"""edit and delete of one own message by log_id: database check > the user's yes > re-check > press > database proof.
What cannot be confirmed is never called done and never retried."""

import time

from pro_katalk.core.chat_models import DELETED_FOR_EVERYONE_TYPE_FLAG, DELETED_HERE_STATUS
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.automatic_login import log_in_if_asked
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.confirmation_policy import ACTION_DELETE, ACTION_EDIT, load_confirmation_policy
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token
from pro_katalk.services.reaction_target import ReactionTarget, load_target, pick_verified_room, resolve_screen_room
from pro_katalk.services.screen_lock import hold_screen_lock

PURPOSE = "change"
CHECK_WAIT_SECONDS = 15.0
CHECK_POLL_SECONDS = 0.5
# Said before every delete, and in the answer
DELETE_SCOPE = "Deleted on this computer only: it stays on the user's phone and for everyone else"
DELETE_SCOPE_KOREAN = "이 컴퓨터에서만 지워지고 휴대폰과 상대방에게는 남아요"
EVERYONE_SCOPE = "Deleted for everyone in the chat; it cannot be undone"
EVERYONE_SCOPE_KOREAN = "대화방의 모두에게서 지워지고 되돌릴 수 없어요"


def _row(database, chat_id: int, log_id: int) -> tuple:
    """(text, sent at, status, type, revision)"""
    return tuple(database.connection.execute(
        "SELECT coalesce(message, ''), sentAt, status, type, coalesce(revision, 0) FROM NTChatMessage "
        "WHERE chatId = ? AND logId = ?", (chat_id, log_id),
    ).fetchone() or ("", 0, None, 0, 0))


def _load_own_target(database, chat_selector: str, log_id: int, action: str) -> ReactionTarget:
    chat_id, room_name = resolve_screen_room(chat_selector, None, database, load_send_preferences())
    target = load_target(
        database, chat_id, room_name, log_id, action, f"Ask the user to {action} it in KakaoTalk")
    if not target.history[target.index].is_own:
        raise ProKaTalkError(
            f"{action}_not_own_message", "That message is not the user's own; nothing was changed", ["Check the log_id"]
        )
    return target


def _is_deleted_for_everyone(database, chat_id: int, log_id: int) -> bool:
    row = database.connection.execute(
        "SELECT type, status FROM NTChatMessage WHERE chatId = ? AND logId = ?", (chat_id, log_id)).fetchone()
    # One deleted here meanwhile carries the same bit (the hiding view): that is not for everyone
    return bool(row and row[0] & DELETED_FOR_EVERYONE_TYPE_FLAG and row[1] != DELETED_HERE_STATUS)


def _wait_until_stored(is_stored) -> bool:
    deadline = time.monotonic() + CHECK_WAIT_SECONDS
    while not is_stored():
        if time.monotonic() >= deadline:
            return False
        time.sleep(CHECK_POLL_SECONDS)
    return True


def _raise_if_refused(left: dict, is_old_text_stored: bool) -> None:
    """Refused only with KakaoTalk's own words on screen and the old text still stored"""
    if not left["kakaotalk_says"] or not is_old_text_stored:
        return
    next_steps = ["Tell the user what KakaoTalk says"]
    if left["is_dialog_left_open"]:
        next_steps.append("A dialog is still open in KakaoTalk: ask the user to look at it and close it")
    if left["is_draft_left"]:
        next_steps.append("The new text is still in the message box: tell the user not to send it by accident")
    raise ProKaTalkError("edit_refused", "KakaoTalk did not take the edit", next_steps, data=left)


def _change(
    action: str, chat_selector: str, log_id: int, new_text: str | None, confirm_token: str | None, is_dry_run: bool,
    is_for_everyone: bool = False,
) -> CommandResult:
    database = open_database()
    target = _load_own_target(database, chat_selector, log_id, action)
    before = _row(database, target.chat_id, log_id)
    text, sent_at = before[:2]
    # A yes for "on this computer only" never covers "for everyone"
    shown = [action, target.chat_id, log_id, text, sent_at, new_text, *(["everyone"] if is_for_everyone else [])]
    plan = {"chat": target.room_name_for_screen or "me", "log_id": log_id, "message": text}
    if new_text is not None:
        plan["new_text"] = new_text
    elif is_for_everyone:
        plan["scope"], plan["scope_korean"] = EVERYONE_SCOPE, EVERYONE_SCOPE_KOREAN
    else:
        plan["scope"], plan["scope_korean"] = DELETE_SCOPE, DELETE_SCOPE_KOREAN
    # Deleting for everyone is asked every time: no setting turns that off
    needs_confirmation = is_for_everyone or load_confirmation_policy().needs_confirmation(
        action, target.room_name_for_screen or "", target.room_name_for_screen is None, chat_id=target.chat_id)
    if is_dry_run:
        return CommandResult(is_ok=True, code="dry_run", summary="The message was found; nothing was changed",
                             data={**plan, "needs_confirmation": needs_confirmation})
    if confirm_token is not None:
        if not claim_token(PURPOSE, confirm_token, shown):
            raise ProKaTalkError(
                "confirmation_invalid",
                "The confirmation is unknown, used, expired or for something else; nothing was changed",
                [f"Run {action} without --confirm, show the user the new preview and ask again"],
            )
    elif needs_confirmation:
        token = issue_token(PURPOSE, shown)
        return CommandResult(
            is_ok=False, code="confirmation_required", summary="Nothing was changed: the user has to confirm",
            data={**plan, "confirm_token": token, "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS},
            next_steps=[
                "Show the user the chat and the message" + (" and say data.scope" if new_text is None else ""),
                f"After their yes, run the same {action} command with --confirm {token}",
            ],
        )

    def is_unchanged() -> bool:
        # Status and type too: a message deleted meanwhile (from the phone) keeps its text and time
        return _row(database, target.chat_id, log_id)[:4] == before[:4]

    preferences = load_send_preferences()
    log_in_if_asked()
    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        picked = pick_verified_room(screen, target.chat_id, target.room_name_for_screen, None, preferences)
        with screen.open_chat(picked.row) as chat:
            # Read again: the room may have moved on while the user decided
            fresh = _load_own_target(database, chat_selector, log_id, action)
            if not is_unchanged():
                raise ProKaTalkError(f"{action}_target_moved", "The message changed; nothing was changed", ["Run it again"])
            if is_for_everyone:
                chat.delete_message_for_everyone(fresh.history, fresh.index, is_unchanged)
            elif new_text is None:
                chat.delete_message_here(fresh.history, fresh.index, is_unchanged)
            else:
                chat.edit_message(fresh.history, fresh.index, new_text, is_unchanged)
            if is_for_everyone:
                is_stored = _wait_until_stored(lambda: _is_deleted_for_everyone(database, target.chat_id, log_id))
            elif new_text is None:
                is_stored = _wait_until_stored(
                    lambda: _row(database, target.chat_id, log_id)[2] == DELETED_HERE_STATUS)
            else:
                is_stored = _wait_until_stored(lambda: _row(database, target.chat_id, log_id)[0] == new_text)
                if not is_stored:
                    left = chat.finish_refused_edit(new_text)
                    _raise_if_refused(left, _row(database, target.chat_id, log_id)[0] == text)
                    plan.update(left)
    if not is_stored:
        return CommandResult(
            is_ok=False, code=f"{action}_not_confirmed", summary="It was pressed but the database does not show it",
            data=plan, next_steps=["Ask the user to look at the chat. Do not run it again"],
        )
    if new_text is None:
        return CommandResult(is_ok=True, code="deleted", summary=plan["scope"], data=plan)
    return CommandResult(
        is_ok=True, code="edited", summary="The message now reads the new text", data=plan,
        hints=["KakaoTalk marks it 수정됨 on this computer; whether others see that mark is not known"],
    )


def edit_own_message(
    chat_selector: str, log_id: int, new_text: str, confirm_token: str | None = None, is_dry_run: bool = False
) -> CommandResult:
    if not new_text.strip():
        raise ProKaTalkError("nothing_to_send", "Give the new text", ["pro-katalk edit --help"])
    return _change(ACTION_EDIT, chat_selector, log_id, new_text, confirm_token, is_dry_run)


def delete_own_message(
    chat_selector: str, log_id: int, confirm_token: str | None = None, is_dry_run: bool = False,
    is_for_everyone: bool = False,
) -> CommandResult:
    return _change(ACTION_DELETE, chat_selector, log_id, None, confirm_token, is_dry_run, is_for_everyone)
