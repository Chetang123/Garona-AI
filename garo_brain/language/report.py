from .vocabulary import load_language_data
from .grammar import load_grammar
from .sources import get_sources


def get_language_report():
    vocabulary = load_language_data().get("entries", [])
    grammar = load_grammar().get("rules", [])
    sources = get_sources()

    return {
        "total_vocabulary": len(vocabulary),
        "verified_vocabulary": sum(
            1 for item in vocabulary
            if item.get("status") == "verified"
        ),
        "pending_vocabulary": sum(
            1 for item in vocabulary
            if item.get("status") == "pending"
        ),
        "rejected_vocabulary": sum(
            1 for item in vocabulary
            if item.get("status") == "rejected"
        ),
        "total_grammar_rules": len(grammar),
        "verified_grammar_rules": sum(
            1 for item in grammar
            if item.get("status") == "verified"
        ),
        "total_sources": len(sources)
    }
