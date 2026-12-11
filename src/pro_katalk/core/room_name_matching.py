"""One rule for "the same room name": spaces, punctuation, emoji and font styles do not count."""

import re
import unicodedata

# Small capitals look like letters but NFKC leaves them alone; their Unicode name says which letter they are
SMALL_CAPITAL_NAME_PATTERN = re.compile(r"^LATIN (?:LETTER )?SMALL CAPITAL ([A-Z])$")


def _fold_small_capital(character: str) -> str:
    match = SMALL_CAPITAL_NAME_PATTERN.match(unicodedata.name(character, ""))
    return match.group(1).lower() if match else character


def reduce_to_letters(name: str) -> str:
    """Styled letters (bold, full width, small capitals) become plain ones, then only letters and digits stay."""
    plain_text = unicodedata.normalize("NFKC", name).casefold()
    return "".join(_fold_small_capital(character) for character in plain_text if character.isalnum())
