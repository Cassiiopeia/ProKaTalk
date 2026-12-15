"""Saved login in the OS keychain, and one careful attempt when the app shows the login screen."""

import getpass
import json
import sys
import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.platform_selection import select_login_screen
from pro_katalk.services.screen_lock import hold_screen_lock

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


def _record_attempt() -> None:
    path = resolve_work_folder("login") / ATTEMPT_FILE_NAME
    try:
        last_attempt = json.loads(path.read_text(encoding="utf-8"))["at"]
    except (OSError, ValueError, KeyError, TypeError):
        last_attempt = 0
    if time.time() - last_attempt < SECONDS_BETWEEN_ATTEMPTS:
        raise ProKaTalkError(
            "login_attempted_recently", "A login was already tried within the hour", ["Log in by hand in KakaoTalk"]
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"at": int(time.time())}), encoding="utf-8")


def log_in() -> CommandResult:
    """Only on a certain login screen > saved login > one attempt, then stop."""
    with hold_screen_lock():
        return _log_in_once()


def _log_in_once() -> CommandResult:
    screen = select_login_screen()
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
    if not screen.submit_login(email, password):
        screen.raise_if_other_device_dialog_shown()
        raise ProKaTalkError(
            "login_failed",
            "KakaoTalk did not reach the chat list",
            ["Finish any device verification in KakaoTalk, or check the saved password with pro-katalk auth set"],
        )
    return CommandResult(is_ok=True, code="logged_in", summary="Logged in with the saved login")
