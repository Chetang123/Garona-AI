import sqlite3
from .results import DATABASE


def get_category_analytics():
    """Calculate evaluation performance by category."""

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute("""
            SELECT
                category,
                COUNT(*) AS total_tests,
                SUM(CASE WHEN score IS NOT NULL THEN 1 ELSE 0 END)
                    AS automatic_tests,
                SUM(CASE WHEN status = 'needs_human_review'
                    THEN 1 ELSE 0 END) AS manual_reviews,
                AVG(score) AS average_score
            FROM evaluation_results
            GROUP BY category
            ORDER BY category
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def print_analytics():
    categories = get_category_analytics()

    print("\n========== GARONA CATEGORY ANALYTICS ==========")

    if not categories:
        print("No evaluation results available yet.")
        return

    for item in categories:
        print(f"\nCategory: {item['category']}")
        print("Total tests:", item["total_tests"])
        print("Automatic tests:", item["automatic_tests"])
        print("Manual reviews:", item["manual_reviews"])

        score = item["average_score"]

        if score is not None:
            print("Average keyword score:", round(score, 2))
        else:
            print("Average keyword score: Not available")


if __name__ == "__main__":
    print_analytics()
