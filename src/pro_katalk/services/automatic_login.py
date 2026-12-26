"""Logging in again by itself (config auto-login on), before a command uses the app.

Setting on > screen not locked > no other-device notice > login screen shown > user not typing > one `login` attempt."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.platform_selection import select_login_screen
from pro_katalk.services.login import log_in
from pro_katalk.services.setting_values import read_setting

# Keys or mouse used within this many seconds: the user is at the computer, so nothing is typed for them
QUIET_SECONDS_BEFORE_AUTOMATIC_LOGIN = 60
LOGGED_IN_NOTE = "KakaoTalk was logged out and this command logged in again by itself: tell the user"

_has_logged_in = False


def log_in_if_asked() -> None:
    """Never called for a dry run or --ask: those only look"""
    global _has_logged_in
    if not read_setting("auto_login.is_turned_on"):
        return
    screen = select_login_screen()
    if not screen.is_app_running():
        return
    # Before anything else, and without using up an attempt
    if screen.is_screen_locked():
        raise ProKaTalkError(
            "screen_locked", "The screen is locked, so nothing can be typed", ["Unlock it and run the command again"])
    # Another device signed in on purpose: logging back in would fight it
    if screen.is_logged_out_notice_shown():
        raise ProKaTalkError(
            "logged_out_by_other_device",
            "KakaoTalk was logged out because another device logged in; it was left as it is",
            ["Tell the user. Only if they ask: pro-katalk login"],
        )
    screen.raise_if_other_device_dialog_shown()
    if not screen.is_login_screen_shown():
        return
    if screen.seconds_since_user_input() < QUIET_SECONDS_BEFORE_AUTOMATIC_LOGIN:
        raise ProKaTalkError(
            "user_is_active",
            "KakaoTalk is logged out, but the computer is in use; nothing was typed",
            ["Ask the user to log in, or run the command again when they are away"],
        )
    log_in()
    _has_logged_in = True


def with_login_note(result: CommandResult) -> CommandResult:
    """Says in the answer, successful or not, that a login happened on the way"""
    if _has_logged_in:
        result.data["is_logged_in_automatically"] = True
        result.hints.append(LOGGED_IN_NOTE)
    return result
