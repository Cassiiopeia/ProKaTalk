"""Reaction names repeat across sets, so each one gets a stable key: set/name, with #n when repeated in its set."""

# (set name, button description as the app reads it: basic ones bare, other sets in parentheses)
ReactionEntry = tuple[str, str]

DEFAULT_REACTION = "미니 문방구/메모지"
# Offered, never used by itself, when the default is not on this account
FALLBACK_REACTION = "기본/체크"


def bare_name(description: str) -> str:
    text = description.strip()
    return text[1:-1] if text.startswith("(") and text.endswith(")") else text


def build_keys(entries: list[ReactionEntry]) -> list[str]:
    """One key per entry, in the same order"""
    totals: dict[str, int] = {}
    for set_name, description in entries:
        base = f"{set_name}/{bare_name(description)}"
        totals[base] = totals.get(base, 0) + 1
    seen: dict[str, int] = {}
    keys = []
    for set_name, description in entries:
        base = f"{set_name}/{bare_name(description)}"
        seen[base] = seen.get(base, 0) + 1
        keys.append(f"{base}#{seen[base]}" if totals[base] > 1 else base)
    return keys


def find_matches(entries: list[ReactionEntry], query: str) -> list[int]:
    """Indexes the words could mean: a key, else the exact description, else the name without parentheses"""
    keys = build_keys(entries)
    if query in keys:
        return [keys.index(query)]
    exact = [index for index, (_, description) in enumerate(entries) if description == query]
    return exact or [index for index, (_, description) in enumerate(entries) if bare_name(description) == bare_name(query)]


def search_entries(entries: list[ReactionEntry], words: str) -> list[int]:
    """Indexes whose set name and reaction name together contain every word"""
    wanted = words.casefold().split()
    return [
        index
        for index, (set_name, description) in enumerate(entries)
        if wanted and all(word in f"{set_name} {bare_name(description)}".casefold() for word in wanted)
    ]
