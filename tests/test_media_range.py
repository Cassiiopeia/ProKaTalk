"""One day far down a long drawer is listed in one opening and few stops (made-up pictures)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, timedelta

from PIL import Image

from pro_katalk.platform.windows import room_drawer, room_media_range, screen_elements
from pro_katalk.platform.windows.room_archive import give_screen_back
from pro_katalk.services import room_reading

ITEM_COUNT = 700
COLUMNS = 3
SIDE = 100
PITCH = 108
NOTCH_PIXELS = 36
WINDOW = (screen_elements.DRAWER_CONTENT_LEFT + 340, screen_elements.DRAWER_ITEMS_TOP + 340 + 60)


def _color(index: int) -> tuple[int, int, int]:
    """A colour that says which item it is"""
    return (index % 250, index // 250 * 40, 120)


class FakeDrawerDesktop:
    def __init__(self, received_folder=None):
        self.scrolled = 0
        self.selected: set[int] = set()
        self.received_folder = received_folder
        self.result_windows: list[int] = []
        self.input_tick = 0
        self.is_person_typing_on_scroll = False

    def last_input_tick(self):
        return self.input_tick

    def list_kakaotalk_windows(self):
        return list(self.result_windows)

    def window_class(self, handle):
        return "result"

    def close_window(self, handle):
        self.result_windows.remove(handle)

    def post_click(self, handle, x, y):
        if (x, y) == tuple(size - offset for size, offset in zip(WINDOW, screen_elements.DRAWER_DOWNLOAD_OFFSET, strict=True)):
            for index in self.selected:
                (self.received_folder / f"{index}.jpg").write_bytes(b"x")
            self.result_windows.append(9)
            return
        column = (x - screen_elements.DRAWER_CONTENT_LEFT - 8) // PITCH
        row = (y - screen_elements.DRAWER_ITEMS_TOP - 8 + self.scrolled) // PITCH
        self.selected ^= {row * COLUMNS + column}

    def scale(self, handle):
        return 1.0

    def window_size(self, handle):
        return WINDOW

    def post_wheel(self, handle, notches):
        self.scrolled -= notches * NOTCH_PIXELS
        self.input_tick += self.is_person_typing_on_scroll

    def capture_window(self, handle):
        content = Image.new("RGB", (340, 340), "white")
        for index in range(ITEM_COUNT):
            left, top = 8 + (index % COLUMNS) * PITCH, 8 + index // COLUMNS * PITCH - self.scrolled
            if -SIDE < top < 340:
                content.paste(_color(index), (left, top, left + SIDE, top + SIDE))
        picture = Image.new("RGB", WINDOW, "white")
        picture.paste(content, (screen_elements.DRAWER_CONTENT_LEFT, screen_elements.DRAWER_ITEMS_TOP))
        return picture


def test_a_day_in_the_middle_of_700_items_takes_few_stops(monkeypatch):
    monkeypatch.setattr(room_media_range, "SCROLL_SETTLE_SECONDS", 0)
    drawer = room_media_range._Drawer(FakeDrawerDesktop(), 1)
    found = room_media_range.gather_items(drawer, newer_count=350, wanted_count=7)
    assert [found[index].getpixel((50, 50)) for index in range(350, 357)] == [_color(index) for index in range(350, 357)]
    assert drawer.stops <= 5


EXPORT_LINES = "--------------- {0.year}년 {0.month}월 {0.day}일 ---------------\n[Lee] [오후 1:00] {1}\n"


class HistoryArchive:
    """One photo message per day: the newest day first in the drawer"""

    calls: list = []

    def open_room(self, title):
        return False

    def export_history(self, title, destination):
        days = [date(2026, 1, 1) + timedelta(days=number) for number in range(5)]
        texts = ["사진", "사진 3장", "hello", "동영상", "사진 2장"]
        destination.write_text("".join(EXPORT_LINES.format(*pair) for pair in zip(days, texts, strict=True)), encoding="utf-8")

    def capture_media_range(self, title, newer_count, labels, destination):
        self.calls.append((newer_count, len(labels)))
        return room_media_range.MediaRange(offsets=list(range(len(labels))), stops=3)


class Provider:
    @contextmanager
    def connect(self):
        yield HistoryArchive()


def test_the_history_says_where_the_day_is_and_who_sent_it(tmp_path, monkeypatch):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    monkeypatch.setattr(room_reading, "select_room_archive_provider", Provider)
    result = room_reading.list_media_range("Team", "2026-01-02", "2026-01-03")
    # Newer than that day: two photos and one video
    assert HistoryArchive.calls == [(3, 3)]
    assert [(item["number"], item["time"], item["sender"]) for item in result.data["items"]] == [
        (1, "13:00", "Lee"),
        (2, "13:00", "Lee"),
        (3, "13:00", "Lee"),
    ]


def test_numbers_of_the_sheet_are_downloaded_in_one_opening(tmp_path, monkeypatch):
    monkeypatch.setattr(room_media_range, "SCROLL_SETTLE_SECONDS", 0)
    monkeypatch.setattr(room_drawer, "SETTLE_SECONDS", 0)
    desktop = FakeDrawerDesktop(tmp_path)
    files = room_media_range.download_range_items(desktop, 1, 350, [2, 4], tmp_path)
    assert sorted(path.name for path in files.files) == ["352.jpg", "354.jpg"]
    assert desktop.selected == set()


def test_input_from_the_person_stops_the_walk_and_the_front_window_returns(monkeypatch):
    monkeypatch.setattr(room_media_range, "SCROLL_SETTLE_SECONDS", 0)
    desktop = FakeDrawerDesktop()
    desktop.is_person_typing_on_scroll = True
    drawer = room_media_range._Drawer(desktop, 1)
    room_media_range.gather_items(drawer, newer_count=350, wanted_count=7)
    assert drawer.is_stopped and drawer.stops <= 2

    front = [7]
    desktop.foreground_window = lambda: front[-1]
    desktop.list_kakaotalk_windows = lambda: [1]
    desktop.bring_to_front = front.append
    with give_screen_back(desktop):
        front.append(1)
    assert front[-1] == 7
