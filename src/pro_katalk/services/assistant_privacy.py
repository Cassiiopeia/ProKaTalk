"""An answer must not carry what the user never wrote in that room: such an answer takes their yes.
Common written forms only: words, spelled-out digits or retold content pass."""

import re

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
    ("address", r"[가-힣]+(?:시|도) ?[가-힣]+(?:시|군|구) ?[가-힣0-9]+(?:로|길|동|읍|면) ?\d+|[가-힣0-9]+(?:로|길) \d+(?:-\d+)?"),
    ("secret", r"(?:ghp_|github_pat_|sk-|AKIA|xox[bp]-)[\w-]{8,}"),
    ("secret", r"eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+"),
    ("secret", r"(?i:password|passwd|pw|token|api[_ ]?key|비밀번호|비번) ?(?:[:=]|은|는)? ?(?=\S*\d)\S{3,}"),
    ("secret", r"(?=[\w+/-]*[0-9])(?=[\w+/-]*[A-Za-z])[A-Za-z0-9_+/-]{32,}"),
)


def _is_written_by_user_here(database: ChatDatabase, chat_id: int, part: str) -> bool:
    """What somebody else wrote does not make it the user's to repeat"""
    return database.connection.execute(
        "SELECT 1 FROM NTChatMessage WHERE chatId = ? AND authorId = ? AND instr(message, ?) > 0 LIMIT 1",
        (chat_id, database.own_user_id, part),
    ).fetchone() is not None


def _is_copied_from_another_chat(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...]
) -> bool:
    for part in (piece.strip() for piece in re.split(r"[\n.!?]+", text)):
        if len(part) < SHORTEST_COPIED_PART or any(part in line for line in style_lines):
            continue
        is_elsewhere = database.connection.execute(
            "SELECT 1 FROM NTChatMessage WHERE chatId != ? AND instr(message, ?) > 0 LIMIT 1", (chat_id, part)
        ).fetchone()
        if is_elsewhere and not _is_written_by_user_here(database, chat_id, part):
            return True
    return False


def find_private_parts(
    database: ChatDatabase, chat_id: int, text: str, style_lines: tuple[str, ...] = ()
) -> list[str]:
    """Kinds only, never the values: the answer of a command must not repeat them"""
    found = {
        kind for kind, pattern in PATTERNS for match in re.finditer(pattern, text)
        if not _is_written_by_user_here(database, chat_id, match.group(0))
    }
    if _is_copied_from_another_chat(database, chat_id, text, style_lines):
        found.add("other_chat_text")
    directory = load_room_directory()
    if directory is None:
        # Not checked is not the same as clean
        found.add("room_names_unchecked")
        return sorted(found)
    for room in directory.list_others(chat_id):
        shortest = SHORTEST_PERSON_NAME if room.kind == ROOM_KIND_DIRECT else SHORTEST_ROOM_NAME
        if len(room.name) >= shortest and room.name in text and not _is_written_by_user_here(database, chat_id, room.name):
            found.add("other_room_name")
    return sorted(found)
