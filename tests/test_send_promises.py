"""What cannot be undone: the right room only, never twice, never unasked, no password in output."""

import json
import re
from contextlib import contextmanager
from pathlib import Path

import pytest

from pro_katalk.cli.main import main
from pro_katalk.platform.chat_screen import ROOM_KIND_GROUP, ChatRow, Room
from pro_katalk.services import chat_selection, login, message_sending, screen_lock


class RecordingScreen:
    """Stands where the app would be and only notes what would have been sent"""

    can_list_unopened_rooms = True
    can_send_files = True
    missing_room_next_step = "pro-katalk rooms --refresh"

    def __init__(self, room_names):
        self.room_names = room_names
        self.sent = []
        self.opened_name = ""

    @contextmanager
    def connect(self):
        yield self

    def search_chat_rows(self, query):
        return [ChatRow(name, name) for name in self.room_names if query in name]

    def list_all_rooms(self):
        return [Room(name, ROOM_KIND_GROUP) for name in self.room_names]

    @contextmanager
    def open_chat(self, row):
        self.opened_name = row.name
        yield self

    def send_text(self, text):
        self.sent.append((self.opened_name, text))


@pytest.fixture
def send(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    # the screen lock is one per machine: a real command running now must not fail the test
    monkeypatch.setattr(screen_lock, "resolve_temporary_folder", lambda: tmp_path / "temporary")

    def run(screen, *arguments):
        monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
        # never read this computer's real chats
        monkeypatch.setattr(chat_selection, "load_room_directory", lambda: None)
        main(["send", *arguments])
        return json.loads(capsys.readouterr().out)

    return run


def test_nothing_is_sent_without_a_yes_and_a_yes_counts_once(send):
    screen = RecordingScreen(["work", "work!"])
    token = send(screen, "work", "hello")["data"]["confirm_token"]
    assert screen.sent == []
    assert send(screen, "work", "other text", "--confirm", token)["code"] == "confirmation_invalid"
    token = send(screen, "work", "hello")["data"]["confirm_token"]
    assert send(screen, "work", "hello", "--confirm", token)["code"] == "sent"
    assert send(screen, "work", "hello", "--confirm", token)["code"] == "confirmation_invalid"
    assert screen.sent == [("work", "hello")]


def run_with_yes(capsys, *arguments):
    """A change that loosens safety: once to see it, once with the token of the user's yes"""
    main(list(arguments))
    result = json.loads(capsys.readouterr().out)
    if result["code"] == "change_confirmation_required":
        main([*arguments, "--confirm", result["data"]["confirm_token"]])
        result = json.loads(capsys.readouterr().out)
    return result


def test_a_new_name_or_setting_never_gets_around_the_question(send, capsys):
    screen = RecordingScreen(["work", "home"])
    main(["alias", "add", "team", "work"])
    assert json.loads(capsys.readouterr().out)["code"] == "change_confirmation_required"
    run_with_yes(capsys, "alias", "add", "boss", "work", "--always-confirm")
    main(["alias", "add", "boss", "home", "--replace", "--always-confirm"])
    assert json.loads(capsys.readouterr().out)["code"] == "change_confirmation_required"
    run_with_yes(capsys, "config", "confirmation", "off")
    run_with_yes(capsys, "alias", "add", "team", "work")
    assert send(screen, "team", "hello")["code"] == "confirmation_required"
    assert screen.sent == []


@pytest.mark.parametrize("requested_name", ["wo rk", "wor", "work?"])
def test_an_unclear_name_sends_nothing(send, requested_name):
    screen = RecordingScreen(["work", "work!"])
    assert not send(screen, requested_name, "hello")["ok"]
    assert screen.sent == []


def test_the_saved_password_is_never_printed(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))

    class Screen:
        def is_login_screen_shown(self):
            return True

        def is_chat_list_shown(self):
            return False

        def raise_if_other_device_dialog_shown(self):
            pass

        def submit_login(self, email, password):
            return False

    class Keychain:
        def get_password(self, service, entry):
            return "made-up-secret"

    monkeypatch.setattr(login, "_keychain", Keychain)
    monkeypatch.setattr(login, "select_login_screen", Screen)
    for arguments in (["login"], ["login"]):
        main(arguments)
    printed = capsys.readouterr()
    assert "made-up-secret" not in printed.out + printed.err


def test_no_file_of_another_tool_is_used():
    """macOS and Windows: home folder paths lead to ProKaTalk or KakaoTalk only"""
    source_folder = Path(message_sending.__file__).resolve().parents[1]
    allowed_start = re.compile(r"DEFAULT_HOME_FOLDER_NAME|\"(Library/Containers|AppData/)")
    foreign = [
        f"{path.name}: {line.strip()}"
        for path in source_folder.rglob("*.py")
        for line in path.read_text(encoding="utf-8").splitlines()
        if "kakaocli" in line.lower()
        or any(not allowed_start.match(rest) for rest in re.findall(r"Path\.home\(\) / (.*)", line))
    ]
    assert foreign == []
