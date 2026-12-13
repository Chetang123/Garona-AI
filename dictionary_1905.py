import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DICTIONARY_FILE = os.path.join(
    BASE_DIR, "garo_dictionary_1905_full_ocr.txt"
)

def search_1905_dictionary(question, max_results=5):
    if not os.path.exists(DICTIONARY_FILE):
        return ""

    with open(DICTIONARY_FILE, "r", encoding="utf-8") as file:
        lines = file.readlines()

    words = re.findall(r"[a-zA-Z]+", question.lower())
    stop_words = {
        "what", "is", "the", "in", "garo", "meaning",
        "of", "explain", "tell", "me", "a", "an",
        "how", "does", "define", "please"
    }

    keywords = {
        word for word in words
        if len(word) > 2 and word not in stop_words
    }

    if not keywords:
        return ""

    matches = []

    for index, line in enumerate(lines):
        lower_line = line.lower()

        if any(re.search(r"\b" + re.escape(word) + r"\b", lower_line)
               for word in keywords):

            start = max(0, index - 1)
            end = min(len(lines), index + 3)
            passage = "".join(lines[start:end]).strip()

            if passage and passage not in matches:
                matches.append(passage)

            if len(matches) >= max_results:
                break

    if not matches:
        return ""

    return "\n\n".join(matches)[:5000]
