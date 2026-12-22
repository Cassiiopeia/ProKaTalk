"""What cannot be undone: the right room only, never twice, never unasked, no password in output."""

import json
from contextlib import contextmanager

import pytest

from pro_katalk.cli.main import main
from pro_katalk.platform.chat_screen import ROOM_KIND_GROUP, ChatRow, Room
from pro_katalk.services import login, message_sending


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

    def run(screen, *arguments):
        monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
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


def test_a_second_alias_does_not_get_around_always_confirm(send, capsys):
    screen = RecordingScreen(["work"])
    main(["alias", "add", "team", "work"])
    main(["alias", "add", "boss", "work", "--always-confirm"])
    capsys.readouterr()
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
