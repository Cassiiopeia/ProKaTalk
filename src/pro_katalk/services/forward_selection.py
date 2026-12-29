"""Which messages of one chat are forwarded, read from the local database: by log id, the last bundle or a period."""

import json
import time
from dataclasses import dataclass, replace

from pro_katalk.core.chat_models import PENDING_LOG_ID, TEXT_MESSAGE_TYPES, not_deleted_here_condition
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import (
    SHARED_KIND_FILE,
    SHARED_KIND_PHOTO,
    SHARED_KIND_TEXT,
    SHARED_KIND_VIDEO,
    SharedLine,
)
from pro_katalk.services.attachment_listing import _parse_attachment, _to_attachment_entry
from pro_katalk.services.chat_reading import MESSAGE_SQL, _chat_conditions
from pro_katalk.services.shared_title_proof import count_deleted_below

# NTChatMessage.type > kind the share function is used on (voice messages have no verified share)
KIND_BY_TYPE = {
    **{type_code: SHARED_KIND_TEXT for type_code in TEXT_MESSAGE_TYPES},
    2: SHARED_KIND_PHOTO,
    27: SHARED_KIND_PHOTO,
    3: SHARED_KIND_VIDEO,
    18: SHARED_KIND_FILE,
}
# System events: they neither belong to a bundle nor break it
SYSTEM_TYPE_CODE = 0
# Attachments of one sender this close together were posted as one bundle
BUNDLE_GAP_SECONDS = 120
# Newest messages a bundle or a named message is looked for in
SOURCE_HISTORY_LIMIT = 300
OWN_SENDER = "me"
TEXT_EXCERPT_CHARACTERS = 80
# Attachment fields a shared copy keeps (size, checksum, key, file name; the lists are of a multi-photo message)
FINGERPRINT_FIELDS = ("s", "cs", "name", "sl", "kl")


@dataclass(frozen=True)
class SourceMessage:
    chat_id: int
    log_id: int
    author_id: int
    type_code: int
    line: SharedLine | None  # None for kinds that cannot be shared
    sender: str
    size_bytes: int | None
    is_expired: bool
    fingerprint: str  # "" for texts: what tells one photo, video or file from another


def load_source_messages(database: ChatDatabase, chat_selector: str, since: str | None, until: str | None,
                         limit: int = SOURCE_HISTORY_LIMIT) -> list[SourceMessage]:
    """Newest messages of the chat, oldest first; excluded chats are refused by the chat conditions"""
    condition, parameters = _chat_conditions(chat_selector, since, until, database)
    # m.status: the joined user table may have a status column of its own
    is_still_here = not_deleted_here_condition("m.status")
    sql = (
        MESSAGE_SQL.replace("AS sender_name", "AS sender_name, m.attachment", 1)
        + f" WHERE {condition} AND {is_still_here} AND m.logId < ? ORDER BY m.sentAt DESC, m.logId DESC LIMIT ?"
    )
    rows = database.connection.execute(sql, (*parameters, PENDING_LOG_ID, limit)).fetchall()[::-1]
    return _with_deleted_counts(database, [_to_source_message(row, database.own_user_id) for row in rows])


def _with_deleted_counts(database: ChatDatabase, messages: list[SourceMessage]) -> list[SourceMessage]:
    """Each line told how many notice rows follow it on screen"""
    shareable = [message for message in messages if message.line is not None]
    if not shareable:
        return messages
    log_ids = [message.log_id for message in shareable]
    order = sorted(range(len(log_ids)), key=log_ids.__getitem__)
    counts = count_deleted_below(database, shareable[0].chat_id, [log_ids[index] for index in order])
    by_log_id = {log_ids[index]: count for index, count in zip(order, counts, strict=True)}
    return [
        message if message.line is None
        else replace(message, line=replace(message.line, deleted_below=by_log_id[message.log_id]))
        for message in messages
    ]


def _to_source_message(row: tuple, own_user_id: int) -> SourceMessage:
    chat_id, log_id, author_id, type_code, message, sent_at, sender_name, attachment_text = row
    entry = _to_attachment_entry(row, _now_milliseconds())
    kind = KIND_BY_TYPE.get(type_code)
    line = None
    if kind:
        line = SharedLine(
            kind,
            entry["item_count"] if kind == SHARED_KIND_PHOTO else 0,
            (message or "") if kind == SHARED_KIND_TEXT else "",
            author_id == own_user_id,
            int(sent_at or 0),
        )
    sender = OWN_SENDER if author_id == own_user_id else (sender_name or "(unknown)")
    return SourceMessage(chat_id, log_id, author_id, type_code, line, sender,
                         None if kind == SHARED_KIND_TEXT else entry["size_bytes"],
                         kind != SHARED_KIND_TEXT and entry["is_expired"],
                         "" if kind == SHARED_KIND_TEXT else _fingerprint(attachment_text))


def _fingerprint(attachment_text: str | None) -> str:
    attachment = _parse_attachment(attachment_text)
    return json.dumps([attachment.get(field) for field in FINGERPRINT_FIELDS])


def _now_milliseconds() -> int:
    return int(time.time() * 1000)


def _is_attachment(message: SourceMessage) -> bool:
    return message.line is not None and message.line.kind != SHARED_KIND_TEXT


def pick_by_log_ids(messages: list[SourceMessage], log_ids: list[int]) -> list[SourceMessage]:
    """In the order they were posted"""
    by_log_id = {message.log_id: message for message in messages}
    missing = [log_id for log_id in log_ids if log_id not in by_log_id]
    if missing:
        raise ProKaTalkError(
            "message_not_found", "A log id is not among the newest messages of this chat; nothing was shared",
            ["Take the ids from: pro-katalk attachments <chat> or pro-katalk read <chat>"], data={"missing": missing},
        )
    unsupported = [log_id for log_id in log_ids if by_log_id[log_id].line is None]
    if unsupported:
        raise ProKaTalkError(
            "message_kind_not_supported", "Only texts, photos, videos and files can be forwarded; nothing was shared",
            ["Leave these log ids out"], data={"unsupported": unsupported},
        )
    return [message for message in messages if message.log_id in set(log_ids)]


def pick_last_bundle(messages: list[SourceMessage], sender: str | None) -> list[SourceMessage]:
    """The newest attachment (of the sender) and the ones posted with it: same author, close in time,
    no other person's message in between"""
    matching = [index for index, message in enumerate(messages)
                if _is_attachment(message) and (sender is None or message.sender == sender)]
    if not matching:
        raise _no_attachment(messages)
    bundle = [messages[matching[-1]]]
    for message in reversed(messages[: matching[-1]]):
        if message.type_code == SYSTEM_TYPE_CODE:
            continue
        if message.author_id != bundle[0].author_id or bundle[0].line.sent_at - _sent_at(message) > BUNDLE_GAP_SECONDS:
            break
        if _is_attachment(message):
            bundle.insert(0, message)
    return bundle


def pick_in_period(messages: list[SourceMessage], sender: str | None) -> list[SourceMessage]:
    """Every attachment of one sender in the loaded period"""
    found = [message for message in messages
             if _is_attachment(message) and (sender is None or message.sender == sender)]
    if not found:
        raise _no_attachment(messages)
    senders = sorted({message.sender for message in found})
    if len(senders) > 1:
        raise ProKaTalkError(
            "sender_ambiguous", "Several people posted attachments in this period; nothing was shared",
            ["Ask the user whose, then add --sender"], data={"senders": senders},
        )
    return found


def _sent_at(message: SourceMessage) -> int:
    return message.line.sent_at if message.line else 0


def _no_attachment(messages: list[SourceMessage]) -> ProKaTalkError:
    senders = sorted({message.sender for message in messages if _is_attachment(message)})
    return ProKaTalkError(
        "attachment_not_found", "No photo, video or file matches; nothing was shared",
        ["Check the chat, the sender name and the period"], data={"senders": senders},
    )


def to_preview_items(messages: list[SourceMessage]) -> list[dict]:
    """What the user is shown before saying yes"""
    items = []
    for message in messages:
        item = {
            "log_id": message.log_id,
            "kind": message.line.kind,
            "sender": message.sender,
            "sent_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(message.line.sent_at)),
        }
        if message.line.kind == SHARED_KIND_PHOTO:
            item["photo_count"] = message.line.photo_count
        if message.line.kind == SHARED_KIND_TEXT:
            item["text"] = message.line.text[:TEXT_EXCERPT_CHARACTERS]
            item["text_length"] = len(message.line.text)
            item["is_text_cut"] = len(message.line.text) > TEXT_EXCERPT_CHARACTERS
        else:
            item["size_bytes"] = message.size_bytes
            item["is_expired"] = message.is_expired
        items.append(item)
    return items
