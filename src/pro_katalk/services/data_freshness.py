"""How current the local chat database is: an app that is signed out or cut off stops receiving without saying so."""

import time
from dataclasses import replace
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_MACOS
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.platform_selection import (
    current_platform_name,
    select_chat_database_provider,
    select_login_screen,
)
from pro_katalk.services.quiet_spell import find_quiet_spell
from pro_katalk.services.setting_values import read_setting

# Older than this with an unknown sign-in state is worth a warning (24 hours)
STALE_AFTER_SECONDS = 24 * 60 * 60
SIGN_IN_NEXT_STEP = (
    "Before trusting 'latest': ask the user to open and sign in to KakaoTalk (or run: pro-katalk login), then read again"
)
PROBLEM_CLOSED = "app_closed"
PROBLEM_NOT_RESPONDING = "app_not_responding"
PROBLEM_SIGNED_OUT = "signed_out"
PROBLEM_NOT_CONNECTED = "no_connection"
PROBLEM_UNKNOWN_AND_OLD = "sign_in_unknown_and_old"
PROBLEM_TEXTS = {
    PROBLEM_CLOSED: "KakaoTalk is not running, so this computer receives nothing",
    PROBLEM_NOT_RESPONDING: "KakaoTalk is open but does not answer, so this computer may receive nothing",
    PROBLEM_SIGNED_OUT: "KakaoTalk is signed out, so this computer receives nothing",
    PROBLEM_NOT_CONNECTED: "KakaoTalk is open but has no network connection, so this computer receives nothing",
}
# Text typed and not sent may be lost, so the app is never restarted unasked
RESTART_NEXT_STEP = (
    "Ask the user whether to quit and reopen KakaoTalk, by force if it does not answer (text typed but not sent may "
    "be lost); never do it unasked. "
    "Then run: pro-katalk login"
)


def read_sign_in_state() -> bool | None:
    """True signed in, False signed out, None when it cannot be told (app closed, window closed, no permission)"""
    try:
        return select_login_screen().read_sign_in_state()
    except ProKaTalkError:
        return None


def _is_app_closed() -> bool:
    """Only a certain "not running" counts; anything else leaves the sign-in state to speak"""
    try:
        return not select_login_screen().is_app_running()
    except ProKaTalkError:
        return False


def read_connection_state() -> bool | None:
    try:
        return select_login_screen().has_network_connection()
    except ProKaTalkError:
        return None


def read_response_state() -> bool | None:
    try:
        return select_login_screen().is_app_responding(read_setting("receiving.response_seconds"))
    except ProKaTalkError:
        return None


def _find_problem(
    is_app_closed: bool, is_responding: bool | None, is_signed_in: bool | None, is_connected: bool | None,
    age_seconds: float,
) -> str | None:
    """Why nothing may be arriving, or None"""
    if is_app_closed:
        return PROBLEM_CLOSED
    if is_responding is False:
        return PROBLEM_NOT_RESPONDING
    if is_signed_in is False:
        return PROBLEM_SIGNED_OUT
    if is_connected is False:
        return PROBLEM_NOT_CONNECTED
    if is_signed_in is None and age_seconds > STALE_AFTER_SECONDS:
        return PROBLEM_UNKNOWN_AND_OLD
    return None


def _describe_warning(problem: str | None, age_seconds: float) -> str | None:
    if problem is None:
        return None
    age_hours = int(age_seconds // 3600)
    if problem == PROBLEM_UNKNOWN_AND_OLD:
        return (
            f"The newest message on this computer is {age_hours} hour(s) old and the sign-in state is unknown: "
            "newer messages may be missing"
        )
    return (
        f"{PROBLEM_TEXTS[problem]}: the newest message is {age_hours} hour(s) old and newer ones may be missing"
    )


def describe_freshness(database: ChatDatabase, is_quiet_included: bool = True) -> dict | None:
    # Room table, not the message table: one small scan even with a million messages
    newest_time = database.connection.execute("SELECT max(lastUpdatedAt) FROM NTChatRoom").fetchone()[0]
    if not newest_time:
        return None
    is_app_closed = _is_app_closed()
    is_responding = None if is_app_closed else read_response_state()
    # An app that does not answer would hold every screen read until it times out
    is_signed_in = None if is_app_closed or is_responding is False else read_sign_in_state()
    is_connected = None if is_app_closed else read_connection_state()
    age_seconds = time.time() - newest_time
    problem = _find_problem(is_app_closed, is_responding, is_signed_in, is_connected, age_seconds)
    warning = _describe_warning(problem, age_seconds)
    quiet = find_quiet_spell(database) if is_quiet_included and not warning else None
    return {
        "newest_message_at": datetime.fromtimestamp(newest_time).isoformat(timespec="seconds"),
        "is_responding": is_responding,
        "is_signed_in": is_signed_in,
        "is_connected": is_connected,
        "problem": problem,
        "warning": warning,
        # Said, never a reason to stop: a connected app may simply have nothing to receive
        "quiet_notice": quiet["notice"] if quiet else None,
    }


def next_step_for(freshness: dict) -> str:
    """A closed or signed-out app is opened or logged in; a cut-off one is restarted, with the user's yes"""
    is_cut_off = freshness["is_connected"] is False and freshness["is_signed_in"] is not False
    if freshness["is_responding"] is False or is_cut_off:
        return RESTART_NEXT_STEP
    return SIGN_IN_NEXT_STEP


def with_freshness(result: CommandResult) -> CommandResult:
    """Adds data.freshness to an answer read from the local database (macOS); Windows reads the app's screen."""
    if current_platform_name() != PLATFORM_MACOS:
        return result
    freshness = describe_freshness(select_chat_database_provider().open_chat_database())
    if freshness is None:
        return result
    data = {**result.data, "freshness": freshness}
    if not freshness["warning"]:
        notices = [freshness["quiet_notice"]] if freshness["quiet_notice"] else []
        return replace(result, data=data, hints=[*notices, *result.hints])
    return replace(
        result,
        data=data,
        summary=f"{result.summary}. WARNING: may be stale",
        next_steps=[next_step_for(freshness), *result.next_steps],
        hints=[freshness["warning"], *result.hints],
    )
