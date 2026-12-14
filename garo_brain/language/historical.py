import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
OCR_FILE = BASE_DIR / "garo_dictionary_1905_full_ocr.txt"


def search_historical_dictionary(query, max_results=5):
    if not query or not query.strip():
        return []

    if not OCR_FILE.exists():
        return []

    try:
        max_results = max(1, min(int(max_results), 20))
    except (TypeError, ValueError):
        max_results = 5

    keywords = {
        word.casefold()
        for word in re.findall(r"[a-zA-Z]+", query)
        if len(word) > 2
    }

    if not keywords:
        return []

    results = []
    current_page = None
    page_lines = []

    def search_page(page_number, lines):
        text = "".join(lines).strip()

        if not text:
            return

        text_lower = text.casefold()

        matched = [
            word for word in keywords
            if re.search(r"\b" + re.escape(word) + r"\b", text_lower)
        ]

        if not matched:
            return

        results.append({
            "page": page_number,
            "text": text[:2500],
            "matched_keywords": sorted(matched),
            "source": "English-Garo Dictionary (1905)",
            "status": "historical_unverified"
        })

    with OCR_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            page_match = re.match(
                r"===== PDF PAGE (\d+) =====",
                line.strip()
            )

            if page_match:
                if current_page is not None:
                    search_page(current_page, page_lines)

                current_page = int(page_match.group(1))
                page_lines = []
            else:
                page_lines.append(line)

    if current_page is not None:
        search_page(current_page, page_lines)

    return results[:max_results]
