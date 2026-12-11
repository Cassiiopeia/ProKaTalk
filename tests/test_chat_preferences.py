"""An excluded chat must not leak through any reading command."""

import json

import pytest

from pro_katalk.cli.main import main
from pro_katalk.core.pro_katalk_paths import HOME_ENVIRONMENT_VARIABLE
from pro_katalk.services import chat_reading
from pro_katalk.testing.fake_chat_database import FakeChatDatabaseProvider


@pytest.fixture
def config_excluding_secret_room(tmp_path, monkeypatch):
    monkeypatch.setenv(HOME_ENVIRONMENT_VARIABLE, str(tmp_path))
    (tmp_path / "config").mkdir()
    config = {"chat_aliases": {"hidden": 20}, "excluded_chat_ids": [20]}
    (tmp_path / "config" / "config.json").write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(chat_reading, "select_chat_database_provider", FakeChatDatabaseProvider)


@pytest.mark.parametrize(
    "arguments",
    [["chats"], ["search", "hello"], ["messages", "--chat", "20"], ["messages", "--chat", "hidden"], ["messages", "--chat", "secret"]],
)
def test_excluded_chat_never_appears(config_excluding_secret_room, capsys, arguments):
    main(arguments)
    assert "secret" not in capsys.readouterr().out
