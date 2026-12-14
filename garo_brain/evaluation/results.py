import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone

DATABASE = Path(__file__).resolve().parent / "evaluation_history.db"


def save_report(report):
    """Save an evaluation report and its individual test results."""

    conn = sqlite3.connect(DATABASE)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                total_tests INTEGER NOT NULL,
                automatic_tests INTEGER NOT NULL,
                manual_reviews INTEGER NOT NULL,
                average_score REAL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluation_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                test_id TEXT NOT NULL,
                category TEXT NOT NULL,
                status TEXT NOT NULL,
                score REAL,
                answer TEXT,
                FOREIGN KEY (run_id) REFERENCES evaluation_runs(id)
            )
        """)

        cursor = conn.execute("""
            INSERT INTO evaluation_runs (
                created_at,
                total_tests,
                automatic_tests,
                manual_reviews,
                average_score
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            datetime.now(timezone.utc).isoformat(),
            report["total_tests"],
            report["automatic_tests"],
            report["manual_reviews"],
            report["average_score"]
        ))

        run_id = cursor.lastrowid

        for result in report["results"]:
            conn.execute("""
                INSERT INTO evaluation_results (
                    run_id,
                    test_id,
                    category,
                    status,
                    score,
                    answer
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                run_id,
                result["id"],
                result["category"],
                result["status"],
                result.get("score"),
                result.get("answer")
            ))

        conn.commit()
        print(f"Evaluation history saved. Run ID: {run_id}")

        return run_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_evaluation_history(limit=10):
    """Return the most recent evaluation runs."""

    limit = max(1, min(int(limit), 100))

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                total_tests INTEGER NOT NULL,
                automatic_tests INTEGER NOT NULL,
                manual_reviews INTEGER NOT NULL,
                average_score REAL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluation_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                test_id TEXT NOT NULL,
                category TEXT NOT NULL,
                status TEXT NOT NULL,
                score REAL,
                answer TEXT,
                FOREIGN KEY (run_id) REFERENCES evaluation_runs(id)
            )
        """)

        rows = conn.execute("""
            SELECT *
            FROM evaluation_runs
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()
