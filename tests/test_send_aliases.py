"""A named room is sent to without asking only when nothing is in doubt."""

import json
from contextlib import nullcontext

import pytest

from pro_katalk.cli.main import main
from pro_katalk.platform.windows import chat_window
from pro_katalk.platform.windows.chat_screen import WindowsChatScreen
from pro_katalk.services import message_sending
from pro_katalk.testing.fake_windows_desktop import FakeWindowsDesktop

TITLE = "\U0001f338 ᴛᴇᴀᴍ"


@pytest.fixture
def run(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    monkeypatch.setattr(chat_window, "FOCUS_WAIT_SECONDS", 0.0)

    def run_command(desktop, *arguments):
        provider = type("Provider", (), {"connect": lambda self: nullcontext(WindowsChatScreen(desktop))})
        monkeypatch.setattr(message_sending, "select_chat_screen_provider", provider)
        main(list(arguments))
        return json.loads(capsys.readouterr().out)

    return run_command


@pytest.mark.parametrize(
    ("room_names", "alias_options", "requested_name", "expected_code"),
    [
        ([TITLE], [], "Team", "sent"),
        ([TITLE], ["--always-confirm"], "team", "confirmation_required"),
        ([TITLE], [], TITLE, "confirmation_required"),
        ([TITLE, TITLE], [], "team", "chat_name_ambiguous"),
        ([TITLE, "team"], [], "team", "chat_name_ambiguous"),
        (["renamed"], [], "team", "chat_not_found"),
        ([TITLE], [], "tea", "chat_not_found"),
    ],
)
def test_only_a_certain_alias_skips_the_confirmation(run, room_names, alias_options, requested_name, expected_code):
    desktop = FakeWindowsDesktop(room_names)
    run(desktop, "alias", "add", "team", TITLE, *alias_options)
    assert run(desktop, "send", requested_name, "hello")["code"] == expected_code
    assert desktop.sent == ([(TITLE, "hello")] if expected_code == "sent" else [])


def test_an_alias_does_not_skip_the_window_check(run):
    desktop = FakeWindowsDesktop([TITLE])
    desktop.can_take_foreground = False
    run(desktop, "alias", "add", "team", TITLE)
    assert run(desktop, "send", "team", "hello")["code"] == "chat_input_not_focused"
    assert desktop.sent == []


def test_alias_changes_keep_the_other_settings_and_refuse_a_broken_file(run, tmp_path):
    config_path = tmp_path / "config" / "config.json"
    config_path.parent.mkdir()
    config_path.write_text(json.dumps({"excluded_chat_ids": [7]}), encoding="utf-8")
    desktop = FakeWindowsDesktop([TITLE])
    run(desktop, "alias", "add", "team", TITLE)
    assert run(desktop, "alias", "add", "TEAM", "other")["code"] == "alias_exists"
    assert json.loads(config_path.read_text(encoding="utf-8"))["excluded_chat_ids"] == [7]
    misspelled = {"send": {"room_aliases": {"team": {"title": TITLE, "should_alway_confirm": True}}}}
    config_path.write_text(json.dumps(misspelled), encoding="utf-8")
    assert run(desktop, "send", "team", "hello")["code"] == "config_invalid"
    assert desktop.sent == []
