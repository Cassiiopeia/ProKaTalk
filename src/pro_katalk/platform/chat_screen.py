"""Chat screen: the port every OS implements to find a chat in the running app and send into it."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pro_katalk.core.chat_models import CHAT_KIND_DIRECT, CHAT_KIND_GROUP, CHAT_KIND_OPEN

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


@dataclass(frozen=True)
class MessageLine:
    """A text message as the database has it, to find its row on screen"""

    text: str
    is_own: bool
    sent_at: int  # epoch seconds


class ReactionPicker(Protocol):
    def list_reactions(self) -> list[tuple[str, str]]:
        """(set name, button description) of every usable reaction, in screen order"""
        ...

    def press_reaction(self, index: int, should_still_press: Callable[[], bool]) -> None:
        """Press the reaction at that index of list_reactions, only if the message row and the check still hold"""
        ...


class OpenedChat(Protocol):
    def send_text(self, text: str) -> None: ...

    def send_files(self, file_paths: list[str]) -> None: ...

    def matching_histories(self, histories: list[list[MessageLine]]) -> list[int]:
        """Indexes of the histories (oldest first) whose newest messages this window shows; macOS only"""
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
