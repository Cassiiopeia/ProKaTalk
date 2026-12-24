"""Proof of a send: the new message of this account, found in the local database of that room."""

import time
from dataclasses import dataclass
from datetime import datetime

from pro_katalk.core.chat_models import TEXT_MESSAGE_TYPES
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import _open_chat_database

# How long KakaoTalk gets to write the sent message into its database
DELIVERY_WAIT_SECONDS = 8.0
DELIVERY_POLL_SECONDS = 0.5
# logId of a row the server has not accepted yet: replaced by the real id once it has (int64 maximum)
PENDING_LOG_ID = 2**63 - 1

NEWEST_LOG_ID_SQL = "SELECT coalesce(max(logId), 0) FROM NTChatMessage WHERE chatId = ? AND logId < ?"
SENT_TEXT_SQL = (
    "SELECT logId, sentAt FROM NTChatMessage WHERE chatId = ? AND logId > ? AND logId < ? AND authorId = ? AND message = ? "
    f"AND type IN ({', '.join('?' * len(TEXT_MESSAGE_TYPES))}) ORDER BY logId LIMIT 1"
)


@dataclass(frozen=True)
class SentMessageCheck:
    """Taken before the send, so an older message with the same text never counts"""

    database: ChatDatabase
    chat_id: int
    newest_log_id_before: int

    def find(self, text: str) -> dict:
        """The id and time of the sent message; raises send_not_confirmed when it does not show up"""
        parameters = (
            self.chat_id, self.newest_log_id_before, PENDING_LOG_ID, self.database.own_user_id, text, *TEXT_MESSAGE_TYPES
        )
        deadline = time.monotonic() + DELIVERY_WAIT_SECONDS
        while True:
            row = self.database.connection.execute(SENT_TEXT_SQL, parameters).fetchone()
            if row:
                log_id, sent_at = row
                return {"is_delivered": True, "log_id": log_id, "sent_at": datetime.fromtimestamp(sent_at).isoformat()}
            if time.monotonic() >= deadline:
                raise ProKaTalkError(
                    "send_not_confirmed",
                    "The text was handed to KakaoTalk but is not in the chat yet",
                    ["Check the chat window before sending again: the message may still arrive"],
                )
            time.sleep(DELIVERY_POLL_SECONDS)


def prepare_sent_message_check(chat_id: int) -> SentMessageCheck | None:
    """None when the database cannot be read (Windows, no permission): the send then has no proof"""
    try:
        database = _open_chat_database()
        newest_log_id = database.connection.execute(NEWEST_LOG_ID_SQL, (chat_id, PENDING_LOG_ID)).fetchone()[0]
    except Exception:  # noqa: BLE001 — same meaning as load_room_directory: cannot tell
        return None
    return SentMessageCheck(database, chat_id, newest_log_id)
