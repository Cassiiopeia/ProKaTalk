"""Saved login in the OS keychain, and one careful attempt when the app shows the login screen."""

import getpass
import json
import sys
import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.login_dialogs import LOGIN_REJECTED, LOGIN_SUCCEEDED, wrong_password_error
from pro_katalk.platform.platform_selection import select_login_screen
from pro_katalk.services.screen_lock import hold_screen_lock

KEYCHAIN_SERVICE_NAME = "pro-katalk"
EMAIL_ENTRY = "kakaotalk-email"
PASSWORD_ENTRY = "kakaotalk-password"
# Repeated failures can lock the account: after a try that did not succeed, the next one waits an hour
SECONDS_BETWEEN_ATTEMPTS = 3600
# Logins that worked, automatic or asked, within any such hour: a loop of kicks and logins must end
MAX_SUCCESSFUL_LOGINS_PER_HOUR = 3
ATTEMPT_FILE_NAME = "last_attempt.json"
# Present from the "another device logged in" notice until the chat list is seen again: automatic login waits
OTHER_DEVICE_SEEN_FILE_NAME = "other_device_notice_seen"


def _keychain():
    # Imported on use: only the login commands need it, so every other command works without it
    try:
        import keyring
    except ImportError as error:
        raise ProKaTalkError(
            "keyring_missing", "The keyring module is not installed", ["Reinstall pro-katalk, or: pip install keyring"]
        ) from error
    return keyring


def save_login() -> CommandResult:
    # A prompt only: a password in arguments or chat would be stored in histories and logs
    if not sys.stdin.isatty():
        raise ProKaTalkError(
            "terminal_required", "The password is typed by the user in a terminal", ["Ask the user to run: pro-katalk auth set"]
        )
    email = input("Kakao account email: ").strip()
    password = getpass.getpass("Kakao account password (hidden): ")
    if not email or not password:
        raise ProKaTalkError("login_incomplete", "Both email and password are needed", ["pro-katalk auth set"])
    keyring = _keychain()
    keyring.set_password(KEYCHAIN_SERVICE_NAME, EMAIL_ENTRY, email)
    keyring.set_password(KEYCHAIN_SERVICE_NAME, PASSWORD_ENTRY, password)
    # A newly saved login may be tried again after a rejected one
    last_attempt = _read_last_attempt()
    if last_attempt.get("is_password_rejected"):
        _write_last_attempt(last_attempt.get("at", 0))
    return CommandResult(is_ok=True, code="login_saved", summary="The login is saved in the OS keychain")


def clear_login() -> CommandResult:
    keyring = _keychain()
    for entry in (EMAIL_ENTRY, PASSWORD_ENTRY):
        if keyring.get_password(KEYCHAIN_SERVICE_NAME, entry) is not None:
            keyring.delete_password(KEYCHAIN_SERVICE_NAME, entry)
    return CommandResult(is_ok=True, code="login_cleared", summary="No login is saved now")


def _read_saved_login() -> tuple[str, str]:
    keyring = _keychain()
    email = keyring.get_password(KEYCHAIN_SERVICE_NAME, EMAIL_ENTRY)
    password = keyring.get_password(KEYCHAIN_SERVICE_NAME, PASSWORD_ENTRY)
    if not email or not password:
        raise ProKaTalkError(
            "login_not_saved", "No login is saved", ["Ask the user to run in a terminal: pro-katalk auth set"]
        )
    return email, password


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


def _write_last_attempt(at: float, is_password_rejected: bool = False) -> None:
    record = _read_last_attempt()
    record.update(at=int(at), is_password_rejected=is_password_rejected)
    _write_attempt_record(record)


def _recent_successes(record: dict) -> list[int]:
    return [at for at in record.get("succeeded_at", []) if time.time() - at < SECONDS_BETWEEN_ATTEMPTS]


def _attempted_recently_error(summary: str, free_at: float) -> ProKaTalkError:
    return ProKaTalkError(
        "login_attempted_recently",
        f"{summary}; the next one is possible at {time.strftime('%H:%M', time.localtime(free_at))}",
        ["Log in by hand in KakaoTalk, or try again after that time"],
    )


def _record_attempt() -> None:
    last_attempt = _read_last_attempt()
    if last_attempt.get("is_password_rejected"):
        raise wrong_password_error()
    successes = _recent_successes(last_attempt)
    if len(successes) >= MAX_SUCCESSFUL_LOGINS_PER_HOUR:
        raise _attempted_recently_error(
            f"{len(successes)} logins already worked within the hour", min(successes) + SECONDS_BETWEEN_ATTEMPTS)
    at = last_attempt.get("at", 0)
    if time.time() - at < SECONDS_BETWEEN_ATTEMPTS:
        raise _attempted_recently_error("A login was already tried within the hour", at + SECONDS_BETWEEN_ATTEMPTS)
    _write_last_attempt(time.time())


def _record_success() -> None:
    """The try that worked no longer blocks the next one; only its time is kept, for the hourly count"""
    _write_attempt_record({"succeeded_at": [*_recent_successes(_read_last_attempt()), int(time.time())]})


def has_saved_login() -> bool:
    try:
        _read_saved_login()
    except ProKaTalkError:
        return False
    return True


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


def log_in(is_automatic: bool = False) -> CommandResult:
    """Only on a certain login screen > saved login > one attempt, then stop.
    is_automatic: nobody asked for this one, so the other-device notice is never closed"""
    with hold_screen_lock():
        return _log_in_once(is_automatic)


def _stop_automatic_at_notice(screen) -> None:
    if screen.is_logged_out_notice_shown():
        remember_other_device_notice()
        raise other_device_logged_out_error()


def _log_in_once(is_automatic: bool) -> CommandResult:
    screen = select_login_screen()
    # Before anything is typed or counted as an attempt
    if screen.is_screen_locked():
        raise screen_locked_error()
    if is_automatic:
        _stop_automatic_at_notice(screen)
    else:
        screen.close_logged_out_notice()
    screen.raise_if_other_device_dialog_shown()
    if not screen.is_login_screen_shown():
        if screen.is_chat_list_shown():
            forget_other_device_notice()
            return CommandResult(is_ok=True, code="login_not_needed", summary="The chat list is shown, so KakaoTalk is logged in")
        raise ProKaTalkError(
            "login_state_unknown",
            "Neither the login screen nor the chat list is shown; nothing was done",
            ["Wait for KakaoTalk to finish starting, or look at the window, then run again"],
        )
    email, password = _read_saved_login()
    # The notice may have come up while the screen was being looked at
    if is_automatic:
        _stop_automatic_at_notice(screen)
    _record_attempt()
    outcome = screen.submit_login(email, password)
    if outcome == LOGIN_REJECTED:
        _write_last_attempt(time.time(), is_password_rejected=True)
        raise wrong_password_error()
    if outcome != LOGIN_SUCCEEDED:
        screen.raise_if_other_device_dialog_shown()
        next_steps = ["Finish any device verification in KakaoTalk, or check the saved password with pro-katalk auth set"]
        if screen.is_wrong_password_shown():
            next_steps.append("The wrong-password text is on screen, perhaps from an earlier try: check the password first")
        raise ProKaTalkError("login_failed", "KakaoTalk did not reach the chat list", next_steps)
    forget_other_device_notice()
    _record_success()
    return CommandResult(is_ok=True, code="logged_in", summary="Logged in with the saved login")
