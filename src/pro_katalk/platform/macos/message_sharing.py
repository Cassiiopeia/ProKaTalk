"""KakaoTalk's own share function, first half: find one message row, right-click it and press share."""

import re

import HIServices

from pro_katalk.platform.chat_screen import (
    CLOCK_PATTERN,
    SHARED_KIND_FILE,
    SHARED_KIND_PHOTO,
    SHARED_KIND_TEXT,
    SHARED_KIND_VIDEO,
    SharedLine,
    is_same_clock,
)
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import (
    application_element,
    children_of,
    find_child,
    frame_of,
    press,
    raise_window,
    read_attribute,
    wait_until,
)
from pro_katalk.platform.macos.message_reaction import is_deleted_notice
from pro_katalk.platform.macos.row_matching import do_rows_match, has_shifted_reading
from pro_katalk.platform.macos.share_picker import (
    MENU_WAIT_SECONDS,
    PICKER_WAIT_SECONDS,
    MacosSharePicker,
    ancestor_of_role,
    click,
    element_at,
    find_picker,
    middle_in_view,
    refused,
)

# Older rows that must also match, and how many messages of screen lag are told apart
CONTEXT_ROWS = 4
LAG_LIMIT = 3
MENU_PROBE_OFFSETS = ((20, 12), (-20, 12), (20, -12), (-20, -12))


# ---- message rows of the chat window ----

def _classify_cell(cell) -> tuple | None:
    """(kind, photo count, text, clock label, element to right-click) of one message cell; None for other rows"""
    children = children_of(cell)
    described = [(str(read_attribute(child, "AXDescription") or ""), child) for child in children]
    if any(name == screen_elements.RETRY_UPLOAD_DESCRIPTION for name, _ in described):
        return None
    clock = ""
    for child in children:
        if read_attribute(child, "AXRole") == "AXStaticText":
            label = str(read_attribute(child, "AXValue") or "")
            clock = clock or (label if CLOCK_PATTERN.search(label) else "")
    for name, child in described:
        photo = re.fullmatch(screen_elements.PHOTO_DESCRIPTION_PATTERN, name)
        if photo:
            return SHARED_KIND_PHOTO, int(photo[2] or 1), "", clock, child
        if name == screen_elements.VIDEO_DESCRIPTION:
            return SHARED_KIND_VIDEO, 0, "", clock, child
        if name == screen_elements.FILE_DESCRIPTION:
            return SHARED_KIND_FILE, 0, "", clock, child
    text_area = find_child(cell, "AXTextArea")
    if text_area is None:
        return None
    return SHARED_KIND_TEXT, 0, str(read_attribute(text_area, "AXValue") or ""), clock, text_area


def _shared_rows(history_area, row_limit: int) -> list[tuple]:
    """(kind, photo count, text, clock, is own, element, deletion notices below it) of the newest rows, top to
    bottom. Read from the bottom and only as far as needed: a long history takes many calls per row"""
    table = find_child(history_area, "AXTable") if history_area else None
    rows = []
    notice_count = 0
    for row in reversed(children_of(table, "AXRow") if table else []):
        for cell in reversed(children_of(row, "AXCell")):
            classified = _classify_cell(cell)
            if classified is None:
                continue
            kind, count, text, clock, element = classified
            if kind == SHARED_KIND_TEXT and is_deleted_notice(cell, element):
                notice_count += 1
                continue
            cell_frame, element_frame = frame_of(cell), frame_of(element)
            if cell_frame is None or element_frame is None:
                continue
            is_own = element_frame[0] - cell_frame[0] > (
                cell_frame[0] + cell_frame[2] - element_frame[0] - element_frame[2])
            rows.append((kind, count, text, clock, is_own, element, notice_count))
            notice_count = 0
        if len(rows) >= row_limit:
            break
    return rows[::-1]


def _is_same_message(row: tuple, line: SharedLine) -> bool:
    # Other notice counts mean the screen and the database are not at the same moment
    return _reads_alike(row, line) and row[6] == line.deleted_below


def _reads_alike(row: tuple, line: SharedLine) -> bool:
    kind, count, text, clock, is_own, _element, _notice_count = row
    return (
        kind == line.kind
        and count == line.photo_count
        and text.rstrip() == line.text.rstrip()
        and is_own == line.is_own
        # A grouped row carries no time
        and (not clock or is_same_clock(clock, line.sent_at))
    )


def find_shared_element(history_area, lines: list[SharedLine], target_index: int):
    """The element of lines[target_index], only when every row from there to the newest matches in order and the
    screen cannot also be read as missing the newest messages"""
    newer_count = len(lines) - 1 - target_index
    rows = _shared_rows(history_area, newer_count + 1 + CONTEXT_ROWS + LAG_LIMIT)
    if len(rows) <= newer_count:
        return None
    checked_count = min(newer_count + 1 + min(CONTEXT_ROWS, target_index), len(rows))
    if not do_rows_match(rows, lines[len(lines) - checked_count:], _is_same_message):
        return None
    # Without the notice counts: with them a shifted reading would look ruled out more often than it is
    if has_shifted_reading(rows, lines, checked_count, _reads_alike, LAG_LIMIT):
        return None
    return rows[-1 - newer_count][5]


def open_share_picker(running_application, window, history_area, lines: list[SharedLine], target_index: int):
    """Right-click the message and press its share item. KakaoTalk has to stay in front while the picker is used"""
    process_identifier = running_application.processIdentifier()
    if find_picker(process_identifier) is not None:
        raise refused("share_picker_already_open", "A share picker is already open", "Close it, then run again")
    element = wait_until(lambda: find_shared_element(history_area, lines, target_index), MENU_WAIT_SECONDS)
    if element is None:
        raise refused(
            "share_message_uncertain",
            "The message could not be told apart on screen (not loaded, or the rows do not match the database)",
            "Check the log_id; an old message or one among identical neighbors cannot be shared by this command",
        )
    raise_window(window)
    middle_in_view(element, history_area)
    # Rows move by scrolling and new messages: the same message still, then its place as it is now
    if find_shared_element(history_area, lines, target_index) != element:
        raise refused("share_message_moved", "The message moved while it was brought into view")
    clicked_frame = frame_of(element)
    x, y = middle_in_view(element, history_area)
    cell = read_attribute(element, "AXParent")
    # This message in this window: another chat's window on top is KakaoTalk too
    click(process_identifier, x, y,
          lambda chain: window in chain and (element in chain or chain[0] == cell), is_right=True)
    application = application_element(process_identifier)

    def find_menu():
        for offset_x, offset_y in MENU_PROBE_OFFSETS:
            menu = ancestor_of_role(element_at(application, x + offset_x, y + offset_y), "AXMenu")
            if menu is not None:
                return menu
        return None

    menu = wait_until(find_menu, MENU_WAIT_SECONDS)
    if menu is None:
        raise refused("message_menu_not_opened", "The menu of this message did not open",
                      "A menu may still be open in KakaoTalk: ask the user to close it, then run again")
    items = [item for item in children_of(menu, "AXMenuItem")
             if read_attribute(item, "AXTitle") == screen_elements.SHARE_MENU_TITLE]
    if frame_of(element) != clicked_frame or find_shared_element(history_area, lines, target_index) != element:
        HIServices.AXUIElementPerformAction(menu, "AXCancel")
        raise refused("share_message_moved", "The chat moved while its menu opened")
    if len(items) != 1 or not press(items[0]):
        HIServices.AXUIElementPerformAction(menu, "AXCancel")
        raise refused("share_not_in_menu", "This message menu has no share item",
                       "Use attachments --save, then send --file, and say that the file was uploaded again")
    picker = wait_until(lambda: find_picker(process_identifier), PICKER_WAIT_SECONDS)
    if picker is None:
        raise refused("share_picker_not_opened", "The share picker did not appear")
    return MacosSharePicker(process_identifier, picker)
