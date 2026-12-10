"""Port: gives the services an open, read-only chat database whatever the operating system."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ChatDatabase:
    connection: Any  # DB-API connection; rows are plain tuples
    own_user_id: int


class ChatDatabaseProvider(Protocol):
    platform_name: str

    def open_chat_database(self) -> ChatDatabase: ...
