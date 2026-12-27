"""watch on Windows: one room's row in the chat list, until something new, the end, or the row cannot be seen."""

import time
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_row_watcher import ChatRowWatcher, RowLook
from pro_katalk.platform.platform_selection import select_chat_row_watcher
from pro_katalk.services.room_reading import resolve_room_title

LOOK_SECONDS = 2.0
# A passing state (a window being moved, a short lock) is waited out; a longer one is told
HIDDEN_LONGEST_SECONDS = 60.0
WHAT_TO_DO = "Tell the user why; once the chat list shows the room, run the same watch again"


def _look(watcher: ChatRowWatcher) -> RowLook:
    try:
        return watcher.look()
    except Exception as error:  # a window gone in the middle: never silence
        return RowLook(f"picture_not_read ({type(error).__name__})")


def _new_message(title: str, was_already_there: bool) -> CommandResult:
    return CommandResult(
        is_ok=True,
        code="new_messages",
        summary="The room already has unread messages" if was_already_there else "Something new came into the room",
        data={"chat": title, "was_already_unread": was_already_there, "noticed_at": _now()},
        next_steps=[f'Tell the user. Reading opens the room and marks it read, so ask first: pro-katalk read "{title}"'],
    )


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _cannot_see(title: str, reason: str, seen_until: str) -> ProKaTalkError:
    return ProKaTalkError(
        "cannot_see_room",
        f"The room's row cannot be seen now ({reason}): whether something came in is unknown",
        [WHAT_TO_DO],
        data={"chat": title, "reason": reason, "last_seen_at": seen_until},
    )


def watch_room_row(room: str, ends_at: float) -> CommandResult:
    title = resolve_room_title(room)
    watcher = select_chat_row_watcher(title)
    try:
        first = _look(watcher)
        if first.hidden_reason:
            raise ProKaTalkError(
                "room_not_visible",
                f"Watching did not start: the room's row cannot be seen ({first.hidden_reason})",
                [WHAT_TO_DO],
                data={"chat": title, "reason": first.hidden_reason},
            )
        if first.unread_mark:
            return _new_message(title, True)
        return _wait(watcher, title, first, ends_at)
    finally:
        watcher.close()


def _wait(watcher: ChatRowWatcher, title: str, seen: RowLook, ends_at: float) -> CommandResult:
    seen_at, hidden_since, hidden_seconds = _now(), None, 0.0
    while time.time() < ends_at:
        time.sleep(max(0.0, min(LOOK_SECONDS, ends_at - time.time())))
        current = _look(watcher)
        now = time.monotonic()
        if current.hidden_reason:
            hidden_since = hidden_since or now
            if now - hidden_since >= HIDDEN_LONGEST_SECONDS:
                raise _cannot_see(title, current.hidden_reason, seen_at)
            continue
        if hidden_since:
            hidden_seconds, hidden_since = hidden_seconds + now - hidden_since, None
        # A mark that appears or changes; with an unchanged one (999+) the time still moves
        if current.unread_mark and (current.unread_mark, current.time_mark) != (seen.unread_mark, seen.time_mark):
            return _new_message(title, False)
        seen, seen_at = current, _now()
    if hidden_since:
        raise _cannot_see(title, current.hidden_reason, seen_at)
    return CommandResult(
        is_ok=True,
        code="watch_timeout",
        summary="Nothing new was seen until the end time",
        data={"chat": title, "hidden_seconds": round(hidden_seconds)},
        next_steps=["Tell the user the watch ended; do not start another without their word"],
    )
