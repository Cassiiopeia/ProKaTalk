"""The promise that matters most: a message goes to one clearly named chat, or nowhere."""

import json

import pytest

from pro_katalk.cli.main import main
from pro_katalk.services import message_sending, room_cache
from pro_katalk.testing.fake_chat_screen import FakeChatScreen

ROOM_NAMES = ["trip crew~", "work", "work!"]


@pytest.fixture(autouse=True)
def home_without_confirmation(monkeypatch, tmp_path):
    """These tests are about picking the room; the user's yes is covered in test_send_guard.py."""
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "config.json").write_text('{"send": {"requires_confirmation": false}}', encoding="utf-8")


@pytest.mark.parametrize(
    ("requested_name", "expected_code", "expected_room"),
    [
        ("tripcrew", "sent", "trip crew~"),
        ("work", "sent", "work"),
        ("wo rk", "chat_name_ambiguous", None),
        ("trip", "chat_not_found", None),
    ],
)
def test_text_goes_to_one_clear_match_or_nowhere(monkeypatch, capsys, requested_name, expected_code, expected_room):
    screen = FakeChatScreen(ROOM_NAMES)
    monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
    main(["send", requested_name, "hello"])
    assert json.loads(capsys.readouterr().out)["code"] == expected_code
    assert screen.sent == ([(expected_room, "hello")] if expected_room else [])


@pytest.mark.parametrize(
    ("room_names", "requested_name", "expected_code"),
    [
        (["ᴅᴇᴍᴏ ʀᴏᴏᴍ"], "demo room", "sent"),
        (["ᴅᴇᴍᴏ ʀᴏᴏᴍ", "demo room!"], "demoroom", "chat_name_ambiguous"),
        (["ᴅᴇᴍᴏ ʀᴏᴏᴍ", "demo room"], "demo room", "sent"),
    ],
)
def test_styled_letters_are_found_through_the_cache(monkeypatch, capsys, room_names, requested_name, expected_code):
    screen = FakeChatScreen(room_names)
    monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
    monkeypatch.setattr(room_cache, "select_chat_screen_provider", lambda: screen)
    main(["rooms", "--refresh"])
    capsys.readouterr()
    main(["send", requested_name, "hello"])
    assert json.loads(capsys.readouterr().out)["code"] == expected_code
