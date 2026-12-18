import re

from garo_brain.language.vocabulary import load_language_data
from garo_brain.language.grammar import get_grammar_rules
from garo_brain.language.historical import search_historical_dictionary


QUESTION_STOPWORDS = {
    "you", "what", "is", "how", "do", "does", "did",
    "the", "a", "an", "in", "on", "at", "for", "to",
    "of", "and", "or", "with", "from", "can", "could",
    "would", "should", "please", "tell", "me", "explain",
    "say", "word", "words", "meaning", "garo"
}


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def phrase_matches(phrase, question):
    phrase = normalize_text(phrase).casefold()
    question = normalize_text(question).casefold()

    if not phrase or not question:
        return False

    # Prevent ordinary question words from matching accidentally.
    if phrase in QUESTION_STOPWORDS and phrase != question:
        return False

    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return re.search(pattern, question) is not None


def format_original_content(content):
    if isinstance(content, dict):
        return "; ".join(
            f"{normalize_text(key)}: {normalize_text(value)}"
            for key, value in content.items()
            if value
        )

    if isinstance(content, (list, tuple, set)):
        return "; ".join(
            normalize_text(item)
            for item in content
            if item
        )

    return normalize_text(content)


def get_verified_community_knowledge(
    conn,
    question,
    max_vocabulary=8,
    max_grammar=5
):
    """Retrieve only reviewed and verified community knowledge."""

    if conn is None:
        return [], []

    question = normalize_text(question)

    if not question:
        return [], []

    vocabulary = []
    grammar = []

    rows = conn.execute("""
        SELECT kind, english, garo, meaning, example, dialect
        FROM community_contributions
        WHERE status = 'verified'
        ORDER BY reviewed_at DESC, id DESC
    """).fetchall()

    for row in rows:
        entry = dict(row)

        if entry["kind"] == "vocabulary":
            if (
                phrase_matches(entry["english"], question)
                and len(vocabulary) < max_vocabulary
            ):
                vocabulary.append(entry)

        elif entry["kind"] == "grammar":
            topic = normalize_text(entry["english"])

            if (
                topic
                and phrase_matches(topic, question)
                and len(grammar) < max_grammar
            ):
                grammar.append(entry)

    return vocabulary, grammar


def build_language_context(
    question,
    max_vocabulary=8,
    max_grammar=5,
    conn=None
):
    question = normalize_text(question)

    if not question:
        return ""

    data = load_language_data()

    verified_results = []
    pending_results = []
    user_provided_results = []

    # Keep track of relevant English terms for historical lookup.
    historical_candidates = []

    for entry in data.get("entries", []):
        english = normalize_text(entry.get("english"))

        if not phrase_matches(english, question):
            continue

        status = entry.get("status", "missing")
        source = entry.get("source", "")

        if english and english.casefold() not in {
            item.casefold() for item in historical_candidates
        }:
            historical_candidates.append(english)

        if status == "verified":
            if len(verified_results) < max_vocabulary:
                verified_results.append(entry)

        elif status == "user_provided" and source == "english_garo_csv":
            if len(user_provided_results) < max_vocabulary:
                user_provided_results.append(entry)

        elif status == "pending" and source == "garo_dictionary.py":
            if len(pending_results) < max_vocabulary:
                pending_results.append(entry)

    sections = []

    # 1. Verified vocabulary
    if verified_results:
        formatted = []

        for entry in verified_results:
            formatted.append("\n".join([
                f"English: {normalize_text(entry.get('english'))}",
                "Garo information: " + format_original_content(
                    entry.get("original_content", entry.get("garo", ""))
                ),
                f"Source: {normalize_text(entry.get('source'))}",
                "Status: verified"
            ]))

        sections.append(
            "VERIFIED GARO VOCABULARY:\n" + "\n\n".join(formatted)
        )

    # 2. Original custom dictionary
    if pending_results:
        formatted = []

        for entry in pending_results:
            formatted.append("\n".join([
                f"English: {normalize_text(entry.get('english'))}",
                "Original Garo information: " + format_original_content(
                    entry.get("original_content", "")
                ),
                f"Dialect: {normalize_text(entry.get('dialect'))}",
                f"Source: {normalize_text(entry.get('source'))}",
                "Status: pending review; not independently verified"
            ]))

        sections.append(
            "ORIGINAL CUSTOM DICTIONARY "
            "(PENDING REVIEW, NOT VERIFIED):\n"
            + "\n\n".join(formatted)
        )

    # 3. User-provided CSV vocabulary
    if user_provided_results:
        formatted = []

        for entry in user_provided_results:
            formatted.append("\n".join([
                f"English: {normalize_text(entry.get('english'))}",
                f"User-provided Garo: {normalize_text(entry.get('garo'))}",
                f"Meaning: {normalize_text(entry.get('meaning'))}",
                f"Example: {normalize_text(entry.get('example'))}",
                f"Source: {normalize_text(entry.get('source'))}",
                "Status: user-provided; not independently verified"
            ]))

        sections.append(
            "USER-PROVIDED ENGLISH-GARO VOCABULARY:\n"
            + "\n\n".join(formatted)
        )

    # 4. Verified grammar
    grammar_results = []

    for rule in get_grammar_rules(status="verified"):
        topic = normalize_text(rule.get("topic"))

        if topic and phrase_matches(topic, question):
            grammar_results.append(rule)

            if topic.casefold() not in {
                item.casefold() for item in historical_candidates
            }:
                historical_candidates.append(topic)

        if len(grammar_results) >= max_grammar:
            break

    if grammar_results:
        formatted = []

        for rule in grammar_results:
            formatted.append("\n".join([
                f"Topic: {normalize_text(rule.get('topic'))}",
                f"Explanation: {normalize_text(rule.get('explanation'))}",
                f"Example: {normalize_text(rule.get('example'))}",
                "Status: verified"
            ]))

        sections.append(
            "VERIFIED GARO GRAMMAR:\n" + "\n\n".join(formatted)
        )

    # 5. Verified community contributions
    community_vocabulary, community_grammar = (
        get_verified_community_knowledge(
            conn,
            question,
            max_vocabulary=max_vocabulary,
            max_grammar=max_grammar
        )
    )

    for entry in community_vocabulary:
        term = normalize_text(entry.get("english"))
        if term and term.casefold() not in {
            item.casefold() for item in historical_candidates
        }:
            historical_candidates.append(term)

    for entry in community_grammar:
        term = normalize_text(entry.get("english"))
        if term and term.casefold() not in {
            item.casefold() for item in historical_candidates
        }:
            historical_candidates.append(term)

    if community_vocabulary:
        formatted = []

        for entry in community_vocabulary:
            formatted.append("\n".join([
                f"English: {normalize_text(entry.get('english'))}",
                f"Garo: {normalize_text(entry.get('garo'))}",
                f"Meaning: {normalize_text(entry.get('meaning'))}",
                f"Example: {normalize_text(entry.get('example'))}",
                f"Dialect: {normalize_text(entry.get('dialect'))}",
                "Status: verified community contribution"
            ]))

        sections.append(
            "VERIFIED COMMUNITY VOCABULARY:\n"
            + "\n\n".join(formatted)
        )

    if community_grammar:
        formatted = []

        for entry in community_grammar:
            formatted.append("\n".join([
                f"Topic: {normalize_text(entry.get('english'))}",
                f"Garo grammar: {normalize_text(entry.get('garo'))}",
                f"Explanation: {normalize_text(entry.get('meaning'))}",
                f"Example: {normalize_text(entry.get('example'))}",
                f"Dialect: {normalize_text(entry.get('dialect'))}",
                "Status: verified community contribution"
            ]))

        sections.append(
            "VERIFIED COMMUNITY GRAMMAR:\n"
            + "\n\n".join(formatted)
        )

    # 6. Historical dictionary: search matched terms, not the whole question.
    historical_results = []
    historical_seen = set()

    for candidate in historical_candidates:
        results = search_historical_dictionary(
            candidate,
            max_results=2
        )

        for result in results:
            key = (
                result.get("page"),
                normalize_text(result.get("text")).casefold()
            )

            if key in historical_seen:
                continue

            historical_seen.add(key)
            historical_results.append(result)

            if len(historical_results) >= 3:
                break

        if len(historical_results) >= 3:
            break

    if historical_results:
        formatted = []

        for result in historical_results:
            formatted.append("\n".join([
                f"Source: {result.get('source', 'Historical dictionary')}",
                f"PDF page: {result.get('page')}",
                "Matched keywords: " + ", ".join(
                    result.get("matched_keywords", [])
                ),
                "Historical OCR text: " + normalize_text(
                    result.get("text")
                ),
                "Status: historical and unverified"
            ]))

        sections.append(
            "HISTORICAL GARO DICTIONARY REFERENCES "
            "(1905, OCR, NOT MODERN VERIFIED KNOWLEDGE):\n"
            + "\n\n".join(formatted)
        )

    if not sections:
        return ""

    return (
        "GARONA AI LANGUAGE KNOWLEDGE CONTEXT\n\n"
        "Use these sources according to their status. "
        "Verified information may be treated as reviewed knowledge. "
        "Pending and user-provided information is reference material, "
        "not independently verified. Historical OCR material is old "
        "dictionary evidence and may contain recognition errors. "
        "Never present historical or unverified material as modern "
        "verified A·chik Garo. Do not invent translations or grammar. "
        "If sources disagree, explain the uncertainty. "
        "If reliable information is unavailable, say so.\n\n"
        + "\n\n".join(sections)
    )
