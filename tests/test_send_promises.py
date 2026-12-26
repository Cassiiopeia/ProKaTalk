"""What cannot be undone: the right room only, never twice, never unasked, no password in output."""

import json
import re
import shlex
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from pro_katalk.cli.commands import config as config_command
from pro_katalk.cli.main import main
from pro_katalk.core.action_registry import Action
from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.setting_documents import GENERATED_PATHS, render_document, setting_sayings
from pro_katalk.core.setting_registry import KIND_BOOL, KIND_CHOICE, SETTINGS_BY_KEY, Setting
from pro_katalk.platform.chat_screen import ROOM_KIND_GROUP, ChatRow, Room, ShownMessage
from pro_katalk.services import chat_selection, confirmation_settings, login, message_sending, screen_lock, style_settings
from pro_katalk.services import settings as settings_service
from pro_katalk.services.config_file import read_config
from pro_katalk.services.room_identity import RoomDirectory, RoomIdentity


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


def test_nothing_is_sent_without_a_yes_and_a_yes_counts_once(send, capsys):
    screen = RecordingScreen(["work", "work!"])
    token = send(screen, "work", "hello")["data"]["confirm_token"]
    assert screen.sent == []
    assert send(screen, "work", "other text", "--confirm", token)["code"] == "confirmation_invalid"
    token = send(screen, "work", "hello")["data"]["confirm_token"]
    assert send(screen, "work", "hello", "--confirm", token)["code"] == "sent"
    assert send(screen, "work", "hello", "--confirm", token)["code"] == "confirmation_invalid"
    # a named room does not ask, but a token that is given still covers that one text once
    main(["alias", "add", "team", "work"])
    main(["alias", "add", "team", "work", "--confirm", json.loads(capsys.readouterr().out)["data"]["confirm_token"]])
    capsys.readouterr()
    token = send(screen, "team", "hi", "--ask")["data"]["confirm_token"]
    assert send(screen, "team", "changed", "--confirm", token)["code"] == "confirmation_invalid"
    assert screen.sent == [("work", "hello")]


FIRST_SENT_AT = 1_790_000_000
WANTED_TEXTS = [f"wanted {number}" for number in range(10)]
RIVAL_TEXTS = [f"rival {number}" for number in range(10)]


def shown_rows(texts, numbers):
    """Window rows of message number n, sent n minutes after the first"""
    return [
        ShownMessage(texts[n], False, f"{datetime.fromtimestamp(FIRST_SENT_AT + n * 60):%H:%M}", None) for n in numbers
    ]


@pytest.mark.parametrize(
    "rival_stored, window, expected",
    [
        (RIVAL_TEXTS, shown_rows(WANTED_TEXTS, range(2, 10)), "sent"),
        # the other chat's window, its database one message behind the two chats' common texts
        (WANTED_TEXTS[:9], shown_rows(WANTED_TEXTS, range(2, 10)), "chat_id_not_proven"),
        # the other chat's window, scrolled up or still loading
        (RIVAL_TEXTS, shown_rows(RIVAL_TEXTS, range(3)), "chat_id_not_proven"),
        # nothing of the other chat stored on this computer
        ([], shown_rows(WANTED_TEXTS, range(2, 10)), "chat_id_not_proven"),
        # the other chat's window, far behind in the database: common rows below five rows of its own
        (
            WANTED_TEXTS[:5],
            shown_rows([f"other {number}" for number in range(5)], range(5)) + shown_rows(WANTED_TEXTS, range(2, 10)),
            "chat_id_not_proven",
        ),
        # both chats hold the same messages
        (WANTED_TEXTS, shown_rows(WANTED_TEXTS, range(2, 10)), "chat_id_not_proven"),
    ],
)
def test_two_chats_of_one_title_get_a_text_only_on_rows_no_other_chat_has(
    send, monkeypatch, capsys, rival_stored, window, expected
):
    database = sqlite3.connect(":memory:")
    database.execute("CREATE TABLE NTChatMessage (chatId, logId, message, authorId, sentAt, type, status DEFAULT 1)")
    for chat_id, texts in ((1, WANTED_TEXTS), (2, rival_stored)):
        database.executemany(
            "INSERT INTO NTChatMessage VALUES (?, ?, ?, 9, ?, 1, 1)",
            [(chat_id, n, text, FIRST_SENT_AT + n * 60) for n, text in enumerate(texts)],
        )
    rooms = RoomDirectory([RoomIdentity(chat_id, "work", ROOM_KIND_GROUP, 3, 0) for chat_id in (1, 2)])

    class SharedTitleScreen(RecordingScreen):
        def has_open_window(self, room_name):
            return True

        def shown_messages(self):
            return window

    screen = SharedTitleScreen(["work", "work"])
    monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
    monkeypatch.setattr(message_sending, "prepare_sent_message_check", lambda chat_id: None)
    monkeypatch.setattr(chat_selection, "load_room_directory", lambda: rooms)
    monkeypatch.setattr(
        chat_selection, "_open_chat_database", lambda: SimpleNamespace(connection=database, own_user_id=1)
    )

    def run(*arguments):
        main(["send", "--chat-id", "1", "hello", *arguments])
        return json.loads(capsys.readouterr().out)

    result = run()
    if result["code"] == "confirmation_required":
        result = run("--confirm", result["data"]["confirm_token"])
    assert result["code"] == expected
    assert screen.sent == ([("work", "hello")] if expected == "sent" else [])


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
    # the own chat keeps its flag when named by its title
    run_with_yes(capsys, "alias", "add", "memo", "--me", "--always-confirm")
    main(["config", "self-chat", "home"])
    capsys.readouterr()
    assert send(screen, "home", "hello")["code"] == "confirmation_required"
    # a yes for one title says nothing about a title that only looks like it
    run_with_yes(capsys, "config", "confirmation", "on")
    run_with_yes(capsys, "alias", "add", "house", "home")
    main(["alias", "add", "other", "home!"])
    assert json.loads(capsys.readouterr().out)["code"] == "change_confirmation_required"
    assert screen.sent == []


@pytest.mark.parametrize("requested_name", ["wo rk", "wor", "work?"])
def test_an_unclear_name_sends_nothing(send, requested_name):
    screen = RecordingScreen(["work", "work!"])
    assert not send(screen, requested_name, "hello")["ok"]
    assert screen.sent == []


def test_the_saved_password_is_never_printed(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))

    class Screen:
        def is_screen_locked(self):
            return False

        def is_logged_out_notice_shown(self):
            return False

        def is_login_screen_shown(self):
            return True

        def is_chat_list_shown(self):
            return False

        def close_logged_out_notice(self):
            pass

        def is_wrong_password_shown(self):
            return False

        def raise_if_other_device_dialog_shown(self):
            pass

        def submit_login(self, email, password):
            return "unanswered"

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


def test_every_setting_the_code_reads_is_registered_and_the_documents_follow():
    """Adding a setting is one registry entry: nothing reads around it and no document keeps its own copy"""
    repository = Path(__file__).resolve().parents[1]
    sources = {path: path.read_text(encoding="utf-8") for path in (repository / "src").rglob("*.py")}
    read_keys = {key for source in sources.values() for key in re.findall(r'read_setting\("([^"]+)"\)', source)}
    assert read_keys - set(SETTINGS_BY_KEY) == set()
    top_level_keys = {key.split(".")[0] for key in SETTINGS_BY_KEY}
    direct_keys = {key for source in sources.values() for key in re.findall(r'read_config\(\)\.get\("([^"]+)"', source)}
    assert direct_keys - top_level_keys == set()
    for relative_path in GENERATED_PATHS:
        text = (repository / relative_path).read_text(encoding="utf-8")
        assert render_document(relative_path, text) == text, f"run site/render_settings.py: {relative_path}"


def test_a_registry_entry_cannot_quietly_ask_less():
    """A forgotten rule stops the program; only reactions are unasked on a new install"""
    with pytest.raises(ValueError):
        Setting("new.switch", KIND_BOOL, False, "a", "b", command="config x")
    with pytest.raises(ValueError):
        Setting("confirm.forward", KIND_CHOICE, "ask", "a", "b", new_install_value="auto")
    with pytest.raises(TypeError):
        Action("new", "send", False, ("text",))
    assert DEFAULT_CONFIG["confirm"] == {"react": "auto", "rooms": {}}
    assert all(setting.loosens for setting in SETTINGS_BY_KEY.values() if setting.command)



# One value for every placeholder of the commands the settings table teaches
TABLE_VALUES = {
    "<action>": "send-text", "<ask|auto|default>": "ask", "<on|off>": "off", "<chat_id>": "1", "<room>": "1",
    "<name>": "lunch", "<title>": "Memo", "<megabytes>": "100", "<key>": "heart",
    "<word,word>": "helper", "<key|auto|off>": "off", "<number>": "2", "<minutes>": "2",
}
STYLE_VALUES = {"mode": "me", "reaction": "heart", "reply_reaction": "off"}


def test_every_command_of_the_settings_table_runs_as_written(monkeypatch, capsys, tmp_path):
    """A table that teaches a command the tool refuses sends every agent into the same error"""
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))

    def no_chat_database():
        raise ProKaTalkError("database_not_found", "none here")

    # never read this computer's real chats
    monkeypatch.setattr(settings_service, "open_database", no_chat_database)
    monkeypatch.setattr(confirmation_settings, "load_room_directory", lambda: None)
    refused = []
    for saying in setting_sayings():
        # optional parts left out; on the system the row names first
        command = re.sub(r" \[[^\]]*\]", "", saying.command)
        if command.startswith("style set"):
            field_name = saying.name.removeprefix("style.")
            command = command.replace(f" {field_name} <value>", f" {field_name} {STYLE_VALUES.get(field_name, 'hello')}")
        for placeholder, value in TABLE_VALUES.items():
            command = command.replace(placeholder, value)
        for module in (config_command, settings_service, style_settings):
            monkeypatch.setattr(module, "current_platform_name", lambda system=saying.platforms[0]: system)
        # a room by id on macOS needs the chat database: "me" is the own chat everywhere
        command = command.replace("--room 1", "--room me")
        if command.startswith(("config include", "config remove-chat-alias")):
            setup = ["exclude", "1"] if "include" in command else ["chat-alias", "lunch", "1"]
            main(["config", *setup])
            capsys.readouterr()
        result = run_with_yes(capsys, *shlex.split(command))
        if not result["ok"]:
            refused.append((saying.command, command, result["code"]))
    assert refused == []


def test_a_setting_for_a_room_is_saved_only_when_the_room_is_found(monkeypatch, capsys, tmp_path):
    """"Ask me for this room" by a nickname has to hold for that room; a word no room has is refused"""
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    directory = RoomDirectory([RoomIdentity(11, "team lunch", ROOM_KIND_GROUP, 3, 0)])
    monkeypatch.setattr(confirmation_settings, "load_room_directory", lambda: directory)
    main(["config", "chat-alias", "lunch", "11"])
    capsys.readouterr()
    main(["config", "confirm", "set", "send-text", "ask", "--room", "lunch"])
    assert json.loads(capsys.readouterr().out)["ok"]
    saved = read_config()["confirm"]["rooms"]
    assert saved == {"team lunch": {"send-text": "ask"}}
    main(["config", "confirm", "set", "send-text", "ask", "--room", "nowhere"])
    assert json.loads(capsys.readouterr().out)["code"] == "chat_not_found"
    assert read_config()["confirm"]["rooms"] == saved
