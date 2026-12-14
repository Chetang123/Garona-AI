import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "language_data.json"


def load_language_data():
    if not DATA_FILE.exists():
        return {"entries": []}

    with DATA_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def search_vocabulary(english, verified_only=False):
    data = load_language_data()
    query = english.strip().casefold()

    results = []

    for entry in data.get("entries", []):
        if entry.get("english", "").strip().casefold() != query:
            continue

        if verified_only and entry.get("status") != "verified":
            continue

        results.append(entry)

    return results


def get_verified_vocabulary(english):
    return search_vocabulary(english, verified_only=True)


def get_pending_vocabulary():
    data = load_language_data()

    return [
        entry for entry in data.get("entries", [])
        if entry.get("status") == "pending"
    ]
