"""List the photos, videos and files of one chat from the local database (metadata only, nothing is downloaded)."""

import json
import time
from urllib.parse import parse_qs, urlparse

from pro_katalk.core.chat_models import label_message_type
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import MESSAGE_SQL, _chat_conditions, _open_chat_database

# NTChatMessage.type that carry a downloadable item: 2 photo, 3 video, 5 voice, 18 file, 27 several photos
# Deleted ones carry the deleted flag on top, so they never match
ATTACHMENT_TYPE_CODES = (2, 3, 5, 18, 27)
FILE_TYPE_CODE = 18
VIDEO_TYPE_CODE = 3
DEFAULT_ATTACHMENT_LIMIT = 50


def _parse_attachment(text: str | None) -> dict:
    try:
        parsed = json.loads(text or "")
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def link_expiry_milliseconds(attachment: dict, link: str) -> int | None:
    """When the link really ends: the stored expiry or the earlier signature in the link (photos 3 days, files 14)"""
    moments = []
    if isinstance(attachment.get("expire"), int):
        moments.append(attachment["expire"])
    signed_seconds = parse_qs(urlparse(link).query).get("expires", [""])[0]
    if signed_seconds.isdecimal():
        moments.append(int(signed_seconds) * 1000)
    return min(moments, default=None)


def pick_single_link(type_code: int, attachment: dict) -> tuple[str, int | None]:
    """(link, size) of a one-item message. A video may carry a higher-quality copy: urlh with its size sh"""
    if type_code == VIDEO_TYPE_CODE and attachment.get("urlh") and isinstance(attachment.get("sh"), int):
        return attachment["urlh"], attachment["sh"]
    size = attachment.get("s")
    return attachment.get("url") or "", size if isinstance(size, int) else None


def _to_attachment_entry(row: tuple, now_milliseconds: int) -> dict:
    chat_id, log_id, _author, type_code, _message, sent_at, sender_name, attachment_text = row
    attachment = _parse_attachment(attachment_text)
    link, size_bytes = pick_single_link(type_code, attachment)
    if type_code != VIDEO_TYPE_CODE:
        size_bytes = attachment.get("s")
    expire_milliseconds = link_expiry_milliseconds(
        attachment, link or next(iter(attachment.get("imageUrls") or []), ""))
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
        "is_expired": expire_milliseconds is not None and expire_milliseconds < now_milliseconds,
        "expires_at": expire_milliseconds // 1000 if expire_milliseconds is not None else None,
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
