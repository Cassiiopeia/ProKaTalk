"""Saved login in the OS keychain, and one careful attempt when the app shows the login screen."""

import getpass
import json
import sys
import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.login_dialogs import LOGIN_REJECTED, LOGIN_SUCCEEDED, wrong_password_error
from pro_katalk.platform.platform_selection import select_login_screen
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.setting_values import read_setting

KEYCHAIN_SERVICE_NAME = "pro-katalk"
EMAIL_ENTRY = "kakaotalk-email"
PASSWORD_ENTRY = "kakaotalk-password"
# Repeated failures can lock the account, so one try per hour
SECONDS_BETWEEN_ATTEMPTS = 3600
ATTEMPT_FILE_NAME = "last_attempt.json"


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


def _write_last_attempt(at: float, is_password_rejected: bool = False) -> None:
    path = resolve_work_folder("login") / ATTEMPT_FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"at": int(at), "is_password_rejected": is_password_rejected}), encoding="utf-8")


def _record_attempt() -> None:
    last_attempt = _read_last_attempt()
    if last_attempt.get("is_password_rejected"):
        raise wrong_password_error()
    if time.time() - last_attempt.get("at", 0) < SECONDS_BETWEEN_ATTEMPTS:
        raise ProKaTalkError(
            "login_attempted_recently", "A login was already tried within the hour", ["Log in by hand in KakaoTalk"]
        )
    _write_last_attempt(time.time())


def has_saved_login() -> bool:
    try:
        _read_saved_login()
    except ProKaTalkError:
        return False
    return True


def log_in_if_asked() -> None:
    """Before the app is used: log in again by itself when the user turned that on and the login screen shows.
    The same single careful attempt as `login`; what stops it stops the command"""
    if read_setting("auto_login.is_enabled") and select_login_screen().is_login_screen_shown():
        log_in()


def log_in() -> CommandResult:
    """Only on a certain login screen > saved login > one attempt, then stop."""
    with hold_screen_lock():
        return _log_in_once()


def _log_in_once() -> CommandResult:
    screen = select_login_screen()
    screen.close_logged_out_notice()
    screen.raise_if_other_device_dialog_shown()
    if not screen.is_login_screen_shown():
        if screen.is_chat_list_shown():
            return CommandResult(is_ok=True, code="login_not_needed", summary="The chat list is shown, so KakaoTalk is logged in")
        raise ProKaTalkError(
            "login_state_unknown",
            "Neither the login screen nor the chat list is shown; nothing was done",
            ["Wait for KakaoTalk to finish starting, or look at the window, then run again"],
        )
    email, password = _read_saved_login()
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
    return CommandResult(is_ok=True, code="logged_in", summary="Logged in with the saved login")
