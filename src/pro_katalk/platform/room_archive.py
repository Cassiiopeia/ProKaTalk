"""Room archive: the port for reading what is in one room through the app's own screens."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pro_katalk.core.errors import ProKaTalkError

MEDIA_TAB_PHOTOS = "photos"
MEDIA_TAB_FILES = "files"


@dataclass(frozen=True)
class MediaRange:
    offsets: list[int]  # which of the wanted items are on the sheet, in its order
    stops: int  # pictures taken on the way
    is_stopped: bool = False  # the person used the mouse or keyboard


@dataclass(frozen=True)
class MediaDownload:
    files: list[Path]
    is_stopped: bool = False
    failure: ProKaTalkError | None = None  # why the walk broke off; files still holds what had arrived


class RoomArchive(Protocol):
    """Every method takes the room's exact title and acts only on the one window carrying it."""

    def open_room(self, title: str) -> bool:
        """Open the room's window; False when it was already open."""
        ...

    def export_history(self, title: str, destination: Path) -> None:
        """Write the chat history the app has, as the app's own text export."""
        ...

    def capture_chat(self, title: str, pages: int, folder: Path) -> list[Path]:
        """Pictures of the chat window, newest screen first, scrolling up for each further page."""
        ...

    def capture_media(self, title: str, tab: str, page: int, folder: Path) -> Path:
        """A picture of the room's photo/video or file list."""
        ...

    def capture_media_range(self, title: str, newer_count: int, labels: list[str], destination: Path) -> MediaRange:
        """One contact sheet of the photo items behind newer_count newer ones, numbered in the order of labels."""
        ...

    def save_media_range(self, title: str, newer_count: int, file_counts: dict[int, int]) -> MediaDownload:
        """Download items of that stretch in one opening: {offset from its first item: files that item holds}."""
        ...

    def save_media(self, title: str, tab: str, page: int, x: int, y: int) -> list[Path]:
        """Download the item at that point of the media picture; returns the files the app wrote."""
        ...


class RoomArchiveProvider(Protocol):
    def connect(self) -> AbstractContextManager[RoomArchive]: ...
