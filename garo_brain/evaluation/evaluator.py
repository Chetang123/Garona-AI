from tutor import ask_garona
from .test_cases import TEST_CASES
from .results import save_report


def evaluate_answer(test, answer):
    """Basic keyword-based evaluation."""

    if test.get("manual_review"):
        return {
            "score": None,
            "status": "needs_human_review"
        }

    answer_lower = answer.lower()

    keywords = test.get("keywords", [])

    matched = [
        word for word in keywords
        if word.lower() in answer_lower
    ]

    score = round(len(matched) / len(keywords) * 100) if keywords else 0

    return {
        "score": score,
        "status": "passed" if score == 100 else "needs_review",
        "matched_keywords": matched,
        "missing_keywords": [
            word for word in keywords
            if word not in matched
        ]
    }


def run_evaluation():
    """Run all predefined Garona intelligence tests."""

    results = []

    for test in TEST_CASES:
        print(f"\nRunning: {test['id']} - {test['category']}")

        response = ask_garona(
            test["question"],
            max_output_tokens=512
        )

        if not response or not response.get("answer"):
            results.append({
                "id": test["id"],
                "category": test["category"],
                "status": "generation_failed",
                "score": None
            })
            continue

        answer = response["answer"]
        evaluation = evaluate_answer(test, answer)

        results.append({
            "id": test["id"],
            "category": test["category"],
            "question": test["question"],
            "answer": answer,
            **evaluation
        })

        print("Answer:", answer)
        print("Evaluation:", evaluation["status"])

    automatic_results = [
        result for result in results
        if result["score"] is not None
    ]

    average_score = (
        round(
            sum(r["score"] for r in automatic_results)
            / len(automatic_results),
            2
        )
        if automatic_results else None
    )

    return {
        "total_tests": len(results),
        "automatic_tests": len(automatic_results),
        "manual_reviews": sum(
            1 for r in results
            if r["status"] == "needs_human_review"
        ),
        "average_score": average_score,
        "results": results
    }


if __name__ == "__main__":
    report = run_evaluation()
    save_report(report)

    print("\n========== GARONA EVALUATION REPORT ==========")
    print("Total tests:", report["total_tests"])
    print("Automatic tests:", report["automatic_tests"])
    print("Manual reviews:", report["manual_reviews"])
    print("Average keyword score:", report["average_score"])
