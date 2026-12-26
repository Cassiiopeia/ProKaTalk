"""Rooms by who wrote last: waiting for their answer, or waiting for mine."""

import time

from pro_katalk.core.chat_models import (
    CHAT_KIND_DIRECT,
    DELETED_TYPE_FLAG,
    DELETED_TYPE_LABEL,
    PENDING_LOG_ID,
    SYSTEM_EVENT_TYPE,
    cut_long_text,
    sent_condition,
)
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_reading import (
    CHAT_SUMMARY_SQL,
    MESSAGE_SQL,
    SELF_CHAT_ROOM_TYPE,
    _to_chat_message,
    _to_chat_summary,
    exclusion_condition,
)
from pro_katalk.services.room_filters import list_quiet_chat_ids

DEFAULT_WAITING_DAYS = 7
DEFAULT_WAITING_LIMIT = 15
SECONDS_PER_DAY = 24 * 60 * 60
# Enough to see what is being asked; read shows the whole message
LAST_TEXT_LIMIT = 200


def list_waiting_rooms(days: int, limit: int) -> tuple[list[dict], list[dict]]:
    """(awaiting their answer, awaiting mine), newest first. Group chats count only where the user wrote lately."""
    database = open_database()
    directory = ChatDirectory(database)
    since = int(time.time()) - days * SECONDS_PER_DAY if days > 0 else 0
    condition, excluded_parameters = exclusion_condition("r.chatId")
    rows = database.connection.execute(
        f"{CHAT_SUMMARY_SQL} WHERE {condition} AND r.lastUpdatedAt >= ? AND r.type != ? ORDER BY r.lastUpdatedAt DESC",
        (*excluded_parameters, since, SELF_CHAT_ROOM_TYPE),
    ).fetchall()
    quiet_chat_ids = list_quiet_chat_ids(database)
    awaiting_them, awaiting_me = [], []
    for row in rows:
        chat_id = row[0]
        if chat_id in quiet_chat_ids:
            continue
        # Who wrote last among what the other side has: not an unsent or a deleted message
        last = database.connection.execute(
            f"{MESSAGE_SQL} WHERE m.chatId = ? AND m.type != ? AND {sent_condition('m.')} AND m.logId != ? "
            "ORDER BY m.logId DESC LIMIT 1",
            (chat_id, SYSTEM_EVENT_TYPE, DELETED_TYPE_FLAG, PENDING_LOG_ID),
        ).fetchone()
        if last is None:
            continue
        message = _to_chat_message(last, database.own_user_id)
        # Their last message was deleted here by the user: they have seen it, so the room is not brought up
        if message.type_label == DELETED_TYPE_LABEL and not message.is_own_message:
            continue
        target = awaiting_them if message.is_own_message else awaiting_me
        if limit > 0 and len(target) >= limit:
            continue
        if not message.is_own_message and _to_chat_summary(row, database).kind != CHAT_KIND_DIRECT:
            if not _has_own_message_since(database, chat_id, since):
                continue
        last = cut_long_text(message.to_json_dict(), LAST_TEXT_LIMIT)
        target.append({"chat_id": chat_id, "chat": directory.room_name(chat_id), "last": last})
    return awaiting_them, awaiting_me


def _has_own_message_since(database, chat_id: int, since: int) -> bool:
    return database.connection.execute(
        f"SELECT 1 FROM NTChatMessage WHERE chatId = ? AND authorId = ? AND sentAt >= ? AND {sent_condition()} "
        "AND logId != ? LIMIT 1",
        (chat_id, database.own_user_id, since, DELETED_TYPE_FLAG, PENDING_LOG_ID),
    ).fetchone() is not None
