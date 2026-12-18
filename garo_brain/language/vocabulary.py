import csv
import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "language_data.json"

CSV_FILE = (
    Path(__file__).resolve().parents[1]
    / "knowledge"
    / "vocabulary"
    / "english_garo_2000.csv"
)


def load_language_data():
    entries = []

    # Load existing JSON vocabulary.
    if DATA_FILE.exists():
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
            entries.extend(data.get("entries", []))

    # Load the new English-Garo CSV vocabulary.
    if CSV_FILE.exists():
        with CSV_FILE.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:
            reader = csv.DictReader(file)

            for row in reader:
                english = (row.get("english") or "").strip()
                garo = (row.get("garo") or "").strip()

                if not english or not garo:
                    continue

                entries.append({
                    "english": english,
                    "garo": garo,
                    "meaning": row.get("meaning", ""),
                    "example": row.get("example", ""),
                    "category": row.get("category", ""),
                    "status": row.get("status", "user_provided"),
                    "source": "english_garo_csv"
                })

    return {"entries": entries}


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
        if entry.get("status") in ("pending", "user_provided")
    ]
