"""One open chat window: prove it is the requested chat, then type or paste into it."""

import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ChatRow
from pro_katalk.platform.input_box import clear_own_text, say_draft_left
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import (
    FOCUS_SETTLE_SECONDS,
    children_of,
    find_child,
    frame_of,
    is_value_settable,
    press,
    raise_window,
    read_attribute,
    set_attribute_error_code,
    wait_until,
    write_attribute,
)
from pro_katalk.platform.macos.kakaotalk_application import is_other_device_dialog_shown, other_device_login_error
from pro_katalk.platform.macos.keyboard_and_clipboard import (
    KEY_CODE_RETURN,
    KEY_CODE_V,
    brought_to_front,
    clipboard_holding_files,
    press_key,
)
from pro_katalk.platform.macos.message_changing import (
    delete_message_for_everyone,
    delete_message_here,
    edit_message,
    finish_refused_edit,
    quoting,
)
from pro_katalk.platform.macos.message_reaction import open_reaction_picker, read_shown_messages
from pro_katalk.platform.macos.message_sharing import open_share_picker
from pro_katalk.platform.macos.own_window_record import (
    find_recorded_window,
    forget_kept_window,
    is_kept_window,
    is_own_window,
    is_surely_gone,
    mark_kept_window_closed,
    read_kept_window,
    remember_kept_window,
    remember_own_window,
)
from pro_katalk.platform.macos.window_capture import capture_window_pages

WINDOW_WAIT_SECONDS = 5.0
ROW_SELECT_WAIT_SECONDS = 2.0
# Large videos take a while to be read into the confirm sheet
FILE_SHEET_WAIT_SECONDS = 20.0
# How long to watch the history for a failed upload
UPLOAD_WATCH_SECONDS = 8.0
# A second dialog for the accepted files, after the refusal is acknowledged
FOLLOW_UP_SHEET_WAIT_SECONDS = 2.0
# How deep the file dialog nests its texts
FILE_SHEET_TEXT_DEPTH = 6
# Time for KakaoTalk to show its "closing cancels the upload" question
CLOSE_QUESTION_WAIT_SECONDS = 1.5
# Newest history rows looked at for a failed upload, and how deep a row nests its text
HISTORY_ROWS_TO_CHECK = 8
HISTORY_ROW_DEPTH = 5
# kAXErrorInvalidUIElement, reported for a row without a parent table
AX_ERROR_INVALID_ELEMENT = -25202


# Time for the window of the room that was shared to
SHARE_WINDOW_SETTLE_SECONDS = 1.5
# Pause between the two reads that have to agree
HISTORY_SETTLE_SECONDS = 0.7


def _nothing_sent(code: str, summary: str, data: dict | None = None) -> ProKaTalkError:
    return ProKaTalkError(
        code, f"{summary}; nothing was sent", ["Keep hands off the Mac and run the command again"], data
    )


def windows_titled(application, title: str) -> list:
    windows = read_attribute(application, "AXWindows") or []
    return [
        window
        for window in windows
        if read_attribute(window, "AXIdentifier") != screen_elements.MAIN_WINDOW
        and read_attribute(window, "AXTitle") == title
    ]


def _select_row(running_application, main_window, row: ChatRow) -> int:
    """Once in the background, then once more with KakaoTalk in front: other apps or system dialogs can block it.

    Returns 0 when the row is selected, else the last AXError.
    """
    table = read_attribute(row.handle, "AXParent")
    if table is None:
        return AX_ERROR_INVALID_ELEMENT
    error_code = 0

    # The list may still be redrawing after the search: nothing is typed yet, so retrying is safe
    def is_selected() -> bool:
        nonlocal error_code
        error_code = set_attribute_error_code(table, "AXSelectedRows", [row.handle])
        return error_code == 0

    raise_window(main_window)
    if wait_until(is_selected, ROW_SELECT_WAIT_SECONDS):
        return 0
    with brought_to_front(running_application):
        raise_window(main_window)
        wait_until(is_selected, ROW_SELECT_WAIT_SECONDS)
    return error_code


def _select_and_open_row(running_application, main_window, row: ChatRow, find_fresh_row) -> None:
    """Select the row and press Return: works even when the row is scrolled out of view.

    A row that cannot be selected may be a stale handle of a redrawn list: the list is read once more.
    """
    error_code = _select_row(running_application, main_window, row)
    if error_code:
        row = find_fresh_row()
        if row is not None:
            error_code = _select_row(running_application, main_window, row)
    if error_code:
        raise _chat_not_opened(running_application, "The chat row could not be selected", {"ax_error": error_code})
    write_attribute(read_attribute(row.handle, "AXParent"), "AXFocused", True)
    time.sleep(FOCUS_SETTLE_SECONDS)
    press_key(running_application.processIdentifier(), KEY_CODE_RETURN)


def _chat_not_opened(running_application, summary: str, data: dict | None = None) -> ProKaTalkError:
    """The other-device question can sit over a visible chat list and swallow the open"""
    if is_other_device_dialog_shown(running_application):
        return other_device_login_error()
    error = _nothing_sent("chat_not_opened", summary, data)
    error.next_steps = [
        "Close any alert or dialog on this Mac and keep hands off it",
        "Then run the command again; if it had --confirm, that token is used up, so run it without it for a new preview",
    ]
    return error


def _is_below(area, history_frame) -> bool:
    """The floating new-message preview lies over the history; the message box starts under it."""
    if history_frame is None:
        return True
    area_frame = frame_of(area)
    return area_frame is not None and area_frame[1] >= history_frame[1] + history_frame[3]


def _message_input(window):
    """The one writable text area under the history, or None: more than one is not a proof."""
    history_area = _history_area(window)
    history_frame = frame_of(history_area) if history_area else None
    message_boxes = []
    for scroll_area in children_of(window, "AXScrollArea"):
        if find_child(scroll_area, "AXTable") is None:
            text_area = find_child(scroll_area, "AXTextArea")
            if text_area is not None and is_value_settable(text_area) and _is_below(scroll_area, history_frame):
                message_boxes.append(text_area)
    return message_boxes[0] if len(message_boxes) == 1 else None


def _history_area(window):
    for scroll_area in children_of(window, "AXScrollArea"):
        if find_child(scroll_area, "AXTable") is not None:
            return scroll_area
    return None


def _history_rows(window) -> list:
    history_area = _history_area(window)
    return children_of(find_child(history_area, "AXTable"), "AXRow") if history_area else []


def _count_failed_uploads(window, first_row: int) -> int:
    """Failed uploads from that history row down."""

    def has_failure_text(element, depth: int) -> bool:
        if read_attribute(element, "AXValue") in screen_elements.UPLOAD_FAILED_TEXTS:
            return True
        return depth > 0 and any(has_failure_text(child, depth - 1) for child in children_of(element))

    return sum(has_failure_text(row, HISTORY_ROW_DEPTH) for row in _history_rows(window)[first_row:])


def _texts_under(element, depth: int) -> list[str]:
    texts = [value for value in (read_attribute(element, name) for name in ("AXValue", "AXTitle")) if isinstance(value, str)]
    for child in children_of(element) if depth > 0 else []:
        texts += _texts_under(child, depth - 1)
    return texts


def _refused_type_error(file_paths: list[str], sheet_texts: list[str]) -> ProKaTalkError:
    """Names the refused files when the dialog lists them, otherwise every file of this send"""
    prefix = screen_elements.ACCEPTED_FILE_LIST_PREFIX
    end = next((index for index, text in enumerate(sheet_texts) if text.startswith(prefix)), len(sheet_texts))
    shown = unicodedata.normalize("NFC", " ".join(sheet_texts[:end]))
    listed = [path for path in file_paths if unicodedata.normalize("NFC", Path(path).name) in shown]
    return ProKaTalkError(
        "file_type_not_supported",
        "KakaoTalk does not accept this file type; nothing was sent",
        ["Tell the user which files were refused"],
        data={"refused_files": listed or file_paths, "sent_files": []},
    )


class MacosOpenedChat:
    def __init__(self, running_application, application, window, input_field):
        self._running_application = running_application
        self._process_identifier = running_application.processIdentifier()
        self._application = application
        self._window = window
        self._input_field = input_field
        self._is_still_quoting = None  # set while a reply bar is up

    def _focus_input(self) -> None:
        """Keystrokes go to KakaoTalk's focused field: check it is this chat right before typing."""
        raise_window(self._window)
        write_attribute(self._input_field, "AXFocused", True)
        time.sleep(FOCUS_SETTLE_SECONDS)
        focused_element = read_attribute(self._application, "AXFocusedUIElement")
        if focused_element != self._input_field:
            raise _nothing_sent("chat_input_not_focused", "The message input of this chat is not focused")

    @contextmanager
    def quoting(self, history, target_index: int):
        raise_window(self._window)
        self.raise_if_draft_in_input()
        with quoting(self._window, _history_area(self._window), self._input_field, history, target_index) as check:
            self._is_still_quoting = check
            try:
                yield
            finally:
                self._is_still_quoting = None

    def edit_message(self, history, target_index: int, new_text: str, should_still_press) -> None:
        raise_window(self._window)
        self.raise_if_draft_in_input()
        edit_message(
            self._window, _history_area(self._window), self._input_field, history, target_index, new_text,
            should_still_press,
        )

    def finish_refused_edit(self, new_text: str) -> dict:
        return finish_refused_edit(self._window, self._input_field, new_text)

    def delete_message_here(self, history, target_index: int, should_still_press) -> None:
        raise_window(self._window)
        self.raise_if_draft_in_input()
        delete_message_here(self._window, _history_area(self._window), history, target_index, should_still_press)

    def delete_message_for_everyone(self, history, target_index: int, should_still_press) -> None:
        raise_window(self._window)
        self.raise_if_draft_in_input()
        delete_message_for_everyone(_history_area(self._window), history, target_index, should_still_press)

    def raise_if_draft_in_input(self) -> None:
        if read_attribute(self._input_field, "AXValue"):
            raise _nothing_sent("draft_in_input", "The chat already has unsent text, which would be lost")

    def send_text(self, text: str) -> None:
        self.raise_if_draft_in_input()
        self._focus_input()
        if not write_attribute(self._input_field, "AXValue", text):
            raise _nothing_sent("text_not_entered", "The text could not be entered")
        # Checked again because anything may have taken the keyboard while the text was entered
        if read_attribute(self._application, "AXFocusedUIElement") != self._input_field:
            self._stop_before_enter(text, "chat_input_not_focused", "The message input of this chat lost the keyboard")
        # Without the bar Enter would send an ordinary message
        if self._is_still_quoting and not self._is_still_quoting():
            self._stop_before_enter(text, "reply_bar_gone", "The reply bar disappeared before sending")
        press_key(self._process_identifier, KEY_CODE_RETURN)
        if wait_until(lambda: not read_attribute(self._input_field, "AXValue"), WINDOW_WAIT_SECONDS) is None:
            raise ProKaTalkError("send_not_confirmed", "The text is still in the input box", ["Check the chat window"])

    def _stop_before_enter(self, own_text: str, code: str, summary: str) -> None:
        error = _nothing_sent(code, summary)
        if not clear_own_text(
                lambda: read_attribute(self._input_field, "AXValue"),
                lambda value: write_attribute(self._input_field, "AXValue", value), own_text):
            say_draft_left(error)
        raise error

    def capture_pictures(self, pages: int, folder: Path) -> list[Path]:
        raise_window(self._window)
        title = read_attribute(self._window, "AXTitle")
        return capture_window_pages(self._process_identifier, title, _history_area(self._window), pages, folder)

    def shown_messages(self):
        raise_window(self._window)
        previous = None

        # The history fills in after the window shows: two equal reads in a row mean it settled
        def read_settled():
            nonlocal previous
            latest = read_shown_messages(_history_area(self._window))
            is_settled = bool(latest) and latest == previous
            previous = latest
            if not is_settled:
                time.sleep(HISTORY_SETTLE_SECONDS)
            return latest if is_settled else None

        return wait_until(read_settled, WINDOW_WAIT_SECONDS) or []

    def open_reaction_picker(self, history, target_index: int, is_room_unproven: bool):
        raise_window(self._window)
        return open_reaction_picker(self._window, _history_area(self._window), history, target_index, is_room_unproven)

    @contextmanager
    def open_share_picker(self, lines, target_index: int, target_name: str):
        """The share picker of one message; KakaoTalk stays in front. Closed afterwards: the target room's window,
        only if sharing opened it"""
        windows_before = list(read_attribute(self._application, "AXWindows") or [])
        with brought_to_front(self._running_application):
            picker = open_share_picker(
                self._running_application, self._window, _history_area(self._window), lines, target_index)
            try:
                yield picker
            finally:
                picker.close()
                # Sharing to another room opens its window
                time.sleep(SHARE_WINDOW_SETTLE_SECONDS)
                for window in read_attribute(self._application, "AXWindows") or []:
                    if window not in windows_before and read_attribute(window, "AXTitle") == target_name:
                        _close_unless_uploading(window)

    def send_files(self, file_paths: list[str]) -> None:
        # One fixed start for both counts: an older failure leaving a sliding window would hide a new one
        first_row = max(len(_history_rows(self._window)) - HISTORY_ROWS_TO_CHECK, 0)
        failed_before = _count_failed_uploads(self._window, first_row)
        # A dialog that was there before is not ours: none of its buttons are pressed
        if find_child(self._window, "AXSheet") is not None:
            raise _nothing_sent("file_dialog_already_open", "A dialog is already open in this chat window")
        with brought_to_front(self._running_application), clipboard_holding_files(file_paths):
            self._focus_input()
            press_key(self._process_identifier, KEY_CODE_V, is_command_held=True)
            sheet = wait_until(lambda: find_child(self._window, "AXSheet"), FILE_SHEET_WAIT_SECONDS)
            if sheet is None:
                raise _nothing_sent("file_dialog_missing", "The file confirm dialog did not appear")
            # Inside the block: KakaoTalk reads the file while uploading, so the clipboard must still hold it
            self._confirm_file_sheet(sheet, file_paths)
            has_failed = wait_until(lambda: _count_failed_uploads(self._window, first_row) > failed_before, UPLOAD_WATCH_SECONDS)
        if has_failed:
            raise ProKaTalkError(
                "upload_failed",
                "KakaoTalk reports a failed upload",
                ["Check which files arrived in the chat before sending any again"],
            )

    def _is_sheet_cancelled(self, sheet) -> bool:
        """True only when its cancel button was pressed and the sheet went away"""
        buttons = children_of(sheet, "AXButton")
        cancel_buttons = [b for b in buttons if read_attribute(b, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES]
        if len(cancel_buttons) != 1:
            return False
        press(cancel_buttons[0])
        return wait_until(lambda: find_child(self._window, "AXSheet") is None, FILE_SHEET_WAIT_SECONDS) is not None

    def _close_refusal_sheet(self, sheet, file_paths: list[str], texts: list[str]) -> None:
        """Title and refusal text matched: acknowledge or cancel so the next send works, then raise. Nothing is sent"""
        buttons = [button for button in children_of(sheet, "AXButton") if read_attribute(button, "AXTitle")]
        cancel_buttons = [b for b in buttons if read_attribute(b, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES]
        if cancel_buttons:
            press(cancel_buttons[0])
        elif len(buttons) == 1 and read_attribute(buttons[0], "AXTitle") in screen_elements.DIALOG_ACKNOWLEDGE_TITLES:
            press(buttons[0])
            # A dialog for the files it does accept would send only a part of them: cancelled
            follow_up = wait_until(lambda: find_child(self._window, "AXSheet"), FOLLOW_UP_SHEET_WAIT_SECONDS)
            if follow_up is not None and not self._is_sheet_cancelled(follow_up):
                raise ProKaTalkError(
                    "send_not_confirmed",
                    "KakaoTalk refused a file and then showed another dialog that could not be cancelled",
                    ["Check the chat window and the chat before sending anything again"],
                )
        raise _refused_type_error(file_paths, texts)

    def _confirm_file_sheet(self, sheet, file_paths: list[str]) -> None:
        texts = _texts_under(sheet, FILE_SHEET_TEXT_DEPTH)
        buttons = children_of(sheet, "AXButton")
        cancel_buttons = [b for b in buttons if read_attribute(b, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES]
        # Untitled buttons (an extra control in newer KakaoTalk sheets) are not send buttons
        send_buttons = [b for b in buttons if b not in cancel_buttons and read_attribute(b, "AXTitle")]
        is_file_sheet = any(text in screen_elements.FILE_SHEET_TITLES for text in texts)
        is_refusing = any(known in text for text in texts for known in screen_elements.REFUSED_FILE_TEXTS)
        if is_file_sheet and is_refusing:
            self._close_refusal_sheet(sheet, file_paths, texts)
        if not is_file_sheet or len(cancel_buttons) != 1 or len(send_buttons) != 1:
            for button in cancel_buttons:
                press(button)
            raise _nothing_sent("unexpected_file_dialog", "The file dialog looks different than expected")
        press(send_buttons[0])
        if wait_until(lambda: find_child(self._window, "AXSheet") is None, FILE_SHEET_WAIT_SECONDS) is None:
            raise ProKaTalkError("send_not_confirmed", "The file dialog did not close", ["Check the chat window"])


@contextmanager
def open_chat_window(
    running_application, application, main_window, row: ChatRow, find_fresh_row, should_keep_open: bool = False,
    kept_chat_id: int | None = None,
):
    # A record already there is a window the user closed (their wish holds until the assistant is turned on again)
    # or one of ours that is only unseen now: either way none is opened to keep, and the record is not written over
    if kept_chat_id is not None and read_kept_window(kept_chat_id):
        should_keep_open, kept_chat_id = False, None
    already_open = windows_titled(application, row.name)
    # A window carries only a name: a friend with the user's name would look like the self chat
    if already_open and row.is_self and not (len(already_open) == 1 and is_own_window(running_application, already_open[0])):
        raise ProKaTalkError(
            "self_chat_window_open",
            "A window with your name is already open and may be someone else's chat; nothing was sent",
            ["Close that window, then run again"],
        )
    if not already_open:
        _select_and_open_row(running_application, main_window, row, find_fresh_row)
    # Exactly one window with the requested title, or nothing is typed
    windows = wait_until(lambda: windows_titled(application, row.name), WINDOW_WAIT_SECONDS)
    if not windows or len(windows) != 1:
        raise _chat_not_opened(running_application, "No single window with the requested chat name opened")
    input_field = wait_until(lambda: _message_input(windows[0]), WINDOW_WAIT_SECONDS)
    if input_field is None:
        raise _nothing_sent("input_not_found", "The message input was not found")
    if row.is_self and should_keep_open and not already_open:
        remember_own_window(running_application, windows[0])
    # Only a window this command opened: one the user had open stays theirs
    if kept_chat_id is not None and not already_open:
        remember_kept_window(running_application, windows[0], kept_chat_id, row.name)
    try:
        yield MacosOpenedChat(running_application, application, windows[0], input_field)
    finally:
        # Close only what this command opened, unless the caller asked for the room to stay
        if not already_open and not should_keep_open and _close_unless_uploading(windows[0]):
            # An open right after a close would find the window still going away
            wait_until(lambda: not windows_titled(application, row.name), WINDOW_WAIT_SECONDS)


def _recorded_window(application, record: dict):
    """The window of the record when the app lists it now; None says nothing about whether it still exists"""
    return find_recorded_window(record, read_attribute(application, "AXWindows") or [])


def is_usable_kept_window(running_application, application, record: dict) -> bool:
    window = _recorded_window(application, record)
    return window is not None and is_kept_window(running_application, window, record)


def find_kept_chat(running_application, application, chat_id: int) -> MacosOpenedChat | None:
    """The window kept for that room, when it can be used without stepping on the user; None otherwise.
    A window that surely is gone was closed by the user, which is remembered"""
    record = read_kept_window(chat_id)
    if not record:
        return None
    window = _recorded_window(application, record)
    if window is None:
        if is_surely_gone(running_application, record):
            mark_kept_window_closed(chat_id)
        return None
    # There after all, so the user did not close it
    mark_kept_window_closed(chat_id, False)
    is_only_one = len(windows_titled(application, record.get("title"))) == 1
    if not is_only_one or not is_kept_window(running_application, window, record):
        return None
    input_field = _message_input(window)
    if input_field is None or read_attribute(input_field, "AXValue"):
        return None
    return MacosOpenedChat(running_application, application, window, input_field)


def close_kept_chat(running_application, application, chat_id: int) -> None:
    """The record goes only when the window is surely gone, or the user moved it and so took it over. Anything in
    the way (typing, an upload, another desktop, a screen that cannot be read) leaves it for a later command"""
    record = read_kept_window(chat_id)
    if not record:
        return
    window = _recorded_window(application, record)
    if window is None:
        if not is_surely_gone(running_application, record):
            return
    elif is_kept_window(running_application, window, record):
        input_field = _message_input(window)
        if input_field is None or read_attribute(input_field, "AXValue") or not _close_unless_uploading(window):
            return
    elif frame_of(window) is None:
        return
    forget_kept_window(chat_id)


def _close_unless_uploading(window) -> bool:
    """KakaoTalk asks before closing a window that is still uploading: answer no and leave it open.
    True when the window is on its way out."""
    close_button = read_attribute(window, "AXCloseButton")
    if close_button is None:
        return False
    press(close_button)
    question = wait_until(lambda: find_child(window, "AXSheet"), CLOSE_QUESTION_WAIT_SECONDS)
    if question is None:
        return True
    for button in children_of(question, "AXButton"):
        if read_attribute(button, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES:
            press(button)
    return False
