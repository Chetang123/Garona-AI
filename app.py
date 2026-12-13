import os
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "change-this-secret")
DB_PATH = os.getenv("DATABASE_PATH", "chat_history.db")
MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5")

def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection

def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

@app.route("/")
def home():
    return render_template("index.html")

@app.get("/api/history")
def history():
    with get_db() as db:
        rows = db.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT 30"
        ).fetchall()
    return jsonify([dict(row) for row in reversed(rows)])

@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()

    if not message:
        return jsonify({"error": "Please enter a message."}), 400
    if len(message) > 6000:
        return jsonify({"error": "Message is too long. Please keep it under 6,000 characters."}), 400

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return jsonify({"error": "OPENAI_API_KEY is missing. Add it to your .env file."}), 503

    # Keep a short recent conversation as context.
    with get_db() as db:
        previous = db.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT 10"
        ).fetchall()
        previous = list(reversed(previous))

    conversation = [
        {
            "role": "system",
            "content": (
                "You are Garo AI, a friendly assistant focused on helping people "
                "learn, understand, translate, and write in the Garo language. "
                "You may also answer general questions. Be honest when you are "
                "uncertain about a Garo word, spelling, dialect, or translation; "
                "never invent a translation and present it as certain. When useful, "
                "give the Garo text and an English explanation. Use clear, beginner-friendly language."
            )
        }
    ]
    conversation.extend({"role": row["role"], "content": row["content"]} for row in previous)
    conversation.append({"role": "user", "content": message})

    try:
        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model=MODEL,
            input=conversation
        )
        answer = (response.output_text or "").strip()
        if not answer:
            answer = "I couldn't generate a response. Please try again."
    except Exception as error:
        app.logger.exception("OpenAI request failed")
        return jsonify({"error": "AI request failed. Check your API key, model name, internet connection, and API billing."}), 502

    now = datetime.utcnow().isoformat()
    with get_db() as db:
        db.execute(
            "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
            ("user", message, now)
        )
        db.execute(
            "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
            ("assistant", answer, datetime.utcnow().isoformat())
        )

    return jsonify({"reply": answer})

@app.post("/api/clear")
def clear_history():
    with get_db() as db:
        db.execute("DELETE FROM messages")
    return jsonify({"ok": True})

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
