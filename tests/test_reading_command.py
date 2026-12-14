"""read and its older names give one conversation, with the same options and keys, on both systems."""

import json

import pytest
from test_room_reading import FakeProvider

from pro_katalk.cli.main import main
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.services import chat_reading, conversation_reading, room_reading
from pro_katalk.testing.fake_chat_database import FakeChatDatabaseProvider

# system > chat, how many messages it holds, a time after the first of them
CONVERSATIONS = {PLATFORM_WINDOWS: ("Team", 3, "2026-12-10"), PLATFORM_MACOS: ("10", 1, "1971-01-01")}


@pytest.fixture(params=[PLATFORM_WINDOWS, PLATFORM_MACOS])
def system(request, tmp_path, monkeypatch):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    monkeypatch.setattr(room_reading, "select_room_archive_provider", FakeProvider)
    monkeypatch.setattr(chat_reading, "select_chat_database_provider", FakeChatDatabaseProvider)
    monkeypatch.setattr(conversation_reading, "current_platform_name", lambda: request.param)
    return request.param


def _answer(capsys, *arguments) -> dict:
    main(list(arguments))
    return json.loads(capsys.readouterr().out)


def test_the_older_names_answer_like_read(system, capsys):
    chat, count, _ = CONVERSATIONS[system]
    read = _answer(capsys, "read", chat)
    assert read["code"] == "messages_read"
    assert read["data"]["total"] == len(read["data"]["messages"]) == count
    assert all({"date", "time", "sender", "text"} <= set(message) for message in read["data"]["messages"])
    assert _answer(capsys, "messages", "--chat", chat) == read
    assert _answer(capsys, "history", chat) == {**read, "code": "history_read"}


def test_every_option_narrows_the_conversation(system, capsys):
    chat, count, later = CONVERSATIONS[system]
    assert len(_answer(capsys, "read", chat, "--limit", "1")["data"]["messages"]) == 1
    assert len(_answer(capsys, "read", chat, "--limit", "0")["data"]["messages"]) == count
    assert _answer(capsys, "read", chat, "--since", later)["data"]["total"] == count - 1
    assert _answer(capsys, "read", chat, "--until", later)["data"]["total"] == 1
    assert _answer(capsys, "read", chat, "--since", "yesterday")["code"] == "invalid_time"


@pytest.mark.parametrize(("arguments", "result_key"), [(("chats",), "chats"), (("search", "hello"), "messages")])
def test_database_commands_treat_nonpositive_limits_as_unlimited(tmp_path, monkeypatch, capsys, arguments, result_key):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    monkeypatch.setattr(chat_reading, "select_chat_database_provider", FakeChatDatabaseProvider)
    all_results = _answer(capsys, *arguments)["data"][result_key]
    assert len(all_results) == 2
    assert _answer(capsys, *arguments, "--limit", "1")["data"][result_key] == all_results[:1]
    assert _answer(capsys, *arguments, "--limit", "0")["data"][result_key] == all_results
    assert _answer(capsys, *arguments, "--limit", "-1")["data"][result_key] == all_results
