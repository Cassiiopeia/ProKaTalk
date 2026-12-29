"""watch on Windows: one room's row in the chat list, until something new, the end, or the row cannot be seen."""

import time
from datetime import datetime

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import has_look_alikes
from pro_katalk.platform.chat_row_watcher import ChatRowWatcher, RowLook
from pro_katalk.platform.platform_selection import select_chat_row_watcher
from pro_katalk.services.room_reading import resolve_room_title

LOOK_SECONDS = 2.0
# A passing state (a window being moved, a tab looked at for a moment) is waited out; a longer one is told once
UNTOLD_HIDDEN_SECONDS = 60.0
# Nothing the user would want to be called back for: it ends by itself, when they are back
REASON_SCREEN_LOCKED = "screen_locked"
# Looks further apart than any look takes: the computer slept
ASLEEP_GAP_SECONDS = 60.0


# Said with every answer about what came: the mark is all that is read of a row
CAPPED_MARK_HINT = "Once the unread mark stops counting (300+), further messages within the same minute are not told"


LOOK_ALIKE_HINT = (
    "This title can be mistaken for a similar one (I, l and 1, O and 0, spacing): a room with such a name that is on screen "
    "may be watched instead while this one is not. Tell the user"
)


# The width of the chat list is the user's: the tool never changes it
WIDEN_STEP = (
    "A narrow chat list cuts names short, and a cut name is never matched: ask the user whether they will widen the chat "
    "list window. Do not resize it yourself"
)


def _steps_for(reason: str) -> list[str]:
    return [WIDEN_STEP] if reason == "row_not_shown_or_title_not_read" else []


def _hints(title: str) -> list[str]:
    return [CAPPED_MARK_HINT, *([LOOK_ALIKE_HINT] if has_look_alikes(title) else [])]


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _moment(epoch_seconds: float) -> str:
    return datetime.fromtimestamp(epoch_seconds).astimezone().isoformat(timespec="seconds")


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

    def count(self, reason: str, seconds: float) -> None:
        """A stretch that is already over: between two runs, or while the computer slept"""
        self.seconds[reason] = self.seconds.get(reason, 0.0) + seconds

    def add(self, reason: str) -> None:
        now = time.time()
        if self.since is None:
            self.since = self.counted_to = now
        self.count(reason, now - self.counted_to)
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


def _new_message(
    title: str, unseen: Unseen, was_already_there: bool, came_while_not_seen: bool, row: RowLook, ends_at: float
) -> CommandResult:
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
        next_steps=[
            f'Tell the user. Reading opens the room and marks it read, so ask first: pro-katalk read "{title}"',
            "To be told of the next one while this stays unread: "
            f'pro-katalk watch --room "{title}" --until {_moment(ends_at)} --seen {row.unread_mark}.{row.time_mark}',
        ],
        hints=_hints(title),
    )


def _hidden_notice(title: str, unseen: Unseen, ends_at: float) -> CommandResult:
    until = _moment(ends_at)
    # The next run counts from the start of this stretch, so the time between the two is not lost
    before = round(sum(unseen.seconds.values()) - (unseen.counted_to - unseen.since))
    since = _moment(unseen.since)
    command = f'pro-katalk watch --room "{title}" --until {until} --hidden-since {since} --unseen-before {max(before, 0)}'
    return CommandResult(
        is_ok=True,
        code="room_hidden",
        summary=f"The room's row cannot be seen now ({unseen.reason}): the user can bring it back",
        data={"chat": title, "reason": unseen.reason, "ends_at": until, **unseen.describe()},
        next_steps=[f"Tell the user the reason once, and at once keep waiting: {command}", *_steps_for(unseen.reason)],
        hints=_hints(title),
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
        hints=_hints(title),
    )


def watch_room_row(
    room: str, ends_at: float, hidden_since: float | None, unseen_before: int, seen_mark: str | None = None
) -> CommandResult:
    """hidden_since: this run goes on from one that told the user the row is hidden, with no mark seen until then.
    seen_mark: the unread row the user was already told of, "mark.time" as the answer's next step gave it"""
    title = resolve_room_title(room)
    watcher = select_chat_row_watcher(title)
    try:
        first = _look(watcher)
        unseen = Unseen()
        was_hidden_told = hidden_since is not None
        if was_hidden_told:
            if unseen_before:
                unseen.count("earlier_stretches", unseen_before)
            unseen.count("hidden_before_this_run", max(time.time() - hidden_since, 0.0))
        told = RowLook(None, *seen_mark.split(".", 1)) if seen_mark else None
        if first.hidden_reason:
            # A first start needs the row: a title that is doubled or cannot be read is not watched
            if first.hidden_reason != REASON_SCREEN_LOCKED and not was_hidden_told and not told:
                raise ProKaTalkError(
                    "room_not_visible",
                    f"Watching did not start: the room's row cannot be seen ({first.hidden_reason})",
                    ["Tell the user why; once the chat list shows the room, run the same watch again",
                     *_steps_for(first.hidden_reason)],
                    data={"chat": title, "reason": first.hidden_reason},
                )
            unseen.add(first.hidden_reason)
        elif first.unread_mark and not told:
            # After a hidden stretch the mark was not there before it
            return _new_message(title, unseen, not was_hidden_told, was_hidden_told, first, ends_at)
        elif told and first.unread_mark and (first.unread_mark, first.time_mark) != (told.unread_mark, told.time_mark):
            return _new_message(title, unseen, False, False, first, ends_at)
        if told and first.hidden_reason:
            first = RowLook(first.hidden_reason, told.unread_mark, told.time_mark)
        return _wait(watcher, title, first, unseen, ends_at, was_hidden_told)
    finally:
        watcher.close()


def _wait(
    watcher: ChatRowWatcher, title: str, seen: RowLook, unseen: Unseen, ends_at: float, was_hidden_told: bool
) -> CommandResult:
    # Until the first sight of the row, a mark may be from any time of the hidden stretch
    is_back_from_unseen = was_hidden_told and seen.hidden_reason is not None
    looked_at = time.time()
    while time.time() < ends_at:
        time.sleep(max(0.0, min(LOOK_SECONDS, ends_at - time.time())))
        gap, looked_at = time.time() - looked_at, time.time()
        if gap >= ASLEEP_GAP_SECONDS:
            is_back_from_unseen = True
            if unseen.since is None:  # a stretch going on counts it by itself
                unseen.count("computer_asleep", gap)
        current = _look(watcher)
        if current.hidden_reason:
            unseen.add(current.hidden_reason)
            is_for_the_user = current.hidden_reason != REASON_SCREEN_LOCKED
            if is_for_the_user and not was_hidden_told and unseen.lasted() >= UNTOLD_HIDDEN_SECONDS:
                return _hidden_notice(title, unseen, ends_at)
            continue
        came_while_not_seen = unseen.since is not None or is_back_from_unseen
        is_back_from_unseen = False
        unseen.end()
        # A mark that appears or changes; with an unchanged one (300+) the time still moves
        if current.unread_mark and (current.unread_mark, current.time_mark) != (seen.unread_mark, seen.time_mark):
            return _new_message(title, unseen, False, came_while_not_seen, current, ends_at)
        seen = current
    return _ended(title, unseen)
