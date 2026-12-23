"""Port: gives the services an open, read-only chat database whatever the operating system."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ChatDatabase:
    connection: Any  # DB-API connection; rows are plain tuples
    own_user_id: int
    # Files whose change means new data may be there (empty when the system has none to watch)
    file_paths: tuple[str, ...] = ()


class ChatDatabaseProvider(Protocol):
    platform_name: str

    def open_chat_database(self) -> ChatDatabase: ...
