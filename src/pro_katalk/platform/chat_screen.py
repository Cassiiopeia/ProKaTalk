"""Chat screen: the port every OS implements to find a chat in the running app and send into it."""

import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

from pro_katalk.core.chat_models import CHAT_KIND_DIRECT, CHAT_KIND_GROUP, CHAT_KIND_OPEN

CLOCK_PATTERN = re.compile(r"(\d{1,2}):(\d{2})")

# Text rows of an open window needed to prove which chat it is when its title cannot
MINIMUM_PROOF_ROWS = 8
MINIMUM_PROOF_TEXTS = 3

# Kinds shared with the database side come from its model; team and self are only seen on screen
ROOM_KIND_OPEN = CHAT_KIND_OPEN
ROOM_KIND_TEAM = "team"
ROOM_KIND_SELF = "self"
ROOM_KIND_GROUP = CHAT_KIND_GROUP
ROOM_KIND_DIRECT = CHAT_KIND_DIRECT


@dataclass(frozen=True)
class Room:
    name: str
    kind: str


@dataclass(frozen=True)
class ChatRow:
    name: str  # room name as the window title shows it
    handle: object  # OS element, opaque to services
    is_self: bool = False  # found by the self chat badge, not by name
    member_count: int | None = None  # as the list shows it: None for one-to-one chats and where rows are not listed


# Kinds of message the share function is used on
SHARED_KIND_TEXT = "text"
SHARED_KIND_PHOTO = "photo"
SHARED_KIND_VIDEO = "video"
SHARED_KIND_FILE = "file"


@dataclass(frozen=True)
class SharedLine:
    """A shareable message as the database has it, to find its row on screen"""

    kind: str
    photo_count: int  # 0 unless kind is photo
    text: str  # "" unless kind is text
    is_own: bool
    sent_at: int  # epoch seconds
    deleted_below: int = 0  # messages deleted for everyone between this one and the next shareable one


@dataclass(frozen=True)
class ShareTarget:
    """One row of KakaoTalk's share picker"""

    name: str
    member_count: int | None  # None for one-to-one chats
    preview: str  # last message the picker shows, "" when none
    is_self: bool
    handle: object  # OS element, opaque to services


@dataclass(frozen=True)
class MessageLine:
    """A text message as the database has it, to find its row on screen"""

    text: str
    is_own: bool
    sent_at: int  # epoch seconds
    deleted_below: int = 0  # messages deleted for everyone between this one and the next text message


@dataclass(frozen=True)
class ShownMessage:
    """A text row as the window shows it"""

    text: str
    is_own: bool
    clock_label: str  # "" on a row the app draws without a time
    day: date | None  # from the date divider above it; None when none is on screen


def is_same_clock(clock_label: str, sent_at: int) -> bool:
    """False for a label without a time"""
    found = CLOCK_PATTERN.search(clock_label)
    if found is None:
        return False
    moment = datetime.fromtimestamp(sent_at)
    is_morning_label = "오전" in clock_label or "AM" in clock_label.upper()
    is_afternoon_label = "오후" in clock_label or "PM" in clock_label.upper()
    if (is_morning_label and moment.hour >= 12) or (is_afternoon_label and moment.hour < 12):
        return False
    return (int(found[1]) % 12, int(found[2])) == (moment.hour % 12, moment.minute)


class ReactionPicker(Protocol):
    def list_reactions(self) -> list[tuple[str, str]]:
        """(set name, button description) of every usable reaction, in screen order"""
        ...

    def list_set(self, set_name: str, start_share: float) -> list[tuple[str, str]]:
        """list_reactions of one set only, found from where the saved list had it; empty when not met"""
        ...

    def press_reaction(self, index: int, should_still_press: Callable[[], bool]) -> None:
        """Press the reaction at that index of list_reactions, only if the message row and the check still hold"""
        ...


class OpenedChat(Protocol):
    def raise_if_draft_in_input(self) -> None:
        """Unsent text in the message box would be lost: stop before anything goes to this chat"""
        ...

    def send_text(self, text: str) -> None: ...

    def quoting(self, history: list[MessageLine], target_index: int) -> AbstractContextManager[None]:
        """A send inside the block quotes history[target_index]; macOS only"""
        ...

    def edit_message(
        self, history: list[MessageLine], target_index: int, new_text: str, should_still_press: Callable[[], bool]
    ) -> None:
        """macOS only"""
        ...

    def finish_refused_edit(self, new_text: str) -> dict:
        """After an edit the database never showed: kakaotalk_says, is_dialog_left_open, is_draft_left"""
        ...

    def delete_message_here(
        self, history: list[MessageLine], target_index: int, should_still_press: Callable[[], bool]
    ) -> None:
        """Deletes on this computer only; macOS only"""
        ...

    def delete_message_for_everyone(
        self, history: list[MessageLine], target_index: int, should_still_press: Callable[[], bool]
    ) -> None:
        """Deletes for everyone in the chat, at once and for good; macOS only"""
        ...

    def send_files(self, file_paths: list[str]) -> list[str] | None:
        """Returns the files the screen cannot prove were taken (Windows); None or empty when there are none"""
        ...

    def is_app_running(self) -> bool: ...

    def shown_messages(self) -> list[ShownMessage]:
        """Text rows of this window once it stopped loading, top to bottom; macOS only"""
        ...

    def capture_pictures(self, pages: int, folder: Path) -> list[Path]:
        """Pictures of this chat window only, newest screen first (macOS; Windows captures through RoomArchive)."""
        ...

    def open_reaction_picker(
        self, history: list[MessageLine], target_index: int, is_room_unproven: bool
    ) -> AbstractContextManager[ReactionPicker]:
        """The reaction picker of exactly history[target_index] (oldest first, ending at the newest); macOS only.
        is_room_unproven: the title came from the caller, so many more rows have to match"""
        ...


class ChatScreen(Protocol):
    # False when rooms that are not open stay invisible, so only an exact name may be sent to
    can_list_unopened_rooms: bool
    can_send_files: bool
    missing_room_next_step: str  # what to try when no room has the requested name

    def search_chat_rows(self, query: str) -> list[ChatRow]: ...

    def has_open_window(self, room_name: str) -> bool: ...

    def find_self_chat_row(self, self_chat_name: str) -> ChatRow | None:
        """The user's own chat; the name is for an OS that cannot recognize it on screen."""
        ...

    def list_all_rooms(self) -> list[Room]:
        """Every room in the list; slow on large accounts, so callers cache it."""
        ...

    def open_chat(self, row: ChatRow, should_keep_open: bool = False) -> AbstractContextManager[OpenedChat]:
        """Open the row and yield it only when the opened window is that chat; a window opened here is closed after."""
        ...


class ChatScreenProvider(Protocol):
    def connect(self) -> AbstractContextManager[ChatScreen]:
        """Bring the app to a usable chat list and restore the search box afterwards."""
        ...
