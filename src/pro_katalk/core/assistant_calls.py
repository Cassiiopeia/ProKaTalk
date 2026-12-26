"""Is a message a call for the assistant? Words only: who wrote it and when is checked by the caller."""

import re

# What may stick to a calling word and still be that word: 비서야, 비서님, 비서한테. Not 비서실
KOREAN_ENDINGS = ("야", "아", "님", "씨", "가", "는", "도", "를", "한테", "에게")
WORD_CHARACTER = "[0-9A-Za-z가-힣]"


def _pattern(word: str) -> str:
    endings = "|".join(KOREAN_ENDINGS)
    return f"(?<!{WORD_CHARACTER}){re.escape(word)}(?:{endings})?(?!{WORD_CHARACTER})"


def is_call(text: str, words: list[str]) -> bool:
    return any(re.search(_pattern(word.strip()), text, re.IGNORECASE) for word in words if word.strip())
