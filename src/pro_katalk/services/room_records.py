"""Who is in a room, call history and schedules, from the local database."""

import json
import plistlib

from pro_katalk.core.chat_models import UNKNOWN_SENDER_NAME
from pro_katalk.core.room_name_matching import does_room_name_contain
from pro_katalk.services.chat_directory import ChatDirectory, build_filter, describe_moment, open_database
from pro_katalk.services.chat_reading import resolve_chat_id

# NTEvent.eventType of a schedule made in KakaoTalk; the other types are calendars the app subscribes to
OWN_SCHEDULE_EVENT_TYPE = 0
CALL_RESULTS = {"bye": "answered", "canceled": "canceled", "deny": "declined", "noanswer": "no answer"}
# messageType of a video call starts with this
VIDEO_CALL_PREFIX = "v_"


def list_members(chat_selector: str, name_part: str | None) -> tuple[str, list[str], int]:
    """Room name, member names sorted (read markers list everyone in the room), and the app's member count"""
    database = open_database()
    directory = ChatDirectory(database)
    chat_id = resolve_chat_id(chat_selector, database)
    row = database.connection.execute(
        "SELECT watermarkKeys, activeMembersCount FROM NTChatRoom WHERE chatId = ?", (chat_id,)
    ).fetchone()
    member_ids, member_count = [], 0
    if row:
        member_count = row[1] or 0
        try:
            member_ids = [value for value in plistlib.loads(row[0] or b"") if isinstance(value, int)]
        except (plistlib.InvalidFileException, ValueError, TypeError):
            member_ids = []
    names = sorted(
        name for name in (directory.user_name(member_id) for member_id in member_ids) if name != UNKNOWN_SENDER_NAME
    )
    if name_part:
        names = [name for name in names if does_room_name_contain(name, name_part)]
    return directory.room_name(chat_id), names, member_count


def list_calls(chat_selector: str | None, limit: int, since: str | None, until: str | None) -> list[dict]:
    database = open_database()
    directory = ChatDirectory(database)
    condition, parameters = build_filter(database, "c.chatId", "m.sentAt", chat_selector, since, until)
    rows = database.connection.execute(
        "SELECT c.chatId, c.callerId, c.messageType, c.duration, m.sentAt FROM NTCallHistory c "
        "LEFT JOIN NTChatMessage m ON m.chatId = c.chatId AND m.logId = c.logId "
        f"WHERE {condition} ORDER BY m.sentAt DESC LIMIT ?",
        (*parameters, limit if limit > 0 else -1),
    ).fetchall()
    calls = []
    for chat_id, caller_id, message_type, duration, sent_at in rows:
        kind = message_type or ""
        result = kind.removeprefix(VIDEO_CALL_PREFIX)
        calls.append({
            "chat_id": chat_id,
            "chat": directory.room_name(chat_id),
            "caller": directory.user_name(caller_id),
            "is_video": kind.startswith(VIDEO_CALL_PREFIX),
            "result": CALL_RESULTS.get(result, result),
            "duration_seconds": duration or 0,
            **describe_moment(sent_at),
        })
    return calls


def list_events(limit: int, since: str | None, until: str | None) -> list[dict]:
    """Schedules made in KakaoTalk, latest start first"""
    database = open_database()
    directory = ChatDirectory(database)
    condition, parameters = build_filter(database, "chatId", "startAt", None, since, until)
    rows = database.connection.execute(
        "SELECT chatId, subject, note, locationInfo, startAt, endAt, isAllDay FROM NTEvent "
        f"WHERE eventType = ? AND {condition} ORDER BY startAt DESC LIMIT ?",
        (OWN_SCHEDULE_EVENT_TYPE, *parameters, limit if limit > 0 else -1),
    ).fetchall()
    events = []
    for chat_id, subject, note, location_text, start_at, end_at, is_all_day in rows:
        try:
            location = json.loads(location_text or "").get("name")
        except (ValueError, AttributeError):
            location = None
        events.append({
            "title": subject or "",
            "chat": directory.room_name(chat_id) if chat_id else None,
            "start": describe_moment(start_at),
            "end": describe_moment(end_at),
            "is_all_day": bool(is_all_day),
            "location": location,
            "note": note or "",
        })
    return events
