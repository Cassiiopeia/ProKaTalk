"""One open chat window: prove it is the requested chat and has the keyboard, then type into it."""

import time

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.windows import screen_elements

FOCUS_WAIT_SECONDS = 3.0
SEND_WAIT_SECONDS = 5.0
FILE_DIALOG_WAIT_SECONDS = 5.0
# A large file keeps uploading after the dialog closes; only the dialog is waited for
FILE_DIALOG_CLOSE_WAIT_SECONDS = 15.0
POLL_SECONDS = 0.1


def _nothing_sent(code: str, summary: str) -> ProKaTalkError:
    return ProKaTalkError(code, f"{summary}; nothing was sent", ["Keep hands off the PC and run the command again"])


def _is_true_within(condition, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while not condition():
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)
    return True


def find_message_inputs(desktop, window_handle: int) -> list[int]:
    return desktop.list_child_controls(window_handle, screen_elements.MESSAGE_INPUT_CLASS_NAME)


def list_chat_windows(desktop) -> list[tuple[int, str]]:
    """Open chat windows as (handle, room name): KakaoTalk's own windows that have one message box."""
    windows = []
    for handle in desktop.list_kakaotalk_windows():
        title = desktop.window_title(handle)
        if (
            desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME
            and title
            and title != screen_elements.MAIN_WINDOW_TITLE
            and len(find_message_inputs(desktop, handle)) == 1
        ):
            windows.append((handle, title))
    return windows


def find_chat_window(desktop, room_name: str) -> int | None:
    """The one open window with exactly this title; two of them cannot be told apart."""
    handles = [handle for handle, name in list_chat_windows(desktop) if name == room_name]
    if len(handles) > 1:
        raise ProKaTalkError("chat_name_ambiguous", "Two chat windows have that name; nothing was done", ["Close one"])
    return handles[0] if handles else None


class WindowsOpenedChat:
    def __init__(self, desktop, window_handle: int, room_name: str):
        self._desktop = desktop
        self._window_handle = window_handle
        self._room_name = room_name
        inputs = find_message_inputs(desktop, window_handle)
        if len(inputs) != 1:
            raise _nothing_sent("input_not_found", "The message box of this chat was not found")
        self._input_handle = inputs[0]

    def _is_safe_to_type(self) -> bool:
        """The intended window is in front, still has that name, is the only one, and its message box has the keyboard."""
        same_name_handles = [handle for handle, name in list_chat_windows(self._desktop) if name == self._room_name]
        return (
            same_name_handles == [self._window_handle]
            and self._desktop.foreground_window() == self._window_handle
            and self._desktop.focused_control(self._window_handle) == self._input_handle
        )

    def focus_input(self) -> None:
        self._desktop.focus_control(self._window_handle, self._input_handle)
        if not _is_true_within(self._is_safe_to_type, FOCUS_WAIT_SECONDS):
            raise _nothing_sent("chat_input_not_focused", "The message box of this chat is not focused")

    def _is_input_empty(self) -> bool:
        return self._desktop.control_text(self._input_handle) in screen_elements.MESSAGE_INPUT_PLACEHOLDERS

    def send_text(self, text: str) -> None:
        if not self._is_input_empty():
            raise _nothing_sent("draft_in_input", "The chat already has unsent text, which would be lost")
        self.focus_input()
        line_text = text.replace("\r\n", "\n")
        self._desktop.set_control_text(self._input_handle, line_text.replace("\n", "\r\n"))
        entered_text = self._desktop.control_text(self._input_handle).replace("\r\n", "\n").replace("\r", "\n")
        if entered_text != line_text:
            self._desktop.set_control_text(self._input_handle, "")
            raise _nothing_sent("text_not_entered", "The text could not be entered")
        # Checked again because anything may have taken the keyboard while the text was entered
        if not self._is_safe_to_type():
            self._desktop.set_control_text(self._input_handle, "")
            raise _nothing_sent("chat_input_not_focused", "The message box of this chat lost the keyboard")
        self._desktop.press_enter()
        if not _is_true_within(self._is_input_empty, SEND_WAIT_SECONDS):
            raise ProKaTalkError("send_not_confirmed", "The text is still in the message box", ["Check the chat window"])

    def send_files(self, file_paths: list[str]) -> None:
        """Opt-in, failed on the one real PC tried: files on the clipboard > paste > the app's send dialog > confirm it."""
        if not self._is_input_empty():
            raise _nothing_sent("draft_in_input", "The chat already has unsent text, which would be lost")
        self.focus_input()
        # The user's own clipboard comes back (success and failure)
        saved_clipboard = self._desktop.save_clipboard()
        try:
            self._paste_and_confirm(file_paths)
        finally:
            self._desktop.restore_clipboard(saved_clipboard)

    def _paste_and_confirm(self, file_paths: list[str]) -> None:
        self._desktop.put_files_on_clipboard(file_paths)
        if not self._is_safe_to_type():
            raise _nothing_sent("chat_input_not_focused", "The message box of this chat lost the keyboard")
        windows_before = set(self._desktop.list_kakaotalk_windows())
        self._desktop.press_paste()
        if not _is_true_within(lambda: self._find_file_dialog() is not None, FILE_DIALOG_WAIT_SECONDS):
            failure = _nothing_sent("file_dialog_not_found", "KakaoTalk showed no send dialog for the pasted files")
            failure.data = self._describe_after_paste(windows_before)
            self._clear_after_failed_paste()
            raise failure
        dialog_handle = self._find_file_dialog()
        if self._desktop.foreground_window() != dialog_handle:
            self._desktop.close_window(dialog_handle)
            raise _nothing_sent("unexpected_file_dialog", "The file dialog is not in front")
        self._desktop.press_enter()
        if not _is_true_within(lambda: self._find_file_dialog() is None, FILE_DIALOG_CLOSE_WAIT_SECONDS):
            raise ProKaTalkError("send_not_confirmed", "The file dialog did not close", ["Check the chat window"])

    def _describe_after_paste(self, windows_before: set[int]) -> dict:
        """What the paste changed, to name the unknown dialog. Chat windows are left out."""
        chat_handles = {handle for handle, _ in list_chat_windows(self._desktop)}
        new_handles = set(self._desktop.list_kakaotalk_windows()) - windows_before - chat_handles
        return {
            "new_windows": [
                {"class": self._desktop.window_class(handle), "title": self._desktop.window_title(handle)}
                for handle in sorted(new_handles)
            ],
            "is_message_box_empty": self._is_input_empty(),
        }

    def _clear_after_failed_paste(self) -> None:
        """A late dialog or a pasted attachment must not go out later. No Escape: it closes the chat window."""
        late_dialog_handle = self._find_file_dialog()
        if late_dialog_handle is not None:
            self._desktop.close_window(late_dialog_handle)
        if not self._is_input_empty():
            self._desktop.set_control_text(self._input_handle, "")

    def _find_file_dialog(self) -> int | None:
        for handle in self._desktop.list_kakaotalk_windows():
            if self._desktop.window_title(handle) in screen_elements.FILE_SEND_DIALOG_TITLES:
                return handle
        return None
