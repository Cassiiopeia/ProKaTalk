"""KakaoTalk's share picker and the real clicks it needs: choose one chat row, confirm, or close.

Right-clicks and row clicks are real mouse events at the middle of an element that was just read; the cursor is
put back. A click happens only when the element under that point belongs to KakaoTalk."""

import time

import HIServices
import Quartz

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ShareTarget
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import (
    application_element,
    children_of,
    find_child,
    frame_of,
    press,
    read_attribute,
    wait_until,
    write_attribute,
)

MENU_WAIT_SECONDS = 3.0
PICKER_WAIT_SECONDS = 5.0
SCROLL_SETTLE_SECONDS = 1.0
SEARCH_SETTLE_SECONDS = 1.0
SETTLE_ATTEMPTS = 6
MOUSE_STEP_SECONDS = 0.1


def refused(code: str, summary: str, next_step: str = "Keep hands off the Mac and run the command again"):
    return ProKaTalkError(code, f"{summary}; nothing was shared", [next_step])


# ---- real clicks ----

def ancestors(element) -> list:
    """The element and everything it sits in, up to its window or popover"""
    chain = []
    while element is not None:
        chain.append(element)
        element = read_attribute(element, "AXParent")
    return chain


def _topmost_at(process_identifier: int, x: float, y: float):
    """What a real click would hit; None when it is not KakaoTalk"""
    error, element = HIServices.AXUIElementCopyElementAtPosition(HIServices.AXUIElementCreateSystemWide(), x, y, None)
    if error or element is None:
        return None
    error, owner = HIServices.AXUIElementGetPid(element, None)
    return element if not error and owner == process_identifier else None


def click(process_identifier: int, x: float, y: float, is_expected, is_right: bool = False) -> None:
    """One real click, then the cursor goes back. is_expected(chain) judges what lies under the point right now"""
    hit = _topmost_at(process_identifier, x, y)
    if hit is None or not is_expected(ancestors(hit)):
        raise refused("share_click_blocked", "Something else lies on the spot to click")
    button = Quartz.kCGMouseButtonRight if is_right else Quartz.kCGMouseButtonLeft
    events = ((Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp) if is_right
              else (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp))
    previous = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    for event_type in events:
        event = Quartz.CGEventCreateMouseEvent(None, event_type, (x, y), button)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, 1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(MOUSE_STEP_SECONDS)
    time.sleep(MOUSE_STEP_SECONDS)
    Quartz.CGWarpMouseCursorPosition(previous)


def middle_in_view(element, scroll_area) -> tuple[float, float]:
    """The middle of the element, scrolled into the visible part of its list"""
    for is_scrolled in (False, True):
        frame, view = frame_of(element), frame_of(scroll_area)
        if frame is None or view is None:
            break
        x, y = frame[0] + frame[2] / 2, frame[1] + frame[3] / 2
        if view[1] <= y <= view[1] + view[3]:
            return x, y
        table = find_child(scroll_area, "AXTable")
        table_frame = frame_of(table) if table else None
        bar = read_attribute(scroll_area, "AXVerticalScrollBar")
        if is_scrolled or table_frame is None or bar is None or table_frame[3] <= view[3]:
            break
        value = (y - table_frame[1] - view[3] / 2) / (table_frame[3] - view[3])
        write_attribute(bar, "AXValue", max(0.0, min(1.0, value)))
        time.sleep(SCROLL_SETTLE_SECONDS)
    raise refused("share_target_not_visible", "The row could not be scrolled into view")


# ---- share picker ----

def ancestor_of_role(element, role: str):
    while element is not None and read_attribute(element, "AXRole") != role:
        element = read_attribute(element, "AXParent")
    return element


def element_at(application, x: float, y: float):
    error, element = HIServices.AXUIElementCopyElementAtPosition(application, x, y, None)
    return None if error else element


def find_picker(process_identifier: int):
    """The picker is a popover outside the window list: looked up under every KakaoTalk window on screen"""
    application = application_element(process_identifier)
    windows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID)
    for window in windows or []:
        if window.get("kCGWindowOwnerPID") != process_identifier:
            continue
        bounds = window["kCGWindowBounds"]
        element = element_at(application, bounds["X"] + bounds["Width"] / 2, bounds["Y"] + bounds["Height"] / 2)
        popover = ancestor_of_role(element, "AXPopover")
        if popover is not None and any(
            read_attribute(text, "AXValue") in screen_elements.SHARE_PICKER_TITLES
            for text in children_of(popover, "AXStaticText")
        ):
            return popover
    return None


def _button(picker, titles: tuple[str, ...]):
    found = [b for b in children_of(picker, "AXButton") if read_attribute(b, "AXTitle") in titles]
    return found[0] if len(found) == 1 else None


def _shown_fields(target: ShareTarget) -> tuple:
    """What a row shows, without its handle: rows can be reused when the list changes"""
    return target.name, target.member_count, target.preview, target.is_self


def _row_name(row) -> str:
    cell = find_child(row, "AXCell")
    text = find_child(cell, "AXStaticText") if cell else None
    return str(read_attribute(text, "AXValue") or "") if text else ""


def _descriptions(cell) -> list[str]:
    return [str(read_attribute(child, "AXDescription") or "") for child in children_of(cell)]


class ShareMayHaveBeenSent(ProKaTalkError):
    def __init__(self):
        super().__init__(
            "share_may_have_been_sent", "Confirm was pressed but the app answered an error",
            ["Check the target chat before trying again"],
        )


class MacosSharePicker:
    def __init__(self, process_identifier: int, picker):
        self._process_identifier = process_identifier
        self._picker = picker

    def _scroll_area(self):
        scroll_area = find_child(self._picker, "AXScrollArea")
        if scroll_area is None:
            raise refused("share_picker_changed", "The share picker looks different than expected", "Report it in an issue")
        return scroll_area

    def _rows(self) -> list:
        table = find_child(self._scroll_area(), "AXTable")
        return children_of(table, "AXRow") if table else []

    def search(self, query: str, is_self: bool = False) -> list[ShareTarget]:
        """Rows of the chats tab named exactly like the query. The self chat is one row: reading stops at it"""
        # A just opened picker is filled in a moment later
        def find_controls():
            tabs = [b for b in children_of(self._picker, "AXButton")
                    if read_attribute(b, "AXDescription") == screen_elements.SHARE_CHATS_TAB_LABEL]
            field = find_child(self._picker, "AXTextField")
            return (tabs[0], field) if len(tabs) == 1 and field is not None else None

        controls = wait_until(find_controls, PICKER_WAIT_SECONDS)
        if controls is None or not wait_until(lambda: press(controls[0]), PICKER_WAIT_SECONDS):
            raise refused("share_picker_not_ready", "The share picker did not get ready")
        field = controls[1]
        time.sleep(SEARCH_SETTLE_SECONDS)
        if not write_attribute(field, "AXValue", query) or read_attribute(field, "AXValue") != query:
            raise refused("share_search_failed", "The search field did not take the room name")
        time.sleep(SEARCH_SETTLE_SECONDS)
        # Only the name is read of every row: reading whole rows of a long list takes minutes
        # Search results can still be changing: two equal reads of the rows that matter
        previous = None
        for _attempt in range(SETTLE_ATTEMPTS):
            targets = self._read_targets(query, is_self)
            if previous is not None and list(map(_shown_fields, targets)) == list(map(_shown_fields, previous)):
                return targets
            previous = targets
            time.sleep(SEARCH_SETTLE_SECONDS / 2)
        raise refused("share_search_unsettled", "The search results kept changing")

    def _read_targets(self, query: str, is_self: bool) -> list[ShareTarget]:
        targets = []
        for row in self._rows():
            target = self._to_target(row) if _row_name(row) == query else None
            if target is not None:
                targets.append(target)
                if is_self and target.is_self:
                    break
        return targets

    @staticmethod
    def _to_target(row) -> ShareTarget | None:
        cell = find_child(row, "AXCell")
        if cell is None:
            return None
        texts = [str(read_attribute(t, "AXValue") or "") for t in children_of(cell, "AXStaticText")]
        if not texts:
            return None
        counts = [text.replace(",", "") for text in texts[1:]]
        member_count = next((int(text) for text in counts if text.isdecimal()), None)
        preview_area = find_child(cell, "AXTextArea")
        preview = str(read_attribute(preview_area, "AXValue") or "") if preview_area else ""
        is_self = screen_elements.SHARE_SELF_BADGE in _descriptions(cell)
        return ShareTarget(texts[0], member_count, preview, is_self, row)

    @staticmethod
    def _is_checked(cell) -> bool:
        prefix, unchecked = screen_elements.SHARE_CHECK_PREFIX, screen_elements.SHARE_UNCHECKED_IMAGE
        return any(mark.startswith(prefix) and not mark.startswith(unchecked)
                   for mark in _descriptions(cell))

    def _is_only_target_checked(self, target: ShareTarget) -> bool:
        """Every row is read again: exactly one is checked, and it still shows what the target showed"""
        checked = [row for row in self._rows()
                   if (cell := find_child(row, "AXCell")) is not None and self._is_checked(cell)]
        if len(checked) != 1:
            return False
        shown = self._to_target(checked[0])
        return shown is not None and _shown_fields(shown) == _shown_fields(target)

    def send_to(self, target: ShareTarget, before_press, forget_press) -> None:
        """Choose this row with one click > before_press() > prove the choice again > confirm.
        ShareMayHaveBeenSent from the press on: the caller must never send it again by itself"""
        cell = find_child(target.handle, "AXCell")
        marks = [child for child in children_of(cell)
                 if str(read_attribute(child, "AXDescription") or "").startswith(screen_elements.SHARE_CHECK_PREFIX)]
        if len(marks) != 1 or _row_name(target.handle) != target.name or self._is_checked(cell):
            raise refused("share_row_changed", "The list changed while the room was chosen")
        x, y = middle_in_view(marks[0], self._scroll_area())
        click(self._process_identifier, x, y,
              lambda chain: self._picker in chain and (marks[0] in chain or target.handle in chain))
        if not wait_until(lambda: self._is_checked(cell), MENU_WAIT_SECONDS):
            raise refused("share_target_not_selected", "The room could not be chosen")
        confirm = _button(self._picker, screen_elements.SHARE_CONFIRM_TITLES)
        if confirm is None or not read_attribute(confirm, "AXEnabled"):
            raise refused("share_target_not_selected", "The room could not be chosen")
        before_press()
        if not self._is_only_target_checked(target):
            forget_press()
            raise refused("share_choice_changed", "What is checked is no longer exactly the chosen room")
        # A busy app can report an error after it has acted
        if not press(confirm):
            raise ShareMayHaveBeenSent()

    def close(self) -> None:
        # Found again: the element held since the opening can have gone stale
        picker = find_picker(self._process_identifier)
        if picker is None:
            return
        cancel = _button(picker, screen_elements.SHARE_CANCEL_TITLES)
        if cancel is None or not press(cancel):
            HIServices.AXUIElementPerformAction(picker, "AXCancel")
