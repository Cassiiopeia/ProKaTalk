"""One room's row, read from the chat list window's own picture: nothing is pressed, opened or saved.

Only the title of each shown row is recognised, to find the wanted one. Previews are never read."""

import ctypes
import hashlib
import threading

from PIL import Image, ImageChops, ImageFilter, ImageOps

from pro_katalk.core.room_name_matching import has_look_alikes, reduce_to_exact_title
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
TIME_WIDTH, MARK_WIDTH, EDGE_GAP, MARK_EXTRA_HEIGHT = 80, 62, 6, 4
# The list's scroll bar. Its column keeps its colour when a row is highlighted, so nothing right of its left edge is
# looked at; its place is asked from the window, shown or not
SCROLL_BAR_CLASS_NAME = "_EVA_CustomScrollCtrl"
# The first filter chip ("all"), above the list: left, right, top and bottom as distances up and right from the list
ALL_CHIP = (22, 62, 30, 12)
# How different from the background a pixel is before it counts, out of 255
# The mark of a muted room is faint, so marks count from a small difference on
ROW_CONTRAST, MARK_CONTRAST = 14, 8
# How close to the mark's own colour a pixel is to count as painted by the mark alone
MARK_COLOUR_TOLERANCE = 4
# How far from the mark's colour towards the white of its digits a pixel counts as digit. Not one half, where
# rounding decides, so the same count gives the same shape on any colour of mark
DIGIT_SHARE, DIGIT_SMALLEST_CONTRAST = 0.45, 8
# Tried on drawn titles: a margin around the crop and this size read Korean titles best
TITLE_ENLARGEMENT, TITLE_MARGIN = 4, 12
# A title read as nothing, mostly a name of one or two letters, is read again cut to its ink and written twice
INK_CONTRAST, SMALLEST_GAP = 40, 8
# A title still blank is read a third time the same way, in grey and larger
THIRD_ENLARGEMENT = 6
# The recognition adds and drops spaces. A blank run this wide, as a share of the title's height, may be a space: a name
# with more spaces than the picture has such runs is not this title
SPACE_SHARE = 0.12
# Such a second reading is taken only as one word without anything easily mistaken in it
CAPTURE_TIMEOUT_SECONDS = 5.0


def _differences(picture: Image.Image, background: tuple, contrast: int) -> Image.Image:
    red, green, blue = ImageChops.difference(picture, Image.new("RGB", picture.size, background)).split()
    strongest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return strongest.point(lambda value: 255 if value > contrast else 0)


def _digest(picture: Image.Image) -> str:
    return hashlib.sha256(picture.tobytes()).hexdigest()[:16]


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
    """A filled mark of any colour: thin letter strokes vanish when eroded, the unread mark does not.

    The value is the shape of the digits inside it, not their colours: the app paints the same count orange or
    pink, and on plain or highlighted rows"""
    solid = _differences(area, background, MARK_CONTRAST).filter(ImageFilter.MinFilter(3))
    if solid.histogram()[255] <= 30 * scale * scale:
        return None
    painted = Image.composite(area, Image.new("RGB", area.size, background), solid).getcolors(area.width * area.height)
    colour = max((count, value) for count, value in painted if value != background)[1]
    own = _differences(area, colour, MARK_COLOUR_TOLERANCE).point(lambda value: 255 - value)
    box = own.filter(ImageFilter.MinFilter(3)).getbbox()
    if box is None:
        return _digest(solid)
    left, top, right, bottom = box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1
    height = bottom - top
    # Inside the round ends, where no pixel is mixed with the row behind
    inside = area.crop((left + height // 4, top + height // 8, right - height // 4, bottom - height // 8))
    return _digits_of(inside, colour)


def _digits_of(inside: Image.Image, colour: tuple) -> str:
    channel = min(range(3), key=colour.__getitem__)  # where a white digit stands out most
    band = inside.getchannel(channel)
    low, high = colour[channel], band.getextrema()[1]
    if high - low < DIGIT_SMALLEST_CONTRAST:
        return _digest(Image.new("L", inside.size))
    return _digest(band.point(lambda value: 255 if value >= low + DIGIT_SHARE * (high - low) else 0))


def _time_value(words: str) -> str:
    """Only letters and digits count: the spacing and punctuation read differ with the row's background"""
    return hashlib.sha256("".join(character for character in words if character.isalnum()).encode("utf-8")).hexdigest()[:16]


def _count_spaces(picture: Image.Image) -> int:
    """How many blank runs inside the title are wide enough to be a space"""
    ink = _differences(picture, picture.getpixel((picture.width - 1, 0)), INK_CONTRAST)
    box = ink.getbbox()
    if box is None:
        return 0
    spaces = blank = 0
    for has_ink in ink.crop(box).getprojection()[0]:
        if has_ink:
            spaces += blank >= SPACE_SHARE * picture.height
            blank = 0
        else:
            blank += 1
    return spaces


def _dark_on_light(picture: Image.Image) -> Image.Image:
    grey = picture.convert("L")
    if grey.getpixel((grey.width - 1, 0)) < 128:
        grey = ImageOps.invert(grey)
    return grey.convert("RGB")


def _written_twice(picture: Image.Image) -> Image.Image | None:
    background = picture.getpixel((picture.width - 1, 0))
    box = _differences(picture, background, INK_CONTRAST).getbbox()
    if box is None:
        return None
    ink = picture.crop(box)
    gap = max(SMALLEST_GAP, ink.height)
    twice = Image.new("RGB", (ink.width * 2 + gap, ink.height), background)
    twice.paste(ink, (0, 0))
    twice.paste(ink, (ink.width + gap, 0))
    return twice


def _word_read_twice(reading: str) -> str:
    """The title, only when both copies read as the same single word with nothing easily mistaken in it"""
    words = reading.split()
    if len(words) != 2 or words[0] != words[1] or has_look_alikes(words[0]):
        return ""
    return words[0]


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
        self.read_words: dict[str, str] = {}

    def close(self) -> None:
        self.reader.close()

    def _title_key(self, picture: Image.Image) -> str:
        words = self._words(picture)
        if not words:
            twice = _written_twice(picture)
            words = _word_read_twice(self._words(twice)) if twice else ""
        if not words:
            twice = _written_twice(_dark_on_light(picture))
            words = _word_read_twice(self._words(twice, THIRD_ENLARGEMENT, Image.Resampling.BICUBIC)) if twice else ""
        title = reduce_to_exact_title(words)
        # Only ever takes a match away: an icon after a title adds a run, so a name with fewer spaces is left to the letters
        if title == self.wanted and _count_spaces(picture) < len(self.wanted.split()) - 1:
            return ""
        return title

    def _words(
        self, picture: Image.Image, enlargement: int = TITLE_ENLARGEMENT, resampling=Image.Resampling.LANCZOS
    ) -> str:
        """Recognised once per picture: the list rarely changes between two looks"""
        digest = f"{_digest(picture)}x{enlargement}"
        if digest not in self.read_words:
            framed = ImageOps.expand(picture, TITLE_MARGIN, picture.getpixel((0, 0)))
            enlarged = framed.resize((framed.width * enlargement, framed.height * enlargement), resampling)
            answer = self.reader.read(enlarged)
            if answer is None:
                raise _ReaderSilent
            if not answer:  # not read this time: tried again at the next look
                return ""
            self.read_words[digest] = answer
        return self.read_words[digest]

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

    def _right_limit(self, main_window: int, box: tuple) -> int:
        _, top, right, _ = box
        for handle in self.desktop.list_child_controls(main_window, SCROLL_BAR_CLASS_NAME, visible_only=False):
            left, bar_top, bar_right, _ = self.desktop.control_box(main_window, handle)
            if (bar_top, bar_right) == (top, right) and left < right:
                return left
        return right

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
        end = min(right - at(EDGE_GAP), self._right_limit(main_window, box))
        time_area = picture.crop((right - at(TIME_WIDTH), row_top, end, row_top + at(TITLE_HEIGHT)))
        mark_area = picture.crop((right - at(MARK_WIDTH), row_top + at(TITLE_HEIGHT), end, row_bottom + at(MARK_EXTRA_HEIGHT)))
        return RowLook(
            unread_mark=_mark_of(mark_area, background, scale),
            time_mark=_time_value(self._words(time_area)),
        )
