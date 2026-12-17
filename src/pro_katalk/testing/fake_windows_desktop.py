"""A made-up Windows desktop of chat windows, so the send checks run on any OS."""

from pro_katalk.platform.windows import screen_elements

# A chat window's message box handle is its window handle plus this
INPUT_HANDLE_OFFSET = 1000


class FakeWindowsDesktop:
    def __init__(self, room_names: list[str]):
        self.titles = dict(enumerate(room_names, start=1))
        self.texts = {handle + INPUT_HANDLE_OFFSET: "" for handle in self.titles}
        self.sent: list[tuple[str, str]] = []
        self.foreground = 0
        self.focused = 0
        self.can_take_foreground = True
        # Files: what is on the clipboard, whether a paste opens the send dialog (a window titled like the app's), what was sent
        self.clipboard_files: list[str] = []
        self.pasted_files: list[str] = []
        self.opens_file_dialog_on_paste = True
        self.file_dialog_handle = 0
        self.sent_files: list[tuple[str, list[str]]] = []

    def list_kakaotalk_windows(self) -> list[int]:
        return list(self.titles)

    def list_child_controls(self, window_handle: int, class_name: str) -> list[int]:
        if window_handle == self.file_dialog_handle:
            return []
        return [window_handle + INPUT_HANDLE_OFFSET]

    def window_class(self, window_handle: int) -> str:
        return screen_elements.WINDOW_CLASS_NAME

    def window_title(self, window_handle: int) -> str:
        return self.titles[window_handle]

    def foreground_window(self) -> int:
        return self.foreground

    def focused_control(self, window_handle: int) -> int:
        return self.focused

    def focus_control(self, window_handle: int, control_handle: int) -> None:
        if self.can_take_foreground:
            self.foreground, self.focused = window_handle, control_handle

    def control_text(self, control_handle: int) -> str:
        return self.texts[control_handle]

    def set_control_text(self, control_handle: int, text: str) -> None:
        self.texts[control_handle] = text

    def put_files_on_clipboard(self, file_paths: list[str]) -> None:
        self.clipboard_files = list(file_paths)

    def save_clipboard(self) -> list:
        return list(self.clipboard_files)

    def restore_clipboard(self, contents: list) -> None:
        self.clipboard_files = list(contents)

    def close_window(self, window_handle: int) -> None:
        if window_handle == self.file_dialog_handle:
            self._close_file_dialog()
        else:
            del self.titles[window_handle]

    def press_paste(self) -> None:
        self.pasted_files = list(self.clipboard_files)
        if self.opens_file_dialog_on_paste and self.clipboard_files:
            self.file_dialog_handle = max(self.titles) + 1
            self.titles[self.file_dialog_handle] = screen_elements.FILE_SEND_DIALOG_TITLES[0]
            self.chat_of_dialog = self.foreground
            self.foreground = self.file_dialog_handle

    def press_escape(self) -> None:
        """As in the app: without a dialog, Escape closes the chat window in front."""
        if self.file_dialog_handle:
            self._close_file_dialog()
        else:
            self.titles.pop(self.foreground, None)

    def _close_file_dialog(self) -> None:
        if self.file_dialog_handle:
            self.foreground = self.chat_of_dialog
            del self.titles[self.file_dialog_handle]
            self.file_dialog_handle = 0

    def press_enter(self) -> None:
        if self.file_dialog_handle and self.foreground == self.file_dialog_handle:
            self.sent_files.append((self.titles[self.chat_of_dialog], list(self.pasted_files)))
            self._close_file_dialog()
            return
        self.sent.append((self.titles[self.foreground], self.texts[self.focused]))
        self.texts[self.focused] = ""
