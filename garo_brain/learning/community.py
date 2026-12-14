import re
import sqlite3


ALLOWED_KINDS = {"vocabulary", "grammar"}
MAX_FIELD_LENGTH = 2000


def ensure_community_table(conn):
    """Create the shared community contribution table if needed."""

    conn.execute("""
        CREATE TABLE IF NOT EXISTS community_contributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            english TEXT NOT NULL DEFAULT '',
            garo TEXT NOT NULL DEFAULT '',
            meaning TEXT NOT NULL DEFAULT '',
            example TEXT NOT NULL DEFAULT '',
            dialect TEXT NOT NULL DEFAULT 'Standard A·chik (unconfirmed)',
            status TEXT NOT NULL DEFAULT 'pending',
            conflict_flag INTEGER NOT NULL DEFAULT 0,
            reviewed_by TEXT,
            review_notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            CHECK (kind IN ('vocabulary', 'grammar')),
            CHECK (status IN ('pending', 'verified', 'rejected'))
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_status
        ON community_contributions(status)
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_english
        ON community_contributions(english)
    """)

    conn.commit()


def clean_field(value, field_name, required=False):
    if value is None:
        value = ""
    elif not isinstance(value, str):
        raise ValueError(f"{field_name} must be text.")

    value = re.sub(r"\s+", " ", value).strip()

    if required and not value:
        raise ValueError(f"{field_name} is required.")

    if len(value) > MAX_FIELD_LENGTH:
        raise ValueError(f"{field_name} is too long.")

    return value


def submit_contribution(
    conn,
    user_id,
    kind,
    english="",
    garo="",
    meaning="",
    example="",
    dialect="Standard A·chik (unconfirmed)"
):
    """Save a community contribution for human review."""

    if not user_id:
        raise ValueError("A logged-in user is required.")

    kind = clean_field(kind, "Contribution type", required=True).lower()

    if kind not in ALLOWED_KINDS:
        raise ValueError("Contribution type must be vocabulary or grammar.")

    english = clean_field(english, "English term")
    garo = clean_field(garo, "Garo text")
    meaning = clean_field(meaning, "Meaning")
    example = clean_field(example, "Example")
    dialect = clean_field(dialect, "Dialect", required=True)

    if kind == "vocabulary" and not english:
        raise ValueError("English term is required for vocabulary.")

    if not garo and not meaning and not example:
        raise ValueError("Please provide Garo text, meaning, or an example.")

    conflict_flag = 0

    if kind == "vocabulary" and english:
        existing = conn.execute("""
            SELECT garo, meaning
            FROM community_contributions
            WHERE kind = 'vocabulary'
              AND lower(trim(english)) = lower(trim(?))
              AND status = 'verified'
        """, (english,)).fetchall()

        for row in existing:
            if (
                row["garo"].strip().casefold() != garo.casefold()
                or row["meaning"].strip().casefold() != meaning.casefold()
            ):
                conflict_flag = 1
                break

        duplicate = conn.execute("""
            SELECT id
            FROM community_contributions
            WHERE kind = ?
              AND lower(trim(english)) = lower(trim(?))
              AND lower(trim(garo)) = lower(trim(?))
              AND lower(trim(meaning)) = lower(trim(?))
              AND status != 'rejected'
            LIMIT 1
        """, (kind, english, garo, meaning)).fetchone()

        if duplicate:
            return {
                "success": False,
                "duplicate": True,
                "message": "This contribution already exists."
            }

    cursor = conn.execute("""
        INSERT INTO community_contributions (
            user_id, kind, english, garo, meaning,
            example, dialect, status, conflict_flag
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
    """, (
        user_id, kind, english, garo, meaning,
        example, dialect, conflict_flag
    ))

    conn.commit()

    return {
        "success": True,
        "contribution_id": cursor.lastrowid,
        "status": "pending",
        "conflict_flag": bool(conflict_flag),
        "message": "Contribution submitted for review."
    }


def get_my_contributions(conn, user_id, limit=50):
    """Return only contributions belonging to the requesting user."""

    limit = max(1, min(int(limit), 100))

    rows = conn.execute("""
        SELECT id, kind, english, garo, meaning, example,
               dialect, status, conflict_flag, created_at,
               review_notes
        FROM community_contributions
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT ?
    """, (user_id, limit)).fetchall()

    return [dict(row) for row in rows]
