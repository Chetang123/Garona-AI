import json
from pathlib import Path
from datetime import datetime, timezone

SOURCES_FILE = Path(__file__).resolve().parent / "sources_data.json"


def load_sources():
    if not SOURCES_FILE.exists():
        return {"sources": []}

    with SOURCES_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def add_source(name, source_type, description="", reference=""):
    if not name.strip():
        raise ValueError("Source name is required.")

    data = load_sources()

    source = {
        "id": f"SRC{len(data['sources']) + 1:04d}",
        "name": name.strip(),
        "type": source_type.strip(),
        "description": description.strip(),
        "reference": reference.strip(),
        "added_at": datetime.now(timezone.utc).isoformat()
    }

    data["sources"].append(source)

    temporary_file = SOURCES_FILE.with_suffix(".tmp")

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")

    temporary_file.replace(SOURCES_FILE)

    return source


def get_sources():
    return load_sources().get("sources", [])
