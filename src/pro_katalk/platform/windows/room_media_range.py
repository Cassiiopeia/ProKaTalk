"""One stretch of the drawer's photo list in one opening: scroll there once and put the items on a numbered contact sheet.

The drawer has no readable items, so thumbnails are found in its picture and placed on a grid counted from the newest item.
Positions are an estimate: date headers or a gap in the grid shift them.
"""

import math
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.room_archive import MediaDownload, MediaRange
from pro_katalk.platform.windows import room_drawer, screen_elements

SCROLL_SETTLE_SECONDS = 0.8
# A key tap shorter than this can slip between two looks at the keyboard
PERSON_CHECK_SECONDS = 0.02
NOTCHES_PER_CHECK = 20
# The list's left margin, which never holds a thumbnail, at 100% scale
BACKGROUND_STRIP_PIXELS = 20
# Smallest thumbnail side at 100% scale; text lines such as headers are lower than this
MINIMUM_ITEM_PIXELS = 60
BACKGROUND_TOLERANCE = 8
SHEET_COLUMNS = 4
SHEET_CELL_PIXELS = 220
SHEET_LABEL_PIXELS = 20


@dataclass(frozen=True)
class _Grid:
    first_left: int
    first_top: int
    pitch_x: int
    pitch_y: int
    columns: int


def _runs(mask: Image.Image, is_vertical: bool) -> list[tuple[int, int]]:
    """Stretches of rows (vertical) or columns that hold anything but background"""
    length = mask.height if is_vertical else mask.width
    runs, start = [], None
    for position in range(length + 1):
        box = (0, position, mask.width, position + 1) if is_vertical else (position, 0, position + 1, mask.height)
        is_filled = position < length and mask.crop(box).getbbox() is not None
        if is_filled and start is None:
            start = position
        elif not is_filled and start is not None:
            runs.append((start, position))
            start = None
    return runs


def find_thumbnails(content: Image.Image, scale: float, is_list_end: bool = False) -> list[tuple[int, int, int, int]]:
    """Boxes of the whole thumbnails, row by row; rows cut off at an edge are left out.

    is_list_end: the list scrolls no further, where its last row stays partly under the bar below and is kept
    """
    # Not the most common colour of the whole picture: thumbnails of one plain colour can outnumber the background
    margin = content.crop((0, 0, round(BACKGROUND_STRIP_PIXELS * scale), content.height))
    background = max(margin.getcolors(margin.width * margin.height), key=lambda entry: entry[0])[1]
    difference = ImageChops.difference(content, Image.new("RGB", content.size, background)).convert("L")
    mask = difference.point(lambda value: 255 if value > BACKGROUND_TOLERANCE else 0)
    minimum = MINIMUM_ITEM_PIXELS * scale
    boxes = []
    for top, bottom in _runs(mask, is_vertical=True):
        band = mask.crop((0, top, mask.width, bottom))
        boxes += [(left, top, right, bottom) for left, right in _runs(band, is_vertical=False) if right - left >= minimum]
    tallest = max((box[3] - box[1] for box in boxes if box[3] - box[1] >= minimum), default=0)
    return [
        box
        for box in boxes
        if tallest
        and (box[3] - box[1] >= tallest * 0.95 or (is_list_end and box[3] == content.height and box[3] - box[1] >= minimum))
    ]


def _measure_grid(boxes: list[tuple[int, int, int, int]]) -> _Grid:
    lefts = sorted({box[0] for box in boxes})
    tops = sorted({box[1] for box in boxes})
    side_x, side_y = boxes[0][2] - boxes[0][0], boxes[0][3] - boxes[0][1]
    pitch_x = lefts[1] - lefts[0] if len(lefts) > 1 else side_x
    pitch_y = tops[1] - tops[0] if len(tops) > 1 else side_y
    return _Grid(lefts[0], tops[0], pitch_x, pitch_y, len(lefts))


def _measure_shift(before: Image.Image, after: Image.Image, limit: int) -> int:
    """How many pixels, below limit, the content moved up between the two pictures.

    A limit under one row keeps rows of identical thumbnails from matching one row off.
    """
    old, new = before.convert("L"), after.convert("L")
    width, height = old.size

    def mismatch(shift: int) -> float:
        overlap = ImageChops.difference(old.crop((0, shift, width, height)), new.crop((0, 0, width, height - shift)))
        return ImageStat.Stat(overlap).mean[0]

    return min(range(min(limit, height // 2)), key=mismatch)


class _StoppedByUser(Exception):
    pass


class _SelectionKept(Exception):
    """Downloading on would take the ticked items again, so the walk ends with what has arrived"""


class _Drawer:
    def __init__(self, desktop, handle: int, cursor: tuple[int, int]):
        """cursor: where the mouse was before the drawer was opened, so that a move during the opening counts"""
        self.desktop = desktop
        self.handle = handle
        self.scale = desktop.scale(handle)
        self.notches = 0
        self.stops = 0
        self.is_stopped = False
        self.cursor = cursor
        # Read now, which clears the drawer shortcut's own key presses
        desktop.has_new_key_press()

    def check_person(self) -> None:
        if self.desktop.cursor_position() != self.cursor or self.desktop.has_new_key_press():
            raise _StoppedByUser

    def capture(self) -> Image.Image:
        """The item area only: the list of other rooms, the tabs, the download bar and the scroll bar stay out.

        A scroll bar in the picture would join the rows beside it into one tall thumbnail.
        """
        width, height = self.desktop.window_size(self.handle)
        box = (
            round(screen_elements.DRAWER_CONTENT_LEFT * self.scale),
            round(screen_elements.DRAWER_ITEMS_TOP * self.scale),
            width - round(screen_elements.DRAWER_SCROLL_BAR_WIDTH * self.scale),
            height - round(screen_elements.DRAWER_BOTTOM_BAR_HEIGHT * self.scale),
        )
        self.stops += 1
        return self.desktop.capture_window(self.handle).convert("RGB").crop(box)

    def scroll(self, notches: int) -> Image.Image:
        # A long jump goes in pieces, so that the person can stop it
        for done in range(0, notches, NOTCHES_PER_CHECK):
            self.check_person()
            self.desktop.post_wheel(self.handle, -min(NOTCHES_PER_CHECK, notches - done))
        self.notches += notches
        settled_at = time.monotonic() + SCROLL_SETTLE_SECONDS
        while time.monotonic() < settled_at:
            self.check_person()
            time.sleep(PERSON_CHECK_SECONDS)
        return self.capture()


def _collect(
    content: Image.Image, scale: float, grid: _Grid, scrolled: float, found: dict, is_list_end: bool = False
) -> dict[int, tuple]:
    """Every whole thumbnail gets its index counted from the newest item; returns where each is on this picture"""
    visible = {}
    for box in find_thumbnails(content, scale, is_list_end):
        row = round((box[1] + scrolled - grid.first_top) / grid.pitch_y)
        column = round((box[0] - grid.first_left) / grid.pitch_x)
        visible[row * grid.columns + column] = box
        found.setdefault(row * grid.columns + column, content.crop(box))
    return visible


def gather_items(drawer: _Drawer, newer_count: int, wanted_count: int, on_picture=lambda visible: None) -> dict[int, Image.Image]:
    """The items seen on the way to the wanted ones; stops early once the person uses the mouse or keyboard"""
    found: dict[int, Image.Image] = {}
    try:
        _walk_to_items(drawer, newer_count, wanted_count, on_picture, found)
    except _StoppedByUser:
        drawer.is_stopped = True
    except _SelectionKept:
        pass
    return found


def _walk_to_items(drawer: _Drawer, newer_count: int, wanted_count: int, on_picture, found: dict) -> None:
    # on_picture: called with the items on screen while the drawer still shows them
    """Top picture > one notch to measure the scroll step > one jump to a page above the first wanted row >
    one notch at a time, measuring every step against the picture before, until all are seen"""
    content = drawer.capture()
    boxes = find_thumbnails(content, drawer.scale)
    if not boxes:
        raise ProKaTalkError("media_not_available", "No thumbnail was found in the drawer", ['pro-katalk media "<room>"'])
    grid = _measure_grid(boxes)
    on_picture(_collect(content, drawer.scale, grid, 0, found))
    wanted = range(newer_count, newer_count + wanted_count)
    if all(index in found for index in wanted):
        return
    previous = drawer.scroll(1)
    pixels_per_notch = _measure_shift(content, previous, content.height // 2)
    if pixels_per_notch <= 0:
        on_picture(_collect(content, drawer.scale, grid, 0, found, is_list_end=True))
        return  # the list does not scroll: everything is on the first picture
    scrolled = pixels_per_notch
    on_picture(_collect(previous, drawer.scale, grid, scrolled, found))
    # A page short of the row: a jump past the end of the list stops there, and then its distance is unknown
    first_row_pixels = (wanted.start // grid.columns) * grid.pitch_y
    jump = math.floor((first_row_pixels - content.height) / pixels_per_notch) - drawer.notches
    if jump > 0:
        previous = drawer.scroll(jump)
        scrolled += jump * pixels_per_notch
        on_picture(_collect(previous, drawer.scale, grid, scrolled, found))
    # Enough notches for the wanted rows and a page on each side, so that an unseen item cannot walk the whole drawer
    rows_pixels = (wanted_count // grid.columns + 2) * grid.pitch_y + 2 * content.height
    last_stop = drawer.stops + math.ceil(rows_pixels / pixels_per_notch)
    # The last step before the end is shorter than a notch, so the step is measured, never assumed
    limit = min(pixels_per_notch + pixels_per_notch // 10 + 1, grid.pitch_y)
    while not all(index in found for index in wanted) and drawer.stops < last_stop:
        content = drawer.scroll(1)
        shift = _measure_shift(previous, content, limit)
        if shift == 0:
            on_picture(_collect(content, drawer.scale, grid, scrolled, found, is_list_end=True))
            break
        scrolled += shift
        on_picture(_collect(content, drawer.scale, grid, scrolled, found))
        previous = content


def draw_contact_sheet(pictures: list[Image.Image], labels: list[str], destination: Path) -> None:
    # labels: already numbered
    rows = math.ceil(len(pictures) / SHEET_COLUMNS)
    cell_height = SHEET_CELL_PIXELS + SHEET_LABEL_PIXELS
    sheet = Image.new("RGB", (SHEET_COLUMNS * SHEET_CELL_PIXELS, rows * cell_height), "white")
    draw = ImageDraw.Draw(sheet)
    for position, (picture, label) in enumerate(zip(pictures, labels, strict=True)):
        left, top = (position % SHEET_COLUMNS) * SHEET_CELL_PIXELS, (position // SHEET_COLUMNS) * cell_height
        thumbnail = picture.copy()
        thumbnail.thumbnail((SHEET_CELL_PIXELS - 4, SHEET_CELL_PIXELS - 4))
        draw.text((left + 4, top + 4), label, fill="black")
        sheet.paste(thumbnail, (left + 2, top + SHEET_LABEL_PIXELS))
    sheet.save(destination)


def build_media_range(
    desktop, drawer_handle: int, cursor: tuple[int, int], newer_count: int, labels: list[str], destination: Path
) -> MediaRange:
    """labels: one per wanted item, newest first; the sheet keeps that order"""
    drawer = _Drawer(desktop, drawer_handle, cursor)
    found = gather_items(drawer, newer_count, len(labels))
    seen = [offset for offset in range(len(labels)) if newer_count + offset in found]
    if not seen and drawer.is_stopped:
        return MediaRange(offsets=[], stops=drawer.stops, is_stopped=True)
    if not seen:
        raise ProKaTalkError("media_not_available", "The drawer did not reach that date", ["It may not keep items that old"])
    draw_contact_sheet(
        [found[newer_count + offset] for offset in seen], [f"{offset + 1}  {labels[offset]}" for offset in seen], destination
    )
    return MediaRange(offsets=seen, stops=drawer.stops, is_stopped=drawer.is_stopped)


def download_range_items(
    desktop,
    drawer_handle: int,
    cursor: tuple[int, int],
    newer_count: int,
    file_counts: dict[int, int],
    received_folder: Path,
) -> MediaDownload:
    """Scroll there once; on each picture select the wanted items, download them, and unselect"""
    drawer = _Drawer(desktop, drawer_handle, cursor)
    remaining = {newer_count + offset for offset in file_counts}
    files: list[Path] = []
    items_top = round(screen_elements.DRAWER_ITEMS_TOP * drawer.scale)
    circle_x, circle_y = (round(value * drawer.scale) for value in screen_elements.DRAWER_CHECK_CIRCLE_OFFSET)

    def download_visible(visible: dict[int, tuple]) -> None:
        shown = {index: box for index, box in visible.items() if index in remaining}
        points = [(box[0] + circle_x, box[1] + circle_y + items_top) for box in shown.values()]
        if not points:
            return
        drawer.check_person()
        expected_count = sum(file_counts[index - newer_count] for index in shown)
        files.extend(room_drawer.download_items(desktop, drawer.handle, points, received_folder, expected_count))
        remaining.difference_update(shown)
        if remaining:
            try:
                room_drawer.clear_selection(desktop, drawer.handle, points)
            except ProKaTalkError as error:
                raise _SelectionKept from error

    first = min(remaining)
    gather_items(drawer, first, max(remaining) - first + 1, download_visible)
    if remaining and not files and not drawer.is_stopped:
        raise ProKaTalkError("media_not_saved", "The drawer did not reach those items", ["Run media --date again"])
    return MediaDownload(files=files, is_stopped=drawer.is_stopped)
