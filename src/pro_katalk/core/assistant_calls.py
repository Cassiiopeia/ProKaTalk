"""Is a message a call for the assistant? Words only: who wrote it and when is checked by the caller.
call: surely one. maybe: the word is there, the agent has to judge. "": neither."""

import re
import unicodedata

CALL_SURE = "call"
CALL_MAYBE = "maybe"
# Words people also use for themselves: alone they are only "maybe"
COMMON_WORD_NAMES = ("새싹", "하늘", "바다", "구름", "별", "달", "꽃", "사랑", "행복", "친구", "비서")
# Particles that still leave the word standing: 비서가, 비서한테. Not 비서실
PARTICLES = ("야", "아", "님", "씨", "가", "는", "은", "도", "를", "을", "이", "한테", "에게", "랑", "이랑")
WORD_CHARACTER = "[0-9A-Za-z가-힣]"
# A sentence begins at the start of the text or after its end mark; chat fillers such as "야," or "ㄱㄱ" may come first
SENTENCE_START = r"(?:^|(?<=[.!?\n~]))\s*(?:(?:야|저기|헤이|hey|[ㄱ-ㅎㅏ-ㅣ]+)[\s,]+)*"
# A request just before the name: "정리해줘 모리야"
AFTER_REQUEST = r"(?:줘|해|봐|래|주세요|줄래|까)[\s,.!?~]+"
# Spacing and one mistyped letter are forgiven only for names this long
TOLERANT_NAME_LENGTH = 3
# How a sentence that asks for something ends: "모리 일정 알려줘"
REQUEST_END = r"(?:줘|해|봐|줄래|주세요|\?)\s*(?:$|(?=[.!~\n]))"


def is_weak_name(name: str) -> bool:
    """Too short or too ordinary to stand alone as a call"""
    return len(name.strip()) < 2 or name.strip() in COMMON_WORD_NAMES


def _word_pattern(word: str) -> str:
    letters = "".join(word.split())
    if len(letters) >= TOLERANT_NAME_LENGTH:
        return r"\s?".join(re.escape(letter) for letter in letters)
    return r"\s?".join(re.escape(part) for part in word.split())


def _has_no_final_consonant(word: str) -> bool:
    """비서, 모리: called with 야, never with 아 ("비서아 카페" is not a call)"""
    code = ord(word[-1]) - ord("가")
    return 0 <= code < 11172 and code % 28 == 0


def _form_pattern(word: str, forms: list[str]) -> str:
    """What makes the word a call. 야 and 아 may be drawn out; a written form ends there"""
    patterns = []
    for form in forms:
        if form == "아" and _has_no_final_consonant(word):
            continue
        if not form.strip():
            continue
        if re.fullmatch(WORD_CHARACTER + "+", form):
            drawn_out = "아*" if form.endswith(("야", "아")) else ""
            patterns.append(f"{re.escape(form)}{drawn_out}(?!{WORD_CHARACTER})")
        else:
            patterns.append(re.escape(form))
    return "|".join(patterns) or r"(?!)"


def _is_one_letter_off(token: str, name: str) -> bool:
    return len(token) == len(name) and sum(a != b for a, b in zip(token, name, strict=True)) == 1


def _judge_word(text: str, word: str, forms: list[str]) -> str:
    pattern = _word_pattern(word)
    lowered = word.casefold()
    form = _form_pattern(word, forms)
    calls = [
        f"{SENTENCE_START}{pattern}(?:{form})",
        # The word alone as the whole sentence
        rf"{SENTENCE_START}{pattern}\s*(?:$|(?=[.!?~\n]))",
        rf"{AFTER_REQUEST}{pattern}(?:야|아)?[\s!~.]*$",
    ]
    # An ordinary word as a name is a call only with an ending: a name of its own also at either end of a request
    if not is_weak_name(word):
        calls += [rf"{SENTENCE_START}{pattern}\s+[^.!?\n]*{REQUEST_END}", rf"\s{pattern}[\s!~.]*$"]
    elif word != "비서":
        calls.pop(1)
    if any(re.search(call, text, re.IGNORECASE) for call in calls):
        return CALL_SURE
    particles = "|".join(PARTICLES)
    if re.search(f"(?<!{WORD_CHARACTER}){pattern}(?:{particles})?(?!{WORD_CHARACTER})", text, re.IGNORECASE):
        return CALL_MAYBE
    if len(word) >= TOLERANT_NAME_LENGTH:
        tokens = re.findall(f"{WORD_CHARACTER}+", text.casefold())
        if any(_is_one_letter_off(token, lowered) for token in tokens):
            return CALL_MAYBE
    return ""


def judge_call(text: str, words: list[str], forms: list[str]) -> str:
    """The strongest reading of the text over every calling word"""
    # NFC, not NFKC: separate jamo must not be joined into a calling word
    plain = unicodedata.normalize("NFC", text).strip()
    found = [_judge_word(plain, word.strip(), forms) for word in words if word.strip()]
    if CALL_SURE in found:
        return CALL_SURE
    return CALL_MAYBE if CALL_MAYBE in found else ""
