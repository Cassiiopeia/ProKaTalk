"""A plain SQLite database shaped like the columns the queries read, with made-up rows."""

import sqlite3

from pro_katalk.platform.chat_database_provider import ChatDatabase

OWN_USER_ID = 1
SCHEMA = """
CREATE TABLE NTChatRoom (
    chatId, linkId, directChatMemberUserId, activeMembersCount, countOfNewMessage, lastUpdatedAt, chatName, displayMemberIds
);
CREATE TABLE NTOpenLink (linkId, linkName);
CREATE TABLE NTUser (userId, friendNickName, displayName, nickName);
CREATE TABLE NTChatMessage (chatId, logId, authorId, type, message, sentAt, attachment);
INSERT INTO NTChatRoom VALUES (10, 0, 0, 3, 0, 200, 'team room', NULL), (20, 0, 0, 2, 0, 100, 'secret room', NULL);
INSERT INTO NTChatMessage VALUES (10, 1, 1, 1, '=SUM(A1) hello', 100, NULL), (20, 2, 1, 1, 'hello secret', 101, NULL);
"""


class FakeChatDatabaseProvider:
    platform_name = "fake"

    def open_chat_database(self) -> ChatDatabase:
        connection = sqlite3.connect(":memory:")
        connection.executescript(SCHEMA)
        return ChatDatabase(connection=connection, own_user_id=OWN_USER_ID)
