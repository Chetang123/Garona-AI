from flask import Flask, render_template, request, jsonify, session, redirect, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from tutor import ask_garona
from garo_brain.memory.conversation import get_recent_context
from garo_brain.knowledge.retrieval import build_language_context
from garo_brain.learning.community import (
    ensure_community_table,
    submit_contribution,
    get_my_contributions
)
import sqlite3
import turso_db
import os
import io
from pypdf import PdfReader
from docx import Document
import hmac
import secrets
import uuid
import subprocess
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

app = Flask(__name__)

# =========================================================
# APP SETTINGS
# =========================================================

app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY is missing. Set it in your .env or deployment environment.")

# Secure browser session cookies.
IS_PRODUCTION = os.getenv("GARONA_ENV", "").strip().lower() == "production"
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION
)

DAILY_REQUEST_LIMIT = 40
IST = ZoneInfo('Asia/Kolkata')
# Use Render persistent storage when configured; otherwise use local database.
DATABASE_DIR = Path(os.getenv(
    "GARONA_DATABASE_DIR",
    str(Path(__file__).resolve().parent / "database")
))
DATABASE_DIR.mkdir(parents=True, exist_ok=True)
DATABASE = DATABASE_DIR / "garona_users.db"

# VOCALTWIN CONFIGURATION
VOCALTWIN_DIR = Path.home() / "my_ai_assistant" / "VocalTwin"
VOICE_PYTHON = VOCALTWIN_DIR / "voice_env" / "bin" / "python"
VOICE_OUTPUT_DIR = Path("static") / "voice"
VOICE_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)



# =========================================================


# DOCUMENT TEXT EXTRACTION

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_CHARS = 50000

def extract_document_text(filename, file_data):
    extension = Path(filename).suffix.lower()

    try:
        if extension == ".pdf":
            reader = PdfReader(io.BytesIO(file_data))

            if reader.is_encrypted:
                raise ValueError("This PDF is password-protected.")

            extracted = "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

        elif extension == ".docx":
            document = Document(io.BytesIO(file_data))
            parts = [
                paragraph.text
                for paragraph in document.paragraphs
                if paragraph.text.strip()
            ]

            for table in document.tables:
                for row in table.rows:
                    parts.append(" | ".join(
                        cell.text.strip() for cell in row.cells
                    ))

            extracted = "\n".join(parts)

        elif extension == ".txt":
            extracted = file_data.decode("utf-8-sig")

        else:
            raise ValueError("Please upload a PDF, DOCX or TXT file.")

    except ValueError:
        raise
    except Exception as error:
        print("DOCUMENT EXTRACTION ERROR:", str(error))
        raise ValueError(
            "Could not read this document. Please check that it is valid."
        )

    extracted = extracted.strip()

    if not extracted:
        raise ValueError(
            "No readable text was found. Scanned PDFs are not supported yet."
        )

    if len(extracted) > MAX_DOCUMENT_CHARS:
        extracted = (
            extracted[:MAX_DOCUMENT_CHARS]
            + "\n[Document text truncated at 50,000 characters.]"
        )

    return extracted

# DATABASE
# =========================================================

def get_db():
    if os.getenv("TURSO_DATABASE_URL"):
        return turso_db.connect()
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

    conn.execute("""
        CREATE TABLE IF NOT EXISTS reviewer_login_attempts (
            client_ip TEXT PRIMARY KEY,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            window_started REAL NOT NULL,
            blocked_until REAL NOT NULL DEFAULT 0
        )
    """)

    # Initialize shared community learning table at startup.
    ensure_community_table(conn)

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
# GARONA AI CHAT PAGE
# =========================================================

@app.route("/chat")
def chat():
    if "user_id" not in session:
        return redirect("/")

    return render_template(
        "index.html",
        username=session.get("username", "User"),
        email=session.get("email", "")
    )


def generate_with_gemini(
    question,
    context=None,
    knowledge_context=None,
    image_data=None,
    image_mime_type=None,
    document_text=None
):
    """Generate a Gemini response with memory, knowledge and attachments."""

    try:
        result = ask_garona(
            question,
            max_output_tokens=8192,
            context=context,
            knowledge_context=knowledge_context,
            image_data=image_data,
            image_mime_type=image_mime_type,
            document_text=document_text
        )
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
        image_data = None
        image_mime_type = None
        document_text = None

        if request.content_type and request.content_type.startswith("multipart/form-data"):
            question = request.form.get("question", "").strip()
            conversation_id = request.form.get("conversation_id")
            image_file = request.files.get("image")
            document_file = request.files.get("file")

            if (
                image_file and image_file.filename
                and document_file and document_file.filename
            ):
                return jsonify({
                    "error": "Please attach either an image or a document, not both."
                }), 400

            if document_file and document_file.filename:
                filename = document_file.filename
                extension = Path(filename).suffix.lower()

                if extension not in {".pdf", ".docx", ".txt"}:
                    return jsonify({
                        "error": "Please upload a PDF, DOCX or TXT file."
                    }), 400

                file_data = document_file.read(MAX_DOCUMENT_BYTES + 1)

                if not file_data:
                    return jsonify({
                        "error": "The uploaded document is empty."
                    }), 400

                if len(file_data) > MAX_DOCUMENT_BYTES:
                    return jsonify({
                        "error": "Document is too large. Maximum size is 10 MB."
                    }), 413

                try:
                    document_text = extract_document_text(filename, file_data)
                except ValueError as error:
                    return jsonify({"error": str(error)}), 400

            if image_file and image_file.filename:
                allowed_mime_types = {
                    "image/png",
                    "image/jpeg",
                    "image/webp"
                }

                image_mime_type = image_file.mimetype

                if image_mime_type not in allowed_mime_types:
                    return jsonify({
                        "error": "Please upload a PNG, JPG, JPEG or WEBP image."
                    }), 400

                image_data = image_file.read(10 * 1024 * 1024 + 1)

                if not image_data:
                    return jsonify({"error": "The uploaded image is empty."}), 400

                if len(image_data) > 10 * 1024 * 1024:
                    return jsonify({
                        "error": "Image is too large. Maximum size is 10 MB."
                    }), 413

            if not question and image_data is not None:
                question = "Please analyse this image and explain what it contains."
            elif not question and document_text is not None:
                question = "Please read the attached document and summarize its contents."

        else:
            data = request.get_json(silent=True) or {}
            question = data.get("question", "").strip()
            conversation_id = data.get("conversation_id")

        if not question:
            return jsonify({"answer": "Please ask a question."}), 400

        user_id = session["user_id"]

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

        if normalized_question in creator_questions and image_data is None:
            answer = (
                "I was created and developed by Chetangku Rangsa Marak, "
                "a B.Sc. Physics student from Garo Hills."
            )
        else:
            context = []

            if conversation_id is not None:
                conn = get_db()
                try:
                    context = get_recent_context(
                        conn,
                        user_id,
                        conversation_id,
                        limit=8
                    )
                finally:
                    conn.close()

            knowledge_conn = get_db()
            try:
                knowledge_context = build_language_context(
                    question,
                    conn=knowledge_conn
                )
            finally:
                knowledge_conn.close()

            result, status = generate_with_gemini(
                question,
                context=context,
                knowledge_context=knowledge_context,
                image_data=image_data,
                image_mime_type=image_mime_type,
                document_text=document_text
            )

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
        user_id = session["user_id"]
        data = request.get_json(silent=True) or {}
        question = data.get("question", "").strip()
        conversation_id = data.get("conversation_id")

        if not question:
            return jsonify({"error": "Please ask a question."}), 400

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

        context = []

        if conversation_id is not None:
            conn = get_db()
            try:
                context = get_recent_context(
                    conn,
                    user_id,
                    conversation_id,
                    limit=8
                )
            finally:
                conn.close()

        knowledge_conn = get_db()
        try:
            knowledge_context = build_language_context(
                question,
                conn=knowledge_conn
            )
        finally:
            knowledge_conn.close()

        result, status = generate_with_gemini(
            question,
            context=context,
            knowledge_context=knowledge_context
        )

        if status != "success":
            return jsonify({
                "error": "Garona AI could not complete your request. Please try again."
            }), 500

        answer = result["answer"]

        saved_id = save_chat_turn(
            user_id,
            conversation_id,
            question,
            answer
        )

        if saved_id is None:
            return jsonify({"error": "Conversation not found."}), 404

        audio_url = None

        try:
            filename = generate_voice(answer)
            audio_url = f"/voice/{filename}"
        except Exception as voice_error:
            print("VOCALTWIN ERROR:", str(voice_error))

        return jsonify({
            "answer": answer,
            "conversation_id": saved_id,
            "audio_url": audio_url
        }), 200

    except Exception as e:
        print("VOICE CHAT ERROR:", str(e))
        return jsonify({
            "error": "Voice chat failed. Please try again."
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




@app.route("/contribute")
def contribute_page():
    if "user_id" not in session:
        return redirect("/")
    return render_template("contribute.html")


# =========================================================
# COMMUNITY LEARNING
# =========================================================

@app.route("/api/learning/contribute", methods=["POST"])
def contribute_learning():
    if "user_id" not in session:
        return jsonify({
            "success": False,
            "error": "Please log in first."
        }), 401

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "error": "Please send valid contribution data."
        }), 400

    conn = get_db()

    try:
        ensure_community_table(conn)

        result = submit_contribution(
            conn=conn,
            user_id=session["user_id"],
            kind=data.get("kind", ""),
            english=data.get("english", ""),
            garo=data.get("garo", ""),
            meaning=data.get("meaning", ""),
            example=data.get("example", ""),
            dialect=data.get(
                "dialect",
                "Standard A·chik (unconfirmed)"
            )
        )

        if result.get("duplicate"):
            return jsonify(result), 409

        return jsonify(result), 201

    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400

    except Exception as e:
        conn.rollback()
        print("COMMUNITY CONTRIBUTION ERROR:", str(e))

        return jsonify({
            "success": False,
            "error": "Could not submit your contribution."
        }), 500

    finally:
        conn.close()


@app.route("/api/learning/my-contributions", methods=["GET"])
def my_learning_contributions():
    if "user_id" not in session:
        return jsonify({
            "success": False,
            "error": "Please log in first."
        }), 401

    conn = get_db()

    try:
        ensure_community_table(conn)

        contributions = get_my_contributions(
            conn,
            session["user_id"]
        )

        return jsonify({
            "success": True,
            "contributions": contributions
        }), 200

    except Exception as e:
        print("COMMUNITY HISTORY ERROR:", str(e))

        return jsonify({
            "success": False,
            "error": "Could not load your contributions."
        }), 500

    finally:
        conn.close()




# =========================================================
# SECURE REVIEWER SYSTEM
# =========================================================

def reviewer_origin_is_valid():
    origin = request.headers.get("Origin", "").rstrip("/")
    expected = request.host_url.rstrip("/")

    return bool(origin) and hmac.compare_digest(origin, expected)


def reviewer_session_is_valid():
    return session.get("reviewer_authenticated") is True


def reviewer_csrf_is_valid():
    token = request.headers.get("X-Garona-CSRF", "")
    expected = session.get("reviewer_csrf_token", "")

    return (
        bool(token)
        and bool(expected)
        and hmac.compare_digest(token, expected)
    )


def reviewer_client_ip():
    if IS_PRODUCTION:
        return request.headers.get("CF-Connecting-IP", "").strip()[:64] or "unknown"
    return (request.remote_addr or "unknown")[:64]


def reviewer_login_is_blocked(conn, client_ip, now):
    row = conn.execute(
        "SELECT blocked_until FROM reviewer_login_attempts WHERE client_ip = ?",
        (client_ip,)
    ).fetchone()
    return bool(row and row["blocked_until"] > now)


def record_reviewer_login_failure(conn, client_ip, now):
    row = conn.execute(
        "SELECT failed_attempts, window_started FROM reviewer_login_attempts WHERE client_ip = ?",
        (client_ip,)
    ).fetchone()

    if row is None or now - row["window_started"] >= 900:
        conn.execute("""
            INSERT OR REPLACE INTO reviewer_login_attempts
            (client_ip, failed_attempts, window_started, blocked_until)
            VALUES (?, 1, ?, 0)
        """, (client_ip, now))
        return

    attempts = row["failed_attempts"] + 1
    blocked_until = now + 900 if attempts >= 5 else 0

    conn.execute("""
        UPDATE reviewer_login_attempts
        SET failed_attempts = ?, blocked_until = ?
        WHERE client_ip = ?
    """, (attempts, blocked_until, client_ip))


def clear_reviewer_login_failures(conn, client_ip):
    conn.execute(
        "DELETE FROM reviewer_login_attempts WHERE client_ip = ?",
        (client_ip,)
    )


@app.route("/api/reviewer/login", methods=["POST"])
def reviewer_login():
    if not reviewer_origin_is_valid():
        return jsonify({
            "success": False,
            "error": "Invalid request origin."
        }), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "error": "Invalid login request."
        }), 400

    configured_secret = os.getenv("GARONA_ADMIN_SECRET")
    submitted_secret = data.get("secret", "")
    client_ip = reviewer_client_ip()
    now = datetime.now().timestamp()

    conn = get_db()
    try:
        if reviewer_login_is_blocked(conn, client_ip, now):
            return jsonify({
                "success": False,
                "error": "Too many failed attempts. Try again in 15 minutes."
            }), 429

        valid = (
            configured_secret
            and len(configured_secret) >= 32
            and isinstance(submitted_secret, str)
            and hmac.compare_digest(submitted_secret, configured_secret)
        )

        if not valid:
            record_reviewer_login_failure(conn, client_ip, now)
            conn.commit()
            return jsonify({
                "success": False,
                "error": "Invalid reviewer credentials."
            }), 401

        clear_reviewer_login_failures(conn, client_ip)
        conn.commit()
    finally:
        conn.close()

    session.clear()
    session["reviewer_authenticated"] = True
    session["reviewer_csrf_token"] = secrets.token_urlsafe(32)

    return jsonify({
        "success": True,
        "message": "Reviewer login successful.",
        "csrf_token": session["reviewer_csrf_token"]
    }), 200


@app.route("/api/reviewer/logout", methods=["POST"])
def reviewer_logout():
    if not reviewer_origin_is_valid():
        return jsonify({
            "success": False,
            "error": "Invalid request origin."
        }), 403

    if not reviewer_session_is_valid():
        return jsonify({
            "success": False,
            "error": "Reviewer login required."
        }), 401

    if not reviewer_csrf_is_valid():
        return jsonify({
            "success": False,
            "error": "Invalid security token."
        }), 403

    session.clear()

    return jsonify({
        "success": True,
        "message": "Reviewer logged out."
    }), 200


@app.route("/api/reviewer/pending", methods=["GET"])
def reviewer_pending():
    if not reviewer_session_is_valid():
        return jsonify({
            "success": False,
            "error": "Reviewer login required."
        }), 401

    conn = get_db()

    try:
        ensure_community_table(conn)

        rows = conn.execute("""
            SELECT
                c.id,
                c.user_id,
                u.username AS contributor_username,
                c.kind,
                c.english,
                c.garo,
                c.meaning,
                c.example,
                c.dialect,
                c.conflict_flag,
                c.created_at
            FROM community_contributions AS c
            LEFT JOIN users AS u ON u.id = c.user_id
            WHERE c.status = 'pending'
            ORDER BY c.id ASC
        """).fetchall()

        return jsonify({
            "success": True,
            "contributions": [dict(row) for row in rows]
        }), 200

    except Exception as e:
        print("REVIEWER QUEUE ERROR:", str(e))

        return jsonify({
            "success": False,
            "error": "Could not load pending contributions."
        }), 500

    finally:
        conn.close()


@app.route(
    "/api/reviewer/review/<int:contribution_id>",
    methods=["POST"]
)
def reviewer_review_contribution(contribution_id):
    if not reviewer_origin_is_valid():
        return jsonify({
            "success": False,
            "error": "Invalid request origin."
        }), 403

    if not reviewer_session_is_valid():
        return jsonify({
            "success": False,
            "error": "Reviewer login required."
        }), 401

    if not reviewer_csrf_is_valid():
        return jsonify({
            "success": False,
            "error": "Invalid security token."
        }), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "error": "Invalid review request."
        }), 400

    new_status = data.get("status")

    if new_status not in ("verified", "rejected"):
        return jsonify({
            "success": False,
            "error": "Status must be verified or rejected."
        }), 400

    notes = data.get("review_notes", "")

    if not isinstance(notes, str):
        return jsonify({
            "success": False,
            "error": "Review notes must be text."
        }), 400

    notes = " ".join(notes.split())

    if len(notes) > 2000:
        return jsonify({
            "success": False,
            "error": "Review notes are too long."
        }), 400

    conn = get_db()

    try:
        ensure_community_table(conn)

        cursor = conn.execute("""
            UPDATE community_contributions
            SET
                status = ?,
                reviewed_by = ?,
                review_notes = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND status = 'pending'
        """, (
            new_status,
            "Garona AI Reviewer",
            notes,
            contribution_id
        ))

        if cursor.rowcount != 1:
            conn.rollback()

            return jsonify({
                "success": False,
                "error": "Contribution not found or already reviewed."
            }), 409

        conn.commit()

        return jsonify({
            "success": True,
            "message": (
                "Contribution approved."
                if new_status == "verified"
                else "Contribution rejected."
            ),
            "contribution_id": contribution_id,
            "status": new_status
        }), 200

    except Exception as e:
        conn.rollback()
        print("REVIEWER DECISION ERROR:", str(e))

        return jsonify({
            "success": False,
            "error": "Could not save the review decision."
        }), 500

    finally:
        conn.close()



@app.route("/reviewer")
def reviewer_page():
    return render_template("reviewer.html")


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
