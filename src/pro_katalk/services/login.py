"""Saved login in the OS keychain, and one careful attempt when the app shows the login screen."""

import json
import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.login_dialogs import (
    LOGIN_QUESTION_OPEN,
    LOGIN_REJECTED,
    LOGIN_REJECTED_AFTER_QUESTION,
    LOGIN_SUCCEEDED,
    rejected_after_question_error,
    unfinished_question_error,
    wrong_password_error,
)
from pro_katalk.platform.platform_selection import select_login_screen
from pro_katalk.services import saved_logins
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token
from pro_katalk.services.saved_logins import FIRST_ACCOUNT_NAME
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.typed_password_guard import clear_left_password, guarded_password_entry

# Repeated failures can lock the account: after a try that did not succeed, the next one waits an hour,
# except the one try that continues after the other-device question
SECONDS_BETWEEN_ATTEMPTS = 3600
# Logins that worked or ended at that question, automatic or asked, within any such hour: a loop must end
MAX_SUCCESSFUL_LOGINS_PER_HOUR = 3
# After the other-device question, the person may finish what they answered: the same account, one time
SECONDS_TO_CONTINUE_AFTER_QUESTION = 600
ATTEMPT_FILE_NAME = "last_attempt.json"
REMOVE_TOKEN_PURPOSE = "login_remove"
# Present from the "another device logged in" notice until the chat list is seen again: automatic login waits
OTHER_DEVICE_SEEN_FILE_NAME = "other_device_notice_seen"


def save_login(name: str | None = None) -> CommandResult:
    saved_as = saved_logins.save_login(name)
    # A newly saved login may be tried again after its password was rejected
    record = _read_last_attempt()
    if record.pop("is_password_rejected", False) and FIRST_ACCOUNT_NAME not in record.get("rejected_names", []):
        record["rejected_names"] = [*record.get("rejected_names", []), FIRST_ACCOUNT_NAME]
    if saved_as in record.get("rejected_names", []):
        record["rejected_names"].remove(saved_as)
    _write_attempt_record(record)
    return saved_logins.saved_result(saved_as)


def list_logins() -> CommandResult:
    accounts = saved_logins.describe_accounts(_read_last_attempt().get("last_used"))
    return CommandResult(
        is_ok=True, code="logins_listed", summary=f"{len(accounts)} login(s) saved", data={"accounts": accounts})


def _ask_before_removing(action: str, accounts: list[dict], confirm_token: str | None) -> CommandResult | None:
    """A removed password cannot be read back: shown first, removed only with the token of that very list"""
    shown = [action, [(account["name"], account["address"]) for account in accounts]]
    if confirm_token is not None:
        if claim_token(REMOVE_TOKEN_PURPOSE, confirm_token, shown):
            return None
        raise ProKaTalkError(
            "confirmation_invalid", "The confirmation is unknown, used, expired or for something else; nothing was removed",
            ["Run it again without --confirm and show the user the new preview"])
    token = issue_token(REMOVE_TOKEN_PURPOSE, shown)
    return CommandResult(
        is_ok=False, code="confirmation_required", summary="Nothing was removed: the user has to confirm",
        data={"accounts": accounts, "confirm_token": token, "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS},
        next_steps=["Show the user which accounts go (name and masked address); wait for their yes",
                    f"Then run the same command with --confirm {token}"])


def _forget_last_used(removed_names: set[str]) -> None:
    """Automatic login then waits for a login the user asks for, rather than taking another account"""
    record = _read_last_attempt()
    if record.get("last_used") in removed_names:
        del record["last_used"]
        record["is_last_used_removed"] = True
        _write_attempt_record(record)


def remove_login(name: str, confirm_token: str | None = None) -> CommandResult:
    name = saved_logins.require_name(name)
    accounts = [account for account in saved_logins.describe_accounts(None) if account["name"] == name]
    preview = _ask_before_removing("remove", accounts, confirm_token)
    if preview:
        return preview
    saved_logins.remove_login(name)
    _forget_last_used({name})
    return CommandResult(is_ok=True, code="login_removed", summary=f'The login "{name}" was removed', data={"name": name})


def clear_login(confirm_token: str | None = None) -> CommandResult:
    accounts = saved_logins.describe_accounts(None)
    # Nothing to show still clears what a broken save may have left
    if accounts:
        preview = _ask_before_removing("clear", accounts, confirm_token)
        if preview:
            return preview
    saved_logins.remove_all_logins()
    _forget_last_used({account["name"] for account in accounts})
    return CommandResult(is_ok=True, code="login_cleared", summary="No login is saved now")


def _read_last_attempt() -> dict:
    try:
        record = json.loads((resolve_work_folder("login") / ATTEMPT_FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return record if isinstance(record, dict) else {}


def _write_attempt_record(record: dict) -> None:
    path = resolve_work_folder("login") / ATTEMPT_FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")


def _write_last_attempt(at: float, rejected_name: str | None = None) -> None:
    record = _read_last_attempt()
    record["at"] = int(at)
    if rejected_name:
        record["rejected_names"] = sorted({*record.get("rejected_names", []), rejected_name})
    _write_attempt_record(record)


def _is_password_rejected(record: dict, name: str) -> bool:
    # A record of an earlier version names no account: it was the only one
    was_rejected_before = bool(record.get("is_password_rejected")) and name == FIRST_ACCOUNT_NAME
    return was_rejected_before or name in record.get("rejected_names", [])


def _recent_successes(record: dict) -> list[int]:
    return [at for at in record.get("succeeded_at", []) if time.time() - at < SECONDS_BETWEEN_ATTEMPTS]


def _recent_questions(record: dict) -> list[int]:
    return [at for at in record.get("questioned_at", []) if time.time() - at < SECONDS_BETWEEN_ATTEMPTS]


def _is_continuation_of(record: dict, name: str) -> bool:
    """A record of any other shape allows nothing extra"""
    allowed = record.get("continuation")
    if not isinstance(allowed, dict) or not isinstance(allowed.get("until"), int):
        return False
    return allowed.get("name") == name and time.time() < allowed["until"]


def _attempted_recently_error(summary: str, free_at: float) -> ProKaTalkError:
    return ProKaTalkError(
        "login_attempted_recently",
        f"{summary}; the next one is possible at {time.strftime('%H:%M', time.localtime(free_at))}",
        ["Log in by hand in KakaoTalk, or try again after that time"],
    )


def _record_attempt(name: str, is_automatic: bool) -> bool:
    """The limits are counted for the computer, a rejected password for its account.
    True when this try continues one that ended at the other-device question"""
    last_attempt = _read_last_attempt()
    if _is_password_rejected(last_attempt, name):
        raise wrong_password_error()
    counted = _recent_successes(last_attempt) + _recent_questions(last_attempt)
    if len(counted) >= MAX_SUCCESSFUL_LOGINS_PER_HOUR:
        raise _attempted_recently_error(
            f"{len(counted)} logins were already submitted within the hour", min(counted) + SECONDS_BETWEEN_ATTEMPTS)
    is_continuation = not is_automatic and _is_continuation_of(last_attempt, name)
    at = last_attempt.get("at", 0)
    if not is_continuation and time.time() - at < SECONDS_BETWEEN_ATTEMPTS:
        raise _attempted_recently_error("A login was already tried within the hour", at + SECONDS_BETWEEN_ATTEMPTS)
    last_attempt.pop("continuation", None)
    last_attempt["at"] = int(time.time())
    _write_attempt_record(last_attempt)
    return is_continuation


def _record_question(name: str, is_continuation: bool) -> bool:
    """Counts the submit that ended at the question. True when one more try is allowed after it"""
    record = _read_last_attempt()
    record["questioned_at"] = [*_recent_questions(record), int(time.time())]
    counted = len(_recent_successes(record)) + len(record["questioned_at"])
    is_allowed = not is_continuation and counted < MAX_SUCCESSFUL_LOGINS_PER_HOUR
    if is_allowed:
        record["continuation"] = {"name": name, "until": int(time.time()) + SECONDS_TO_CONTINUE_AFTER_QUESTION}
    _write_attempt_record(record)
    return is_allowed


def _continuation_step(name: str, can_take_over: bool) -> str:
    """What the one extra run is for. Where the question cannot be confirmed for the user, they answer it first"""
    if can_take_over:
        return f"If they say to log the other device out, run within 10 minutes: pro-katalk login {name} --take-over"
    return ("If they confirmed the question in KakaoTalk and it is still on the login screen, "
            f"run once more within 10 minutes: pro-katalk login {name}")


def _record_success(name: str) -> None:
    """The try that worked no longer blocks the next one; only its time is kept, for the hourly count"""
    record = _read_last_attempt()
    record.pop("at", None)
    record["succeeded_at"] = [*_recent_successes(record), int(time.time())]
    record["last_used"] = name
    record.pop("is_last_used_removed", None)
    _write_attempt_record(record)


def has_saved_login() -> bool:
    try:
        return bool(saved_logins.list_names())
    except ProKaTalkError:
        return False


def screen_locked_error() -> ProKaTalkError:
    return ProKaTalkError(
        "screen_locked", "The screen is locked, so nothing can be typed", ["Unlock it and run the command again"])


def other_device_logged_out_error() -> ProKaTalkError:
    """Another device signed in on purpose: logging back in would fight it"""
    return ProKaTalkError(
        "logged_out_by_other_device",
        "KakaoTalk was logged out because another device logged in; it was left as it is",
        ["Tell the user. Only if they ask: pro-katalk login"],
    )


def _other_device_seen_path():
    return resolve_work_folder("login") / OTHER_DEVICE_SEEN_FILE_NAME


def remember_other_device_notice() -> None:
    _other_device_seen_path().parent.mkdir(parents=True, exist_ok=True)
    _other_device_seen_path().touch(mode=OWNER_ONLY_FILE_MODE)


def has_seen_other_device_notice() -> bool:
    return _other_device_seen_path().exists()


def forget_other_device_notice() -> None:
    _other_device_seen_path().unlink(missing_ok=True)


def log_in(is_automatic: bool = False, name: str | None = None, is_take_over: bool = False) -> CommandResult:
    """Only on a certain login screen > saved login > one attempt, then stop.
    is_automatic: nobody asked for this one, so the other-device notice is never closed
    is_take_over: the user said to log the other device out, so its question is confirmed"""
    if is_take_over and is_automatic:
        raise ProKaTalkError("take_over_not_allowed", "Automatic login never logs another device out")
    with hold_screen_lock():
        return _log_in_once(is_automatic, name, is_take_over)


def _prepare_take_over(screen) -> None:
    """Refused where the question cannot be confirmed; a question left open is cancelled and asked again"""
    if not screen.can_take_over():
        raise ProKaTalkError(
            "take_over_unsupported",
            "On this system the question about the other device cannot be confirmed for the user; nothing was typed",
            ["Run pro-katalk login and ask the user to confirm the question in KakaoTalk while it waits"])
    screen.cancel_other_device_question()


def _stop_automatic_at_notice(screen) -> None:
    if screen.is_logged_out_notice_shown():
        remember_other_device_notice()
        raise other_device_logged_out_error()


def _log_in_once(is_automatic: bool, wanted_name: str | None, is_take_over: bool) -> CommandResult:
    screen = select_login_screen()
    # Before anything is typed or counted as an attempt
    if screen.is_screen_locked():
        raise screen_locked_error()
    clear_left_password(screen)
    if is_automatic:
        _stop_automatic_at_notice(screen)
    else:
        screen.close_logged_out_notice()
    if is_take_over:
        _prepare_take_over(screen)
    screen.raise_if_other_device_dialog_shown()
    if not screen.is_login_screen_shown():
        if screen.is_chat_list_shown():
            forget_other_device_notice()
            return CommandResult(
                is_ok=True, code="login_not_needed",
                summary="The chat list is shown, so KakaoTalk is logged in; no account was switched")
        raise ProKaTalkError(
            "login_state_unknown",
            "Neither the login screen nor the chat list is shown; nothing was done",
            ["Wait for KakaoTalk to finish starting, or look at the window, then run again"],
        )
    record = _read_last_attempt()
    if is_automatic and wanted_name is None and record.get("is_last_used_removed"):
        raise ProKaTalkError(
            "login_account_needed", "The account used last was removed; nothing was typed",
            ["Ask the user which account, then: pro-katalk login <name>"])
    name = saved_logins.pick_name(wanted_name, record.get("last_used"), is_automatic)
    email, password = saved_logins.read_login(name)
    # The notice may have come up while the screen was being looked at
    if is_automatic:
        _stop_automatic_at_notice(screen)
    is_continuation = _record_attempt(name, is_automatic)
    try:
        with guarded_password_entry():
            outcome = screen.submit_login(email, password, is_take_over)
        if outcome == LOGIN_QUESTION_OPEN:
            raise unfinished_question_error(screen.can_take_over())
        # The time of this try stays recorded: the hourly limit applies, with no extra try
        if outcome == LOGIN_REJECTED_AFTER_QUESTION:
            raise rejected_after_question_error()
        if outcome not in (LOGIN_SUCCEEDED, LOGIN_REJECTED):
            screen.raise_if_other_device_dialog_shown()
    except ProKaTalkError as error:
        if error.code == "other_device_login_dialog" and _record_question(name, is_continuation):
            error.next_steps = [*error.next_steps, _continuation_step(name, screen.can_take_over())]
        raise
    if outcome == LOGIN_REJECTED:
        _write_last_attempt(time.time(), rejected_name=name)
        raise wrong_password_error()
    if outcome != LOGIN_SUCCEEDED:
        next_steps = ["Finish any device verification in KakaoTalk, or check the saved password with pro-katalk auth set"]
        if screen.is_wrong_password_shown():
            next_steps.append("The wrong-password text is on screen, perhaps from an earlier try: check the password first")
        raise ProKaTalkError("login_failed", "KakaoTalk did not reach the chat list", next_steps)
    forget_other_device_notice()
    _record_success(name)
    return CommandResult(
        is_ok=True, code="logged_in", summary=f'Logged in with the saved login "{name}"', data={"account": name})
