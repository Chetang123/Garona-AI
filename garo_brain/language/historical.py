import re
from pathlib import Path
from statistics import median


BASE_DIR = Path(__file__).resolve().parents[2]
OCR_FILE = BASE_DIR / "garo_dictionary_1905_full_ocr.txt"


# Detect headwords and their pronunciation.
# One or two spaces are allowed between words in compound headwords.
HEADWORD_RE = re.compile(
    r"^\s*([A-Z][A-Za-z'-]*(?:[ \t]{1,2}[A-Za-z][A-Za-z'-]*)*)"
    r"\s*\([^)]*\)"
)

# Used to estimate the right-column position on each page.
SCAN_RE = re.compile(
    r"(?<![A-Za-z])"
    r"([A-Z][A-Za-z'-]*(?:[ \t]{1,2}[A-Za-z][A-Za-z'-]*)*)"
    r"\s*\([^)]*\)"
)


def normalize(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def infer_column_boundary(lines):
    positions = []

    for line in lines:
        for match in SCAN_RE.finditer(line):
            if match.start() >= 30:
                positions.append(match.start())

    if not positions:
        return None

    return round(median(positions))


def extract_headword(text):
    match = HEADWORD_RE.match(text)

    if not match:
        return ""

    return normalize(match.group(1))


def build_page_entries(lines):
    entries = []
    current_entries = [None, None]

    boundary = infer_column_boundary(lines)

    def close_entry(column_index):
        entry = current_entries[column_index]

        if entry:
            entry["text"] = "\n".join(
                item for item in entry["lines"] if item
            )

            if entry["text"].strip():
                entries.append(entry)

        current_entries[column_index] = None

    for raw_line in lines:
        if not raw_line.strip():
            continue

        if boundary is None:
            left = raw_line.strip()
            right = ""
        else:
            left = raw_line[:boundary].strip()
            right = raw_line[boundary:].strip()

        for column_index, text in enumerate((left, right)):
            text = normalize(text)

            if not text or text in {";", "#", ".", ":"}:
                continue

            headword = extract_headword(text)

            if headword:
                close_entry(column_index)

                current_entries[column_index] = {
                    "headword": headword,
                    "lines": [text]
                }

            elif current_entries[column_index]:
                current_entries[column_index]["lines"].append(text)

    for column_index in range(2):
        close_entry(column_index)

    return entries


def search_historical_dictionary(query, max_results=5):
    if not isinstance(query, str) or not query.strip():
        return []

    if not OCR_FILE.exists():
        return []

    try:
        max_results = max(1, min(int(max_results), 20))
    except (TypeError, ValueError):
        max_results = 5

    query = normalize(query).strip(" ?.!")

    if not query:
        return []

    results = []
    seen = set()

    current_page = None
    page_lines = []

    def search_page(page_number, lines):
        for entry in build_page_entries(lines):
            if entry["headword"].casefold() != query.casefold():
                continue

            snippet = entry["text"][:1200]
            key = (page_number, snippet.casefold())

            if key in seen:
                continue

            seen.add(key)

            results.append({
                "page": page_number,
                "text": snippet,
                "matched_keywords": [query],
                "source": "English-Garo Dictionary (1905)",
                "status": "historical_unverified"
            })

            if len(results) >= max_results:
                return

    try:
        with OCR_FILE.open("r", encoding="utf-8") as file:
            for line in file:
                page_match = re.match(
                    r"^\s*===== PDF PAGE (\d+) =====\s*$",
                    line.strip()
                )

                if page_match:
                    if current_page is not None:
                        search_page(current_page, page_lines)

                    current_page = int(page_match.group(1))
                    page_lines = []

                else:
                    page_lines.append(line.rstrip("\n\r"))

        if current_page is not None and len(results) < max_results:
            search_page(current_page, page_lines)

    except (OSError, UnicodeError) as error:
        print("HISTORICAL DICTIONARY ERROR:", error)
        return []

    return results[:max_results]
