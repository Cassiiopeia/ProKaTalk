"""Reading a room: the app's export is understood, and nothing it wrote stays behind."""

import tempfile
from contextlib import contextmanager

import pytest

from pro_katalk.services import room_reading

EXPORT = """Team 님과 카카오톡 대화
저장한 날짜 : 2026-12-13 20:00:00

--------------- 2026년 12월 9일 수요일 ---------------
[Kim] [오전 12:05] first
second line
--------------- 2026년 12월 13일 일요일 ---------------
[Lee] [오후 7:24] later
Park님이 들어왔습니다.
"""


class FakeArchive:
    def open_room(self, title):
        return False

    def export_history(self, title, destination):
        destination.write_text(EXPORT, encoding="utf-8-sig")


class FakeProvider:
    @contextmanager
    def connect(self):
        yield FakeArchive()


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(room_reading, "select_room_archive_provider", FakeProvider)
    return tmp_path


def test_history_is_read_from_the_export_and_the_export_is_deleted(folders):
    result = room_reading.read_history("Team", 0, None)
    assert [(m["date"], m["time"], m["sender"], m["text"]) for m in result.data["messages"]] == [
        ("2026-12-09", "00:05", "Kim", "first\nsecond line"),
        ("2026-12-13", "19:24", "Lee", "later"),
        ("2026-12-13", "", "", "Park님이 들어왔습니다."),
    ]
    assert room_reading.read_history("Team", 1, "2026-12-10").data["total"] == 2
    assert not [path for path in (folders / "pro-katalk").iterdir() if path.is_file()]


def test_discard_deletes_what_was_captured(folders):
    captured = folders / "pro-katalk" / "chat-01.png"
    captured.parent.mkdir()
    captured.write_bytes(b"picture")
    assert room_reading.discard_temporary_files().is_ok
    assert not captured.exists()
