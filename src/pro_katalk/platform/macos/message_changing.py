"""Quote, edit or delete one message of an open chat window. Every step is read back before the next press, and a
step that looks different closes what was opened. No coordinate clicks."""

import threading
import time
from contextlib import contextmanager

import HIServices

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import MessageLine
from pro_katalk.platform.input_box import clear_own_text, say_draft_left
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import (
    children_of,
    find_child,
    press,
    read_attribute,
    wait_until,
    write_attribute,
)
from pro_katalk.platform.macos.message_reaction import (
    CLOSE_LIMIT_SECONDS,
    CLOSE_POLL_SECONDS,
    LATE_QUIET_SECONDS,
    MENU_WAIT_SECONDS,
    find_message_cell,
    scroll_into_view,
)

# How long a closed bar or selection gets to disappear
CLOSE_WAIT_SECONDS = 2.0
# A menu just after the list moved can fail to show: asked once more
MENU_ATTEMPTS = 2


def _stopped(code: str, summary: str) -> ProKaTalkError:
    return ProKaTalkError(code, f"{summary}; nothing was changed", ["Keep hands off the Mac and run the command again"])


def _buttons(element, name: str) -> list:
    """By title or description: icon buttons such as 닫기 carry their name only in the description"""
    return [
        b for b in children_of(element, "AXButton")
        if name in (read_attribute(b, "AXTitle"), read_attribute(b, "AXDescription"))
    ]


def _press_only_button(element, name: str) -> None:
    """press() may report failure for a press KakaoTalk carries out, so only the next screen or the database says
    what happened: stop here only when there is no such button to press"""

    def pressable() -> list | None:
        found = _buttons(element, name)
        return found if len(found) == 1 and read_attribute(found[0], "AXEnabled") is not False else None

    # A bar draws its label before its buttons
    found = wait_until(pressable, MENU_WAIT_SECONDS)
    if found is None:
        raise _stopped("message_button_unavailable", f'The "{name}" button is not there to press')
    press(found[0])


def _dismiss_known_dialog(sheet) -> bool:
    """Only a lone 확인 or OK. Any other window is left for the user: nobody knows what its buttons do"""
    buttons = children_of(sheet, "AXButton")
    if len(buttons) == 1 and any(_buttons(sheet, name) for name in screen_elements.DIALOG_ACKNOWLEDGE_TITLES):
        press(buttons[0])
        return True
    return False


def _texts(element) -> list[str]:
    return [str(read_attribute(part, "AXValue") or "") for part in children_of(element, "AXStaticText")]


def _find_cell(history_area, history: list[MessageLine], target_index: int):
    cell = wait_until(lambda: find_message_cell(history_area, history, target_index), MENU_WAIT_SECONDS)
    if cell is not None and scroll_into_view(history_area, cell):
        cell = find_message_cell(history_area, history, target_index)
    if cell is None:
        raise _stopped(
            "message_target_uncertain",
            "The message could not be told apart on screen (just after a delete, try again in a moment)")
    return cell


def _cancel_late_menu(cell, opener: threading.Thread) -> None:
    started_at = quiet_since = time.monotonic()
    while time.monotonic() - started_at < CLOSE_LIMIT_SECONDS:
        menu = find_child(cell, "AXMenu")
        if menu is not None:
            HIServices.AXUIElementPerformAction(menu, "AXCancel")
        if menu is not None or opener.is_alive():
            quiet_since = time.monotonic()
        if time.monotonic() - quiet_since >= LATE_QUIET_SECONDS:
            return
        time.sleep(CLOSE_POLL_SECONDS)


def _choose_menu_item(
    history_area, history: list[MessageLine], target_index: int, title: str, should_still_press=None
) -> None:
    for _ in range(MENU_ATTEMPTS):
        # Found anew for every ask: the rows may have moved during the wait, and the cell now shows another message
        cell = _find_cell(history_area, history, target_index)
        if find_child(cell, "AXMenu") is not None:
            raise _stopped("message_menu_already_open", "A menu is already open here")
        # AXShowMenu may not return while the menu is open, so it runs beside the reader
        opener = threading.Thread(target=HIServices.AXUIElementPerformAction, args=(cell, "AXShowMenu"), daemon=True)
        opener.start()
        menu = wait_until(lambda cell=cell: find_child(cell, "AXMenu"), MENU_WAIT_SECONDS)
        if menu is not None:
            break
        # A menu that comes late stays up and takes the Enter of the next send
        _cancel_late_menu(cell, opener)
    if menu is None:
        raise _stopped("message_menu_not_opened", "The menu of this message did not open")
    items = [item for item in children_of(menu, "AXMenuItem") if read_attribute(item, "AXTitle") == title]
    if len(items) != 1 or read_attribute(items[0], "AXEnabled") is False:
        HIServices.AXUIElementPerformAction(menu, "AXCancel")
        raise _stopped("message_menu_item_missing", f'The menu of this message has no usable "{title}"')
    # For a press that deletes at once: while the menu was coming the rows may have moved under this cell
    if should_still_press is not None and (
        find_message_cell(history_area, history, target_index) != cell or not should_still_press()
    ):
        HIServices.AXUIElementPerformAction(menu, "AXCancel")
        raise _stopped("delete_target_moved", "The message or its place changed while choosing; it was not deleted")
    # As with buttons: the next screen tells whether it worked
    press(items[0])


def _close_bar(window, input_field, own_text: str | None = None) -> bool:
    """Close the reply or edit bar. False when text is left in the box: own_text, which this command put there, is
    cleared; anything else is not ours to erase"""
    for button in _buttons(window, screen_elements.CLOSE_BAR_BUTTON_TITLE):
        press(button)
    wait_until(lambda: not read_attribute(input_field, "AXValue") or None, CLOSE_WAIT_SECONDS)
    return clear_own_text(
        lambda: read_attribute(input_field, "AXValue"),
        lambda value: write_attribute(input_field, "AXValue", value), own_text)


def _say_what_is_left(error: BaseException, is_draft_left: bool = False, is_selection_left: bool = False) -> None:
    if not isinstance(error, ProKaTalkError):
        return
    if is_draft_left:
        say_draft_left(error)
    if is_selection_left:
        error.data["is_selection_left_open"] = True
        error.next_steps.append("KakaoTalk is still selecting messages: ask the user to press 취소")


def _is_reply_bar_of(window, wanted: str) -> bool:
    quoted = [str(read_attribute(area, "AXValue") or "").rstrip() for area in children_of(window, "AXTextArea")]
    has_label = any(text.endswith(screen_elements.REPLY_BAR_SUFFIX) for text in _texts(window))
    return has_label and quoted == [wanted]


@contextmanager
def quoting(window, history_area, input_field, history: list[MessageLine], target_index: int):
    """The reply bar of exactly that message is up while the block runs. Yields the check for right before Enter"""
    _choose_menu_item(history_area, history, target_index, screen_elements.REPLY_MENU_TITLE)
    wanted = history[target_index].text.rstrip()
    try:
        if wait_until(lambda: _is_reply_bar_of(window, wanted) or None, MENU_WAIT_SECONDS) is None:
            raise _stopped("reply_bar_not_shown", "The reply bar does not show that message")
        yield lambda: _is_reply_bar_of(window, wanted)
    except BaseException as error:
        _say_what_is_left(error, is_draft_left=not _close_bar(window, input_field))
        raise


def edit_message(
    window, history_area, input_field, history: list[MessageLine], target_index: int, new_text: str,
    should_still_press,
) -> None:
    """Returns once 수정 was pressed: only the database says whether it was taken (finish_refused_edit if not)"""
    _choose_menu_item(history_area, history, target_index, screen_elements.EDIT_MENU_TITLE)
    try:
        if wait_until(lambda: _is_editing(window) or None, MENU_WAIT_SECONDS) is None:
            raise _stopped("edit_mode_not_shown", "KakaoTalk did not start editing this message")
        # The box holds the message being edited: anything else means another message was opened
        if str(read_attribute(input_field, "AXValue") or "").rstrip() != history[target_index].text.rstrip():
            raise _stopped("edit_target_differs", "The text being edited is not the chosen message")
        if not write_attribute(input_field, "AXValue", new_text) or read_attribute(input_field, "AXValue") != new_text:
            raise _stopped("text_not_entered", "The new text could not be entered")
        if not should_still_press():
            raise _stopped("edit_target_moved", "The message changed while editing")
        _press_only_button(window, screen_elements.EDIT_BUTTON_TITLE)
    except BaseException as error:
        _say_what_is_left(error, is_draft_left=not _close_bar(window, input_field, new_text))
        raise


def _is_editing(window) -> bool:
    return screen_elements.EDIT_BAR_LABEL in _texts(window)


def finish_refused_edit(window, input_field, new_text: str) -> dict:
    """The database never showed the new text: KakaoTalk's own words, if any, and what is left on screen"""
    sheet = find_child(window, "AXSheet")
    shown = " ".join(_texts(sheet)) if sheet is not None else ""
    is_dialog_left = sheet is not None and not _dismiss_known_dialog(sheet)
    is_draft_left = False
    if is_dialog_left:
        # Nothing can be typed under the dialog: only say what stays in the box
        is_draft_left = bool(read_attribute(input_field, "AXValue"))
    elif _is_editing(window):
        is_draft_left = not _close_bar(window, input_field, new_text)
    return {"kakaotalk_says": shown, "is_dialog_left_open": is_dialog_left, "is_draft_left": is_draft_left}


def delete_message_here(
    window, history_area, history: list[MessageLine], target_index: int, should_still_press
) -> None:
    """"나에게서만 삭제": choose > check that one row only > confirm > the sheet > delete"""
    _choose_menu_item(history_area, history, target_index, screen_elements.DELETE_HERE_MENU_TITLE)

    def checked_cells() -> list:
        table = find_child(history_area, "AXTable")
        cells = [cell for row in children_of(table, "AXRow") for cell in children_of(row, "AXCell")]
        return [c for c in cells if any(read_attribute(b, "AXValue") for b in children_of(c, "AXCheckBox"))]

    def require_only_this_checked(cell) -> None:
        """Right before each press: a second checked row, or another message in this place, would be deleted"""
        if checked_cells() != [cell] or find_message_cell(history_area, history, target_index) != cell:
            raise _stopped("delete_selection_unexpected", "Something else than this message is selected")

    try:
        def find_selectable_cell():
            """The cell as the selection draws it: one taken before that may show another message or none"""
            found = find_message_cell(history_area, history, target_index)
            return found if found is not None and children_of(found, "AXCheckBox") else None

        cell = wait_until(find_selectable_cell, MENU_WAIT_SECONDS)
        boxes = children_of(cell, "AXCheckBox") if cell is not None else []
        if len(boxes) != 1 or checked_cells():
            raise _stopped("delete_selection_unexpected", "The message selection looks different than expected")
        press(boxes[0])
        wait_until(lambda: checked_cells() == [cell] or None, MENU_WAIT_SECONDS)
        require_only_this_checked(cell)
        _press_only_button(window, screen_elements.SELECTION_CONFIRM_TITLE)
        sheet = wait_until(lambda: find_child(window, "AXSheet"), MENU_WAIT_SECONDS)
        if sheet is None or screen_elements.DELETE_SHEET_TITLE not in _texts(sheet):
            raise _stopped("delete_dialog_unexpected", "The delete dialog looks different than expected")
        if not should_still_press():
            raise _stopped("delete_target_moved", "The message changed while choosing")
        require_only_this_checked(cell)
        _press_only_button(sheet, screen_elements.DELETE_BUTTON_TITLE)
    except BaseException as error:
        sheet = find_child(window, "AXSheet")
        for button in _buttons(sheet, screen_elements.SELECTION_CANCEL_TITLE) if sheet is not None else []:
            press(button)
        for button in _buttons(window, screen_elements.SELECTION_CANCEL_TITLE):
            press(button)
        is_closed = wait_until(
            lambda: not _buttons(window, screen_elements.SELECTION_CANCEL_TITLE) or None, CLOSE_WAIT_SECONDS)
        _say_what_is_left(error, is_selection_left=is_closed is None)
        raise


def delete_message_for_everyone(history_area, history: list[MessageLine], target_index: int, should_still_press) -> None:
    """"모두에게서 삭제": the menu item itself deletes, with no dialog, so the last check sits right before it"""
    try:
        _choose_menu_item(
            history_area, history, target_index, screen_elements.DELETE_EVERYONE_MENU_TITLE, should_still_press)
    except ProKaTalkError as error:
        if error.code != "message_menu_item_missing":
            raise
        raise ProKaTalkError(
            "delete_for_everyone_not_offered",
            "KakaoTalk no longer offers to delete this message for everyone (it does so only for a while after "
            "sending); nothing was changed",
            ["Tell the user. Deleting it on this computer only is still possible, if they want that"],
        ) from error
