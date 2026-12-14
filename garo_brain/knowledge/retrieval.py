import re

from garo_brain.language.vocabulary import load_language_data
from garo_brain.language.grammar import get_grammar_rules


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def phrase_matches(phrase, question):
    phrase = normalize_text(phrase).casefold()
    question = normalize_text(question).casefold()

    if not phrase or not question:
        return False

    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return re.search(pattern, question) is not None


def format_vocabulary_entry(entry):
    english = normalize_text(entry.get("english"))
    original = entry.get("original_content", "")

    if isinstance(original, dict):
        details = []
        for key, value in original.items():
            if value:
                details.append(f"{key}: {normalize_text(value)}")
        original_text = "; ".join(details)

    elif isinstance(original, list):
        original_text = "; ".join(
            normalize_text(item)
            for item in original
            if item
        )

    else:
        original_text = normalize_text(original)

    return (
        f"English term: {english}\n"
        f"Verified Garo information: {original_text}"
    )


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

    vocabulary_results = []

    for entry in data.get("entries", []):
        if entry.get("status") != "verified":
            continue

        english = entry.get("english", "")

        if phrase_matches(english, question):
            vocabulary_results.append(entry)

        if len(vocabulary_results) >= max_vocabulary:
            break

    grammar_results = []

    for rule in get_grammar_rules(status="verified"):
        topic = normalize_text(rule.get("topic"))

        if topic and phrase_matches(topic, question):
            grammar_results.append(rule)

        if len(grammar_results) >= max_grammar:
            break

    community_vocabulary, community_grammar = (
        get_verified_community_knowledge(
            conn,
            question,
            max_vocabulary=max_vocabulary,
            max_grammar=max_grammar
        )
    )

    sections = []

    if vocabulary_results:
        sections.append(
            "VERIFIED GARO VOCABULARY FROM THE MAIN DATABASE:\n"
            + "\n\n".join(
                format_vocabulary_entry(entry)
                for entry in vocabulary_results
            )
        )

    if grammar_results:
        formatted_rules = []

        for rule in grammar_results:
            formatted_rules.append(
                "\n".join([
                    f"Topic: {normalize_text(rule.get('topic'))}",
                    f"Explanation: {normalize_text(rule.get('explanation'))}",
                    f"Example: {normalize_text(rule.get('example'))}"
                ])
            )

        sections.append(
            "VERIFIED GARO GRAMMAR FROM THE MAIN DATABASE:\n"
            + "\n\n".join(formatted_rules)
        )

    if community_vocabulary:
        formatted = []

        for entry in community_vocabulary:
            formatted.append("\n".join([
                f"English term: {normalize_text(entry['english'])}",
                f"Garo: {normalize_text(entry['garo'])}",
                f"Meaning: {normalize_text(entry['meaning'])}",
                f"Example: {normalize_text(entry['example'])}",
                f"Dialect: {normalize_text(entry['dialect'])}"
            ]))

        sections.append(
            "VERIFIED COMMUNITY GARO VOCABULARY:\n"
            + "\n\n".join(formatted)
        )

    if community_grammar:
        formatted = []

        for entry in community_grammar:
            formatted.append("\n".join([
                f"Topic: {normalize_text(entry['english'])}",
                f"Garo grammar: {normalize_text(entry['garo'])}",
                f"Explanation: {normalize_text(entry['meaning'])}",
                f"Example: {normalize_text(entry['example'])}",
                f"Dialect: {normalize_text(entry['dialect'])}"
            ]))

        sections.append(
            "VERIFIED COMMUNITY GARO GRAMMAR:\n"
            + "\n\n".join(formatted)
        )

    if not sections:
        return ""

    return (
        "The following information comes from Garona AI's verified "
        "language knowledge databases. Use it accurately when relevant. "
        "Respect the recorded dialect. Do not invent translations or "
        "grammar rules. Pending and rejected contributions are never "
        "trusted knowledge.\n\n"
        + "\n\n".join(sections)
    )
