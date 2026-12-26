"""An answer to somebody else must not carry what the room never held: such an answer takes the user's yes."""

import re

from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.room_identity import load_room_directory

# Shorter room names are ordinary words
SHORTEST_ROOM_NAME = 4
PATTERNS = (
    ("phone_number", r"(?<!\d)0\d{1,2}[-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"),
    ("resident_number", r"(?<!\d)\d{6} ?- ?[1-4]\d{6}(?!\d)"),
    ("email", r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    ("account_number", r"(?<!\d)\d{2,6}-\d{2,6}-\d{4,8}(?!\d)"),
    ("address", r"[가-힣]+(?:시|도) ?[가-힣]+(?:시|군|구) ?[가-힣0-9]+(?:로|길|동|읍|면) ?\d+|[가-힣0-9]+(?:로|길) \d+(?:-\d+)?"),
    ("secret", r"(?:ghp_|github_pat_|sk-|AKIA|xox[bp]-)[\w-]{8,}"),
    ("secret", r"(?i:password|passwd|token|api[_ ]?key|비밀번호|비번) ?(?:[:=]|은|는) ?\S{4,}"),
    ("secret", r"(?=[\w+/-]*[0-9])(?=[\w+/-]*[A-Za-z])[A-Za-z0-9_+/-]{32,}"),
)


def _is_said_in_room(database: ChatDatabase, chat_id: int, part: str) -> bool:
    return database.connection.execute(
        "SELECT 1 FROM NTChatMessage WHERE chatId = ? AND instr(message, ?) > 0 LIMIT 1", (chat_id, part)
    ).fetchone() is not None


def find_private_parts(database: ChatDatabase, chat_id: int, text: str) -> list[str]:
    """Kinds only, never the values: the answer of a command must not repeat them"""
    found = {
        kind for kind, pattern in PATTERNS for match in re.finditer(pattern, text)
        if not _is_said_in_room(database, chat_id, match.group(0))
    }
    directory = load_room_directory()
    for name in directory.list_names_except(chat_id) if directory else ():
        if len(name) >= SHORTEST_ROOM_NAME and name in text and not _is_said_in_room(database, chat_id, name):
            found.add("other_room_name")
    return sorted(found)
