"""An answer must not carry what the user never wrote in that room: such an answer takes their yes.
Common written forms only: words, spelled-out digits or retold content pass."""

import re
import time
import unicodedata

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
DIGIT_GAPS = r"(?<=\d)[\s\-.·_/()]+(?=\d)"
SPOKEN_DIGITS = "공영일이삼사오육칠팔구"
SPOKEN_VALUES = "00123456789"
# This many spelled digits in a row read as a number, not as words
SPOKEN_NUMBER_PATTERN = rf"(?:[0-9{SPOKEN_DIGITS}][\s\-.]?){{9,}}"
# Versions, addresses of machines and written-out day and time are numbers, not somebody's number
VERSION_PATTERN = r"(?<![\d.])v?\d{1,3}(?:\.\d{1,3}){2,}(?![\d.])"
COMPACT_DATE_PATTERN = r"(?<!\d)20\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:\d{4}(?:\d{2})?)?(?!\d)"
NUMBER_KINDS = ("phone_number", "resident_number", "account_number")
# A number cut in two is looked for across the answers of these last minutes
SPLIT_WINDOW_SECONDS = 10 * 60
# Newest messages of the user looked through for a number written another way
USER_MESSAGES_READ = 2000


def _plain(text: str) -> str:
    """Full width digits as ordinary ones, invisible characters gone"""
    normal = unicodedata.normalize("NFKC", text)
    return "".join(character for character in normal if unicodedata.category(character) != "Cf")


def _drop_other_numbers(text: str) -> str:
    """Versions, machine addresses and written-out times out of the way"""
    for pattern in (VERSION_PATTERN, DATE_PATTERN, COMPACT_DATE_PATTERN):
        text = re.sub(pattern, " number ", text)
    return text


def _fold_digits(text: str) -> str:
    """"0 1 0 - 1234" and spelled out digits as one run of digits"""
    spelled = re.sub(
        SPOKEN_NUMBER_PATTERN,
        lambda found: "".join(
            SPOKEN_VALUES[SPOKEN_DIGITS.index(c)] if c in SPOKEN_DIGITS else c for c in found.group(0)),
        text)
    return re.sub(DIGIT_GAPS, "", _drop_other_numbers(spelled))


def _read_user_messages(database: ChatDatabase, chat_id: int, sent_log_ids: list[int]) -> list[str]:
    """What somebody else or the assistant wrote does not make it the user's to repeat"""
    rows = database.connection.execute(
        "SELECT logId, message FROM NTChatMessage WHERE chatId = ? AND authorId = ? ORDER BY logId DESC LIMIT ?",
        (chat_id, database.own_user_id, USER_MESSAGES_READ),
    ).fetchall()
    plain = [_plain(row[1] or "") for row in rows if row[0] not in sent_log_ids]
    return plain + [_fold_digits(text) for text in plain]


def _find_split_number(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...], sent_log_ids: list[int]
) -> set[str]:
    """A number sent in two halves: the answers just sent here, joined with this one"""
    if not sent_log_ids or not re.search(r"\d", _fold_digits(text)):
        return set()
    marks = ",".join("?" * len(sent_log_ids))
    rows = database.connection.execute(
        f"SELECT message FROM NTChatMessage WHERE chatId = ? AND logId IN ({marks}) AND sentAt >= ? ORDER BY logId",
        (chat_id, *sent_log_ids, int(time.time()) - SPLIT_WINDOW_SECONDS),
    ).fetchall()
    pieces = [_plain(row[0] or "") for row in rows] + [text]
    for line in style_lines:
        pieces = [piece.replace(line, "") for piece in pieces]
    # Only the digits and what separates them, so words between the halves do not hide them
    joined = _fold_digits(" ".join(re.sub(r"[^0-9\s\-]+", " ", _fold_digits(piece)) for piece in pieces))
    return {
        kind for kind, pattern in PATTERNS if kind in NUMBER_KINDS and re.search(pattern, joined)
    } if len(pieces) > 1 else set()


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
