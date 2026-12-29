"""An answer must not carry what the user never wrote in that room: such an answer takes their yes.
Common written forms only: words, spelled-out digits or retold content pass."""

import re
import time
import unicodedata
from collections import Counter

from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import ROOM_KIND_DIRECT
from pro_katalk.services.room_identity import load_room_directory

# Shorter room names are ordinary words; a one to one room is a person's name, often three letters
SHORTEST_ROOM_NAME = 4
SHORTEST_PERSON_NAME = 3
# A sentence this long found in another chat and never in this one was copied over
SHORTEST_COPIED_PART = 20
PATTERNS = (
    ("phone_number", r"(?<!\d)0\d{1,2}[-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"),
    ("phone_number", r"\+82[-. ]?\d{1,2}[-. ]?\d{3,4}[-. ]?\d{4}"),
    ("resident_number", r"(?<!\d)\d{6} ?- ?[1-4]\d{6}(?!\d)"),
    ("resident_number", r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[1-4]\d{6}(?!\d)"),
    ("email", r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    ("account_number", r"(?<!\d)\d{2,6}-\d{2,6}-\d{4,8}(?!\d)"),
    ("account_number", r"(?<!\d)\d{10,14}(?!\d)"),
    ("address", r"[가-힣]+(?:시|도) ?[가-힣]+(?:시|군|구) ?[가-힣0-9]+(?:로|길|동|읍|면) ?\d+|[가-힣0-9]+(?:로|길) \d+(?:-\d+)?"),
    ("secret", r"(?:ghp_|github_pat_|sk-|AKIA|xox[bp]-)[\w-]{8,}"),
    ("secret", r"eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+"),
    ("secret", r"(?i:password|passwd|pw|token|api[_ ]?key|비밀번호|비번) ?(?:[:=]|은|는)? ?(?=\S*\d)\S{3,}"),
    ("secret", r"(?=[\w+/-]*[0-9])(?=[\w+/-]*[a-z])(?=[\w+/-]*[A-Z])[A-Za-z0-9_+/-]{32,}"),
)


# Dates are left alone, or the day and hour after one would read as a long number
DATE_PATTERN = r"(?<!\d)20\d\d[-./ ]\d{1,2}[-./ ]\d{1,2}(?!\d)"
DIGIT_GAPS = r"(?<=\d)[\s\-.·_/(),~∼〜・‧•|*]+(?=\d)"
# An amount, a time or a count: not part of somebody's number. A group chained to digits before it stays
AMOUNT_PATTERN = r"(?<![\d\-.])(?<!\d )(\d[\d,]*)\s?(?:원|만원|만|억|천|시간|시|분|월|일|년|%|개|명|호|번)(?![0-9])"
# An amount is written with commas in threes, or is short: a long run of digits is a number whatever follows it
GROUPED_AMOUNT_PATTERN = r"[1-9]\d{0,2}(?:,\d{3})+"
LONGEST_PLAIN_AMOUNT_DIGITS = 8
SPOKEN_DIGITS = "공영일이삼사오육칠팔구"
SPOKEN_VALUES = "00123456789"
# This many spelled digits in a row read as a number, not as words
SPOKEN_NUMBER_PATTERN = rf"(?:[0-9{SPOKEN_DIGITS}][\s\-.,~·]{{0,3}}){{9,}}"
# "이" on its own after a number and before a word that is not itself a lone digit
WORD_THIS_PATTERN = r"(?<=\d )이(?= (?![공영일이삼사오육칠팔구]+(?![가-힣]))[가-힣])"
# Versions, addresses of machines and written-out day and time are numbers, not somebody's number
VERSION_PATTERN = r"(?<![\d.])v?\d{1,3}(?:\.\d{1,3}){2,4}(?![\d.])"
COMPACT_DATE_PATTERN = r"(?<!\d)20\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:\d{4}(?:\d{2})?)?(?!\d)"
NUMBER_KINDS = ("phone_number", "resident_number", "account_number")
# A number cut in two is looked for across the answers of these last minutes
SPLIT_WINDOW_SECONDS = 10 * 60
# Newest messages of the user looked through for a number written another way
USER_MESSAGES_READ = 2000


def _plain(text: str) -> str:
    """Full width digits as ordinary ones, invisible characters and marks put on digits gone"""
    normal = unicodedata.normalize("NFKC", text)
    return "".join(character for character in normal if unicodedata.category(character) not in ("Cf", "Mn", "Me"))


def _drop_other_numbers(text: str) -> str:
    """Versions, machine addresses and written-out times out of the way"""
    for pattern in (VERSION_PATTERN, DATE_PATTERN, COMPACT_DATE_PATTERN):
        text = re.sub(pattern, " number ", text)
    return re.sub(AMOUNT_PATTERN, _drop_amount, text)


def _drop_amount(found: re.Match) -> str:
    number = found.group(1)
    is_amount = re.fullmatch(GROUPED_AMOUNT_PATTERN, number) or (
        "," not in number and len(number) <= LONGEST_PLAIN_AMOUNT_DIGITS)
    return " number " if is_amount else found.group(0)


def _spell_out(text: str) -> str:
    """Spelled out digits as digits. A lone "이" between a number and a word means "this" and stays a word"""
    return re.sub(
        SPOKEN_NUMBER_PATTERN,
        lambda found: "".join(
            SPOKEN_VALUES[SPOKEN_DIGITS.index(c)] if c in SPOKEN_DIGITS else c for c in found.group(0)),
        re.sub(WORD_THIS_PATTERN, "this", text))


def _fold_digits(text: str) -> str:
    """"0 1 0 - 1234" and spelled out digits as one run of digits"""
    return re.sub(DIGIT_GAPS, "", _drop_other_numbers(_spell_out(text)))


# An answer to somebody else is strict: digits this close are read as one number, whatever their shape
NEAR_DIGITS_GAP = 6
SHORTEST_GUARDED_NUMBER = 7
# Only a whole date and a time of day are left out, and only when no digits lead into them
NOT_AFTER_DIGITS = r"(?<!\d)(?<!\d[\-./ ])"
WHOLE_DATE_PATTERN = (NOT_AFTER_DIGITS + r"20\d\d ?[-./년] ?(?:1[0-2]|0?[1-9]) ?[-./월] ?(?:3[01]|[12]\d|0?[1-9])일?"
                      r"(?![\-./]?\d)")
TIME_OF_DAY_PATTERN = NOT_AFTER_DIGITS + r"(?:2[0-3]|[01]?\d)(?::[0-5]\d|시(?: ?[0-5]?\d분)?)(?![\-./:]?\d)"


def _list_near_numbers(text: str) -> list[str]:
    """Runs of digits with little between them, joined"""
    numbers, end = [], None
    for run in re.finditer(r"\d+", text):
        if end is not None and run.start() - end <= NEAR_DIGITS_GAP:
            numbers[-1] += run.group(0)
        else:
            numbers.append(run.group(0))
        end = run.end()
    return numbers


def _list_answer_numbers(pieces: list[str]) -> list[str]:
    """Near numbers over these answers as one text, whole dates and times of day left out"""
    joined = " ".join(_spell_out(_plain(piece)).strip() for piece in pieces)
    for pattern in (WHOLE_DATE_PATTERN, TIME_OF_DAY_PATTERN):
        joined = re.sub(pattern, " ", joined)
    return _list_near_numbers(joined)


def has_number_for_others(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...], sent_log_ids: list[int]
) -> bool:
    """A long number in this answer, or across it and the ones just sent. Only digits the user wrote here pass"""
    if not re.search(r"\d", _spell_out(_plain(text))):
        return False
    pieces = [text]
    if sent_log_ids:
        marks = ",".join("?" * len(sent_log_ids))
        rows = database.connection.execute(
            f"SELECT message FROM NTChatMessage WHERE chatId = ? AND logId IN ({marks}) AND sentAt >= ? ORDER BY logId",
            (chat_id, *sent_log_ids, int(time.time()) - SPLIT_WINDOW_SECONDS),
        ).fetchall()
        pieces = [row[0] or "" for row in rows] + pieces
    for line in style_lines:
        pieces = [piece.replace(line, "") for piece in pieces]
    # A number wholly inside the answers already sent has left: only one this answer is part of counts
    new_numbers = Counter(_list_answer_numbers(pieces)) - Counter(_list_answer_numbers(pieces[:-1]))
    written = [
        "".join(re.findall(r"\d", _spell_out(message)))
        for message in _read_user_messages(database, chat_id, sent_log_ids)
    ]
    return any(
        len(number) >= SHORTEST_GUARDED_NUMBER and not any(number in digits for digits in written)
        for number in new_numbers
    )


def _read_user_messages(database: ChatDatabase, chat_id: int, sent_log_ids: list[int]) -> list[str]:
    """What somebody else or the assistant wrote does not make it the user's to repeat"""
    rows = database.connection.execute(
        "SELECT logId, message FROM NTChatMessage WHERE chatId = ? AND authorId = ? ORDER BY logId DESC LIMIT ?",
        (chat_id, database.own_user_id, USER_MESSAGES_READ),
    ).fetchall()
    plain = [_plain(row[1] or "") for row in rows if row[0] not in sent_log_ids]
    return plain + [_fold_digits(text) for text in plain]


# A number cut in two sits at the end of one answer and the start of the next, a particle or so around it
TAIL_DIGITS = r"(\d[\d\s\-]*)\D{0,6}$"
HEAD_DIGITS = r"^\D{0,6}?(\d[\d\s\-]*)"
SPLIT_NUMBER_LENGTHS = range(10, 15)


def _find_split_number(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...], sent_log_ids: list[int]
) -> set[str]:
    """A number sent in two halves: the end of the answer just sent here joined with the start of this one"""
    if not sent_log_ids:
        return set()
    marks = ",".join("?" * len(sent_log_ids))
    row = database.connection.execute(
        f"SELECT message FROM NTChatMessage WHERE chatId = ? AND logId IN ({marks}) AND sentAt >= ? "
        "ORDER BY logId DESC LIMIT 1", (chat_id, *sent_log_ids, int(time.time()) - SPLIT_WINDOW_SECONDS),
    ).fetchone()
    if row is None:
        return set()
    pieces = [_plain(row[0] or ""), text]
    for line in style_lines:
        pieces = [piece.replace(line, "") for piece in pieces]
    tail = re.search(TAIL_DIGITS, _drop_other_numbers(pieces[0]).strip())
    head = re.search(HEAD_DIGITS, _drop_other_numbers(pieces[1]).strip())
    if not tail or not head:
        return set()
    joined = re.sub(r"\D", "", tail.group(1) + head.group(1))
    if len(joined) not in SPLIT_NUMBER_LENGTHS:
        return set()
    return {"phone_number" if joined.startswith("01") and len(joined) <= 11 else "account_number"}


def _is_copied_from_another_chat(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...], written: list[str]
) -> bool:
    for part in (piece.strip() for piece in re.split(r"[\n.!?]+", text)):
        if len(part) < SHORTEST_COPIED_PART or any(part in line for line in style_lines):
            continue
        is_elsewhere = database.connection.execute(
            "SELECT 1 FROM NTChatMessage WHERE chatId != ? AND instr(message, ?) > 0 LIMIT 1", (chat_id, part)
        ).fetchone()
        if is_elsewhere and not any(part in message for message in written):
            return True
    return False


def find_private_parts(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...] = (),
    sent_log_ids: list[int] | None = None,
) -> list[str]:
    """Kinds only, never the values: the answer of a command must not repeat them"""
    plain = _plain(text)
    sent_log_ids = sent_log_ids or []
    written = _read_user_messages(database, chat_id, sent_log_ids)
    # Folding joins words to digits, so only number kinds read the folded form
    found = {
        kind for kind, pattern in PATTERNS
        for form in ([_drop_other_numbers(plain), _fold_digits(plain)] if kind in NUMBER_KINDS else [plain])
        for match in re.finditer(pattern, form)
        if not any(match.group(0) in message for message in written)
    }
    found |= _find_split_number(database, chat_id, plain, style_lines, sent_log_ids)
    if _is_copied_from_another_chat(database, chat_id, plain, style_lines, written):
        found.add("other_chat_text")
    directory = load_room_directory()
    if directory is None:
        # Not checked is not the same as clean
        found.add("room_names_unchecked")
        return sorted(found)
    for room in directory.list_others(chat_id):
        shortest = SHORTEST_PERSON_NAME if room.kind == ROOM_KIND_DIRECT else SHORTEST_ROOM_NAME
        if len(room.name) >= shortest and room.name in plain and not any(room.name in message for message in written):
            found.add("other_room_name")
    return sorted(found)
