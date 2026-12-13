"""A chat screen with made-up rooms, recording what would have been sent."""

from contextlib import contextmanager

from pro_katalk.platform.chat_screen import ROOM_KIND_GROUP, ChatRow, Room


class FakeChatScreen:
    can_list_unopened_rooms = True
    can_send_files = True
    missing_room_next_step = "pro-katalk rooms --refresh"

    def __init__(self, room_names: list[str]):
        self.room_names = room_names
        self.sent: list[tuple[str, str]] = []
        self._opened_name = ""

    @contextmanager
    def connect(self):
        yield self

    def search_chat_rows(self, query: str) -> list[ChatRow]:
        return [ChatRow(name, name) for name in self.room_names if query in name]

    def find_self_chat_row(self, self_chat_name: str) -> ChatRow | None:
        return ChatRow("me", "me")

    def list_all_rooms(self) -> list[Room]:
        return [Room(name, ROOM_KIND_GROUP) for name in self.room_names]

    @contextmanager
    def open_chat(self, row: ChatRow):
        self._opened_name = row.name
        yield self

    def send_text(self, text: str) -> None:
        self.sent.append((self._opened_name, text))

    def send_files(self, file_paths: list[str]) -> None:
        self.sent.extend((self._opened_name, path) for path in file_paths)
