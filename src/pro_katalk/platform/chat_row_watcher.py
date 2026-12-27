"""One room's row in the chat list, seen without opening the room."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RowLook:
    hidden_reason: str | None = None  # why the row cannot be seen now; the other values mean nothing then
    unread_mark: str | None = None  # changes when the mark changes; None without a mark
    time_mark: str | None = None  # changes when the time shown in the row changes


class ChatRowWatcher(Protocol):
    def look(self) -> RowLook: ...

    def close(self) -> None: ...
