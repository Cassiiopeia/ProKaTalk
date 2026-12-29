"""assistant on, off, status and its two word settings: what the assistant may do unasked, where and until when."""

import time
from datetime import datetime

from pro_katalk.core.assistant_calls import is_weak_name
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.assistant_consent import describe_grant, parse_callers
from pro_katalk.services.assistant_grants import (
    CALLERS_ME,
    MODE_ALL,
    Grant,
    delete_grants,
    load_grants,
    recall_screen_title,
    remember_screen_title,
    save_grant,
)
from pro_katalk.services.assistant_judging import read_voice
from pro_katalk.services.assistant_limits import (
    LONGEST_GRANT_SECONDS,
    LONGEST_WIDENED_GRANT_SECONDS,
    MOST_CALL_FORMS,
    MOST_CALL_WORDS,
)
from pro_katalk.services.assistant_log import EVENT_OFF, EVENT_ON, read_log, write_log
from pro_katalk.services.assistant_members import refuse_name_of_a_member
from pro_katalk.services.assistant_notice import tell_the_user
from pro_katalk.services.assistant_windows import close_ended_windows, is_kept_window_left_open, open_kept_window
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_preferences import load_chat_preferences, load_send_preferences
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.reaction_preferences import check_reaction_setting
from pro_katalk.services.reaction_target import has_no_stored_title, resolve_screen_room
from pro_katalk.services.safety_loosening import check_loosening
from pro_katalk.services.setting_values import read_setting

LOG_ENTRIES_SHOWN = 50
NEWEST_LOG_ID_SQL = "SELECT coalesce(max(logId), 0) FROM NTChatMessage WHERE chatId = ? AND logId < ?"
OFF_WORDS = ("off", "auto")
NO_CALL_WORDS = "none"
KEEP_WINDOW_OFFER_KOREAN = "이 방을 열어 두면 공감이 더 빨라요. 대신 새 글이 바로 읽음으로 바뀌어요"
KEEP_WINDOW_ON_KOREAN = (
    "이 방의 창을 열어 두어요. 새 글이 바로 읽음으로 바뀌어요. 대화 세션이 끊기면 다음 비서 명령까지 창이 남을 수 있어요"
)
KEEP_WINDOW_FAILED_KOREAN = "창을 열어 두지 못해 지금 방식으로 공감해요"
KEEP_WINDOW_UNUSABLE_KOREAN = "창은 열려 있어 새 글이 읽음으로 바뀌지만, 지금은 그 창을 쓸 수 없어 지금 방식으로 공감해요"
def format_moment(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds).astimezone().isoformat(timespec="seconds")


def turn_on(
    selector: str, until: int, callers: str, react_to: str, screen_title: str | None, confirm_token: str | None,
    mode: str, keep_window: bool = False,
) -> CommandResult:
    """Find the room > the user's one yes > remember until when"""
    close_ended_windows()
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
    voice = read_voice(database, chat_id)
    if not voice.words:
        raise ProKaTalkError(
            "assistant_no_name", "The assistant has no name and no calling word here; nothing was changed",
            ['pro-katalk style set assistant_name "<name>" --room <chat>'])
    refuse_name_of_a_member(database, chat_id, voice.words)
    callers_kind, people = parse_callers(database, chat_id, callers)
    is_widened = callers_kind != CALLERS_ME or mode == MODE_ALL
    if until - now > (LONGEST_WIDENED_GRANT_SECONDS if is_widened else LONGEST_GRANT_SECONDS):
        raise ProKaTalkError(
            "assistant_until_too_far",
            "A grant lasts 7 days at most, 24 hours when others can make the assistant speak; nothing was changed", [])
    caller_ids = [person["id"] for person in people]
    allows, allows_korean = describe_grant(callers_kind, people, react_to, mode, voice.words)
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
        "keep_window": keep_window,
        "keep_window_korean": KEEP_WINDOW_ON_KOREAN if keep_window else KEEP_WINDOW_OFFER_KOREAN,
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
    grant = Grant(
        chat_id, started_at=now, until=until, callers=callers_kind, react_to=react_to, caller_ids=caller_ids,
        mode=mode, seen_log_id=newest, keep_window=keep_window,
    )
    if before is not None:
        # A wait cut off before it printed has not handed its call over: turning on again must not drop it
        grant.seen_log_id, grant.heard_since = before.seen_log_id, before.listens_from(True)
        # What the assistant sent stays known: never a call, and still joined with the next answer
        grant.sent_log_ids = before.sent_log_ids
        if not grant.is_wider_than(before):
            grant.others_heard_since = before.listens_from(False)
    save_grant(grant)
    write_log(EVENT_ON, chat_id, "on", until=until, callers=callers_kind, caller_ids=caller_ids, react_to=react_to,
              mode=mode, was_already_on=before is not None)
    notice = tell_the_user(grant, room)
    # Turned on again without it: the window of the earlier grant goes
    close_ended_windows()
    is_window_kept = keep_window and open_kept_window(chat_id, room_name, title)
    if keep_window and not is_window_kept:
        change["keep_window_korean"] = (
            KEEP_WINDOW_UNUSABLE_KOREAN if is_kept_window_left_open(chat_id) else KEEP_WINDOW_FAILED_KOREAN)
    hints = ["A room that always asks, or is set to ask, keeps asking"]
    if any(is_weak_name(word) and word != "비서" for word in voice.words):
        hints.append("The name is short or an ordinary word: without an ending such as 야 it only counts as maybe")
    if preferences.should_always_confirm_room(room):
        hints.append("This room is always confirmed, so every answer here still asks")
    return CommandResult(
        is_ok=True, code="assistant_on", summary=f"The assistant may answer in this room until {format_moment(until)}",
        data={**change, "is_window_kept": is_window_kept, "call_words": voice.words, "notice_to_user": notice},
        next_steps=["Tell the user it is on, until when and who can call, then: pro-katalk assistant wait"],
        hints=hints,
    )


def turn_off(selector: str | None) -> CommandResult:
    chat_ids = None
    if selector is not None:
        chat_id, _ = resolve_screen_room(selector, None, open_database(), load_send_preferences())
        chat_ids = [chat_id]
    removed = delete_grants(chat_ids)
    for removed_id in removed:
        write_log(EVENT_OFF, removed_id, "off")
    close_ended_windows()
    return CommandResult(
        is_ok=True, code="assistant_off" if removed else "nothing_to_stop",
        summary=f"The assistant was turned off in {len(removed)} room(s)", data={"chat_ids": removed},
    )


def show_status() -> CommandResult:
    close_ended_windows()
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
    """A new word makes more messages a call, so it takes the user's yes. "none" leaves the name alone"""
    words = [] if text == NO_CALL_WORDS else [word.strip() for word in text.split(",") if word.strip()]
    if text != NO_CALL_WORDS and (not words or len(words) > MOST_CALL_WORDS or any(len(word) < 2 for word in words)):
        raise ProKaTalkError(
            "setting_invalid", f"Give 1 to {MOST_CALL_WORDS} calling words of 2 letters or more, split by commas",
            ["pro-katalk config show"])
    before = read_setting("assistant.call_words")
    if any(word not in before for word in words):
        refusal = check_loosening({"setting": "assistant.call_words", "from": before, "to": words}, confirm_token)
        if refusal is not None:
            return refusal
    return _save_assistant_value("call_words", words)


def set_call_forms(text: str, confirm_token: str | None) -> CommandResult:
    """A comma is a form too, so forms are split by spaces"""
    forms = text.split()
    if not forms or len(forms) > MOST_CALL_FORMS:
        raise ProKaTalkError(
            "setting_invalid", f"Give 1 to {MOST_CALL_FORMS} endings, split by spaces", ["pro-katalk config show"])
    before = read_setting("assistant.call_forms")
    if any(form not in before for form in forms):
        refusal = check_loosening({"setting": "assistant.call_forms", "from": before, "to": forms}, confirm_token)
        if refusal is not None:
            return refusal
    return _save_assistant_value("call_forms", forms)


def set_call_reaction(text: str) -> CommandResult:
    value = text if text in OFF_WORDS else check_reaction_setting(text)
    return _save_assistant_value("call_reaction", value)
