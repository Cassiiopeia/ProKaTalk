"""Windows room archive: the app's own chat export, window pictures and drawer downloads."""

import time
from contextlib import contextmanager
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.room_archive import MEDIA_TAB_PHOTOS, MediaDownload, MediaRange
from pro_katalk.platform.windows import room_drawer, room_opening, screen_elements
from pro_katalk.platform.windows.chat_window import WindowsOpenedChat, find_chat_window

DIALOG_WAIT_SECONDS = 8.0
EXPORT_WAIT_SECONDS = 120.0
POLL_SECONDS = 0.2
SETTLE_SECONDS = 0.8
STABLE_SIZE_SECONDS = 3.0
# Less than one screen, so pages overlap and no message falls between them
WHEEL_NOTCHES_PER_PAGE = 4
SCROLL_BACK_NOTCHES = 10


class WindowsRoomArchive:
    def __init__(self, desktop):
        self._desktop = desktop

    def open_room(self, title: str) -> bool:
        return room_opening.open_room(self._desktop, title)

    def _window_of(self, title: str) -> int:
        handle = find_chat_window(self._desktop, title)
        if handle is None:
            raise ProKaTalkError("chat_not_found", "The chat window is not open", ['pro-katalk open "<room>"'])
        return handle

    def _new_windows(self, windows_before: set[int]) -> list[int]:
        return [handle for handle in self._desktop.list_kakaotalk_windows() if handle not in windows_before]

    def _wait_for(self, find, timeout_seconds: float):
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            found = find()
            if found:
                return found
            time.sleep(POLL_SECONDS)
        raise ProKaTalkError(
            "history_export_failed", "KakaoTalk did not save the chat history", ["Keep hands off the PC and run again"]
        )

    def export_history(self, title: str, destination: Path) -> None:
        WindowsOpenedChat(self._desktop, self._window_of(title), title).focus_input()
        windows_before = set(self._desktop.list_kakaotalk_windows())
        self._desktop.press_export_shortcut()
        dialog = self._wait_for(
            lambda: [
                handle
                for handle in self._new_windows(windows_before)
                if self._desktop.window_class(handle) == screen_elements.SAVE_DIALOG_CLASS_NAME
            ],
            DIALOG_WAIT_SECONDS,
        )[0]
        if not self._desktop.save_in_dialog(
            dialog, screen_elements.SAVE_DIALOG_FILE_NAME_ID, screen_elements.SAVE_DIALOG_SAVE_BUTTON_ID, destination
        ):
            self._desktop.close_window(dialog)
        # The app writes the file in pieces behind a progress window, so only a size that stays put means done
        self._wait_for(lambda: self._is_written(destination), EXPORT_WAIT_SECONDS)
        for handle in self._new_windows(windows_before):
            self._desktop.close_window(handle)

    def _is_written(self, path: Path) -> bool:
        if not path.is_file():
            return False
        size = path.stat().st_size
        time.sleep(STABLE_SIZE_SECONDS)
        return size > 0 and path.stat().st_size == size

    def capture_chat(self, title: str, pages: int, folder: Path) -> list[Path]:
        handle = self._window_of(title)
        # A minimized window has no picture, so it is brought up first
        WindowsOpenedChat(self._desktop, handle, title).focus_input()
        message_lists = self._desktop.list_child_controls(handle, screen_elements.LIST_CONTROL_CLASS_NAME)
        if len(message_lists) != 1:
            raise ProKaTalkError("chat_not_readable", "The message list of this chat was not found", ["Run again"])
        paths: list[Path] = []
        previous_pixels = b""
        try:
            for page in range(1, pages + 1):
                picture = self._desktop.capture_window(handle)
                pixels = picture.tobytes()
                if pixels == previous_pixels:
                    break  # as far up as it scrolls
                previous_pixels = pixels
                path = folder / f"chat-{page:02d}.png"
                picture.save(path)
                paths.append(path)
                if page < pages:
                    self._desktop.post_wheel(message_lists[0], WHEEL_NOTCHES_PER_PAGE)
                    time.sleep(SETTLE_SECONDS)
        finally:
            if pages > 1:
                for _ in range(pages):
                    self._desktop.post_wheel(message_lists[0], -SCROLL_BACK_NOTCHES)
        return paths

    def capture_media(self, title: str, tab: str, page: int, folder: Path) -> Path:
        drawer = room_drawer.open_drawer(self._desktop, self._window_of(title), title, tab, page)
        path = folder / f"media-{tab}-{page:02d}.png"
        try:
            room_drawer.capture_drawer(self._desktop, drawer, path)
        finally:
            self._desktop.close_window(drawer)
        return path

    def capture_media_range(self, title: str, newer_count: int, labels: list[str], destination: Path) -> MediaRange:
        # Imported here: the sheet needs Pillow, which only Windows installs with the package
        from pro_katalk.platform.windows import room_media_range

        cursor = self._desktop.cursor_position()
        drawer = room_drawer.open_drawer(self._desktop, self._window_of(title), title, MEDIA_TAB_PHOTOS, 1)
        try:
            return room_media_range.build_media_range(self._desktop, drawer, cursor, newer_count, labels, destination)
        finally:
            self._desktop.close_window(drawer)

    def save_media_range(self, title: str, newer_count: int, file_counts: dict[int, int]) -> MediaDownload:
        from pro_katalk.platform.windows import room_media_range

        cursor = self._desktop.cursor_position()
        drawer = room_drawer.open_drawer(self._desktop, self._window_of(title), title, MEDIA_TAB_PHOTOS, 1)
        try:
            return room_media_range.download_range_items(
                self._desktop, drawer, cursor, newer_count, file_counts, room_drawer.resolve_received_folder()
            )
        finally:
            self._desktop.close_window(drawer)

    def save_media(self, title: str, tab: str, page: int, x: int, y: int) -> list[Path]:
        drawer = room_drawer.open_drawer(self._desktop, self._window_of(title), title, tab, page)
        try:
            return room_drawer.download_item(self._desktop, drawer, x, y, room_drawer.resolve_received_folder())
        finally:
            self._desktop.close_window(drawer)


@contextmanager
def give_screen_back(desktop):
    """The window in front before returns, unless the person has moved on to another program meanwhile"""
    previous = desktop.foreground_window()
    try:
        yield
    finally:
        current = desktop.foreground_window()
        if previous and current != previous and (not current or current in desktop.list_kakaotalk_windows()):
            desktop.bring_to_front(previous)


class WindowsRoomArchiveProvider:
    @contextmanager
    def connect(self):
        # Imported here so the checks can be tested on any OS with a fake desktop
        from pro_katalk.platform.windows.win32_room_desktop import Win32RoomDesktop

        desktop = Win32RoomDesktop()
        if not desktop.list_kakaotalk_windows():
            raise ProKaTalkError("app_not_running", "No KakaoTalk window is on screen", ["Open KakaoTalk, log in, run again"])
        with give_screen_back(desktop):
            yield WindowsRoomArchive(desktop)
