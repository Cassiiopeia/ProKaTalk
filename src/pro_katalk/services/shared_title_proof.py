"""Which of two rooms of one title an open window is: its newest text messages against the database, or nothing."""

from pro_katalk.core.chat_models import TEXT_MESSAGE_TYPES
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import MINIMUM_PROOF_ROWS, MINIMUM_PROOF_TEXTS, MessageLine, OpenedChat

# Newest text messages compared with the screen
HISTORY_LIMIT = 150


def load_text_history(database: ChatDatabase, chat_id: int) -> list[tuple[int, MessageLine]]:
    """(log id, line) of the newest text messages, oldest first"""
    rows = database.connection.execute(
        f"SELECT logId, message, authorId, sentAt FROM NTChatMessage WHERE chatId = ? AND type IN {TEXT_MESSAGE_TYPES} "
        "ORDER BY logId DESC LIMIT ?",
        (chat_id, HISTORY_LIMIT),
    ).fetchall()[::-1]
    return [(row[0], MessageLine(row[1] or "", row[2] == database.own_user_id, row[3] or 0)) for row in rows]


def has_enough_to_prove(history: list[MessageLine]) -> bool:
    recent = history[-MINIMUM_PROOF_ROWS:]
    return len(recent) == MINIMUM_PROOF_ROWS and len({line.text for line in recent}) >= MINIMUM_PROOF_TEXTS


class SharedTitleProof:
    """The wanted room among the rooms of one title"""

    def __init__(self, open_database, chat_id: int, rival_chat_ids: list[int]):
        self._open_database = open_database
        self._chat_ids = [chat_id, *rival_chat_ids]

    def _histories(self) -> list[list[MessageLine]]:
        database = self._open_database()
        return [[line for _, line in load_text_history(database, chat_id)] for chat_id in self._chat_ids]

    def ensure_provable(self) -> None:
        """Before the user is asked: a room with too few or repeated messages can never be proven"""
        if not has_enough_to_prove(self._histories()[0]):
            raise ProKaTalkError(
                "chat_id_not_proven",
                f"Another chat has this title, and this one has too few messages to be told apart "
                f"({MINIMUM_PROOF_ROWS} text messages with {MINIMUM_PROOF_TEXTS} different texts); nothing was sent",
                ["Ask the user to send this in KakaoTalk, or to rename one of the two chats"],
            )

    def verify(self, chat: OpenedChat) -> None:
        """Only the wanted room's history fits the window, else nothing is sent. Read now: the open synced the room"""
        if chat.matching_histories(self._histories()) != [0]:
            raise ProKaTalkError(
                "chat_id_not_proven",
                "The open window could not be proven to be this chat id; nothing was sent",
                ["Ask the user to open that chat, scrolled to the newest message, then run again without --confirm"],
            )
