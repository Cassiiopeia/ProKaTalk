"""read: one conversation in the same shape on every system, from wherever that system keeps it."""

from dataclasses import replace
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.history_export_parsing import count_photos
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.attachment_listing import list_attachments
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_reading import read_chat, resolve_chat_id
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.reaction_counting import with_reaction_counts
from pro_katalk.services.reply_source import add_reply_sources
from pro_katalk.services.room_reading import DATA_WARNING, read_history
from pro_katalk.services.speaking_styles import RoomFacts, describe_room_style, load_speaking_styles, read_room_facts

DEFAULT_READ_LIMIT = 50
PHOTO_KINDS = ("photo", "multi-photo")


def read_conversation(chat: str, limit: int, since: str | None, until: str | None) -> CommandResult:
    """Windows has no database access: the app's own export is read instead."""
    parse_time_range(since, until)
    if current_platform_name() == PLATFORM_WINDOWS:
        history = read_history(chat, limit, since, until)
        # No chat ids on Windows: only the default style applies there
        style = describe_room_style(RoomFacts(room_name=history.data["chat"]), load_speaking_styles())
        return replace(history, data={**history.data, "style": style})
    styles = load_speaking_styles()
    name, messages, total = read_chat(chat, limit, since, until)
    database = open_database()
    facts = read_room_facts(ChatDirectory(database), resolve_chat_id(chat, database))
    return with_freshness(CommandResult(
        is_ok=True,
        code="messages_read",
        summary=f"{len(messages)} of {total} message(s), oldest first",
        data={
            "chat": name,
            "style": describe_room_style(facts, styles),
            "messages": add_reply_sources(database, with_reaction_counts(messages)),
            "total": total,
        },
        hints=[DATA_WARNING],
    ))


def _photo_entry(moment_date: str, moment_time: str, sender: str, count: int) -> dict:
    return {"date": moment_date, "time": moment_time, "sender": sender, "count": count}


def _database_photos(chat: str, since: str | None, until: str | None) -> tuple[str, list[dict]]:
    """Oldest first, from the attachment rows (they know how many photos a message has)"""
    name, _messages, _total = read_chat(chat, 1, since, until)
    since_time, until_time = parse_time_range(since, until)
    photos = []
    for entry in reversed(list_attachments(chat, 0)):
        moment = datetime.fromtimestamp(entry["sent_at"])
        if entry["kind"] not in PHOTO_KINDS or (since_time and moment < since_time) or (until_time and moment >= until_time):
            continue
        photos.append(_photo_entry(f"{moment:%Y-%m-%d}", f"{moment:%H:%M}", entry["sender"], entry["item_count"]))
    return name, photos


def list_photo_messages(chat: str, limit: int, since: str | None, until: str | None) -> CommandResult:
    """Which day photos were sent, as text: nothing on screen beyond the history export (Windows)"""
    parse_time_range(since, until)
    if current_platform_name() == PLATFORM_WINDOWS:
        history = read_history(chat, 0, since, until)
        name = history.data["chat"]
        photos = [
            _photo_entry(message["date"], message["time"], message["sender"], count_photos(message["text"]))
            for message in history.data["messages"]
            if count_photos(message["text"])
        ]
    else:
        name, photos = _database_photos(chat, since, until)
    shown = photos[-limit:] if limit > 0 else photos
    return with_freshness(CommandResult(
        is_ok=True,
        code="photos_listed",
        summary=f"{len(shown)} of {len(photos)} photo message(s), oldest first",
        data={"chat": name, "photos": shown, "total": len(photos), "photo_count": sum(item["count"] for item in photos)},
        hints=[DATA_WARNING],
    ))
