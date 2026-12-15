"""A user with several NTUser rows must not repeat their messages or their direct chat."""

from __future__ import annotations

from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services import chat_reading
from pro_katalk.testing.fake_chat_database import FakeChatDatabaseProvider


def _database_with_a_user_of_two_rows() -> ChatDatabase:
    database = FakeChatDatabaseProvider().open_chat_database()
    database.connection.executescript(
        """
        INSERT INTO NTUser VALUES (7, 'Sam', 'Sam', 'Sam'), (7, 'Sam', 'Sam', 'Sam');
        INSERT INTO NTChatRoom VALUES (30, 0, 7, 2, 0, 300, '', NULL);
        INSERT INTO NTChatMessage VALUES (30, 5, 7, 1, 'once', 300, NULL);
        """
    )
    return database


def test_each_message_and_each_chat_appears_once():
    database = _database_with_a_user_of_two_rows()
    messages = chat_reading.read_messages("30", database=database)
    assert [message.text for message in messages] == ["once"]
    assert [chat.chat_id for chat in chat_reading.list_chats(0, database)].count(30) == 1
