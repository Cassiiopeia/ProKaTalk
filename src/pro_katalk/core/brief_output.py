"""--brief: the same answer in far fewer characters, for agents. One line per message or room, empty values left out."""

from datetime import datetime

# Types whose text speaks for itself; others are marked, with the log_id that attachments --save takes
PLAIN_TEXT_TYPE_LABELS = ("text", "reply")
MATCH_MARK = "> "
# A newline inside a message would let its text pose as another line
LINE_BREAK_REPLACEMENT = " / "


def _short_date(date_text: str) -> str:
    """The year only when it is not this one"""
    return date_text[5:] if date_text.startswith(f"{datetime.now():%Y}-") else date_text


def _one_line(text: str) -> str:
    return LINE_BREAK_REPLACEMENT.join(str(text).splitlines())


def _message_line(message: dict) -> str:
    """Shape: > 12-22 14:01 (room) sender: [not sent] [photo #log_id] text +2 reactions"""
    mark = MATCH_MARK if message.get("is_match") else ""
    room = f"({_one_line(message['chat'])}) " if message.get("chat") else ""
    type_label = message.get("type_label", "text")
    kind = "" if type_label in PLAIN_TEXT_TYPE_LABELS else f"[{type_label} #{message.get('log_id')}] "
    unsent = "[not sent] " if message.get("is_unsent") else ""
    reactions = f" +{message['reaction_count']} reactions" if message.get("reaction_count") else ""
    return (
        f"{mark}{_short_date(message['date'])} {message['time']} {room}{_one_line(message['sender'])}: "
        f"{unsent}{_quoted(message.get('reply_to'))}{kind}{_one_line(message['text'])}{reactions}"
    )


def _quoted(source: dict | None) -> str:
    """Shape: (re sender: text) in front of a reply; a photo or file is named by its type"""
    if not source:
        return ""
    text = source["text"] or f"[{source['type_label']}]"
    return f"(re {_one_line(source['sender'])}: {_one_line(text)}) "


def _room_line(room: dict) -> str:
    """Shape: chat_id kind member_count date name [unread N]"""
    updated_at = room.get("last_updated_at")
    date_text = _short_date(f"{datetime.fromtimestamp(updated_at):%Y-%m-%d}") if updated_at else "-"
    unread = f" [unread {room['unread_count']}]" if room.get("unread_count") else ""
    flags = "".join(f" [{name}]" for name in ("favorite", "pinned") if room.get(f"is_{name}"))
    member = f" [member: {_one_line(', '.join(room['matched_members']))}]" if room.get("matched_members") else ""
    return (
        f"{room['chat_id']} {room['kind']} {room['member_count']} {date_text} {_one_line(room['name'])}{unread}{flags}{member}"
    )


def _tell_same_titles_apart(items: list) -> list:
    """Two rooms of one title would read as one conversation: their lines get the chat id too"""
    chat_ids_by_name: dict[str, set] = {}
    for item in items:
        if isinstance(item, dict) and item.get("chat") and item.get("chat_id"):
            chat_ids_by_name.setdefault(item["chat"], set()).add(item["chat_id"])
    shared = {name for name, chat_ids in chat_ids_by_name.items() if len(chat_ids) > 1}
    return [
        {**item, "chat": f"{item['chat']} #{item['chat_id']}"}
        if isinstance(item, dict) and item.get("chat") in shared and item.get("chat_id") else item
        for item in items
    ]


def shorten(value):
    """Messages and rooms become lines; anything else only loses its empty keys (0 and True stay)"""
    if isinstance(value, list):
        return [shorten(item) for item in _tell_same_titles_apart(value)]
    if not isinstance(value, dict):
        return value
    if {"date", "time", "sender", "text"} <= value.keys():
        return _message_line(value)
    if {"chat_id", "kind", "name", "member_count"} <= value.keys():
        return _room_line(value)
    return {
        key: shorten(item)
        for key, item in value.items()
        if not (item is None or item is False or item == "" or item == [])
    }
