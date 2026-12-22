"""How current the local chat database is: an app that is signed out stops receiving without saying so."""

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

# Older than this with an unknown sign-in state is worth a warning (24 hours)
STALE_AFTER_SECONDS = 24 * 60 * 60
SIGN_IN_NEXT_STEP = (
    "Before trusting 'latest': ask the user to open and sign in to KakaoTalk (or run: pro-katalk login), then read again"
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


def _describe_warning(is_app_closed: bool, is_signed_in: bool | None, age_seconds: float) -> str | None:
    age_hours = int(age_seconds // 3600)
    if is_app_closed:
        return (
            f"KakaoTalk is not running, so this computer receives nothing: the newest message is {age_hours} hour(s) old "
            "and newer ones may be missing"
        )
    if is_signed_in is False:
        return (
            f"KakaoTalk is signed out, so this computer receives nothing: the newest message is {age_hours} hour(s) old "
            "and newer ones may be missing"
        )
    if is_signed_in is None and age_seconds > STALE_AFTER_SECONDS:
        return (
            f"The newest message on this computer is {age_hours} hour(s) old and the sign-in state is unknown: "
            "newer messages may be missing"
        )
    return None


def describe_freshness(database: ChatDatabase) -> dict | None:
    # Room table, not the message table: one small scan even with a million messages
    newest_time = database.connection.execute("SELECT max(lastUpdatedAt) FROM NTChatRoom").fetchone()[0]
    if not newest_time:
        return None
    is_app_closed = _is_app_closed()
    is_signed_in = None if is_app_closed else read_sign_in_state()
    return {
        "newest_message_at": datetime.fromtimestamp(newest_time).isoformat(timespec="seconds"),
        "is_signed_in": is_signed_in,
        "warning": _describe_warning(is_app_closed, is_signed_in, time.time() - newest_time),
    }


def with_freshness(result: CommandResult) -> CommandResult:
    """Adds data.freshness to an answer read from the local database (macOS); Windows reads the app's screen."""
    if current_platform_name() != PLATFORM_MACOS:
        return result
    freshness = describe_freshness(select_chat_database_provider().open_chat_database())
    if freshness is None:
        return result
    data = {**result.data, "freshness": freshness}
    if not freshness["warning"]:
        return replace(result, data=data)
    return replace(
        result,
        data=data,
        summary=f"{result.summary}. WARNING: may be stale",
        next_steps=[SIGN_IN_NEXT_STEP, *result.next_steps],
        hints=[freshness["warning"], *result.hints],
    )
