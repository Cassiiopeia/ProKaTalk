"""Proof of a send: the new message of this account, found in the local database of that room."""

import json
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from pro_katalk.core.chat_models import PENDING_LOG_ID, TEXT_MESSAGE_TYPES
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.attachment_listing import FILE_TYPE_CODE
from pro_katalk.services.chat_reading import _open_chat_database

# How long KakaoTalk gets to write the sent message into its database
DELIVERY_WAIT_SECONDS = 8.0
DELIVERY_POLL_SECONDS = 0.5
# A file message is written once its upload is through
UPLOAD_CONFIRM_WAIT_SECONDS = 30.0
# The message column keeps this much of a long text; the whole text goes into an attached file
STORED_TEXT_LIMIT = 3999

NEWEST_LOG_ID_SQL = "SELECT coalesce(max(logId), 0) FROM NTChatMessage WHERE chatId = ? AND logId < ?"
SENT_TEXT_SQL = (
    "SELECT logId, sentAt, message FROM NTChatMessage WHERE chatId = ? AND logId > ? AND logId < ? AND authorId = ? "
    f"AND type IN ({', '.join('?' * len(TEXT_MESSAGE_TYPES))}) ORDER BY logId"
)
SENT_FILE_SQL = (
    "SELECT attachment FROM NTChatMessage WHERE chatId = ? AND logId > ? AND logId < ? AND authorId = ? AND type = ?"
)


def _attachment_name(attachment_text: str | None) -> str | None:
    try:
        return json.loads(attachment_text or "").get("name")
    except (ValueError, AttributeError):
        return None


def _is_same_text(sent_text: str, stored_text: str) -> bool:
    """Spaces and line breaks aside; a long text matches by the part the database keeps"""
    sent, stored = " ".join(sent_text.split()), " ".join(stored_text.split())
    return sent.startswith(stored) if len(stored_text) >= STORED_TEXT_LIMIT else sent == stored


def _to_delivery(row: tuple, is_text_changed: bool) -> dict:
    log_id, sent_at, _ = row
    moment = datetime.fromtimestamp(int(sent_at)).isoformat()
    delivery = {"is_delivered": True, "log_id": log_id, "sent_at": moment}
    return {**delivery, "is_text_changed": True} if is_text_changed else delivery


@dataclass(frozen=True)
class SentMessageCheck:
    """Taken before the send, so an older message with the same text never counts"""

    database: ChatDatabase
    chat_id: int
    newest_log_id_before: int

    def has_uploaded_files(self, file_names: list[str]) -> bool:
        """True once every name, as often as it was sent, is a new own file message. False after the wait"""
        expected = Counter(unicodedata.normalize("NFC", name) for name in file_names)
        parameters = (
            self.chat_id, self.newest_log_id_before, PENDING_LOG_ID, self.database.own_user_id, FILE_TYPE_CODE)
        deadline = time.monotonic() + UPLOAD_CONFIRM_WAIT_SECONDS
        while True:
            rows = self.database.connection.execute(SENT_FILE_SQL, parameters).fetchall()
            sent = Counter(unicodedata.normalize("NFC", _attachment_name(row[0]) or "") for row in rows)
            if not expected - sent:
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(DELIVERY_POLL_SECONDS)

    def find(self, text: str) -> dict:
        """The id and time of the sent message. A new own text that reads differently counts as sent (is_text_changed),
        so it is never sent twice; no new own text at all raises send_not_confirmed"""
        parameters = (
            self.chat_id, self.newest_log_id_before, PENDING_LOG_ID, self.database.own_user_id, *TEXT_MESSAGE_TYPES
        )
        deadline = time.monotonic() + DELIVERY_WAIT_SECONDS
        while True:
            rows = self.database.connection.execute(SENT_TEXT_SQL, parameters).fetchall()
            matched_row = next((row for row in rows if _is_same_text(text, row[2] or "")), None)
            if matched_row:
                return _to_delivery(matched_row, is_text_changed=False)
            if time.monotonic() >= deadline:
                if rows:
                    return _to_delivery(rows[-1], is_text_changed=True)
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
