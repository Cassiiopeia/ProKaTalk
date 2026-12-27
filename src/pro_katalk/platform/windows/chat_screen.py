"""Windows chat screen: the chats that already have their own window open.

The chat list is one custom-drawn control with no per-room elements, so rooms cannot be listed or picked from it.
"""

from contextlib import contextmanager

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ChatRow, Room
from pro_katalk.platform.windows.chat_window import WindowsOpenedChat, list_chat_windows
from pro_katalk.platform.windows.room_opening import is_locked_or_logged_out, locked_or_logged_out_error

OPEN_THE_CHAT = (
    "Run: pro-katalk open \"<exact room title>\", then run again. "
    "If it says more than one chat matches, ask the user to double-click the chat in the chat list instead"
)


class WindowsChatScreen:
    can_list_unopened_rooms = False
    can_send_files = False
    missing_room_next_step = OPEN_THE_CHAT

    def __init__(self, desktop):
        self._desktop = desktop

    def search_chat_rows(self, query: str) -> list[ChatRow]:
        """Every open chat window: the caller matches names, so there is nothing to type into a search box."""
        return [ChatRow(name, handle) for handle, name in list_chat_windows(self._desktop)]

    def find_self_chat_row(self, self_chat_name: str) -> ChatRow | None:
        if not self_chat_name:
            raise ProKaTalkError(
                "self_chat_name_missing",
                "Windows cannot tell which chat is yours; nothing was sent",
                ["Ask the user for the title of their own chat window, then run: pro-katalk config self-chat \"<title>\""],
            )
        rows = [row for row in self.search_chat_rows("") if row.name == self_chat_name]
        if len(rows) > 1:
            raise ProKaTalkError("chat_name_ambiguous", "Two chat windows have that name; nothing was sent", ["Close one"])
        return rows[0] if rows else None

    def list_all_rooms(self) -> list[Room]:
        raise ProKaTalkError(
            "rooms_not_listable_on_windows", "The chat list on Windows cannot be read room by room", [OPEN_THE_CHAT]
        )

    @contextmanager
    def open_chat(self, row: ChatRow, should_keep_open: bool = False):
        yield WindowsOpenedChat(self._desktop, row.handle, row.name)


class WindowsChatScreenProvider:
    @contextmanager
    def connect(self):
        # Imported here so the checks above can be tested on any OS with a fake desktop
        from pro_katalk.platform.windows.win32_room_desktop import Win32RoomDesktop

        # The room desktop can picture a window, which reading the app's send window needs
        desktop = Win32RoomDesktop()
        if not desktop.list_kakaotalk_windows():
            raise ProKaTalkError("app_not_running", "No KakaoTalk window is on screen", ["Open KakaoTalk, log in, run again"])
        # Once for every command: otherwise a login screen reads as a wrong room or a missing self chat
        if not list_chat_windows(desktop) and is_locked_or_logged_out(desktop):
            raise locked_or_logged_out_error("nothing was sent")
        yield WindowsChatScreen(desktop)
