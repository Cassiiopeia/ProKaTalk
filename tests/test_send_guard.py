"""A send reaches the intended room with the user's yes, or nothing happens. Turning the yes off keeps the room check."""

import json
import os
import subprocess
import sys

import pytest

from pro_katalk.cli.main import main
from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.platform.windows import chat_window
from pro_katalk.platform.windows.chat_screen import WindowsChatScreen
from pro_katalk.services import message_sending
from pro_katalk.testing.fake_windows_desktop import FakeWindowsDesktop


class FakeProvider:
    def __init__(self, desktop):
        self.desktop = desktop

    def connect(self):
        from contextlib import nullcontext

        return nullcontext(WindowsChatScreen(self.desktop))


@pytest.fixture
def run_send(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    monkeypatch.setattr(chat_window, "FOCUS_WAIT_SECONDS", 0.0)

    def run(desktop, *arguments, send_settings=None):
        if send_settings is not None:
            (tmp_path / "config").mkdir(exist_ok=True)
            (tmp_path / "config" / "config.json").write_text(json.dumps({"send": send_settings}), encoding="utf-8")
        monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: FakeProvider(desktop))
        main(["send", *arguments])
        return json.loads(capsys.readouterr().out)

    return run


def test_nothing_is_sent_until_the_same_message_is_confirmed_once(run_send):
    desktop = FakeWindowsDesktop(["work"])
    preview = run_send(desktop, "work", "hello")
    token = preview["data"]["confirm_token"]
    assert preview["code"] == "confirmation_required" and desktop.sent == []
    assert run_send(desktop, "work", "something else", "--confirm", token)["code"] == "confirmation_invalid"
    token = run_send(desktop, "work", "hello")["data"]["confirm_token"]
    assert run_send(desktop, "work", "hello", "--confirm", token)["code"] == "sent"
    assert run_send(desktop, "work", "hello", "--confirm", token)["code"] == "confirmation_invalid"
    assert desktop.sent == [("work", "hello")]


@pytest.mark.parametrize(
    ("room_names", "can_take_foreground", "requested_name", "expected_code"),
    [
        (["work"], False, "work", "chat_input_not_focused"),
        (["work", "work"], True, "work", "chat_name_ambiguous"),
        (["work!"], True, "work", "chat_not_found"),
    ],
)
def test_room_check_still_applies_without_confirmation(run_send, room_names, can_take_foreground, requested_name, expected_code):
    desktop = FakeWindowsDesktop(room_names)
    desktop.can_take_foreground = can_take_foreground
    settings = {"requires_confirmation": False}
    assert run_send(desktop, requested_name, "hello", send_settings=settings)["code"] == expected_code
    assert desktop.sent == []


@pytest.mark.parametrize("send_settings", [{}, {"requires_confirmation": "false"}, {"requires_confirmation": 0}])
def test_only_a_literal_false_turns_confirmation_off(run_send, send_settings):
    desktop = FakeWindowsDesktop(["work"])
    assert run_send(desktop, "work", "hello", send_settings=send_settings)["code"] != "sent"
    assert desktop.sent == []


def test_committed_config_sample_matches_the_defaults():
    from pathlib import Path

    sample_path = Path(__file__).resolve().parent.parent / "config.sample.json"
    assert json.loads(sample_path.read_text(encoding="utf-8")) == DEFAULT_CONFIG


def test_the_result_is_printed_even_where_the_console_cannot_encode_it(tmp_path):
    """A crash while printing would look like a failed send, and the agent would send again."""
    missing_file = str(tmp_path / "party \U0001f389.txt")
    environment = {**os.environ, "PRO_KATALK_HOME": str(tmp_path), "PYTHONIOENCODING": "cp949"}
    completed = subprocess.run(
        [sys.executable, "-m", "pro_katalk.cli.main", "send", "work", "--file", missing_file],
        capture_output=True,
        env=environment,
        check=False,
    )
    assert json.loads(completed.stdout.decode("utf-8"))["code"] == "file_not_found"
