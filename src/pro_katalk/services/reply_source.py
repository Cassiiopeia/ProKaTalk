"""Which message a reply answers: added to reply entries as reply_to, read from the answered row itself.

The reply carries its own copy of the quoted text, which outlives a deletion, so that copy is never used.
"""

import json

from pro_katalk.core.chat_models import (
    OWN_SENDER_NAME,
    TEXT_MESSAGE_TYPES,
    UNKNOWN_SENDER_NAME,
    is_deleted_type,
    label_message_type,
)
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import ChatDirectory

REPLY_TYPE_LABEL = "reply"
QUOTED_TEXT_LIMIT = 80


def read_answered_log_id(database: ChatDatabase, chat_id: int, log_id: int) -> int | None:
    row = database.connection.execute(
        "SELECT attachment FROM NTChatMessage WHERE chatId = ? AND logId = ?", (chat_id, log_id)
    ).fetchone()
    try:
        source_log_id = json.loads(row[0] or "")["src_logId"] if row else None
    except (ValueError, KeyError, TypeError):
        return None
    return source_log_id if isinstance(source_log_id, int) else None


def _quoted_text(type_code: int, message_text: str | None) -> str:
    """Text messages only, one short line; a photo or file is told by its type_label"""
    if type_code not in TEXT_MESSAGE_TYPES:
        return ""
    text = " ".join((message_text or "").split())
    return text if len(text) <= QUOTED_TEXT_LIMIT else f"{text[:QUOTED_TEXT_LIMIT]}…"


def _describe_source(directory: ChatDirectory, chat_id: int, source_log_id: int) -> dict:
    database = directory.database
    row = database.connection.execute(
        "SELECT authorId, type, message FROM NTChatMessage WHERE chatId = ? AND logId = ?", (chat_id, source_log_id)
    ).fetchone()
    if row is None:
        # Not on this computer: whether it was deleted cannot be told, so nothing of it is quoted
        return {"log_id": source_log_id, "sender": UNKNOWN_SENDER_NAME, "is_own_message": False,
                "type_label": "unavailable", "text": ""}
    author_id, type_code, message_text = row
    is_own_message = author_id == database.own_user_id
    return {
        "log_id": source_log_id,
        "sender": OWN_SENDER_NAME if is_own_message else directory.user_name(author_id),
        "is_own_message": is_own_message,
        "type_label": label_message_type(type_code),
        "text": "(deleted message)" if is_deleted_type(type_code) else _quoted_text(type_code, message_text),
    }


def add_reply_sources(database: ChatDatabase, entries: list[dict]) -> list[dict]:
    """Message dicts in, the same dicts out; replies gain reply_to (chat_id, log_id and type_label are needed)"""
    directory = ChatDirectory(database)
    for entry in entries:
        if entry.get("type_label") != REPLY_TYPE_LABEL:
            continue
        source_log_id = read_answered_log_id(database, entry["chat_id"], entry["log_id"])
        if source_log_id is not None:
            entry["reply_to"] = _describe_source(directory, entry["chat_id"], source_log_id)
    return entries
