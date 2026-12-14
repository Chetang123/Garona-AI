import json
from pathlib import Path

GRAMMAR_FILE = Path(__file__).resolve().parent / "grammar_data.json"


def load_grammar():
    if not GRAMMAR_FILE.exists():
        return {"rules": []}

    with GRAMMAR_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_grammar_rules(status=None):
    data = load_grammar()
    rules = data.get("rules", [])

    if status is not None:
        rules = [
            rule for rule in rules
            if rule.get("status") == status
        ]

    return rules


def search_grammar(keyword, verified_only=False):
    query = keyword.strip().casefold()

    if not query:
        return []

    rules = get_grammar_rules()

    results = []

    for rule in rules:
        if verified_only and rule.get("status") != "verified":
            continue

        searchable_text = " ".join([
            str(rule.get("topic", "")),
            str(rule.get("explanation", "")),
            str(rule.get("example", ""))
        ]).casefold()

        if query in searchable_text:
            results.append(rule)

    return results
