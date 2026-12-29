"""One open chat window: prove it is the requested chat and has the keyboard, then type into it."""

import time
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.input_box import clear_own_text, say_draft_left
from pro_katalk.platform.windows import screen_elements

FOCUS_WAIT_SECONDS = 3.0
SEND_WAIT_SECONDS = 5.0
FILE_DIALOG_WAIT_SECONDS = 5.0
# A large file keeps uploading after the dialog closes; only the dialog is waited for
FILE_DIALOG_CLOSE_WAIT_SECONDS = 15.0
# KakaoTalk may answer the send window with one more window (a notice) before it sends anything
FOLLOW_UP_WAIT_SECONDS = 1.0
POLL_SECONDS = 0.1
# The send window is read for a refused file only after its words had time to be drawn
DIALOG_PAINT_SECONDS = 0.5


def _nothing_sent(code: str, summary: str) -> ProKaTalkError:
    return ProKaTalkError(
        code, f"{summary}; nothing was sent", ["Keep hands off the PC and run the command again"],
        {"is_nothing_pressed": True},
    )


def _is_true_within(condition, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while not condition():
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)
    return True


def has_window_size(desktop, window_handle: int, size_at_full_scale: tuple[int, int]) -> bool:
    scale = desktop.scale(window_handle)
    return all(
        abs(actual - expected * scale) <= screen_elements.WINDOW_SIZE_TOLERANCE
        for actual, expected in zip(desktop.window_size(window_handle), size_at_full_scale, strict=True)
    )


def _shows_refused_file(picture, scale: float) -> bool:
    """Whether the warning colour of a refused file is drawn right of the icons"""
    area = picture.crop((round(screen_elements.REFUSED_FILE_LEFT * scale), 0, picture.width, picture.height))
    tolerance = screen_elements.REFUSED_FILE_COLOUR_TOLERANCE
    matching = sum(
        count
        for count, colour in area.getcolors(area.width * area.height)
        if all(abs(a - b) <= tolerance for a, b in zip(colour, screen_elements.REFUSED_FILE_COLOUR, strict=True))
    )
    return matching >= screen_elements.REFUSED_FILE_SMALLEST_AREA * scale * scale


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

    def raise_if_draft_in_input(self) -> None:
        if not self._is_input_empty():
            raise _nothing_sent("draft_in_input", "The chat already has unsent text, which would be lost")

    def send_text(self, text: str) -> None:
        self.raise_if_draft_in_input()
        self.focus_input()
        line_text = text.replace("\r\n", "\n")
        self._desktop.set_control_text(self._input_handle, line_text.replace("\n", "\r\n"))
        entered_text = self._desktop.control_text(self._input_handle).replace("\r\n", "\n").replace("\r", "\n")
        if entered_text != line_text:
            self._desktop.set_control_text(self._input_handle, "")
            raise _nothing_sent("text_not_entered", "The text could not be entered")
        # Checked again because anything may have taken the keyboard while the text was entered
        if not self._is_safe_to_type():
            error = _nothing_sent("chat_input_not_focused", "The message box of this chat lost the keyboard")
            if not clear_own_text(
                    lambda: "" if self._is_input_empty() else self._desktop.control_text(self._input_handle),
                    lambda value: self._desktop.set_control_text(self._input_handle, value), line_text):
                say_draft_left(error)
            raise error
        self._desktop.press_enter()
        if not _is_true_within(self._is_input_empty, SEND_WAIT_SECONDS):
            raise ProKaTalkError("send_not_confirmed", "The text is still in the message box", ["Check the chat window"])

    def is_app_running(self) -> bool:
        return any(handle == self._window_handle for handle, _ in list_chat_windows(self._desktop))

    def send_files(self, file_paths: list[str]) -> list[str]:
        """Opt-in: the files are dropped on the chat window > the app's own send dialog > confirm it.
        Returns the files whose type could be refused: no refusal mark seen is not proof that they went."""
        self.raise_if_draft_in_input()
        self.focus_input()
        if not self._is_safe_to_type():
            raise _nothing_sent("chat_input_not_focused", "The message box of this chat lost the keyboard")
        windows_before = set(self._desktop.list_kakaotalk_windows())
        self._desktop.drop_files(self._window_handle, file_paths)
        if not _is_true_within(lambda: self._find_file_dialog(windows_before) is not None, FILE_DIALOG_WAIT_SECONDS):
            # With the app's "confirm before sending files" setting off, the files are already in the chat
            failure = ProKaTalkError(
                "send_not_confirmed",
                "KakaoTalk showed no send window, so the files may already be sent",
                [
                    "Look at the chat with read or view before sending again, or the files may go twice",
                    "To get a sure answer, the user turns on KakaoTalk settings > Chats > confirm before sending files",
                ],
            )
            failure.data = self._describe_after_drop(windows_before)
            self._clear_after_failed_drop(windows_before)
            raise failure
        dialog_handle = self._find_file_dialog(windows_before)
        # A photo's dialog takes longer to come forward than a plain file's
        if not _is_true_within(lambda: self._desktop.foreground_window() == dialog_handle, FOCUS_WAIT_SECONDS):
            self._desktop.close_window(dialog_handle)
            raise _nothing_sent("unexpected_file_dialog", "The file dialog is not in front")
        refusable = self._raise_if_file_refused(dialog_handle, file_paths)
        self._desktop.press_enter()
        # This very window: a notice may take its place within a few milliseconds
        has_closed = lambda: dialog_handle not in self._desktop.list_kakaotalk_windows()  # noqa: E731
        if not _is_true_within(has_closed, FILE_DIALOG_CLOSE_WAIT_SECONDS):
            raise ProKaTalkError("send_not_confirmed", "The file dialog did not close", ["Check the chat window"])
        self._answer_follow_up(windows_before | {dialog_handle})
        return refusable

    def _raise_if_file_refused(self, dialog_handle: int, file_paths: list[str]) -> list[str]:
        """Enter on a send window with a refused file sends the rest, or nothing, and looks like success: close it."""
        refusable = [path for path in file_paths if Path(path).suffix.lower() not in screen_elements.NEVER_REFUSED_SUFFIXES]
        if not refusable:
            return []
        time.sleep(DIALOG_PAINT_SECONDS)
        if not _shows_refused_file(self._desktop.capture_window(dialog_handle), self._desktop.scale(dialog_handle)):
            return refusable
        self._desktop.close_window(dialog_handle)
        # Which of them it was is only drawn, so all that could be are named
        raise ProKaTalkError(
            "file_type_not_supported",
            "KakaoTalk does not accept this file type; nothing was sent",
            ["Tell the user which files were refused"],
            data={"refused_files": refusable, "sent_files": [], "is_nothing_pressed": True},
        )

    def _answer_follow_up(self, known_windows: set[int]) -> None:
        """The photo bundle notice gets its OK; any other window is left alone and never reported as sent."""
        if not _is_true_within(lambda: self._find_file_dialog(known_windows) is not None, FOLLOW_UP_WAIT_SECONDS):
            return
        notice_handle = self._find_file_dialog(known_windows)
        if notice_handle is None:
            return
        if has_window_size(self._desktop, notice_handle, screen_elements.PHOTO_BUNDLE_NOTICE_SIZE):
            if _is_true_within(lambda: self._desktop.foreground_window() == notice_handle, FOCUS_WAIT_SECONDS):
                self._desktop.press_enter()
        if not _is_true_within(lambda: self._find_file_dialog(known_windows) is None, FOCUS_WAIT_SECONDS):
            raise ProKaTalkError(
                "send_not_confirmed",
                "KakaoTalk shows a window over the chat, so it is not known whether the files were sent",
                ["Ask the user to answer the window in KakaoTalk, then look at the chat before sending again"],
            )

    def _describe_after_drop(self, windows_before: set[int]) -> dict:
        """What the drop changed, to name an unknown dialog. Chat windows are left out."""
        chat_handles = {handle for handle, _ in list_chat_windows(self._desktop)}
        new_handles = set(self._desktop.list_kakaotalk_windows()) - windows_before - chat_handles
        return {
            "new_windows": [
                {"class": self._desktop.window_class(handle), "title": self._desktop.window_title(handle)}
                for handle in sorted(new_handles)
            ],
            "is_message_box_empty": self._is_input_empty(),
        }

    def _clear_after_failed_drop(self, windows_before: set[int]) -> None:
        """A late dialog must not send later. No Escape: it closes the chat window."""
        late_dialog_handle = self._find_file_dialog(windows_before)
        if late_dialog_handle is not None:
            self._desktop.close_window(late_dialog_handle)

    def _find_file_dialog(self, windows_before: set[int]) -> int | None:
        """A window that came up after the drop, has the chat window class, has no message box and is not a chat."""
        for handle in self._desktop.list_kakaotalk_windows():
            if (
                handle not in windows_before
                and self._desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME
                and not self._desktop.window_title(handle)
                and not find_message_inputs(self._desktop, handle)
            ):
                return handle
        return None
