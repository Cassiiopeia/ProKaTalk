"""Windows file sending is off until the user turns it on, and then goes only through the app's own send dialog."""

from __future__ import annotations

import pytest
from test_send_guard import run_send  # noqa: F401  (pytest fixture)

from pro_katalk.platform.windows import chat_window
from pro_katalk.testing.fake_windows_desktop import FakeWindowsDesktop

ON = {"requires_confirmation": False, "should_try_windows_file_sending": True}


@pytest.fixture
def made_up_file(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("made-up content", encoding="utf-8")
    return str(path)


def test_files_are_refused_while_the_option_is_off(run_send, made_up_file):  # noqa: F811
    desktop = FakeWindowsDesktop(["work"])
    answer = run_send(desktop, "work", "--file", made_up_file, send_settings={"requires_confirmation": False, "should_try_windows_file_sending": False})
    assert answer["code"] == "files_not_supported_on_windows"
    assert desktop.dropped_files == [] and desktop.sent_files == []


def test_files_are_sent_by_default_without_any_setting(run_send, made_up_file, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chat_window, "FILE_DIALOG_WAIT_SECONDS", 0.0)
    desktop = FakeWindowsDesktop(["work"])
    assert run_send(desktop, "work", "--file", made_up_file, send_settings={"requires_confirmation": False})["code"] == "sent"


def test_a_file_goes_to_the_intended_chat_through_the_send_dialog(run_send, made_up_file, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chat_window, "FILE_DIALOG_WAIT_SECONDS", 0.0)
    desktop = FakeWindowsDesktop(["work", "other"])
    answer = run_send(desktop, "work", "--file", made_up_file, send_settings=ON)
    assert answer["code"] == "sent"
    assert desktop.sent_files == [("work", [made_up_file])]


def test_nothing_is_confirmed_when_the_app_shows_no_send_dialog(run_send, made_up_file, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chat_window, "FILE_DIALOG_WAIT_SECONDS", 0.0)
    desktop = FakeWindowsDesktop(["work"])
    desktop.opens_file_dialog_on_drop = False
    answer = run_send(desktop, "work", "--file", made_up_file, send_settings=ON)
    assert answer["code"] == "file_dialog_not_found"
    assert desktop.sent_files == [] and desktop.sent == []
    # The chat window stays open
    assert desktop.list_kakaotalk_windows() == [1]
