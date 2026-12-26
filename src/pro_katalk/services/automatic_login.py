"""Logging in again by itself (config auto-login on), before a command uses the app.

Setting on > screen not locked > no other-device notice > login screen shown > user not typing > one `login` attempt."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.platform_selection import select_login_screen
from pro_katalk.services.login import (
    forget_other_device_notice,
    has_seen_other_device_notice,
    log_in,
    other_device_logged_out_error,
    remember_other_device_notice,
    screen_locked_error,
)
from pro_katalk.services.setting_values import read_setting

# Keys or mouse used within this many seconds: the user is at the computer, so nothing is typed for them
QUIET_SECONDS_BEFORE_AUTOMATIC_LOGIN = 60
LOGGED_IN_NOTE = "KakaoTalk was logged out and this command logged in again by itself: tell the user"

_has_logged_in = False


def log_in_if_asked(is_only_asking: bool = False) -> None:
    """Never called for a dry run. is_only_asking: this call would only ask for the user's yes, so it never logs in"""
    global _has_logged_in
    if not read_setting("auto_login.is_turned_on"):
        return
    screen = select_login_screen()
    if not screen.is_app_running():
        return
    # Before anything else, and without using up an attempt
    if screen.is_screen_locked():
        raise screen_locked_error()
    # The person logged in again: an earlier notice no longer holds automatic login back
    if screen.is_chat_list_shown():
        forget_other_device_notice()
        return
    if screen.is_logged_out_notice_shown():
        remember_other_device_notice()
        raise other_device_logged_out_error()
    screen.raise_if_other_device_dialog_shown()
    if not screen.is_login_screen_shown():
        return
    # Also after the person closed the notice by hand
    if has_seen_other_device_notice():
        raise other_device_logged_out_error()
    if is_only_asking:
        raise ProKaTalkError(
            "login_needed_before_asking",
            "KakaoTalk is logged out. Finding the room needs the app, and a call that still has to ask does not log in",
            ["Ask the user; after their yes run pro-katalk login (or they log in by hand), then run this command again"],
        )
    if screen.seconds_since_user_input() < QUIET_SECONDS_BEFORE_AUTOMATIC_LOGIN:
        raise ProKaTalkError(
            "user_is_active",
            "KakaoTalk is logged out, but the computer is in use; nothing was typed",
            ["Ask the user to log in, or run the command again when they are away"],
        )
    # The person may have logged in meanwhile: then nothing was done here
    _has_logged_in = log_in(is_automatic=True).code == "logged_in"


def with_login_note(result: CommandResult) -> CommandResult:
    """Says in the answer, successful or not, that a login happened on the way"""
    if _has_logged_in:
        result.data["is_logged_in_automatically"] = True
        result.hints.append(LOGGED_IN_NOTE)
    return result
