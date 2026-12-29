"""What cannot be undone: the right room only, never twice, never unasked, no password in output."""

import json
import re
import shlex
import sqlite3
import sys
import time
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
from pro_katalk.services import (
    assistant_answering,
    assistant_judging,
    assistant_notice,
    assistant_privacy,
    assistant_report,
    assistant_room,
    assistant_waiting,
    chat_selection,
    confirmation_settings,
    login,
    message_sending,
    saved_logins,
    screen_lock,
    style_settings,
    watch_running,
)
from pro_katalk.services import settings as settings_service
from pro_katalk.services.config_file import read_config
from pro_katalk.services.deleted_here import hide_deleted_here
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

        def submit_login(self, email, password, is_take_over=False):
            return "unanswered"

    class Keychain:
        def get_password(self, service, entry):
            return "made-up-secret"

    monkeypatch.setattr(saved_logins, "keychain", Keychain)
    monkeypatch.setattr(login, "select_login_screen", Screen)
    for arguments in (["login"], ["login"]):
        main(arguments)
    printed = capsys.readouterr()
    assert "made-up-secret" not in printed.out + printed.err


def test_logins_that_keep_working_stop_within_the_hour(monkeypatch, tmp_path):
    """A kick after every login must not become a login a minute"""
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    submitted = []

    class Screen:
        def is_screen_locked(self):
            return False

        def is_login_screen_shown(self):
            return True

        def close_logged_out_notice(self):
            pass

        def raise_if_other_device_dialog_shown(self):
            pass

        def submit_login(self, email, password, is_take_over=False):
            submitted.append(email)
            return login.LOGIN_SUCCEEDED

    monkeypatch.setattr(login, "select_login_screen", Screen)
    monkeypatch.setattr(saved_logins, "pick_name", lambda *arguments: "default")
    monkeypatch.setattr(saved_logins, "read_login", lambda name: ("made-up", "made-up"))
    for _ in range(login.MAX_SUCCESSFUL_LOGINS_PER_HOUR):
        assert login.log_in().code == "logged_in"
    with pytest.raises(ProKaTalkError) as refused:
        login.log_in()
    assert refused.value.code == "login_attempted_recently"
    assert len(submitted) == login.MAX_SUCCESSFUL_LOGINS_PER_HOUR


def test_a_second_login_never_writes_over_the_first(monkeypatch, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    stored = {}

    class Keychain:
        def get_password(self, service, entry):
            return stored.get(entry)

        def set_password(self, service, entry, value):
            stored[entry] = value

        def delete_password(self, service, entry):
            del stored[entry]

    monkeypatch.setattr(saved_logins, "keychain", Keychain)
    monkeypatch.setattr(saved_logins.sys.stdin, "isatty", lambda: True)

    def save(name, address):
        monkeypatch.setattr("builtins.input", lambda prompt: address)
        monkeypatch.setattr(saved_logins.getpass, "getpass", lambda prompt: f"secret of {address}")
        return saved_logins.save_login(name)

    assert save(None, "first@example.com") == "default"
    before = dict(stored)
    for name, address in ((None, "second@example.com"), ("default", "second@example.com")):
        with pytest.raises(ProKaTalkError):
            save(name, address)
    assert stored == before
    assert save("work", "second@example.com") == "work"
    with pytest.raises(ProKaTalkError) as same_name:
        save("Work", "third@example.com")
    assert same_name.value.code == "login_name_taken" and stored["kakaotalk-email:work"] == "second@example.com"
    with pytest.raises(ProKaTalkError) as asked:
        saved_logins.pick_name(None, None, is_automatic=False)
    assert asked.value.code == "login_account_needed" and "secret" not in str(asked.value.data)
    assert saved_logins.pick_name(None, "work", is_automatic=True) == "work"
    saved_logins.remove_login("work")
    with pytest.raises(ProKaTalkError):
        saved_logins.pick_name(None, "work", is_automatic=True)
    assert stored.pop("kakaotalk-accounts") == "[]" and stored == before


def test_a_message_deleted_here_keeps_no_content_in_any_query():
    """Every command reads the same table name, so the hiding holds for queries written later too"""
    connection = sqlite3.connect(":memory:")
    connection.execute(
        'CREATE TABLE NTChatMessage(logId INT, type INT, status INT, message TEXT, attachment TEXT, "order" INT)')
    connection.executemany("INSERT INTO NTChatMessage VALUES (?, 1, ?, ?, ?, 0)",
                           [(1, 2, "gone", '{"a": 1}'), (2, 1, "kept", None), (3, None, "kept too", None)])
    hide_deleted_here(connection)
    rows = connection.execute("SELECT m.logId, m.type, m.status, m.message, m.attachment FROM NTChatMessage m").fetchall()
    assert rows == [(1, 16385, 2, None, None), (2, 1, 1, "kept", None), (3, 1, None, "kept too", None)]
    assert connection.execute("SELECT count(*) FROM NTChatMessage WHERE message LIKE '%gone%'").fetchone() == (0,)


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


ME, OTHER = 1, 2


@pytest.fixture
def assistant(send, monkeypatch, capsys, tmp_path):
    """One room with the assistant turned on for anyone, on a made-up database and a recording screen"""
    if sys.platform == "win32":
        pytest.skip("the assistant is not built on Windows")
    database = sqlite3.connect(":memory:", check_same_thread=False)
    database.execute("CREATE TABLE NTChatMessage (chatId, logId, message, authorId, sentAt, type, status DEFAULT 1)")
    database.execute("CREATE TABLE NTUser (userId, friendNickName, displayName, nickName)")
    database.execute("INSERT INTO NTUser VALUES (?, '', '', 'other')", (OTHER,))
    chat_database = SimpleNamespace(connection=database, own_user_id=ME, file_paths=[])
    rooms = RoomDirectory([RoomIdentity(10, "work", ROOM_KIND_GROUP, 3, 0)])
    for module in (assistant_answering, assistant_room, assistant_waiting):
        monkeypatch.setattr(module, "open_database", lambda: chat_database)
        monkeypatch.setattr(module, "resolve_screen_room", lambda *arguments: (10, "work"))
    monkeypatch.setattr(assistant_room, "has_no_stored_title", lambda *arguments: False)
    def no_chat_database():
        raise ProKaTalkError("database_not_found", "none here")

    # never read this computer's real chats
    monkeypatch.setattr(settings_service, "open_database", no_chat_database)
    monkeypatch.setattr(assistant_judging, "describe_room_style", lambda *arguments: {"assistant_name": "Mori"})
    monkeypatch.setattr(assistant_judging, "read_room_facts", lambda *arguments: None)
    monkeypatch.setattr(assistant_judging, "ChatDirectory", lambda database: None)
    monkeypatch.setattr(assistant_report, "ChatDirectory", lambda database: SimpleNamespace(room_name=lambda chat_id: "work"))
    monkeypatch.setattr(assistant_privacy, "load_room_directory", lambda: rooms)
    monkeypatch.setattr(assistant_notice, "send_message", lambda *arguments, **options: SimpleNamespace(code="sent"))
    monkeypatch.setattr(assistant_waiting, "react_to_message",
                        lambda *arguments, **options: SimpleNamespace(code="reacted", data={"reaction": "check"}))
    monkeypatch.setattr(watch_running, "find_stale_freshness", lambda database: None)
    monkeypatch.setattr(watch_running, "find_quiet_spell", lambda database: None)
    monkeypatch.setattr(assistant_waiting, "BURST_QUIET_SECONDS", 0)
    monkeypatch.setattr(assistant_answering, "find_self_chat_id", lambda database: 99)
    monkeypatch.setattr(chat_selection, "load_room_directory", lambda: rooms)
    screen = RecordingScreen(["work"])
    monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
    # what was sent appears in the database, as KakaoTalk would write it
    monkeypatch.setattr(message_sending, "prepare_sent_message_check", lambda chat_id: SimpleNamespace(
        find=lambda text: {"is_delivered": True, "log_id": say(text)}))
    monkeypatch.setattr(message_sending, "_recall_title", lambda chat_id: None)
    monkeypatch.setattr(message_sending, "plan_reply_reaction", lambda *arguments: None)
    log_ids = iter(range(100, 999))

    def run(*arguments):
        capsys.readouterr()
        main(list(arguments))
        return json.loads(capsys.readouterr().out)

    def say(text, author=ME):
        log_id = next(log_ids)
        database.execute("INSERT INTO NTChatMessage VALUES (10, ?, ?, ?, ?, 1, 1)", (log_id, text, author, int(time.time())))
        return log_id

    def turn_on():
        return run_with_yes(capsys, "assistant", "on", "work", "--until", "24:00", "--callers", "anyone")

    assert turn_on()["code"] == "assistant_on"
    return SimpleNamespace(
        run=run, say=say, turn_on=turn_on, screen=screen, database=database, home=tmp_path,
        wait=lambda: run("assistant", "wait", "--timeout", "1s"),
        answer=lambda log_id, *words: run("answer", "10", str(log_id), *words),
    )


def test_an_excluded_room_is_not_read_by_wait(assistant):
    assistant.say("Mori, secret")
    run = assistant.run("config", "exclude", "10")
    assert run["ok"]
    assert assistant.wait()["code"] == "assistant_not_on"


def test_another_person_is_answered_unasked_only_up_to_the_limit(assistant):
    codes = [assistant.answer(assistant.say("Mori, hi", OTHER), "yes")["code"] for _ in range(8)]
    assert codes.count("sent") == len(assistant.screen.sent) == 5


def test_a_grant_file_written_by_hand_allows_nothing(assistant):
    assistant.run("assistant", "off")
    forged = {"chat_id": 10, "started_at": 1, "until": 9_999_999_999, "callers": "anyone", "mode": "all"}
    (assistant.home / "work" / "assistant" / "rooms.json").write_text(json.dumps({"10": forged}))
    assert assistant.answer(assistant.say("Mori, hi", OTHER), "yes")["code"] == "confirmation_required"
    assert assistant.screen.sent == []


def test_the_checking_note_goes_once_to_a_call(assistant, capsys):
    run_with_yes(capsys, "config", "working-note", "on")
    call = assistant.say("Mori, look this up")
    codes = [assistant.answer(call, "--working")["code"] for _ in range(3)]
    assert codes == ["sent", "confirmation_required", "confirmation_required"]


def test_the_users_stop_and_call_are_not_lost_while_others_are_gathered(assistant, monkeypatch):
    real_collect = assistant_waiting._collect_following

    def cut_off(*arguments):
        raise KeyboardInterrupt

    assistant.say("Mori, mine")
    monkeypatch.setattr(assistant_waiting, "_collect_following", cut_off)
    with pytest.raises(KeyboardInterrupt):
        assistant.wait()
    monkeypatch.setattr(assistant_waiting, "_collect_following", real_collect)
    # cut off before it printed: turning on again and waiting hands the call over still
    assistant.turn_on()
    assert [message["text"] for message in assistant.wait()["data"]["messages"]] == ["Mori, mine"]

    def stop_meanwhile(*arguments):
        assistant.say("Mori 그만 봐")
        return real_collect(*arguments)

    assistant.say("Mori, again", OTHER)
    monkeypatch.setattr(assistant_waiting, "_collect_following", stop_meanwhile)
    assert assistant.wait()["code"] == "assistant_ended"
    assert assistant.run("assistant", "status")["data"]["rooms"] == []


@pytest.mark.parametrize("text", ["01099998888번이에요", "01012345678원", "110555901234년", "9001011234567시"])
def test_a_number_with_a_unit_word_behind_it_is_asked(assistant, text):
    assert assistant.answer(assistant.say("Mori, number", OTHER), text)["code"] == "confirmation_required"
    assert assistant.screen.sent == []


def test_a_name_somebody_else_takes_later_silences_neither_call_nor_stop(assistant):
    assistant.say("hello", OTHER)
    assistant.wait()
    assistant.database.execute("UPDATE NTUser SET nickName = 'Mori'")
    assistant.say("Mori, still me")
    assert assistant.wait()["code"] == "called"
    assistant.say("Mori 그만 봐")
    assert assistant.wait()["code"] == "assistant_ended"


def test_an_answer_to_somebody_else_asks_for_a_long_number_in_any_shape(assistant):
    shapes = (
        ("1,099,998,888원",), ("110,555,901,234원",), ("010번 9999번 8888번",), ("900101번 1234567번",), ("11055590원", "1234번"),
        ("010 이 삼사오 육칠팔구",),
        ("110.555.901.234",), ("010-2026-12-26",), ("110555원", "901234원"),
        # digits of a map link are a number too: kept strict
        ("https://map.example.com/p/1234567890",),
    )
    for texts in shapes:
        assistant.database.execute("DELETE FROM NTChatMessage")
        call = assistant.say("Mori, number", OTHER)
        codes = [assistant.answer(call, text)["code"] for text in texts]
        assert "confirmation_required" in codes, (texts, codes)


def test_only_a_number_this_answer_adds_asks(assistant, capsys):
    call = assistant.say("Mori, number", OTHER)
    asked = assistant.answer(call, "11055590123")
    assert assistant.answer(call, "11055590123", "--confirm", asked["data"]["confirm_token"])["code"] == "sent"
    # the number already left with the user's yes; "이" before a word means "this", not 2
    assert assistant.answer(assistant.say("Mori, when", OTHER), "see you there on floor 3")["code"] == "sent"
    assistant.database.execute("DELETE FROM NTChatMessage")
    assert assistant.answer(assistant.say("Mori, which"), "123456789 이 방 맞아요")["code"] == "sent"
    for text in ("010 이 번호 말고", "3 이 정도면 돼요", "5명 이 자리에 앉아요", "2 이 사이에 와요"):
        assistant.database.execute("DELETE FROM NTChatMessage")
        assert assistant.answer(assistant.say("Mori, which"), text)["code"] == "sent", text


def test_turning_on_again_keeps_what_was_sent_and_widening_does_not_reach_back(assistant, capsys):
    assert assistant.answer(assistant.say("Mori, hi"), "hello")["code"] == "sent"
    grants = assistant.home / "work" / "assistant" / "rooms.json"
    sent_log_ids = json.loads(grants.read_text())["10"]["sent_log_ids"]
    assistant.turn_on()
    assert json.loads(grants.read_text())["10"]["sent_log_ids"] == sent_log_ids
    assistant.run("assistant", "off")
    assert run_with_yes(capsys, "assistant", "on", "work", "--until", "24:00")["code"] == "assistant_on"
    assistant.say("Mori, let me in", OTHER)
    time.sleep(1.1)
    assistant.turn_on()
    assert assistant.wait()["code"] == "assistant_still_waiting"


def test_no_reaction_is_put_on_a_call_in_the_chat_with_yourself(assistant, monkeypatch):
    monkeypatch.setattr(assistant_waiting, "find_self_chat_id", lambda database: 10)
    assistant.say("Mori, note this")
    assert assistant.wait()["data"]["reaction"] == {"skipped": "chat_with_yourself"}


@pytest.mark.parametrize("is_left_open, said", [(True, "창은 열려 있어"), (False, "창을 열어 두지 못해")])
def test_a_kept_window_that_cannot_be_used_is_not_called_closed(assistant, monkeypatch, capsys, is_left_open, said):
    monkeypatch.setattr(assistant_room, "open_kept_window", lambda *arguments: False)
    monkeypatch.setattr(assistant_room, "is_kept_window_left_open", lambda chat_id: is_left_open)
    data = run_with_yes(capsys, "assistant", "on", "work", "--until", "24:00", "--keep-window")["data"]
    assert data["keep_window_korean"].startswith(said) and data["is_window_kept"] is False


def test_a_send_that_stops_partway_never_calls_an_unfinished_file_sent_or_offers_it_again(monkeypatch, tmp_path):
    """One paste per kind: after a failure the earlier pastes are looked at again, and only proven files count as sent"""
    from pro_katalk.services import file_sending

    photo, video, program = (tmp_path / name for name in ("a.jpg", "v.mp4", "x.exe"))
    for path in (photo, video, program):
        path.write_bytes(b"made-up")
    # state of each paste by its row types: at send time, then when looked at again after the failure
    states = {}

    class Check:
        def find(self, file_count, wait_seconds, row_types):
            readings = states[row_types[0]]
            return readings.pop(0) if len(readings) > 1 else readings[0]

    class Chat:
        def __init__(self, stops_at, is_closing):
            self.stops_at, self.is_closing, self.is_alive = stops_at, is_closing, True

        def is_app_running(self):
            return self.is_alive

        def send_files(self, file_paths):
            if file_paths != [str(self.stops_at)]:
                return []
            self.is_alive = not self.is_closing
            raise ProKaTalkError("file_type_not_supported", "Refused; nothing was sent", [], {"is_nothing_pressed": True})

    monkeypatch.setattr(file_sending, "prepare_sent_file_check", lambda chat_id: Check())

    def stopped(paths, stops_at, is_closing=False):
        with pytest.raises(ProKaTalkError) as error:
            file_sending.send_files_by_kind(Chat(stops_at, is_closing), [str(path) for path in paths], 1)
        return error.value

    # an unconfirmed photo, then a refused file: the photo is not left out
    states.update({2: [file_sending.STATE_MISSING], 5: [file_sending.STATE_MISSING]})
    error = stopped([photo, program], program)
    assert error.data["uncertain_files"] == [str(photo)] and error.data["sent_files"] == []
    # a video still uploading when the app closes is not "sent"
    states.update({3: [file_sending.STATE_UPLOADING], 5: [file_sending.STATE_MISSING]})
    error = stopped([video, program], program, is_closing=True)
    assert error.data["sent_files"] == [] and str(video) in error.data["uncertain_files"]
    # refused, yet a row of it exists: nothing is offered to send again
    states.update({5: [file_sending.STATE_UPLOADING]})
    error = stopped([program], program)
    assert error.data["not_sent_files"] == [] and error.data["uncertain_files"] == [str(program)]
