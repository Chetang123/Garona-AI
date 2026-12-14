import json
from datetime import datetime, timezone
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "language_data.json"

ALLOWED_STATUSES = {"verified", "rejected", "pending"}


def update_entry_status(english, status, reviewer, notes=""):
    if status not in ALLOWED_STATUSES:
        raise ValueError("Invalid verification status.")

    if status in {"verified", "rejected"} and not reviewer:
        raise ValueError("A reviewer is required.")

    with DATA_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    matches = [
        entry for entry in data["entries"]
        if entry["english"].casefold() == english.strip().casefold()
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Expected one matching entry, found {len(matches)}."
        )

    entry = matches[0]
    entry["status"] = status
    entry["reviewer"] = reviewer
    entry["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    entry["review_notes"] = notes

    temporary_file = DATA_FILE.with_suffix(".tmp")

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")

    temporary_file.replace(DATA_FILE)

    return entry
