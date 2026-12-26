"""assistant on, off, status and its two word settings: what the assistant may do unasked, where and until when."""

import time
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.assistant_consent import describe_grant, parse_callers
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
from pro_katalk.services.assistant_judging import NOTICE_PREFIX
from pro_katalk.services.assistant_limits import (
    LONGEST_GRANT_SECONDS,
    LONGEST_WIDENED_GRANT_SECONDS,
    MOST_CALL_WORDS,
)
from pro_katalk.services.assistant_log import EVENT_OFF, EVENT_ON, read_log, write_log
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_preferences import load_chat_preferences, load_send_preferences
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.confirmation_policy import ACTION_SEND_TEXT
from pro_katalk.services.message_sending import send_message
from pro_katalk.services.reaction_preferences import check_reaction_setting
from pro_katalk.services.reaction_target import has_no_stored_title, resolve_screen_room
from pro_katalk.services.safety_loosening import check_loosening
from pro_katalk.services.setting_values import read_setting

LOG_ENTRIES_SHOWN = 50
NEWEST_LOG_ID_SQL = "SELECT coalesce(max(logId), 0) FROM NTChatMessage WHERE chatId = ? AND logId < ?"
OFF_WORDS = ("off", "auto")
def format_moment(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds).astimezone().isoformat(timespec="seconds")


def turn_on(
    selector: str, until: int, callers: str, react_to: str, screen_title: str | None, confirm_token: str | None,
    mode: str,
) -> CommandResult:
    """Find the room > the user's one yes > remember until when"""
    now = int(time.time())
    database = open_database()
    preferences = load_send_preferences()
    chat_id, room_name = resolve_screen_room(selector, screen_title, database, preferences)
    if chat_id in load_chat_preferences().excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "This chat is on the exclude list; nothing was changed", [])
    title = screen_title or recall_screen_title(chat_id)
    # The chat with yourself is found without a title
    if room_name is not None and not title and has_no_stored_title(database, chat_id):
        raise ProKaTalkError(
            "screen_title_needed",
            "The database stores no title for this room; nothing was changed",
            ['Add --title "<exact title on screen>" (pro-katalk rooms "<part>")'],
        )
    room = title or room_name or ChatDirectory(database).room_name(chat_id)
    callers_kind, people = parse_callers(database, chat_id, callers)
    is_widened = callers_kind != CALLERS_ME or mode == MODE_ALL
    if until - now > (LONGEST_WIDENED_GRANT_SECONDS if is_widened else LONGEST_GRANT_SECONDS):
        raise ProKaTalkError(
            "assistant_until_too_far",
            "A grant lasts 7 days at most, 24 hours when others can make the assistant speak; nothing was changed", [])
    caller_ids = [person["id"] for person in people]
    allows, allows_korean = describe_grant(callers_kind, people, react_to, mode)
    change = {
        "setting": "assistant",
        "room": room,
        "chat_id": chat_id,
        "until": format_moment(until),
        "callers": callers_kind,
        "caller_ids": caller_ids,
        "caller_names": [person["name"] for person in people],
        "react_to": react_to,
        "mode": mode,
        "allows_unasked": allows,
        "allows_unasked_korean": allows_korean,
    }
    before = load_grants().get(chat_id)
    if before is not None:
        change["replaces"] = {
            "until": format_moment(before.until), "callers": before.callers, "react_to": before.react_to,
            "mode": before.mode,
        }
    refusal = check_loosening(change, confirm_token)
    if refusal is not None:
        refusal.next_steps.insert(
            0, "Only the user can say yes: show this preview and wait for their answer before running with the token")
        return refusal
    newest = database.connection.execute(NEWEST_LOG_ID_SQL, (chat_id, 2**63 - 1)).fetchone()[0]
    if screen_title:
        remember_screen_title(chat_id, screen_title)
    save_grant(Grant(
        chat_id, started_at=now, until=until, callers=callers_kind, react_to=react_to, caller_ids=caller_ids,
        mode=mode, seen_log_id=newest,
    ))
    write_log(EVENT_ON, chat_id, "on", until=until, callers=callers_kind, caller_ids=caller_ids, react_to=react_to,
              mode=mode, was_already_on=before is not None)
    notice = _tell_the_user(chat_id, room, until, callers_kind, mode)
    hints = ["A room that always asks, or is set to ask, keeps asking"]
    if preferences.should_always_confirm_room(room):
        hints.append("This room is always confirmed, so every answer here still asks")
    return CommandResult(
        is_ok=True, code="assistant_on", summary=f"The assistant may answer in this room until {format_moment(until)}",
        data={**change, "call_words": read_setting("assistant.call_words"), "notice_to_user": notice},
        next_steps=["Tell the user it is on, until when and who can call, then: pro-katalk assistant wait"],
        hints=hints,
    )


def _tell_the_user(chat_id: int, room: str, until: int, callers: str, mode: str) -> str:
    """One line to the chat with yourself, so a grant the user did not mean to give is seen on their phone"""
    who = {CALLERS_ME: "나만", CALLERS_PEOPLE: "지정한 사람", CALLERS_ANYONE: "누구나"}[callers]
    ending = datetime.fromtimestamp(until).strftime("%m-%d %H:%M")
    text = f"{NOTICE_PREFIX} 비서를 켰어요: {room} · {ending}까지 · 부를 수 있는 사람: {who}"
    text += " · 부르지 않아도 답함" if mode == MODE_ALL else ""
    try:
        result = send_message(None, text, [], False, granted_actions=(ACTION_SEND_TEXT,))
    except Exception as error:  # noqa: BLE001 — the grant stands; the answer says the notice did not go
        code = error.code if isinstance(error, ProKaTalkError) else type(error).__name__
    else:
        code = result.code
    write_log(EVENT_ON, chat_id, f"notice_{code}")
    return "sent" if code == "sent" else f"not_sent ({code}): tell the user yourself that it is on"


def turn_off(selector: str | None) -> CommandResult:
    chat_ids = None
    if selector is not None:
        chat_id, _ = resolve_screen_room(selector, None, open_database(), load_send_preferences())
        chat_ids = [chat_id]
    removed = delete_grants(chat_ids)
    for removed_id in removed:
        write_log(EVENT_OFF, removed_id, "off")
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


def show_log() -> CommandResult:
    entries = read_log()[-LOG_ENTRIES_SHOWN:]
    return CommandResult(
        is_ok=True, code="assistant_log", summary=f"The last {len(entries)} things the assistant did",
        data={"entries": [{**entry, "at": format_moment(entry["at"])} for entry in entries]},
        hints=["Ids, times and results only: no message text is kept"],
    )


def _save_assistant_value(name: str, value) -> CommandResult:
    config = read_config()
    config.setdefault("assistant", {})[name] = value
    write_config(config)
    return CommandResult(is_ok=True, code="setting_saved", summary="Saved", data={name: value})


def set_call_words(text: str, confirm_token: str | None) -> CommandResult:
    """A new word makes more messages a call, so it takes the user's yes"""
    words = [word.strip() for word in text.split(",") if word.strip()]
    if not words or len(words) > MOST_CALL_WORDS or any(len(word) < 2 for word in words):
        raise ProKaTalkError(
            "setting_invalid", f"Give 1 to {MOST_CALL_WORDS} calling words of 2 letters or more, split by commas",
            ["pro-katalk config show"])
    before = read_setting("assistant.call_words")
    if any(word not in before for word in words):
        refusal = check_loosening({"setting": "assistant.call_words", "from": before, "to": words}, confirm_token)
        if refusal is not None:
            return refusal
    return _save_assistant_value("call_words", words)


def set_call_reaction(text: str) -> CommandResult:
    value = text if text in OFF_WORDS else check_reaction_setting(text)
    return _save_assistant_value("call_reaction", value)
