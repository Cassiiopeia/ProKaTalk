"""The chat room drawer: a picture of a room's photos, videos or files, and the download of one of them."""

import ctypes
import os
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.room_archive import MEDIA_TAB_PHOTOS
from pro_katalk.platform.windows import screen_elements
from pro_katalk.platform.windows.chat_window import WindowsOpenedChat, has_window_size

DRAWER_WAIT_SECONDS = 10.0
DOWNLOAD_WAIT_SECONDS = 180.0
SETTLE_SECONDS = 1.5
POLL_SECONDS = 0.2
# Clicks without a pause between them leave only the last item selected
SELECTION_PAUSE_SECONDS = 0.2
SELECTION_ATTEMPTS = 3
WHEEL_NOTCHES_PER_PAGE = 3
CSIDL_DOCUMENTS = 5


def resolve_received_folder() -> Path:
    buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_DOCUMENTS, None, 0, buffer)
    return Path(buffer.value) / screen_elements.RECEIVED_FILES_FOLDER_NAME


def _list_drawers(desktop) -> list[int]:
    return [
        handle
        for handle in desktop.list_kakaotalk_windows()
        if desktop.window_title(handle) == screen_elements.DRAWER_WINDOW_TITLE
    ]


def _wait_for(find, timeout_seconds: float, code: str, summary: str):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        found = find()
        if found:
            return found
        time.sleep(POLL_SECONDS)
    raise ProKaTalkError(code, summary, ["Keep hands off the PC and run the command again"])


def open_drawer(desktop, window_handle: int, title: str, tab: str, page: int) -> int:
    """Always opened anew from the room's own window, so it shows that room with nothing selected."""
    for drawer in _list_drawers(desktop):
        desktop.close_window(drawer)
    _wait_for(lambda: not _list_drawers(desktop), DRAWER_WAIT_SECONDS, "media_not_available", "An old drawer did not close")
    WindowsOpenedChat(desktop, window_handle, title).focus_input()
    desktop.press_drawer_shortcut()
    drawer = _wait_for(lambda: _list_drawers(desktop), DRAWER_WAIT_SECONDS, "media_not_available", "The drawer did not open")[0]
    time.sleep(SETTLE_SECONDS)
    if tab == MEDIA_TAB_PHOTOS:
        scale = desktop.scale(drawer)
        desktop.post_click(drawer, *(round(value * scale) for value in screen_elements.DRAWER_PHOTOS_TAB_POINT))
        time.sleep(SETTLE_SECONDS)
    if page > 1:
        # The items are not a list control: the drawer window itself takes the wheel
        desktop.post_wheel(drawer, -WHEEL_NOTCHES_PER_PAGE * (page - 1))
        time.sleep(SETTLE_SECONDS)
    return drawer


def capture_drawer(desktop, drawer: int, destination: Path) -> None:
    width, height = desktop.window_size(drawer)
    content_left = round(screen_elements.DRAWER_CONTENT_LEFT * desktop.scale(drawer))
    desktop.capture_window(drawer).crop((content_left, 0, width, height)).save(destination)


def _list_files(folder: Path) -> set[str]:
    return set(os.listdir(folder)) if folder.is_dir() else set()


def download_item(desktop, drawer: int, x: int, y: int, received_folder: Path) -> list[Path]:
    """x and y are a point of the drawer picture. Returns the files the app wrote for it."""
    # How many files the item holds is not known here: only the save result window tells that all are there
    return _download(desktop, drawer, [(x, y)], received_folder, _click_items, expected_count=None)


def _click_items(desktop, drawer: int, points: list[tuple[int, int]]) -> None:
    content_left = round(screen_elements.DRAWER_CONTENT_LEFT * desktop.scale(drawer))
    for x, y in points:
        # The check circle is there only until the app notices that the real mouse is elsewhere, so the click is not held
        desktop.post_click(drawer, content_left + x, y, hold_seconds=0)
        time.sleep(SELECTION_PAUSE_SECONDS)


def _has_check_mark(picture: Image.Image, x: int, y: int, radius: int) -> bool:
    circle = picture.crop((x - radius, y - radius, x + radius, y + radius))
    yellow_count = sum(
        count
        for count, (red, green, blue) in circle.getcolors(circle.width * circle.height)
        if red > 230 and green > 200 and blue < 60
    )
    return yellow_count > circle.width * circle.height * 0.3


def measure_shift(before: Image.Image, after: Image.Image, limit: int) -> int:
    """How many pixels, below limit, the content moved up between the two pictures.

    A limit under one row keeps rows of identical thumbnails from matching one row off.
    """
    old, new = before.convert("L"), after.convert("L")
    width, height = old.size

    def mismatch(shift: int) -> float:
        overlap = ImageChops.difference(old.crop((0, shift, width, height)), new.crop((0, 0, width, height - shift)))
        return ImageStat.Stat(overlap).mean[0]

    return min(range(min(limit, height // 2)), key=mismatch)


def _capture_items(desktop, drawer: int) -> Image.Image:
    """The drawer between its tabs and the download bar"""
    scale = desktop.scale(drawer)
    width, height = desktop.window_size(drawer)
    top = round(screen_elements.DRAWER_ITEMS_TOP * scale)
    bottom = height - round(screen_elements.DRAWER_BOTTOM_BAR_HEIGHT * scale)
    left = round(screen_elements.DRAWER_CONTENT_LEFT * scale)
    right = width - round(screen_elements.DRAWER_SCROLL_BAR_WIDTH * scale)
    return desktop.capture_window(drawer).convert("RGB").crop((left, top, right, bottom))


def _tick_items(desktop, drawer: int, points: list[tuple[int, int]]) -> None:
    """points: check circles as the list is now; the picture decides which clicks were lost.
    A click on an item under the first tick's bar only scrolls it into view, so the move is measured every time."""
    scale = desktop.scale(drawer)
    content_left = round(screen_elements.DRAWER_CONTENT_LEFT * scale)
    radius = round(screen_elements.DRAWER_CHECK_CIRCLE_RADIUS * scale)
    # The list moves by no more than the bar's height, which is under one row of thumbnails
    limit = round(screen_elements.DRAWER_BOTTOM_BAR_HEIGHT * scale) + radius
    before = _capture_items(desktop, drawer)

    def locate_unticked(wanted: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Those without a check mark, at the height where the list has them now"""
        moved = measure_shift(before, _capture_items(desktop, drawer), limit)
        picture = desktop.capture_window(drawer).convert("RGB")
        return [(x, y - moved) for x, y in wanted if not _has_check_mark(picture, content_left + x, y - moved, radius)]

    for _ in range(SELECTION_ATTEMPTS):
        for point in points:
            _click_items(desktop, drawer, locate_unticked([point]))
        time.sleep(SELECTION_PAUSE_SECONDS)
        if not locate_unticked(points):
            return
    raise ProKaTalkError("media_not_saved", "The items could not be selected in the drawer", ["Run the command again"])


def clear_selection(desktop, drawer: int, points: list[tuple[int, int]]) -> None:
    """points: the check circles that were ticked. The picture has to show none of them ticked"""
    scale = desktop.scale(drawer)
    offset_x, offset_y = (round(value * scale) for value in screen_elements.DRAWER_CLEAR_SELECTION_OFFSET)
    content_left = round(screen_elements.DRAWER_CONTENT_LEFT * scale)
    radius = round(screen_elements.DRAWER_CHECK_CIRCLE_RADIUS * scale)
    for _ in range(SELECTION_ATTEMPTS):
        desktop.post_click(drawer, content_left + offset_x, desktop.window_size(drawer)[1] - offset_y)
        time.sleep(SELECTION_PAUSE_SECONDS)
        picture = desktop.capture_window(drawer).convert("RGB")
        if not any(_has_check_mark(picture, content_left + x, y, radius) for x, y in points):
            return
    raise ProKaTalkError("media_not_saved", "The selection in the drawer could not be cleared", ["Run the command again"])


def download_items(
    desktop, drawer: int, points: list[tuple[int, int]], received_folder: Path, expected_count: int
) -> list[Path]:
    """points: the check circles of the wanted items; expected_count: the files they hold by the history"""
    return _download(desktop, drawer, points, received_folder, _tick_items, expected_count)


def _download(
    desktop, drawer: int, points: list[tuple[int, int]], received_folder: Path, select, expected_count: int | None
) -> list[Path]:
    """Select the item at every point, then one press of the download button"""
    scale = desktop.scale(drawer)
    width, height = desktop.window_size(drawer)
    content_left = round(screen_elements.DRAWER_CONTENT_LEFT * scale)
    items_top = round(screen_elements.DRAWER_ITEMS_TOP * scale)
    items_bottom = height - round(screen_elements.DRAWER_BOTTOM_BAR_HEIGHT * scale)
    if not all(0 <= x < width - content_left and items_top <= y < items_bottom for x, y in points):
        raise ProKaTalkError("media_point_outside", "That point is not on an item", ["Take x and y from the media picture"])
    windows_before = set(desktop.list_kakaotalk_windows())
    files_before = _list_files(received_folder)
    select(desktop, drawer, points)
    time.sleep(SETTLE_SECONDS)
    offset_x, offset_y = (round(value * scale) for value in screen_elements.DRAWER_DOWNLOAD_OFFSET)
    desktop.post_click(drawer, width - offset_x, height - offset_y)
    new_names = _wait_for_download(desktop, windows_before, files_before, received_folder, expected_count)
    return [received_folder / name for name in new_names]


def _file_sizes(folder: Path, names: set[str]) -> dict[str, int]:
    return {name: (folder / name).stat().st_size for name in names}


def _is_save_result(desktop, handle: int) -> bool:
    return not desktop.window_title(handle) and has_window_size(desktop, handle, screen_elements.SAVE_RESULT_WINDOW_SIZE)


def _wait_for_download(
    desktop, windows_before: set, files_before: set[str], folder: Path, expected_count: int | None
) -> list[str]:
    """A new window alone proves nothing (a message popup is one too): wait for the save result window or every file"""
    deadline = time.monotonic() + DOWNLOAD_WAIT_SECONDS
    sizes: dict[str, int] = {}
    while True:
        time.sleep(SETTLE_SECONDS)
        new_windows = [handle for handle in desktop.list_kakaotalk_windows() if handle not in windows_before]
        if any(desktop.window_class(handle) == screen_elements.SAVE_DIALOG_CLASS_NAME for handle in new_windows):
            for handle in new_windows:
                desktop.close_window(handle)
            raise ProKaTalkError(
                "download_asks_for_a_folder",
                "KakaoTalk asks where to save each download, which is not supported",
                ["Ask the user to turn that setting off in KakaoTalk"],
            )
        previous_sizes, sizes = sizes, _file_sizes(folder, _list_files(folder) - files_before)
        has_all_files = expected_count is not None and new_windows and len(sizes) >= expected_count
        is_reported_done = sizes and any(_is_save_result(desktop, handle) for handle in new_windows)
        if (has_all_files or is_reported_done) and sizes == previous_sizes:
            for handle in new_windows:
                desktop.close_window(handle)
            return sorted(sizes)
        if time.monotonic() >= deadline:
            break
    if not sizes:
        raise ProKaTalkError("media_not_saved", "No new file appeared", ["The item may have expired; run media again"])
    raise ProKaTalkError(
        "media_incomplete",
        "The download did not finish; the files that arrived were left in KakaoTalk's received folder",
        ["Run media again, or take the files from that folder"],
        data={"arrived": sorted(sizes), "expected_count": expected_count},
    )
