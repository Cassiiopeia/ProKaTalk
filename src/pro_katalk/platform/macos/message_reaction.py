"""One message of an open chat window: find its row, open its menu, pick a reaction. No coordinate clicks."""

import re
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime

import HIServices

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import (
    CLOCK_PATTERN,
    MINIMUM_PROOF_ROWS,
    MINIMUM_PROOF_TEXTS,
    MessageLine,
    ShownMessage,
    is_same_clock,
)
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import (
    children_of,
    find_child,
    frame_of,
    press,
    read_attribute,
    wait_until,
    write_attribute,
)
from pro_katalk.platform.macos.row_matching import do_rows_match, has_shifted_reading

MENU_WAIT_SECONDS = 5.0
# With --title the rows are the proof: a window just opened gets longer to draw them
UNPROVEN_ROWS_WAIT_SECONDS = 10.0
PICKER_WAIT_SECONDS = 5.0
PICKER_SEARCH_DEPTH = 7
# A bubble sits close to one side (own 18, others 60); the deleted notice keeps more than this from both, also
# while messages are being selected and it moves over for the check boxes (124 each side becomes 140 and 108)
MESSAGE_SIDE_MARGIN_PIXELS = 85
# The picker sits this close under the cell of its message
CELL_POPOVER_DEPTH = 3
# The picker loads rows while scrolling
PICKER_SCROLL_SETTLE_SECONDS = 0.7
PICKER_SCROLL_STEP_LIMIT = 60
# Pixels kept between two scroll steps, so no row falls in between
PICKER_SCROLL_OVERLAP = 60
# How long a scrolled message list takes to draw
ROW_SCROLL_SETTLE_SECONDS = 0.5
# One set of a list that was read before: a short settle, then the descriptions are compared with that list
PICKER_SET_SETTLE_SECONDS = 0.3
# Older rows that must also match
CONTEXT_ROWS = 3
# A screen lagging by up to this many messages must be told apart from a current one
LAG_LIMIT = 3
# How long nothing may show up before a menu or picker counts as gone (longer after a failure: it may come late)
CLOSE_QUIET_SECONDS = 1.0
LATE_QUIET_SECONDS = 3.0
CLOSE_LIMIT_SECONDS = 10.0
CLOSE_POLL_SECONDS = 0.2
# A date divider holds the date and nothing else: "2026년 12월 25일 금요일", "2026. 12. 25. (금)", "Friday, December 25, 2026"
NUMERIC_DIVIDER_PATTERN = re.compile(
    r"(\d{4})\s*[년./-]\s*(\d{1,2})\s*[월./-]\s*(\d{1,2})\s*[일.]?(\s*\(?[월화수목금토일](요일)?\)?)?"
)
ENGLISH_DIVIDER_PATTERN = re.compile(r"([A-Z][a-z]+day, )?([A-Z][a-z]+) (\d{1,2}), (\d{4})")


def _refused(code: str, summary: str, next_step: str = "Keep hands off the Mac and run the command again") -> ProKaTalkError:
    return ProKaTalkError(code, f"{summary}; no reaction was changed", [next_step])


def is_deleted_notice(cell, text_area) -> bool:
    """The row left where a message was deleted for everyone. The database keeps no message there, so it is not
    compared with one. A message of the very same words stays a message: it leans to a side or shows a time"""
    if str(read_attribute(text_area, "AXValue") or "") != screen_elements.DELETED_NOTICE_TEXT:
        return False
    if any(read_attribute(part, "AXRole") == "AXStaticText" for part in children_of(cell)):
        return False
    cell_frame, text_frame = frame_of(cell), frame_of(text_area)
    if cell_frame is None or text_frame is None:
        return False
    left_gap = text_frame[0] - cell_frame[0]
    return min(left_gap, cell_frame[2] - left_gap - text_frame[2]) > MESSAGE_SIDE_MARGIN_PIXELS


def _text_rows(history_area, newest_count: int | None = None) -> list[tuple]:
    """(cell, text, clock label or "", is own side, deletion notices below it) of the rows that show message text, top to bottom.
    newest_count: read from the bottom only that many, as reading a whole long window takes seconds"""
    table = find_child(history_area, "AXTable") if history_area else None
    rows = []
    notice_count = 0
    for row in reversed(children_of(table, "AXRow") if table else []):
        if newest_count is not None and len(rows) >= newest_count:
            break
        for cell in reversed(children_of(row, "AXCell")):
            text_area = find_child(cell, "AXTextArea")
            if text_area is None:
                continue
            labels = (str(read_attribute(label, "AXValue") or "") for label in children_of(cell, "AXStaticText"))
            clock = next((label for label in labels if CLOCK_PATTERN.search(label)), "")
            cell_frame, text_frame = frame_of(cell), frame_of(text_area)
            if cell_frame is None or text_frame is None:
                continue
            if is_deleted_notice(cell, text_area):
                notice_count += 1
                continue
            left_gap = text_frame[0] - cell_frame[0]
            right_gap = cell_frame[0] + cell_frame[2] - text_frame[0] - text_frame[2]
            text = str(read_attribute(text_area, "AXValue") or "")
            rows.append((cell, text, clock, left_gap > right_gap, notice_count))
            notice_count = 0
    return rows[::-1]


def _reads_alike(row: tuple, line: MessageLine) -> bool:
    """Text, side and time: what tells whether the screen could also be read one message off"""
    _, text, clock, is_own, _notice_count = row
    if text.rstrip() != line.text.rstrip() or is_own != line.is_own:
        return False
    # A grouped row carries no time: text and side are all it can be checked by
    return CLOCK_PATTERN.search(clock) is None or is_same_clock(clock, line.sent_at)


def _is_same_message(row: tuple, line: MessageLine) -> bool:
    # Other notice counts mean the screen and the database are not at the same moment: a neighbor could be taken
    return _reads_alike(row, line) and row[4] == line.deleted_below


def _divider_day(row) -> date | None:
    """The date of a divider row: one label that is only a date (a file row's expiry date is not one)"""
    parts = [part for cell in children_of(row, "AXCell") for part in children_of(cell)]
    if any(read_attribute(part, "AXRole") != "AXStaticText" for part in parts):
        return None
    labels = [label for label in (str(read_attribute(part, "AXValue") or "").strip() for part in parts) if label]
    if len(labels) != 1:
        return None
    numeric, english = NUMERIC_DIVIDER_PATTERN.fullmatch(labels[0]), ENGLISH_DIVIDER_PATTERN.fullmatch(labels[0])
    try:
        if numeric:
            return date(int(numeric[1]), int(numeric[2]), int(numeric[3]))
        if english:
            return datetime.strptime(f"{english[2]} {english[3]} {english[4]}", "%B %d %Y").date()
    except ValueError:
        return None
    return None


def read_shown_messages(history_area) -> list[ShownMessage]:
    """Text rows top to bottom, each with the day of the divider above it"""
    table = find_child(history_area, "AXTable") if history_area else None
    text_rows = {row[0]: row for row in _text_rows(history_area)}
    shown, day = [], None
    for table_row in children_of(table, "AXRow") if table else []:
        cells = [cell for cell in children_of(table_row, "AXCell") if cell in text_rows]
        if not cells:
            day = _divider_day(table_row) or day
        for cell in cells:
            _, text, clock, is_own, _notice_count = text_rows[cell]
            shown.append(ShownMessage(text, is_own, clock, day))
    return shown


def find_message_cell(history_area, history: list[MessageLine], target_index: int, minimum_rows: int = 0):
    """The cell of history[target_index], only when every row from there to the newest matches in order
    and the screen cannot also be read as missing the newest messages"""
    newer_count = len(history) - 1 - target_index
    checked_count = max(newer_count + 1 + min(CONTEXT_ROWS, target_index), minimum_rows)
    # The rows compared below, and LAG_LIMIT more for reading them shifted
    rows = _text_rows(history_area, checked_count + LAG_LIMIT)
    if len(rows) <= newer_count or (minimum_rows and min(len(rows), len(history)) < checked_count):
        return None
    compared_count = min(checked_count, len(rows))
    if not do_rows_match(rows, history[len(history) - checked_count :], _is_same_message):
        return None
    # Without the notice counts: with them a shifted reading would look ruled out more often than it is
    if has_shifted_reading(rows, history, compared_count, _reads_alike, LAG_LIMIT):
        return None
    return rows[-1 - newer_count][0]


def scroll_into_view(history_area, cell) -> bool:
    """A message menu does not open on a row scrolled out of the window. True when the list was moved"""
    frame, view = frame_of(cell), frame_of(history_area)
    if frame is None or view is None or (view[1] <= frame[1] and frame[1] + frame[3] <= view[1] + view[3]):
        return False
    table = find_child(history_area, "AXTable")
    table_frame = frame_of(table) if table else None
    bar = read_attribute(history_area, "AXVerticalScrollBar")
    if table_frame is None or bar is None or table_frame[3] <= view[3]:
        return False
    value = (frame[1] + frame[3] / 2 - table_frame[1] - view[3] / 2) / (table_frame[3] - view[3])
    write_attribute(bar, "AXValue", max(0.0, min(1.0, value)))
    time.sleep(ROW_SCROLL_SETTLE_SECONDS)
    return True


def _choose_reaction_item(cell) -> None:
    menu = wait_until(lambda: find_child(cell, "AXMenu"), MENU_WAIT_SECONDS)
    if menu is None:
        raise _refused("message_menu_not_opened", "The menu of this message did not open")
    items = [
        item
        for item in children_of(menu, "AXMenuItem")
        if read_attribute(item, "AXTitle") == screen_elements.REACTION_MENU_TITLE
    ]
    if len(items) != 1:
        raise _refused(
            "reaction_not_in_menu",
            "This message menu has no reaction item (the chat with yourself has none)",
            "Tell the user this message cannot be given a reaction here",
        )
    if not press(items[0]):
        raise _refused("reaction_menu_not_pressed", "The reaction item of the menu could not be pressed")


def _find_popover(element, depth: int):
    """Message rows are left out: walking a long list takes seconds, and the picker of a message sits in its cell"""
    if read_attribute(element, "AXRole") == "AXPopover":
        return element
    if depth == 0 or read_attribute(element, "AXRole") == "AXTable":
        return None
    for child in children_of(element):
        found = _find_popover(child, depth - 1)
        if found is not None:
            return found
    return None


def _find_picker(window, cell):
    found = _find_popover(cell, CELL_POPOVER_DEPTH)
    return found if found is not None else _find_popover(window, PICKER_SEARCH_DEPTH)


def _buttons_under(element, depth: int = 4) -> list:
    buttons = []
    for child in children_of(element):
        if read_attribute(child, "AXRole") == "AXButton":
            buttons.append(child)
        elif depth:
            buttons.extend(_buttons_under(child, depth - 1))
    return buttons


class MacosReactionPicker:
    """The picker's browse list only: its search also returns locked (paid) reactions, so it is never used"""

    def __init__(self, popover, history_area, history: list[MessageLine], target_index: int, cell, minimum_rows: int):
        self._minimum_rows = minimum_rows
        self._popover = popover
        self._history_area = history_area
        self._history = history
        self._target_index = target_index
        self._cell = cell
        self._positions: list[tuple] = []  # (set name, y, x, description, scroll value)

    def _scroll_area(self):
        scroll_area = find_child(self._popover, "AXScrollArea")
        if scroll_area is None:
            raise self._changed()
        return scroll_area

    @staticmethod
    def _changed() -> ProKaTalkError:
        return _refused("reaction_picker_changed", "The reaction picker looks different than expected", "Report it in an issue")

    def _visible_buttons(self) -> dict[tuple, object]:
        """(set name, y, x) inside the list > button"""
        content = children_of(self._scroll_area())[0]
        origin = frame_of(content)
        found = {}
        for set_list in children_of(content, "AXList"):
            set_name = str(read_attribute(set_list, "AXDescription") or "")
            if set_name in screen_elements.RECENT_REACTION_SET_LABELS:
                continue
            for button in _buttons_under(set_list):
                frame = frame_of(button)
                if not set_name or frame is None or origin is None:
                    raise self._changed()
                found[(set_name, round(frame[1] - origin[1]), round(frame[0] - origin[0]))] = button
        return found

    def _scroll_to(self, value: float, settle_seconds: float = PICKER_SCROLL_SETTLE_SECONDS) -> None:
        bar = read_attribute(self._scroll_area(), "AXVerticalScrollBar")
        if bar is not None:
            write_attribute(bar, "AXValue", value)
        time.sleep(settle_seconds)

    def _set_span(self, set_name: str) -> tuple[float, float] | None:
        """(top, height) of that set inside the list; only the sets near the view exist"""
        content = children_of(self._scroll_area())[0]
        for set_list in children_of(content, "AXList"):
            if str(read_attribute(set_list, "AXDescription") or "") == set_name:
                frame, origin = frame_of(set_list), frame_of(content)
                return (frame[1] - origin[1], frame[3]) if frame and origin else None
        return None

    def list_set(self, set_name: str, start_share: float) -> list[tuple[str, str]]:
        """One set only, looked for from where the saved list had it (start_share: 0 top, 1 end).
        Empty when it was not met: the caller then reads the whole list"""
        content, view = frame_of(children_of(self._scroll_area())[0]), frame_of(self._scroll_area())
        if content is None or view is None:
            raise self._changed()
        hidden_height = max(content[3] - view[3], 1)
        step = max(view[3] - PICKER_SCROLL_OVERLAP, 1)
        position = max(content[3] * start_share - step, 0)
        seen: dict[tuple, tuple[str, float]] = {}
        for _step in range(PICKER_SCROLL_STEP_LIMIT):
            value = min(1.0, position / hidden_height)
            self._scroll_to(value, PICKER_SET_SETTLE_SECONDS)
            span = self._set_span(set_name)
            try:
                buttons = self._visible_buttons()
            except ProKaTalkError:
                return []  # not drawn yet after the short settle: the whole list is read instead
            for place, button in buttons.items():
                if place[0] == set_name:
                    seen[place] = (str(read_attribute(button, "AXDescription") or ""), value)
            is_read_to_its_end = span is not None and position + view[3] >= span[0] + span[1]
            if is_read_to_its_end or value >= 1.0:
                break
            # A set met below its top is read from the top
            position = span[0] if span and not seen else position + step
        order = sorted(seen, key=lambda place: (place[1], place[2]))
        self._positions = [(*place, *seen[place]) for place in order]
        return [(entry[0], entry[3]) for entry in self._positions]

    def list_reactions(self) -> list[tuple[str, str]]:
        seen: dict[tuple, tuple[str, float]] = {}
        position = 0.0
        for _step in range(PICKER_SCROLL_STEP_LIMIT):
            content, view = frame_of(children_of(self._scroll_area())[0]), frame_of(self._scroll_area())
            if content is None or view is None:
                raise self._changed()
            hidden_height = max(content[3] - view[3], 1)
            value = min(1.0, position / hidden_height)
            self._scroll_to(value)
            for place, button in self._visible_buttons().items():
                seen[place] = (str(read_attribute(button, "AXDescription") or ""), value)
            if value >= 1.0:
                # Rows that loaded at the end make the list longer: go on until it stops growing
                grown = frame_of(children_of(self._scroll_area())[0])
                if grown is None or grown[3] <= content[3]:
                    break
            position += max(view[3] - PICKER_SCROLL_OVERLAP, 1)
        else:
            raise _refused("reaction_list_incomplete", "The reaction list did not reach its end")
        order = sorted(seen, key=lambda place: (place[1], place[2]))
        self._positions = [(*place, *seen[place]) for place in order]
        return [(entry[0], entry[3]) for entry in self._positions]

    def press_reaction(self, index: int, should_still_press) -> None:
        set_name, top, left, description, scroll_value = self._positions[index]
        self._scroll_to(scroll_value, PICKER_SET_SETTLE_SECONDS)
        def shows_wanted(button) -> bool:
            return read_attribute(button, "AXDescription") == description

        def find_wanted():
            try:
                button = self._visible_buttons().get((set_name, top, left))
            except ProKaTalkError:
                return None  # still drawing
            return button if button is not None and shows_wanted(button) else None

        button = wait_until(find_wanted, PICKER_WAIT_SECONDS)
        if button is None:
            raise self._moved_in_list()
        if read_attribute(button, "AXEnabled") is False:
            raise _refused("reaction_locked", "This reaction is locked on this account", "Ask the user for another reaction")
        # Last look: the row may have moved while the picker was open
        cell = find_message_cell(self._history_area, self._history, self._target_index, self._minimum_rows)
        if cell != self._cell or not should_still_press():
            raise _refused("reaction_target_moved", "The message, its reactions or the settings changed while choosing")
        # A late redraw can put another reaction on the same button
        if not shows_wanted(button):
            raise self._moved_in_list()
        if not press(button):
            raise _refused("reaction_not_pressed", "The reaction could not be pressed")

    @staticmethod
    def _moved_in_list() -> ProKaTalkError:
        """A code that is tried again: nothing was pressed"""
        return _refused("reaction_target_moved", "The reaction list moved while choosing")


def _close_menu_and_picker(window, cell, opener: threading.Thread, quiet_seconds: float) -> bool:
    """Cancel whatever shows up until nothing has for a while; False when something stays open"""
    started_at = quiet_since = time.monotonic()
    while True:
        leftovers = [e for e in (find_child(cell, "AXMenu"), _find_picker(window, cell)) if e is not None]
        for element in leftovers:
            HIServices.AXUIElementPerformAction(element, "AXCancel")
        now = time.monotonic()
        if leftovers or opener.is_alive():
            quiet_since = now
        if now - quiet_since >= quiet_seconds:
            return True
        if now - started_at >= CLOSE_LIMIT_SECONDS:
            return False
        time.sleep(CLOSE_POLL_SECONDS)


@contextmanager
def open_reaction_picker(window, history_area, history: list[MessageLine], target_index: int, is_room_unproven: bool):
    minimum_rows = MINIMUM_PROOF_ROWS if is_room_unproven else 0
    checked_texts = {line.text for line in history[-max(MINIMUM_PROOF_ROWS, len(history) - target_index) :]}
    cell = None
    if not is_room_unproven or len(checked_texts) >= MINIMUM_PROOF_TEXTS:
        wait_seconds = UNPROVEN_ROWS_WAIT_SECONDS if is_room_unproven else MENU_WAIT_SECONDS
        cell = wait_until(lambda: find_message_cell(history_area, history, target_index, minimum_rows), wait_seconds)
    if cell is not None and scroll_into_view(history_area, cell):
        cell = find_message_cell(history_area, history, target_index, minimum_rows)
    if cell is None and is_room_unproven:
        raise _refused(
            "title_proof_too_weak",
            f"The window named by --title is not proven to be this chat: it takes {MINIMUM_PROOF_ROWS} matching "
            f"text rows with {MINIMUM_PROOF_TEXTS} different texts",
            "Ask the user to add this reaction in KakaoTalk",
        )
    if cell is None:
        raise _refused(
            "reaction_target_uncertain",
            "The message could not be told apart on screen (not loaded, or the rows do not match the database)",
            "Run read again and check the log_id; an old message cannot be given a reaction",
        )
    if find_child(cell, "AXMenu") is not None or _find_picker(window, cell) is not None:
        raise _refused("reaction_popover_already_open", "A menu or popover is already open here", "Close it, then run again")
    # AXShowMenu may not return while the menu is open, so it runs beside the reader
    opener = threading.Thread(target=HIServices.AXUIElementPerformAction, args=(cell, "AXShowMenu"), daemon=True)
    try:
        opener.start()
        _choose_reaction_item(cell)
        popover = wait_until(lambda: _find_picker(window, cell), PICKER_WAIT_SECONDS)
        if popover is None:
            raise _refused("reaction_picker_not_opened", "The reaction picker did not appear")
        yield MacosReactionPicker(popover, history_area, history, target_index, cell, minimum_rows)
    except BaseException as error:
        is_closed = _close_menu_and_picker(window, cell, opener, LATE_QUIET_SECONDS)
        if not is_closed and isinstance(error, ProKaTalkError):
            error.next_steps.append("A menu or picker is still open in KakaoTalk: ask the user to close it")
        raise
    else:
        _close_menu_and_picker(window, cell, opener, CLOSE_QUIET_SECONDS)
