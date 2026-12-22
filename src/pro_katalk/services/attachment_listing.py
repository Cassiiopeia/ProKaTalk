"""List the photos, videos and files of one chat from the local database (metadata only, nothing is downloaded)."""

import json
import time

from pro_katalk.core.chat_models import label_message_type
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import MESSAGE_SQL, _chat_conditions, _open_chat_database

# NTChatMessage.type that carry a downloadable item: 2 photo, 3 video, 5 voice, 18 file, 27 several photos
# Deleted ones carry the deleted flag on top, so they never match
ATTACHMENT_TYPE_CODES = (2, 3, 5, 18, 27)
FILE_TYPE_CODE = 18
DEFAULT_ATTACHMENT_LIMIT = 50


def _parse_attachment(text: str | None) -> dict:
    try:
        parsed = json.loads(text or "")
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _to_attachment_entry(row: tuple, now_milliseconds: int) -> dict:
    chat_id, log_id, _author, type_code, _message, sent_at, sender_name, attachment_text = row
    attachment = _parse_attachment(attachment_text)
    expire_milliseconds = attachment.get("expire")
    size_bytes = attachment.get("s")
    # Several photos in one message: the size list is summed, the count is the list length
    item_count = len(attachment.get("imageUrls") or []) or 1
    if isinstance(size_bytes, list):
        size_bytes = sum(size for size in size_bytes if isinstance(size, int))
    elif "sl" in attachment and isinstance(attachment["sl"], list):
        size_bytes = sum(size for size in attachment["sl"] if isinstance(size, int))
    return {
        "chat_id": chat_id,
        "log_id": log_id,
        "sent_at": sent_at,
        "sender": sender_name or "(unknown)",
        "kind": label_message_type(type_code),
        "file_name": attachment.get("name") if type_code == FILE_TYPE_CODE else None,
        "item_count": item_count,
        "size_bytes": size_bytes if isinstance(size_bytes, int) else None,
        "is_expired": isinstance(expire_milliseconds, int) and expire_milliseconds < now_milliseconds,
    }


def list_attachments(
    chat_selector: str, limit: int = DEFAULT_ATTACHMENT_LIMIT, database: ChatDatabase | None = None
) -> list[dict]:
    """Newest first: photos, multi-photo messages and files with size and whether the download link has expired"""
    database = database or _open_chat_database()
    condition, parameters = _chat_conditions(chat_selector, None, None, database)
    type_marks = ", ".join("?" * len(ATTACHMENT_TYPE_CODES))
    sql = (
        MESSAGE_SQL.replace("AS sender_name", "AS sender_name, m.attachment", 1)
        + f" WHERE {condition} AND m.type IN ({type_marks}) ORDER BY m.sentAt DESC LIMIT ?"
    )
    rows = database.connection.execute(sql, (*parameters, *ATTACHMENT_TYPE_CODES, limit if limit > 0 else -1)).fetchall()
    now_milliseconds = int(time.time() * 1000)
    return [_to_attachment_entry(row, now_milliseconds) for row in rows]
