import sqlite3
from .results import DATABASE


def compare_evaluations():
    """Compare the two most recent evaluation runs."""

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    try:
        runs = conn.execute("""
            SELECT *
            FROM evaluation_runs
            ORDER BY id DESC
            LIMIT 2
        """).fetchall()

        if not runs:
            return {"status": "no_data"}

        latest = dict(runs[0])

        if len(runs) < 2:
            return {
                "status": "need_two_runs",
                "latest": latest
            }

        previous = dict(runs[1])

        old_score = previous["average_score"]
        new_score = latest["average_score"]

        if old_score is not None and new_score is not None:
            score_change = round(new_score - old_score, 2)
        else:
            score_change = None

        latest_results = conn.execute("""
            SELECT test_id, category, status, score
            FROM evaluation_results
            WHERE run_id = ?
            ORDER BY id
        """, (latest["id"],)).fetchall()

        previous_results = conn.execute("""
            SELECT test_id, category, status, score
            FROM evaluation_results
            WHERE run_id = ?
        """, (previous["id"],)).fetchall()

        previous_scores = {
            row["test_id"]: row["score"]
            for row in previous_results
        }

        test_comparison = []

        for row in latest_results:
            old = previous_scores.get(row["test_id"])
            new = row["score"]

            change = (
                round(new - old, 2)
                if old is not None and new is not None
                else None
            )

            test_comparison.append({
                "test_id": row["test_id"],
                "category": row["category"],
                "previous_score": old,
                "latest_score": new,
                "change": change,
                "status": row["status"]
            })

        return {
            "status": "comparison_ready",
            "previous_run": previous,
            "latest_run": latest,
            "score_change": score_change,
            "test_comparison": test_comparison
        }

    finally:
        conn.close()


if __name__ == "__main__":
    report = compare_evaluations()

    print("\n========== GARONA PERFORMANCE COMPARISON ==========")

    if report["status"] == "no_data":
        print("No evaluation runs found.")

    elif report["status"] == "need_two_runs":
        print("Only one evaluation run exists.")
        print("A second run is needed for comparison.")

    else:
        print("Previous score:", report["previous_run"]["average_score"])
        print("Latest score:", report["latest_run"]["average_score"])
        print("Score change:", report["score_change"])

        print("\nIndividual test comparisons:")

        for test in report["test_comparison"]:
            print(test)
