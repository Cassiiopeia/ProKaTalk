"""answer: reaction and reply to one message in one window. Inside a grant it goes without asking."""

import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.assistant_grants import (
    ANSWER_LOCK_NAME,
    Grant,
    delete_grants,
    find_grant,
    hold_lock,
    recall_screen_title,
    update_grant,
)
from pro_katalk.services.assistant_judging import (
    CALL_LIMIT_WINDOW_SECONDS,
    Message,
    Voice,
    is_asking_to_stop,
    is_calling,
    is_from_others_in_all_mode,
    judge_message,
    load_message,
    may_react_unasked,
    read_voice,
)
from pro_katalk.services.assistant_limits import (
    MOST_QUICK_EXCHANGES,
    MOST_QUICK_EXCHANGES_OWN,
    OWN_CALLS_PER_TEN_MINUTES,
    QUICK_CALL_SECONDS,
    UNASKED_ANSWERS_PER_ROOM_PER_DAY,
    UNASKED_ANSWERS_PER_ROOM_PER_HOUR,
    UNASKED_TEXT_LIMIT_FOR_OTHERS,
    UNASKED_TEXT_LIMIT_FOR_USER,
    WORKING_NOTES_PER_MESSAGE,
    read_capped,
)
from pro_katalk.services.assistant_log import (
    EVENT_ANSWER,
    EVENT_OFF,
    EVENT_REACTION,
    EVENT_WORKING_NOTE,
    find_answers,
    write_log,
)
from pro_katalk.services.assistant_notice import announce_if_unknown
from pro_katalk.services.assistant_privacy import find_private_parts, has_number_for_others
from pro_katalk.services.assistant_windows import close_ended_windows
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_chat_preferences, load_send_preferences
from pro_katalk.services.chat_reading import find_self_chat_id
from pro_katalk.services.confirmation_policy import ACTION_REACT, ACTION_REPLY, ACTION_SEND_TEXT
from pro_katalk.services.message_reacting import ReactRequest, react_to_message
from pro_katalk.services.message_sending import send_message
from pro_katalk.services.reaction_target import resolve_screen_room
from pro_katalk.services.setting_values import read_setting

WORKING_NOTE = "확인하고 있어요"
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 24 * SECONDS_PER_HOUR


def _count_quick_exchanges(answers: list[dict], call_sent_at: int) -> int:
    """How many calls in a row came right after the answer before them, this one included"""
    count, next_call_at = 0, call_sent_at
    for entry in reversed(answers):
        if not 0 <= next_call_at - entry.get("at", 0) < QUICK_CALL_SECONDS:
            break
        count, next_call_at = count + 1, entry.get("call_at", 0)
    return count


def _find_limit_reached(chat_id: int, message: Message, is_working_note: bool) -> str:
    """Why this one may not go unasked any more; counted from the log, so it survives off and on"""
    now = time.time()
    if now - message.sent_at > read_capped("assistant.answer_within_minutes") * 60:
        return "old_call"
    # The short note is an answer too: it counts in every total
    notes = find_answers(chat_id, now - SECONDS_PER_DAY, EVENT_WORKING_NOTE)
    answers = sorted(find_answers(chat_id, now - SECONDS_PER_DAY) + notes, key=lambda e: e.get("at", 0))
    if len(answers) >= UNASKED_ANSWERS_PER_ROOM_PER_DAY:
        return "answers_per_day"
    if sum(e.get("at", 0) >= now - SECONDS_PER_HOUR for e in answers) >= UNASKED_ANSWERS_PER_ROOM_PER_HOUR:
        return "answers_per_hour"
    if is_working_note and sum(e.get("log_id") == message.log_id for e in notes) >= WORKING_NOTES_PER_MESSAGE:
        return "working_notes"
    if sum(e.get("log_id") == message.log_id for e in answers) >= read_capped("assistant.answers_per_call"):
        return "answers_per_call"
    most_quick = MOST_QUICK_EXCHANGES_OWN if message.is_own else MOST_QUICK_EXCHANGES
    if _count_quick_exchanges(answers, message.sent_at) >= most_quick:
        return "talking_with_a_program"
    answered = {
        e.get("log_id") for e in answers
        if e.get("sender_id") == message.author_id and e.get("at", 0) >= now - CALL_LIMIT_WINDOW_SECONDS
    }
    most = OWN_CALLS_PER_TEN_MINUTES if message.is_own else read_capped("assistant.calls_per_person")
    if message.log_id not in answered and len(answered) >= most:
        return "calls_per_person"
    return ""


def _find_reasons_to_ask(
    database, chat_id: int, message: Message, text: str, is_working_note: bool, style_lines: tuple[str, ...],
    is_self_chat: bool, grant: Grant | None,
) -> list[str]:
    limit = UNASKED_TEXT_LIMIT_FOR_USER if message.is_own else UNASKED_TEXT_LIMIT_FOR_OTHERS
    reasons = ["text_too_long"] if len(text) > limit else []
    # Only the chat with yourself has no one else reading it
    if not is_self_chat:
        sent_log_ids = grant.sent_log_ids if grant else []
        reasons += find_private_parts(database, chat_id, text, style_lines, sent_log_ids)
        if not message.is_own and has_number_for_others(database, chat_id, text, style_lines, sent_log_ids):
            reasons.append("number_for_others")
    reached = _find_limit_reached(chat_id, message, is_working_note)
    return reasons + ([reached] if reached else [])


def _has_asked_to_stop(database, grant: Grant, voice: Voice) -> bool:
    """The user's "stop" in the room, read here too: no wait may be running to see it"""
    rows = database.connection.execute(
        "SELECT logId, message, sentAt FROM NTChatMessage WHERE chatId = ? AND authorId = ? AND sentAt >= ?",
        (grant.chat_id, database.own_user_id, grant.listens_from(True)),
    ).fetchall()
    return any(is_asking_to_stop(grant, Message(row[0], row[1] or "", True, row[2] or 0), voice) for row in rows)


def _record(chat_id: int, message: Message, result: str, is_working_note: bool, is_unasked: bool,
            reasons: list[str]) -> None:
    write_log(
        EVENT_WORKING_NOTE if is_working_note else EVENT_ANSWER, chat_id, result, log_id=message.log_id,
        sender_id=message.author_id, call_at=message.sent_at, is_unasked=is_unasked,
        **({"asked_because": reasons} if reasons else {}),
    )

    def change(grant: Grant) -> None:
        if not is_working_note and result != "confirmation_required":
            grant.last_answer_at = int(time.time())

    update_grant(chat_id, change)


def _answer(
    selector: str, log_id: int, text: str | None, is_quote: bool, screen_title: str | None,
    confirm_token: str | None, is_working_note: bool = False,
) -> CommandResult:
    """Find the message > what the grant covers for it > react alone, or react and reply"""
    database = open_database()
    chat_id, room_name = resolve_screen_room(selector, screen_title, database, load_send_preferences())
    if chat_id in load_chat_preferences().excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "This chat is on the exclude list; nothing was done", [])
    message = load_message(database, chat_id, log_id)
    if message is None:
        raise ProKaTalkError(
            "message_not_found", "This chat has no text message with that log_id", ['pro-katalk read "<chat>"'])
    if is_working_note:
        if not read_setting("assistant.should_say_it_is_working"):
            return CommandResult(
                is_ok=True, code="working_note_off", summary="The user has not asked for this note; nothing was sent")
        text, is_quote = WORKING_NOTE, False
    with hold_lock(ANSWER_LOCK_NAME):
        grant = find_grant(chat_id)
        voice = read_voice(database, chat_id) if grant else Voice((), [])
        if grant and _has_asked_to_stop(database, grant, voice):
            delete_grants([chat_id])
            write_log(EVENT_OFF, chat_id, "asked_in_room")
            raise ProKaTalkError(
                "assistant_ended", "The user asked in the room to stop: the assistant is off there; nothing was sent",
                ["Tell the user in one line it is off"])
        if grant:
            announce_if_unknown(grant, recall_screen_title(chat_id) or room_name or "me")
        may_react = bool(grant) and may_react_unasked(grant, message, voice)
        if text is None:
            result = react_to_message(ReactRequest(str(chat_id), log_id, confirm_token=confirm_token,
                                                   screen_title=screen_title), is_granted=may_react)
            write_log(EVENT_REACTION, chat_id, result.code, log_id=log_id, is_unasked=may_react and not confirm_token)
            return result

        is_covered = bool(grant) and (
            is_calling(grant, message, voice)
            # The user's own "maybe" is theirs to have answered; somebody else's takes the user's yes
            or (message.is_own and bool(judge_message(grant, message, voice)))
            or is_from_others_in_all_mode(grant, message, voice)
            or log_id in grant.follow_up_log_ids)
        # Shown to the user first, whatever the room allows: private content, a long text, a limit reached
        reasons = []
        if grant or not message.is_own:
            reasons = _find_reasons_to_ask(
                database, chat_id, message, text, is_working_note, voice.openings, room_name is None, grant)
        if reasons:
            is_covered = False
        granted_actions = ()
        reply_to_log_id = log_id
        if is_covered:
            granted_actions = (ACTION_SEND_TEXT, ACTION_REPLY)
            # The chat with yourself (no room name) gets no reaction on a call
            if may_react and room_name is not None:
                granted_actions += (ACTION_REACT,)
            else:
                # A reaction the grant does not cover would turn the whole answer into a question
                reply_to_log_id = None
        if is_working_note:
            reply_to_log_id = None
        self_chat_id = find_self_chat_id(database) if room_name is None else None
        try:
            result = send_message(
                None, text, [], False, confirm_token, chat_id=None if chat_id == self_chat_id else chat_id,
                reply_to_log_id=reply_to_log_id, quote_log_id=log_id if is_quote else None,
                screen_title=screen_title, granted_actions=granted_actions, is_ask_only=bool(reasons),
            )
        except ProKaTalkError as error:
            _record(chat_id, message, error.code, is_working_note, is_covered, reasons)
            raise
        _record(chat_id, message, result.code, is_working_note, is_covered and confirm_token is None, reasons)
    if reasons and result.code == "confirmation_required":
        result.data["asked_because"] = reasons
        result.next_steps.insert(0, "Tell the user why this one asks (asked_because) and wait for their own yes")
    return result


def answer(
    selector: str, log_id: int, text: str | None, is_quote: bool, screen_title: str | None,
    confirm_token: str | None, is_working_note: bool = False,
) -> CommandResult:
    """An answer can find the grant ended or the user's "stop": the kept window goes either way"""
    close_ended_windows()
    try:
        return _answer(selector, log_id, text, is_quote, screen_title, confirm_token, is_working_note)
    finally:
        close_ended_windows()
