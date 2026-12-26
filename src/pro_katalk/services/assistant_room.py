"""assistant on, off, status and its two word settings: what the assistant may do unasked, where and until when."""

import time
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.assistant_grants import (
    CALLERS_ANYONE,
    CALLERS_ME,
    CALLERS_PEOPLE,
    MODE_ALL,
    Grant,
    delete_grants,
    load_grants,
    recall_screen_title,
    remember_screen_title,
    save_grant,
)
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.reaction_preferences import check_reaction_setting
from pro_katalk.services.reaction_target import has_no_stored_title, resolve_screen_room
from pro_katalk.services.safety_loosening import check_loosening
from pro_katalk.services.setting_values import read_setting

LONGEST_GRANT_SECONDS = 7 * 24 * 3600
NEWEST_LOG_ID_SQL = "SELECT coalesce(max(logId), 0) FROM NTChatMessage WHERE chatId = ? AND logId < ?"
ANYONE_WARNING = "Other people in this room can call the assistant too, and it answers them right away"
ANYONE_WARNING_KOREAN = "다른 사람도 비서를 부를 수 있고, 비서가 그 사람에게 바로 답해요"
ALL_MODE_WARNING = "The assistant reads what others write here and may answer them without being called"
ALL_MODE_WARNING_KOREAN = "부르지 않아도 다른 사람 글을 보고 비서가 바로 답할 수 있어요"
OFF_WORDS = ("off", "auto")
SENDER_IDS_SQL = """
SELECT DISTINCT m.authorId FROM NTChatMessage m
JOIN NTUser u ON u.userId = m.authorId
WHERE m.chatId = ? AND m.authorId != ? AND ? IN (u.friendNickName, u.displayName, u.nickName)
"""


def _parse_callers(database, chat_id: int, text: str) -> tuple[str, list[int]]:
    """"me", "anyone", or the people the user names: sender ids from wait, or their names in this room"""
    if text in (CALLERS_ME, CALLERS_ANYONE):
        return text, []
    caller_ids = []
    for word in filter(None, (part.strip() for part in text.split(","))):
        if word.isdecimal():
            caller_ids.append(int(word))
            continue
        found = [row[0] for row in database.connection.execute(SENDER_IDS_SQL, (chat_id, database.own_user_id, word))]
        if len(found) != 1:
            raise ProKaTalkError(
                "assistant_caller_unknown",
                "A name does not match exactly one person who wrote in this room; nothing was changed",
                ["pro-katalk members <chat>"], data={"name": word, "matches": len(found)},
            )
        caller_ids.append(found[0])
    if not caller_ids:
        raise ProKaTalkError("assistant_arguments_invalid", "--callers is me, anyone, or names; nothing was changed", [])
    return CALLERS_PEOPLE, caller_ids


def format_moment(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds).astimezone().isoformat(timespec="seconds")


def turn_on(
    selector: str, until: int, callers: str, react_to: str, screen_title: str | None, confirm_token: str | None,
    mode: str,
) -> CommandResult:
    """Find the room > the user's one yes > remember until when"""
    now = int(time.time())
    if until - now > LONGEST_GRANT_SECONDS:
        raise ProKaTalkError("assistant_until_too_far", "A grant lasts 7 days at most; nothing was changed", [])
    database = open_database()
    preferences = load_send_preferences()
    chat_id, room_name = resolve_screen_room(selector, screen_title, database, preferences)
    title = screen_title or recall_screen_title(chat_id)
    # The chat with yourself is found without a title
    if room_name is not None and not title and has_no_stored_title(database, chat_id):
        raise ProKaTalkError(
            "screen_title_needed",
            "The database stores no title for this room; nothing was changed",
            ['Add --title "<exact title on screen>" (pro-katalk rooms "<part>")'],
        )
    room = title or room_name or ChatDirectory(database).room_name(chat_id)
    callers_kind, caller_ids = _parse_callers(database, chat_id, callers)
    change = {
        "setting": "assistant",
        "room": room,
        "chat_id": chat_id,
        "until": format_moment(until),
        "callers": callers_kind,
        "caller_ids": caller_ids,
        "react_to": react_to,
        "mode": mode,
        "allows_unasked": "a reaction and a text or quoted answer when the assistant is called; no file, forward, "
                          "delete or edit",
    }
    warnings = []
    if callers_kind != CALLERS_ME:
        warnings.append((ANYONE_WARNING, ANYONE_WARNING_KOREAN))
    if mode == MODE_ALL:
        warnings.append((ALL_MODE_WARNING, ALL_MODE_WARNING_KOREAN))
    if warnings:
        change["warning"] = ". ".join(english for english, _ in warnings)
        change["warning_korean"] = ". ".join(korean for _, korean in warnings)
    refusal = check_loosening(change, confirm_token)
    if refusal is not None:
        return refusal
    newest = database.connection.execute(NEWEST_LOG_ID_SQL, (chat_id, 2**63 - 1)).fetchone()[0]
    if screen_title:
        remember_screen_title(chat_id, screen_title)
    save_grant(Grant(
        chat_id, started_at=now, until=until, callers=callers_kind, react_to=react_to, caller_ids=caller_ids,
        mode=mode, seen_log_id=newest,
    ))
    hints = ["A room that always asks, or is set to ask, keeps asking"]
    if preferences.should_always_confirm_room(room):
        hints.append("This room is always confirmed, so every answer here still asks")
    return CommandResult(
        is_ok=True, code="assistant_on", summary=f"The assistant may answer in this room until {format_moment(until)}",
        data={**change, "call_words": read_setting("assistant.call_words")},
        next_steps=["Wait for the call now: pro-katalk assistant wait"], hints=hints,
    )


def turn_off(selector: str | None) -> CommandResult:
    chat_ids = None
    if selector is not None:
        chat_id, _ = resolve_screen_room(selector, None, open_database(), load_send_preferences())
        chat_ids = [chat_id]
    removed = delete_grants(chat_ids)
    return CommandResult(
        is_ok=True, code="assistant_off" if removed else "nothing_to_stop",
        summary=f"The assistant was turned off in {len(removed)} room(s)", data={"chat_ids": removed},
    )


def show_status() -> CommandResult:
    grants = load_grants()
    directory = None
    if grants:
        try:
            directory = ChatDirectory(open_database())
        except ProKaTalkError:
            directory = None
    rooms = [
        {
            "chat_id": grant.chat_id,
            "chat": recall_screen_title(grant.chat_id) or (directory.room_name(grant.chat_id) if directory else None),
            "until": format_moment(grant.until),
            "callers": grant.callers,
            "caller_ids": grant.caller_ids,
            "mode": grant.mode,
            "react_to": grant.react_to,
        }
        for grant in grants.values()
    ]
    return CommandResult(
        is_ok=True, code="assistant_status", summary=f"The assistant is on in {len(rooms)} room(s)",
        data={"rooms": rooms, "call_words": read_setting("assistant.call_words")},
    )


def _save_assistant_value(name: str, value) -> CommandResult:
    config = read_config()
    config.setdefault("assistant", {})[name] = value
    write_config(config)
    return CommandResult(is_ok=True, code="setting_saved", summary="Saved", data={name: value})


def set_call_words(text: str, confirm_token: str | None) -> CommandResult:
    """A new word makes more messages a call, so it takes the user's yes"""
    words = [word.strip() for word in text.split(",") if word.strip()]
    if not words or any(len(word) < 2 for word in words):
        raise ProKaTalkError(
            "setting_invalid", "Calling words are 2 letters or more, split by commas", ["pro-katalk config show"])
    before = read_setting("assistant.call_words")
    if any(word not in before for word in words):
        refusal = check_loosening({"setting": "assistant.call_words", "from": before, "to": words}, confirm_token)
        if refusal is not None:
            return refusal
    return _save_assistant_value("call_words", words)


def set_call_reaction(text: str) -> CommandResult:
    value = text if text in OFF_WORDS else check_reaction_setting(text)
    return _save_assistant_value("call_reaction", value)
