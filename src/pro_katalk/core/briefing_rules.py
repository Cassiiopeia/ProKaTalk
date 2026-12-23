"""Fixed rules that sort messages for a briefing; what a message means is left to the agent."""

import re

# Emoticons, stickers: nothing to answer
REACTION_TYPES = (6, 12, 20, 25)
# A message made only of laughing, crying or a one-word nod
REACTION_PATTERN = re.compile(
    r"^[\sㅋㅎㅠㅜㄱㅇ~!.^]*$|^(넵|네|응|ㅇㅋ|오케이|ok|okay|thanks|thx|lol|감사합니다|감사)[\s~!.^ㅋㅎ]*$", re.IGNORECASE
)
# A day or a time: the message may be about something still ahead
DATE_PATTERN = re.compile(
    r"내일|모레|오늘|이번\s?주|다음\s?주|주말|[월화수목금토일]요일|\d{1,2}\s?시(?![간즌])|\d{1,2}\s?월\s?\d{1,2}\s?일|\d{1,2}일(까지|에)|\d{1,2}/\d{1,2}|\d{1,2}:\d{2}|마감"
    r"|\b(tomorrow|tonight|deadline|next week|(mon|tues|wednes|thurs|fri|satur|sun)day|\d{1,2}\s?(am|pm))\b",
    re.IGNORECASE,
)
# Words with which people take something on
PROMISE_PATTERN = re.compile(
    r"(보낼|보내\s?[줄드]|줄|드릴|할|갈|볼|올릴|연락할|확인할|만들|정리할)게|해\s?둘게|해\s?놓을게|해\s?드리겠|하겠습니다|드리겠습니다"
    r"|\b(i'll|i will|will send|let me|i can do|i'm on it)\b",
    re.IGNORECASE,
)


def is_plain_reaction(type_code: int, text: str) -> bool:
    return type_code in REACTION_TYPES or bool(REACTION_PATTERN.match(text.strip()))


def has_date_or_time(text: str) -> bool:
    return bool(DATE_PATTERN.search(text))


def looks_like_promise(text: str) -> bool:
    return bool(PROMISE_PATTERN.search(text))
