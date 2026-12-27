"""watch on Windows: one room's row in the chat list, until something new, the end, or the row cannot be seen."""

import time
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_row_watcher import ChatRowWatcher, RowLook
from pro_katalk.platform.platform_selection import select_chat_row_watcher
from pro_katalk.services.room_reading import resolve_room_title

LOOK_SECONDS = 2.0
# A passing state (a window being moved, a tab looked at for a moment) is waited out; a longer one is told once
UNTOLD_HIDDEN_SECONDS = 60.0
# Nothing the user would want to be called back for: it ends by itself, when they are back
REASON_SCREEN_LOCKED = "screen_locked"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _look(watcher: ChatRowWatcher) -> RowLook:
    try:
        return watcher.look()
    except Exception as error:  # a window gone in the middle: never silence
        return RowLook(f"picture_not_read ({type(error).__name__})")


class Unseen:
    """The stretches in which the row could not be seen, by reason. Wall clock: a sleeping computer counts too"""

    def __init__(self):
        self.seconds: dict[str, float] = {}
        self.since = None  # start of the stretch going on now
        self.reason = None
        self.counted_to = None

    def add(self, reason: str) -> None:
        now = time.time()
        if self.since is None:
            self.since = self.counted_to = now
        self.seconds[reason] = self.seconds.get(reason, 0.0) + now - self.counted_to
        self.reason, self.counted_to = reason, now

    def end(self) -> None:
        if self.since is not None:
            self.add(self.reason)
            self.since = None

    def lasted(self) -> float:
        return 0.0 if self.since is None else time.time() - self.since

    def describe(self) -> dict:
        return {
            "hidden_seconds": round(sum(self.seconds.values())),
            "hidden_seconds_by_reason": {reason: round(seconds) for reason, seconds in self.seconds.items()},
        }


def _new_message(title: str, unseen: Unseen, was_already_there: bool, came_while_not_seen: bool) -> CommandResult:
    if came_while_not_seen:
        summary = "Unread messages are there after a stretch in which the row could not be seen; when they came is unknown"
    elif was_already_there:
        summary = "The room already has unread messages"
    else:
        summary = "Something new came into the room"
    return CommandResult(
        is_ok=True,
        code="new_messages",
        summary=summary,
        data={
            "chat": title,
            "was_already_unread": was_already_there,
            "came_while_not_seen": came_while_not_seen,
            "noticed_at": _now(),
            **unseen.describe(),
        },
        next_steps=[f'Tell the user. Reading opens the room and marks it read, so ask first: pro-katalk read "{title}"'],
    )


def _hidden_notice(title: str, unseen: Unseen, ends_at: float) -> CommandResult:
    until = datetime.fromtimestamp(ends_at).astimezone().isoformat(timespec="seconds")
    command = f'pro-katalk watch --room "{title}" --until {until} --hidden-told'
    return CommandResult(
        is_ok=True,
        code="room_hidden",
        summary=f"The room's row cannot be seen now ({unseen.reason}): the user can bring it back",
        data={"chat": title, "reason": unseen.reason, "ends_at": until, **unseen.describe()},
        next_steps=[f"Tell the user the reason once, and at once keep waiting: {command}"],
    )


def _ended(title: str, unseen: Unseen) -> CommandResult:
    was_hidden_at_the_end, reason = unseen.since is not None, unseen.reason
    unseen.end()
    data = {"chat": title, **unseen.describe()}
    if was_hidden_at_the_end:
        raise ProKaTalkError(
            "cannot_see_room",
            f"The watch ended while the row could not be seen ({reason}): whether something came in is unknown",
            ["Tell the user why, and how long the row was not seen"],
            data={**data, "reason": reason},
        )
    summary = "Nothing new was seen until the end time"
    if data["hidden_seconds"]:
        summary += "; for a part of it the row could not be seen, and only what left an unread mark would show"
    return CommandResult(
        is_ok=True,
        code="watch_timeout",
        summary=summary,
        data=data,
        next_steps=["Tell the user the watch ended and how long the row was not seen; do not start another without their word"],
    )


def watch_room_row(room: str, ends_at: float, was_hidden_told: bool) -> CommandResult:
    title = resolve_room_title(room)
    watcher = select_chat_row_watcher(title)
    try:
        first = _look(watcher)
        unseen = Unseen()
        if first.hidden_reason:
            # A first start needs the row: a title that is doubled or cannot be read is not watched
            if first.hidden_reason != REASON_SCREEN_LOCKED and not was_hidden_told:
                raise ProKaTalkError(
                    "room_not_visible",
                    f"Watching did not start: the room's row cannot be seen ({first.hidden_reason})",
                    ["Tell the user why; once the chat list shows the room, run the same watch again"],
                    data={"chat": title, "reason": first.hidden_reason},
                )
            unseen.add(first.hidden_reason)
        elif first.unread_mark:
            return _new_message(title, unseen, True, False)
        return _wait(watcher, title, first, unseen, ends_at, was_hidden_told)
    finally:
        watcher.close()


def _wait(
    watcher: ChatRowWatcher, title: str, seen: RowLook, unseen: Unseen, ends_at: float, was_hidden_told: bool
) -> CommandResult:
    while time.time() < ends_at:
        time.sleep(max(0.0, min(LOOK_SECONDS, ends_at - time.time())))
        current = _look(watcher)
        if current.hidden_reason:
            unseen.add(current.hidden_reason)
            is_for_the_user = current.hidden_reason != REASON_SCREEN_LOCKED
            if is_for_the_user and not was_hidden_told and unseen.lasted() >= UNTOLD_HIDDEN_SECONDS:
                return _hidden_notice(title, unseen, ends_at)
            continue
        came_while_not_seen = unseen.since is not None
        unseen.end()
        # A mark that appears or changes; with an unchanged one (999+) the time still moves
        if current.unread_mark and (current.unread_mark, current.time_mark) != (seen.unread_mark, seen.time_mark):
            return _new_message(title, unseen, False, came_while_not_seen)
        seen = current
    return _ended(title, unseen)
