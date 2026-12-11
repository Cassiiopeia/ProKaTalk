"""Chat screen: the port every OS implements to find a chat in the running app and send into it."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol


ROOM_KIND_OPEN = "open"
ROOM_KIND_TEAM = "team"
ROOM_KIND_SELF = "self"
ROOM_KIND_GROUP = "group"
ROOM_KIND_DIRECT = "direct"


@dataclass(frozen=True)
class Room:
    name: str
    kind: str


@dataclass(frozen=True)
class ChatRow:
    name: str  # room name as the window title shows it
    handle: object  # OS element, opaque to services


class OpenedChat(Protocol):
    def send_text(self, text: str) -> None: ...

    def send_files(self, file_paths: list[str]) -> None: ...


class ChatScreen(Protocol):
    def search_chat_rows(self, query: str) -> list[ChatRow]: ...

    def find_self_chat_row(self) -> ChatRow | None: ...

    def list_all_rooms(self) -> list[Room]:
        """Every room in the list; slow on large accounts, so callers cache it."""
        ...

    def open_chat(self, row: ChatRow) -> AbstractContextManager[OpenedChat]:
        """Open the row and yield it only when the opened window is that chat."""
        ...


class ChatScreenProvider(Protocol):
    def connect(self) -> AbstractContextManager[ChatScreen]:
        """Bring the app to a usable chat list and restore the search box afterwards."""
        ...
