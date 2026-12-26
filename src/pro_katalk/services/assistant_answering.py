"""answer: reaction and reply to one message in one window. Inside a grant it goes without asking."""

import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.assistant_grants import find_grant, update_grant
from pro_katalk.services.assistant_judging import (
    is_calling,
    is_from_others_in_all_mode,
    load_message,
    may_react_unasked,
    read_openings,
)
from pro_katalk.services.assistant_privacy import find_private_parts
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.chat_reading import find_self_chat_id
from pro_katalk.services.confirmation_policy import ACTION_REACT, ACTION_REPLY, ACTION_SEND_TEXT
from pro_katalk.services.message_reacting import ReactRequest, react_to_message
from pro_katalk.services.message_sending import send_message
from pro_katalk.services.reaction_target import resolve_screen_room
from pro_katalk.services.setting_values import read_setting

WORKING_NOTE = "확인하고 있어요"


def _record_answer(chat_id: int, log_id: int, sent_log_id: int | None, is_counted: bool) -> None:
    def change(grant):
        if is_counted:
            grant.answer_count_by_log_id[str(log_id)] = grant.answer_count_by_log_id.get(str(log_id), 0) + 1
            grant.last_answer_at = int(time.time())
        if sent_log_id is not None:
            grant.sent_log_ids.append(sent_log_id)

    update_grant(chat_id, change)


def answer(
    selector: str, log_id: int, text: str | None, is_quote: bool, screen_title: str | None,
    confirm_token: str | None, is_working_note: bool = False,
) -> CommandResult:
    """Find the message > what the grant covers for it > react alone, or react and reply"""
    database = open_database()
    chat_id, room_name = resolve_screen_room(selector, screen_title, database, load_send_preferences())
    message = load_message(database, chat_id, log_id)
    if message is None:
        raise ProKaTalkError(
            "message_not_found", "This chat has no text message with that log_id", ['pro-katalk read "<chat>"'])
    if is_working_note:
        if not read_setting("assistant.should_say_it_is_working"):
            return CommandResult(
                is_ok=True, code="working_note_off", summary="The user has not asked for this note; nothing was sent")
        text, is_quote = WORKING_NOTE, False
    grant = find_grant(chat_id)
    openings = read_openings(database, chat_id) if grant else ()
    may_react = bool(grant) and may_react_unasked(grant, message, openings)
    if text is None:
        return react_to_message(ReactRequest(str(chat_id), log_id, confirm_token=confirm_token,
                                             screen_title=screen_title), is_granted=may_react)

    is_covered = bool(grant) and (
        is_calling(grant, message, openings)
        or is_from_others_in_all_mode(grant, message, openings)
        or log_id in grant.follow_up_log_ids)
    used_count = grant.answer_count_by_log_id.get(str(log_id), 0) if grant else 0
    # Past the limit, or carrying private content to somebody else: shown to the user first, whatever the room allows
    private_parts = [] if message.is_own else find_private_parts(database, chat_id, text)
    should_ask = bool(private_parts) or (is_covered and used_count >= read_setting("assistant.answers_per_call"))
    if should_ask:
        is_covered = False
    granted_actions = ()
    reply_to_log_id = log_id
    if is_covered:
        granted_actions = (ACTION_SEND_TEXT, ACTION_REPLY)
        if may_react:
            granted_actions += (ACTION_REACT,)
        else:
            # A reaction the grant does not cover would turn the whole answer into a question
            reply_to_log_id = None
    if is_working_note:
        reply_to_log_id = None
    is_self_chat = room_name is None
    self_chat_id = find_self_chat_id(database) if is_self_chat else None
    try:
        result = send_message(
            None, text, [], False, confirm_token, chat_id=None if chat_id == self_chat_id else chat_id,
            reply_to_log_id=reply_to_log_id, quote_log_id=log_id if is_quote else None,
            screen_title=screen_title, granted_actions=granted_actions, is_ask_only=should_ask,
        )
    except ProKaTalkError as error:
        # Enter was pressed: it may be in the chat, so it counts
        if grant and error.code == "send_not_confirmed":
            _record_answer(chat_id, log_id, None, not is_working_note)
        raise
    if private_parts and result.code == "confirmation_required":
        result.data["private_content"] = private_parts
        result.next_steps.insert(0, "The answer holds something this room never had: tell the user which kind")
    if grant and result.code in ("sent", "quote_not_confirmed"):
        _record_answer(chat_id, log_id, result.data.get("log_id"), not is_working_note)
    return result
