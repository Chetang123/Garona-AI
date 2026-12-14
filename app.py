from flask import Flask, render_template, request, jsonify, session, redirect, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from tutor import ask_garona
import sqlite3
import os
import uuid
import subprocess
from pathlib import Path
from urllib.parse import urlparse
from ddgs import DDGS
from datetime import datetime
from zoneinfo import ZoneInfo

app = Flask(__name__)
CORS(app, supports_credentials=True)

# =========================================================
# APP SETTINGS
# =========================================================

app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY is missing. Set it in your .env or deployment environment.")

DAILY_REQUEST_LIMIT = 40
IST = ZoneInfo('Asia/Kolkata')
DATABASE = Path(__file__).resolve().parent / "database" / "garona_users.db"
DATABASE.parent.mkdir(parents=True, exist_ok=True)

# VOCALTWIN CONFIGURATION
VOCALTWIN_DIR = Path.home() / "my_ai_assistant" / "VocalTwin"
VOICE_PYTHON = VOCALTWIN_DIR / "voice_env" / "bin" / "python"
VOICE_OUTPUT_DIR = Path("static") / "voice"
VOICE_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)



# =========================================================
# DATABASE
# =========================================================

def get_db():
    conn = sqlite3.connect(str(DATABASE), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT 'New Chat',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_request_usage (
            user_id INTEGER NOT NULL,
            usage_date TEXT NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, usage_date),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


# Create database when app starts
init_db()



def current_ist_date():
    return datetime.now(IST).date().isoformat()


def consume_daily_request(user_id):
    """Atomically allow at most 40 requests per user per IST date."""

    usage_date = current_ist_date()
    conn = get_db()

    try:
        conn.execute("BEGIN IMMEDIATE")

        conn.execute(
            """INSERT OR IGNORE INTO daily_request_usage
               (user_id, usage_date, request_count)
               VALUES (?, ?, 0)""",
            (user_id, usage_date)
        )

        conn.execute(
            """UPDATE daily_request_usage
               SET request_count = request_count + 1
               WHERE user_id = ? AND usage_date = ?
                 AND request_count < ?""",
            (user_id, usage_date, DAILY_REQUEST_LIMIT)
        )

        if conn.execute("SELECT changes()").fetchone()[0] != 1:
            conn.rollback()
            return False

        row = conn.execute(
            """SELECT request_count FROM daily_request_usage
               WHERE user_id = ? AND usage_date = ?""",
            (user_id, usage_date)
        ).fetchone()

        conn.commit()

        print(
            f"PRIVATE USAGE: user={user_id}, date={usage_date}, "
            f"requests={row['request_count']}/{DAILY_REQUEST_LIMIT}"
        )
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_owned_conversation(user_id, conversation_id):
    """Return a conversation only if it belongs to this user."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id FROM conversations WHERE id=? AND user_id=?",
            (conversation_id, user_id)
        ).fetchone()
    finally:
        conn.close()


def save_chat_turn(user_id, conversation_id, question, answer):
    """Create or update a user's conversation and save both messages."""
    conn = get_db()
    try:
        if conversation_id is not None:
            conversation = conn.execute(
                "SELECT id FROM conversations WHERE id=? AND user_id=?",
                (conversation_id, user_id)
            ).fetchone()

            if not conversation:
                return None

            chat_id = conversation["id"]
        else:
            title = question[:60] or "New Chat"
            cursor = conn.execute(
                "INSERT INTO conversations (user_id, title) VALUES (?, ?)",
                (user_id, title)
            )
            chat_id = cursor.lastrowid

        conn.execute(
            """INSERT INTO messages
               (conversation_id, user_id, role, content)
               VALUES (?, ?, 'user', ?)""",
            (chat_id, user_id, question)
        )

        conn.execute(
            """INSERT INTO messages
               (conversation_id, user_id, role, content)
               VALUES (?, ?, 'assistant', ?)""",
            (chat_id, user_id, answer)
        )

        conn.execute(
            "UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=?",
            (chat_id, user_id)
        )

        conn.commit()
        return chat_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# =========================================================
# VOCALTWIN VOICE GENERATION
# =========================================================

def generate_voice(text):
    request_id = str(uuid.uuid4())

    text_dir = VOCALTWIN_DIR / "voice_requests" / request_id / "text"
    output_dir = VOCALTWIN_DIR / "voice_requests" / request_id / "outputs"

    text_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    (text_dir / "answer.txt").write_text(text, encoding="utf-8")

    result = subprocess.run(
        [
            str(VOICE_PYTHON),
            "main.py",
            "synthesize",
            "--text_dir", str(text_dir),
            "--checkpoint_dir", "checkpoints",
            "--output_dir", str(output_dir),
            "--language", "EN"
        ],
        cwd=str(VOCALTWIN_DIR),
        capture_output=True,
        text=True,
        timeout=180
    )

    if result.returncode != 0:
        print("VOCALTWIN ERROR:", result.stderr)
        raise RuntimeError("Voice generation failed.")

    audio_files = list(output_dir.glob("*.wav"))

    if not audio_files:
        raise RuntimeError("No audio file was generated.")

    filename = f"{request_id}.wav"
    destination = VOICE_OUTPUT_DIR / filename

    import shutil
    shutil.copy2(audio_files[0], destination)

    return filename


@app.route("/voice/<filename>")
def serve_voice(filename):
    if not filename.endswith(".wav") or "/" in filename or "\\" in filename:
        return jsonify({"error": "Invalid audio file."}), 400

    return send_from_directory(VOICE_OUTPUT_DIR, filename)

# =========================================================
# LOGIN PAGE
# =========================================================

@app.route("/")
def home():

    if "user_id" in session:
        return redirect("/chat")

    return render_template("login.html")


# =========================================================
# SIGN UP
# =========================================================

@app.route("/signup", methods=["POST"])
def signup():

    try:

        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "message": "Please enter your information."
            }), 400

        username = data.get("username", "").strip()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        # Check fields
        if not username:
            return jsonify({
                "success": False,
                "message": "Please enter a username."
            }), 400

        if not email:
            return jsonify({
                "success": False,
                "message": "Please enter your email."
            }), 400

        if not password:
            return jsonify({
                "success": False,
                "message": "Please enter a password."
            }), 400

        if len(password) < 6:
            return jsonify({
                "success": False,
                "message": "Password must be at least 6 characters."
            }), 400

        conn = get_db()

        # Check existing email
        existing_user = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing_user:

            conn.close()

            return jsonify({
                "success": False,
                "message": "An account with this email already exists."
            }), 409

        # Hash password
        password_hash = generate_password_hash(password)

        # Create user
        cursor = conn.execute(
            """
            INSERT INTO users (username, email, password)
            VALUES (?, ?, ?)
            """,
            (username, email, password_hash)
        )

        user_id = cursor.lastrowid

        conn.commit()
        conn.close()

        # Log user in automatically
        session.clear()

        session["user_id"] = user_id
        session["username"] = username
        session["email"] = email

        session.modified = True

        return jsonify({
            "success": True,
            "message": "Account created successfully.",
            "redirect": "/chat"
        }), 200

    except Exception as e:

        print("\n==============================")
        print("SIGNUP ERROR:")
        print(str(e))
        print("==============================\n")

        return jsonify({
            "success": False,
            "message": "Could not create your account."
        }), 500


# =========================================================
# LOGIN
# =========================================================

@app.route("/login", methods=["POST"])
def login():
    try:
        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "message": "Please enter your email and password."
            }), 400

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        if not email or not password:
            return jsonify({
                "success": False,
                "message": "Please enter your email and password."
            }), 400

        conn = get_db()

        user = conn.execute(
            "SELECT id, username, email, password FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if user is None:
            return jsonify({
                "success": False,
                "message": "No account was found with this email."
            }), 401

        if not check_password_hash(user["password"], password):
            return jsonify({
                "success": False,
                "message": "Incorrect password."
            }), 401

        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["email"] = user["email"]
        session.modified = True

        return jsonify({
            "success": True,
            "message": "Login successful.",
            "redirect": "/chat"
        }), 200

    except Exception as e:
        print("LOGIN ERROR:")
        print(str(e))

        return jsonify({
            "success": False,
            "message": "Login failed. Please try again."
        }), 500

# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")


# =========================================================
# WEB SOURCE RETRIEVAL
# =========================================================

TRUSTED_SOURCE_DOMAINS = (
    "nasa.gov",
    "nist.gov",
    "cern.ch",
    "iisc.ac.in",
    "iit.ac.in",
    "iitg.ac.in",
    "gov.in",
    "edu",
    "britannica.com",
    "phys.libretexts.org",
    "openstax.org",
    "who.int",
    "un.org",
)

def is_trusted_source(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()

        if parsed.scheme not in ("http", "https"):
            return False

        if not host or parsed.username or parsed.password:
            return False

        return any(
            host == domain or host.endswith("." + domain)
            for domain in TRUSTED_SOURCE_DOMAINS
        )
    except Exception:
        return False


def search_reliable_sources(question, max_results=5):
    sources = []

    try:
        results = DDGS().text(question, max_results=12)

        for result in results:
            url = result.get("href", "")
            title = result.get("title", "").strip()
            description = result.get("body", "").strip()

            if not title or not description or not is_trusted_source(url):
                continue

            sources.append({
                "title": title,
                "url": url,
                "description": description[:1500]
            })

            if len(sources) >= max_results:
                break

    except Exception as e:
        print("SOURCE SEARCH ERROR:", str(e))

    return sources


# =========================================================
# GARONA AI CHAT PAGE
# =========================================================

@app.route("/chat")
def chat():
    if "user_id" not in session:
        return redirect("/")

    return render_template("index.html")


def generate_with_gemini(question):
    """Generate a Gemini response with the existing output limit."""

    try:
        result = ask_garona(question, max_output_tokens=1024)
    except Exception as e:
        print("GEMINI GENERATION ERROR:", str(e))
        return None, "generation_error"

    if result is None:
        return None, "generation_error"

    return result, "success"


@app.route("/ask", methods=["POST"])
def ask():
    if "user_id" not in session:
        return jsonify({
            "error": "Please log in first.",
            "login_required": True
        }), 401

    try:
        data = request.get_json(silent=True) or {}
        question = data.get("question", "").strip()

        if not question:
            return jsonify({"answer": "Please ask a question."}), 400

        user_id = session["user_id"]
        conversation_id = data.get("conversation_id")

        if conversation_id is not None:
            try:
                conversation_id = int(conversation_id)
            except (TypeError, ValueError):
                return jsonify({"error": "Invalid conversation."}), 400

            if not get_owned_conversation(user_id, conversation_id):
                return jsonify({"error": "Conversation not found."}), 404

        if not consume_daily_request(user_id):
            return jsonify({
                "daily_limit_reached": True,
                "error": "Today's usage limit has been reached. Please try again tomorrow."
            }), 429

        creator_questions = [
            "who created you", "who made you", "who is your creator",
            "who developed you", "who built you", "who developed garona ai",
            "who created garona ai", "who made garona ai", "who built garonaai"
        ]

        normalized_question = (
            question.lower().strip().replace("?", "").replace(".", "")
        )

        if normalized_question in creator_questions:
            answer = (
                "I was created and developed by Chetangku Rangsa Marak, "
                "a B.Sc. Physics student from Garo Hills."
            )
        else:
            result, status = generate_with_gemini(question)

            if status != "success":
                return jsonify({
                    "error": "Garona AI could not complete your request. Please try again."
                }), 500

            answer = result["answer"]

        saved_id = save_chat_turn(
            user_id, conversation_id, question, answer
        )

        if saved_id is None:
            return jsonify({"error": "Conversation not found."}), 404

        return jsonify({
            "answer": answer,
            "conversation_id": saved_id
        }), 200

    except Exception as e:
        print("APP ERROR:", str(e))
        return jsonify({
            "error": "Garona AI encountered a problem. Please try again."
        }), 500


@app.route("/ask_voice", methods=["POST"])
def ask_voice():
    if "user_id" not in session:
        return jsonify({
            "error": "Please log in first.",
            "login_required": True
        }), 401

    try:
        data = request.get_json(silent=True) or {}
        question = data.get("question", "").strip()

        if not question:
            return jsonify({"error": "Please ask a question."}), 400

        if not consume_daily_request(session["user_id"]):
            return jsonify({
                "daily_limit_reached": True,
                "error": "Today's usage limit has been reached. Please try again tomorrow."
            }), 429

        result, status = generate_with_gemini(question)

        if status != "success":
            return jsonify({
                "error": "Garona AI could not complete your request. Please try again."
            }), 500

        answer = result["answer"]

        # Generate audio for the Gemini response.
        filename = generate_voice(answer)

        return jsonify({
            "answer": answer,
            "audio_url": f"/voice/{filename}"
        }), 200

    except Exception as e:
        print("VOICE CHAT ERROR:", str(e))
        return jsonify({
            "error": "Voice generation failed. Please try again."
        }), 500


@app.route("/api/conversations", methods=["GET"])
def list_conversations():
    if "user_id" not in session:
        return jsonify({"error": "Please log in first."}), 401

    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT id, title, created_at, updated_at
               FROM conversations
               WHERE user_id=?
               ORDER BY updated_at DESC""",
            (session["user_id"],)
        ).fetchall()

        return jsonify({"conversations": [dict(row) for row in rows]})
    finally:
        conn.close()


@app.route("/api/conversations/<int:conversation_id>", methods=["GET"])
def get_conversation(conversation_id):
    if "user_id" not in session:
        return jsonify({"error": "Please log in first."}), 401

    conn = get_db()
    try:
        conversation = conn.execute(
            """SELECT id, title, created_at, updated_at
               FROM conversations
               WHERE id=? AND user_id=?""",
            (conversation_id, session["user_id"])
        ).fetchone()

        if not conversation:
            return jsonify({"error": "Conversation not found."}), 404

        messages = conn.execute(
            """SELECT role, content, created_at
               FROM messages
               WHERE conversation_id=? AND user_id=?
               ORDER BY id ASC""",
            (conversation_id, session["user_id"])
        ).fetchall()

        return jsonify({
            "conversation": dict(conversation),
            "messages": [dict(message) for message in messages]
        })
    finally:
        conn.close()


@app.route("/upgrade")
def upgrade():

    # Must be logged in
    if "user_id" not in session:
        return redirect("/")

    return """
    <!DOCTYPE html>

    <html>

    <head>

        <meta charset="UTF-8">

        <meta name="viewport"
              content="width=device-width, initial-scale=1.0">

        <title>Upgrade Garona AI</title>

        <style>

            body {
                margin: 0;
                font-family: Arial, sans-serif;
                background: #f7f9fc;
                display: flex;
                align-items: center;
                justify-content: center;
                min-height: 100vh;
                text-align: center;
            }

            .box {
                background: white;
                padding: 40px 30px;
                border-radius: 20px;
                max-width: 400px;
                width: calc(100% - 40px);
                box-shadow: 0 20px 60px rgba(0,0,0,.12);
            }

            .logo {
                width: 65px;
                height: 65px;
                margin: auto;
                border-radius: 18px;
                background: linear-gradient(
                    135deg,
                    #2563eb,
                    #7c3aed
                );
                color: white;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 32px;
                font-weight: bold;
            }

            h1 {
                margin-top: 20px;
            }

            p {
                color: #6b7280;
                line-height: 1.6;
            }

            button {
                width: 100%;
                padding: 14px;
                border: none;
                border-radius: 10px;
                background: linear-gradient(
                    135deg,
                    #2563eb,
                    #7c3aed
                );
                color: white;
                font-size: 15px;
                font-weight: bold;
                cursor: pointer;
                margin-top: 15px;
            }

        </style>

    </head>

    <body>

        <div class="box">

            <div class="logo">G</div>

            <h1>Upgrade Garona AI</h1>

            <p>
                You have used all 20 free questions.
            </p>

            <p>
                Upgrade your account to continue
                using Garona AI.
            </p>

            <button onclick="alert('Payment system coming soon.')">
                Continue to Payment
            </button>

            <button
                onclick="window.location.href='/chat'"
                style="
                    background:#e5e7eb;
                    color:#111827;
                "
            >
                Back to Garona AI
            </button>

        </div>

    </body>

    </html>
    """


# =========================================================
# START SERVER
# =========================================================

if __name__ == "__main__":

    print("")
    print("==============================")
    print("       GARONA AI RUNNING")
    print("==============================")
    print("http://127.0.0.1:5001")
    print("")

    app.run(
        host="0.0.0.0",
        port=5001,
        debug=True
    )
