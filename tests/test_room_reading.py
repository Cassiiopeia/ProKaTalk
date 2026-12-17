"""Reading a room: the app's export is understood, and nothing it wrote stays behind."""

import tempfile
from contextlib import contextmanager

import pytest

from pro_katalk.cli.main import main
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.windows.room_opening import open_room
from pro_katalk.services import conversation_reading, room_reading
from pro_katalk.services.room_aliases import add_room_alias
from pro_katalk.testing.fake_windows_desktop import FakeWindowsDesktop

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


PHOTO_EXPORT = """--------------- 2026년 12월 13일 일요일 ---------------
[Lee] [오후 7:25] 사진 3장
[Kim] [오후 7:26] 사진
[Kim] [오후 7:27] 사진 좋다
"""


def test_photo_messages_are_listed_from_the_history_alone(monkeypatch):
    monkeypatch.setattr(FakeArchive, "export_history", lambda self, title, path: path.write_text(PHOTO_EXPORT, encoding="utf-8"))
    monkeypatch.setattr(conversation_reading, "current_platform_name", lambda: "windows")
    result = conversation_reading.list_photo_messages("Team", 0, None, None)
    assert [(p["time"], p["sender"], p["count"]) for p in result.data["photos"]] == [("19:25", "Lee", 3), ("19:26", "Kim", 1)]
    assert result.data["photo_count"] == 4


def test_discard_deletes_what_was_captured(folders):
    captured = folders / "pro-katalk" / "chat-01.png"
    captured.parent.mkdir()
    captured.write_bytes(b"picture")
    assert room_reading.discard_temporary_files().is_ok
    assert not captured.exists()


class RecordingArchive(FakeArchive):
    def __init__(self, downloads):
        self.calls = []
        self.downloads = downloads

    def capture_chat(self, title, pages, folder):
        self.calls.append(("view", pages))
        return [folder / "chat-01.png"]

    def capture_media(self, title, tab, page, folder):
        self.calls.append(("list", tab, page))
        return folder / "media.png"

    def save_media(self, title, tab, page, x, y):
        self.calls.append(("save", tab, page, x, y))
        path = self.downloads / "photo.png"
        path.write_bytes(b"new")
        return [path]


def test_each_reading_option_reaches_the_app_and_downloads_go_where_asked(folders, monkeypatch, capsys):
    archive = RecordingArchive(folders)
    provider = FakeProvider()
    provider.connect = contextmanager(lambda: (yield archive))
    monkeypatch.setattr(room_reading, "select_room_archive_provider", lambda: provider)
    wanted = folders / "wanted"
    for arguments in (
        ["view", "Team"],
        ["view", "Team", "--pages", "0"],
        ["media", "Team"],
        ["media", "Team", "--files", "--page", "3"],
        ["media", "Team", "--save", "1", "2", "--to", str(wanted)],
        ["media", "Team", "--save", "1", "2", "--to", str(wanted)],
        ["media", "Team", "--files", "--save", "3", "4"],
    ):
        main(list(arguments))
    assert archive.calls == [
        ("view", 1), ("view", 1), ("list", "photos", 1), ("list", "files", 3),
        ("save", "photos", 1, 1, 2), ("save", "photos", 1, 1, 2), ("save", "files", 1, 3, 4),
    ]
    # A second download of the same name keeps the first one
    assert len(list(wanted.iterdir())) == 2
    assert (folders / "pro-katalk" / "photo.png").is_file()


@pytest.mark.parametrize("since", ["2026-13-01", "yesterday"])
def test_an_unreadable_date_is_refused(since):
    with pytest.raises(ProKaTalkError, match="Cannot read time"):
        room_reading.read_history("Team", 0, since)


def test_a_registered_alias_reads_its_room(monkeypatch):
    add_room_alias("lunch", "Team", False, False)
    assert room_reading.read_history("lunch", 0, None).data["chat"] == "Team"


def test_nothing_is_typed_on_the_login_or_lock_screen():
    desktop = FakeWindowsDesktop(["카카오톡"])
    desktop.window_class = lambda window_handle: "EVA_Window"
    with pytest.raises(ProKaTalkError, match="login or lock screen"):
        open_room(desktop, "Team")
    assert not any(desktop.texts.values())


def test_line_ending_like_invite_notice_stays_in_message():
    from pro_katalk.core.history_export_parsing import parse_history_export

    content = (
        "--------------- 2026년 1월 2일 금요일 ---------------\n"
        "[Alice] [오후 3:00] Notice for the team\n"
        "Yesterday I sent Bob님을 초대했습니다.\n"
        "Please say hello\n"
        "[Bob] [오후 3:01] hi\n"
    )
    messages = parse_history_export(content)
    assert len(messages) == 2
    assert messages[0].sender == "Alice"
    assert messages[0].text == "Notice for the team\nYesterday I sent Bob님을 초대했습니다.\nPlease say hello"
    assert messages[1].sender == "Bob"
    assert messages[1].text == "hi"
