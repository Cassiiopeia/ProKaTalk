"""One rule for "the same room name": spaces, punctuation, emoji and font styles do not count."""

import re
import unicodedata

# Small capitals look like letters but NFKC leaves them alone; their Unicode name says which letter they are
SMALL_CAPITAL_NAME_PATTERN = re.compile(r"^LATIN (?:LETTER )?SMALL CAPITAL ([A-Z])$")


def _fold_small_capital(character: str) -> str:
    match = SMALL_CAPITAL_NAME_PATTERN.match(unicodedata.name(character, ""))
    return match.group(1).lower() if match else character


# Invisible marks that pick text or emoji style: the same emoji is typed with or without them
EMOJI_STYLE_SELECTORS = ("\ufe0e", "\ufe0f")


def reduce_to_letters(name: str) -> str:
    """Styled letters (bold, full width, small capitals) become plain ones, then only letters and digits stay."""
    plain_text = unicodedata.normalize("NFKC", name).casefold()
    return "".join(_fold_small_capital(character) for character in plain_text if character.isalnum())


def reduce_to_exact_title(name: str) -> str:
    """For telling rooms apart when nothing else can: only font styles and case are forgiven"""
    plain_text = unicodedata.normalize("NFKC", name).casefold()
    return "".join(_fold_small_capital(character) for character in plain_text).strip()


# What the recognition of a drawn title mixes up: these letters and digits, and where spaces are
LOOK_ALIKES = frozenset(" il|1o0")


def has_look_alikes(title: str) -> bool:
    return bool(LOOK_ALIKES & set(reduce_to_exact_title(title)))


def reduce_to_symbols(name: str) -> str:
    """The only usable key for a name with no letters or digits: normalized text without emoji style selectors."""
    plain_text = unicodedata.normalize("NFKC", name).casefold()
    return "".join(character for character in plain_text if character not in EMOJI_STYLE_SELECTORS).strip()


def reduce_to_comparison_key(name: str) -> str:
    """The key two names are compared by: their letters and digits, or their normalized symbols when they have none."""
    letters = reduce_to_letters(name)
    return letters if letters else reduce_to_symbols(name)


def reduce_to_alias_key(alias: str) -> str:
    """Aliases are what the user says: only case, width and outer spaces are forgiven, never letters or marks."""
    return unicodedata.normalize("NFKC", alias).casefold().strip()


def is_same_room_name(first_name: str, second_name: str) -> bool:
    """True when both names reduce to the same non-empty comparison key (a room named only in symbols still matches)."""
    first_key, second_key = reduce_to_comparison_key(first_name), reduce_to_comparison_key(second_name)
    return bool(first_key) and first_key == second_key


def does_room_name_contain(candidate_name: str, query: str) -> bool:
    """True when the candidate's comparison key contains the query's key as a substring."""
    query_key = reduce_to_comparison_key(query)
    return bool(query_key) and query_key in reduce_to_comparison_key(candidate_name)
