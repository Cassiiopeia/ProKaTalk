"""One room's row, read from the chat list window's own picture: nothing is pressed, opened or saved.

Only the title of each shown row is recognised, to find the wanted one. Previews are never read."""

import ctypes
import hashlib
import threading

from PIL import Image, ImageChops, ImageFilter, ImageOps

from pro_katalk.core.room_name_matching import reduce_to_exact_title
from pro_katalk.platform.chat_row_watcher import RowLook
from pro_katalk.platform.windows import screen_elements, user_session
from pro_katalk.platform.windows.app_health import AppHealth
from pro_katalk.platform.windows.chat_window import find_chat_window
from pro_katalk.platform.windows.picture_text import PictureReader
from pro_katalk.platform.windows.room_opening import is_locked_or_logged_out
from pro_katalk.platform.windows.win32_room_desktop import Win32RoomDesktop

ROOM_LIST_TITLE = "ChatRoomListCtrl"
SEARCH_LIST_TITLE = "SearchListCtrl"
LOCK_VIEW_CLASS_NAME = "EVA_ChildWindow_Dblclk"
LOCK_VIEW_TITLE = "LockModeView"
# All in pixels at 100% scale, from the list's left, top or right edge. Colours are never fixed: every mark is
# told from the background beside it, so another theme or a highlighted row reads the same way
ROW_MARGIN = 4
AVATAR_LEFT, AVATAR_RIGHT, AVATAR_SMALLEST = 18, 66, 40
TITLE_LEFT, TITLE_RIGHT_GAP, TITLE_HEIGHT = 76, 84, 23
# The scroll bar's column keeps its colour when a row is highlighted, and would read as a mark: stay left of it
TIME_WIDTH, MARK_WIDTH, EDGE_GAP, MARK_EXTRA_HEIGHT = 80, 62, 16, 4
# The first filter chip ("all"), above the list: left, right, top and bottom as distances up and right from the list
ALL_CHIP = (22, 62, 30, 12)
# How different from the background a pixel is before it counts, out of 255
# The mark of a muted room is faint, so marks count from a small difference on
ROW_CONTRAST, MARK_CONTRAST, TIME_CONTRAST = 14, 12, 50
# Tried on drawn titles: a margin around the crop and this size read Korean titles best
TITLE_ENLARGEMENT, TITLE_MARGIN = 4, 12
CAPTURE_TIMEOUT_SECONDS = 5.0


def _differences(picture: Image.Image, background: tuple, contrast: int) -> Image.Image:
    red, green, blue = ImageChops.difference(picture, Image.new("RGB", picture.size, background)).split()
    strongest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return strongest.point(lambda value: 255 if value > contrast else 0)


def _digest(picture: Image.Image) -> str:
    return hashlib.sha256(picture.tobytes()).hexdigest()


def _find_rows(picture: Image.Image, box: tuple, scale: float) -> list[tuple[int, int]]:
    """(top, bottom) of every whole avatar in the list. Each line is compared with its own left margin"""
    left, top, _, bottom = box
    filled = []
    for y in range(top, bottom):
        background = picture.getpixel((left + round(ROW_MARGIN * scale), y))
        line = picture.crop((left + round(AVATAR_LEFT * scale), y, left + round(AVATAR_RIGHT * scale), y + 1))
        filled.append(_differences(line, background, ROW_CONTRAST).histogram()[255] > 6 * scale)
    rows, start = [], None
    for y, is_filled in enumerate([*filled, False]):
        if is_filled and start is None:
            start = y
        elif not is_filled and start is not None:
            if y - start >= AVATAR_SMALLEST * scale:
                rows.append((top + start, top + y))
            start = None
    return rows


def _mark_of(area: Image.Image, background: tuple, scale: float) -> str | None:
    """A filled mark of any colour: thin letter strokes vanish when eroded, the unread mark does not"""
    shape = _differences(area, background, MARK_CONTRAST)
    is_filled = shape.filter(ImageFilter.MinFilter(3)).histogram()[255] > 30 * scale * scale
    return _digest(shape) if is_filled else None


class _ReaderSilent(Exception):
    """Text recognition gave no answer: the other titles are not tried in this look"""


class WindowsChatRowWatcher:
    def __init__(self, title: str):
        self.title = title
        self.wanted = reduce_to_exact_title(title)
        self.health = AppHealth()
        self.capture: threading.Thread | None = None
        self.desktop = Win32RoomDesktop()
        self.reader = PictureReader()
        self.read_titles: dict[str, str] = {}

    def close(self) -> None:
        self.reader.close()

    def _title_key(self, picture: Image.Image) -> str:
        """Recognised once per picture: the list rarely changes between two looks"""
        digest = _digest(picture)
        if digest not in self.read_titles:
            framed = ImageOps.expand(picture, TITLE_MARGIN, picture.getpixel((0, 0)))
            enlarged = framed.resize(
                (framed.width * TITLE_ENLARGEMENT, framed.height * TITLE_ENLARGEMENT), Image.Resampling.LANCZOS
            )
            answer = self.reader.read(enlarged)
            if answer is None:
                raise _ReaderSilent
            words = reduce_to_exact_title(answer)
            if not words:  # not read this time: tried again at the next look
                return ""
            self.read_titles[digest] = words
        return self.read_titles[digest]

    def _capture(self, main_window: int) -> Image.Image | None:
        """None when the window does not draw itself in time; no second try while the first still waits"""
        if self.capture is not None and self.capture.is_alive():
            return None
        drawn: list[Image.Image] = []
        self.capture = threading.Thread(target=lambda: drawn.append(self.desktop.capture_window(main_window)), daemon=True)
        self.capture.start()
        self.capture.join(CAPTURE_TIMEOUT_SECONDS)
        return drawn[0] if drawn else None

    def _find_shown_list(self, main_window: int) -> tuple[int | None, str | None]:
        """(room list control, or why there is none)"""
        desktop = self.desktop
        locks = desktop.list_child_controls(main_window, LOCK_VIEW_CLASS_NAME)
        if any(desktop.window_title(handle).startswith(LOCK_VIEW_TITLE) for handle in locks):
            return None, "kakaotalk_locked_or_logged_out"
        titles = {
            desktop.window_title(handle).split("_")[0]: handle
            for handle in desktop.list_child_controls(main_window, screen_elements.LIST_CONTROL_CLASS_NAME)
        }
        if SEARCH_LIST_TITLE in titles:
            return None, "search_open_in_chat_list"
        return (titles[ROOM_LIST_TITLE], None) if ROOM_LIST_TITLE in titles else (None, "chat_tab_not_shown")

    def look(self) -> RowLook:
        desktop = self.desktop
        if user_session.is_screen_locked():
            return RowLook("screen_locked")
        if is_locked_or_logged_out(desktop):
            return RowLook("kakaotalk_locked_or_logged_out")
        main_window = next((
            handle for handle in desktop.list_kakaotalk_windows()
            if desktop.window_title(handle) == screen_elements.MAIN_WINDOW_TITLE
            and desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME
        ), None)
        if main_window is None:
            return RowLook("chat_list_window_not_on_screen")
        if ctypes.windll.user32.IsIconic(main_window):
            return RowLook("chat_list_window_minimized")
        # An open room marks what arrives as read, so its row never gets a mark
        if find_chat_window(desktop, self.title) is not None:
            return RowLook("room_window_open")
        problem = self.health.problem(main_window)
        if problem:
            return RowLook(problem)
        control, reason = self._find_shown_list(main_window)
        if control is None:
            return RowLook(reason)
        try:
            return self._look_at_list(main_window, control)
        except _ReaderSilent:
            return RowLook("text_recognition_not_answering")

    def _look_at_list(self, main_window: int, control: int) -> RowLook:
        desktop, scale = self.desktop, self.desktop.scale(main_window)
        picture = self._capture(main_window)
        if picture is None:
            return RowLook("kakaotalk_not_responding")
        box = desktop.control_box(main_window, control)
        left, top, right, _ = box

        def at(pixels: int) -> int:
            return round(pixels * scale)

        chip_left, chip_right, chip_top, chip_bottom = ALL_CHIP
        chip = picture.crop((left + at(chip_left), top - at(chip_top), left + at(chip_right), top - at(chip_bottom)))
        beside = picture.getpixel((left + at(ROW_MARGIN), top - 2))
        # The chosen chip is filled; with another one chosen the list leaves rooms out
        if _differences(chip, beside, ROW_CONTRAST).histogram()[255] < 0.5 * chip.width * chip.height:
            return RowLook("chat_list_filtered")
        rows = _find_rows(picture, box, scale)
        if not rows:
            return RowLook("chat_list_not_recognised")
        found = [
            (row_top, row_bottom) for row_top, row_bottom in rows
            if self._title_key(picture.crop(
                (left + at(TITLE_LEFT), row_top, right - at(TITLE_RIGHT_GAP), row_top + at(TITLE_HEIGHT))
            )) == self.wanted
        ]
        if len(found) != 1:
            return RowLook("two_rooms_with_this_title" if found else "row_not_shown_or_title_not_read")
        row_top, row_bottom = found[0]
        background = picture.getpixel((left + at(ROW_MARGIN), row_top))
        time_area = picture.crop((right - at(TIME_WIDTH), row_top, right - at(EDGE_GAP), row_top + at(TITLE_HEIGHT)))
        mark_area = picture.crop(
            (right - at(MARK_WIDTH), row_top + at(TITLE_HEIGHT), right - at(EDGE_GAP), row_bottom + at(MARK_EXTRA_HEIGHT))
        )
        return RowLook(
            unread_mark=_mark_of(mark_area, background, scale),
            time_mark=_digest(_differences(time_area, background, TIME_CONTRAST)),
        )
