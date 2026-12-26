"""Made-up chats in memory, shaped like the KakaoTalk database, for the demo and for trying the briefing."""

import json
import sqlite3
import time

from pro_katalk.platform.chat_database_provider import ChatDatabase

OWN_USER_ID = 1
HOUR = 3600
SCHEMA = """
CREATE TABLE NTChatRoom(chatId INT, linkId INT DEFAULT 0, type INT DEFAULT 0, chatName TEXT, pushAlert INT DEFAULT 1,
  lastUpdatedAt INT, lastLogId INT DEFAULT 0, countOfNewMessage INT DEFAULT 0, lastSeenLogId INT DEFAULT 0,
  activeMembersCount INT DEFAULT 2, directChatMemberUserId INT DEFAULT 0, displayMemberIds BLOB, favorite INT DEFAULT 0,
  pin INT DEFAULT -1, extra TEXT);
CREATE TABLE NTChatMessage(
    chatId INT, logId INT, authorId INT, type INT DEFAULT 1, message TEXT, attachment TEXT, sentAt INT, status INT);
CREATE TABLE NTUser(userId INT, friendNickName TEXT, displayName TEXT, nickName TEXT, userType INT DEFAULT 0);
CREATE TABLE NTOpenLink(linkId INT, linkName TEXT, pushAlert INT DEFAULT 1);
CREATE TABLE NTChatMeta(chatId INT, type INT, authorId INT, updatedAt INT, noticeText TEXT, content TEXT);
CREATE TABLE NTEvent(eventType INT, chatId INT, subject TEXT, note TEXT, locationInfo TEXT, startAt INT, endAt INT, isAllDay INT);
"""
# user id -> (Korean name, English name, userType; 1 is a channel)
PEOPLE = {2: ("민아", "Mina", 0), 3: ("준호", "Junho", 0), 4: ("서연", "Seoyeon", 0), 5: ("동네마트", "Corner Mart", 1),
          6: ("지훈", "Jihoon", 0)}
# chat id -> (Korean title, English title, other user id for a direct chat, unread)
ROOMS = {101: ("", "", 2, 2), 102: ("", "", 3, 0), 103: ("스터디방", "Study group", 0, 4),
         104: ("동아리 단톡", "Club chat", 0, 12),
         105: ("", "", 5, 1), 106: ("", "", 6, 0)}
# (chat id, sender id, hours ago, Korean text, English text, reply to my message)
MESSAGES = (
    (101, OWN_USER_ID, 27, "이번 주말에 볼까?", "Want to meet this weekend?", False),
    (101, 2, 20, "좋아! 토요일 12시 30분 괜찮아?", "Sure! Is Saturday 12:30 OK for you?", False),
    (101, 2, 19, "ㅋㅋㅋ", "lol", False),
    (102, 3, 9, "발표 자료 언제쯤 받을 수 있을까?", "When can I get the slides?", False),
    (102, OWN_USER_ID, 8, "오늘 밤 10시까지 보내 줄게", "I'll send them by 10 tonight", False),
    (103, OWN_USER_ID, 30, "과제 다들 언제까지야?", "When is the assignment due?", False),
    (103, 4, 6, "교수님이 마감 오늘 23시 59분이라고 하셨어", "The professor said it is due today at 23:59", True),
    (104, OWN_USER_ID, 50, "회비 냈어요", "I paid the fee", False),
    (104, 6, 5, "다음 주 금요일 7시 회식 참석 여부 알려 주세요", "Please say if you can join the dinner next Friday at 7", False),
    (104, 3, 2, "사진 올려요", "Sharing photos", False),
    (105, 5, 3, "(광고) 주말 특가 안내", "(Ad) Weekend sale", False),
    (106, OWN_USER_ID, 14, "그때 빌린 책 내일 가져다줄까?", "Shall I bring the book back tomorrow?", False),
)


class DemoChatDatabaseProvider:
    platform_name = "demo"

    def __init__(self, language: str = "ko"):
        self.language_index = 0 if language == "ko" else 1

    def open_chat_database(self) -> ChatDatabase:
        connection = sqlite3.connect(":memory:")
        connection.executescript(SCHEMA)
        self._fill(connection, int(time.time()))
        return ChatDatabase(connection=connection, own_user_id=OWN_USER_ID)

    def _fill(self, connection, now: int) -> None:
        index = self.language_index
        for user_id, person in PEOPLE.items():
            connection.execute(
                "INSERT INTO NTUser(userId, friendNickName, userType) VALUES (?, ?, ?)", (user_id, person[index], person[2])
            )
        for chat_id, (korean, english, other_user_id, unread) in ROOMS.items():
            connection.execute(
                "INSERT INTO NTChatRoom(chatId, chatName, directChatMemberUserId, countOfNewMessage, lastUpdatedAt) "
                "VALUES (?, ?, ?, ?, 0)",
                (chat_id, (korean, english)[index], other_user_id, unread),
            )
        log_id_of_own_message = {}
        for log_id, (chat_id, sender_id, hours_ago, korean, english, is_reply) in enumerate(
            sorted(MESSAGES, key=lambda message: -message[2]), start=1
        ):
            attachment, type_code = None, 1
            if is_reply:
                type_code = 26
                attachment = json.dumps({
                    "src_logId": log_id_of_own_message[chat_id], "src_userId": OWN_USER_ID, "src_type": 1, "src_message": "",
                })
            if sender_id == OWN_USER_ID:
                log_id_of_own_message[chat_id] = log_id
            sent_at = now - hours_ago * HOUR
            connection.execute(
                "INSERT INTO NTChatMessage(chatId, logId, authorId, type, message, attachment, sentAt) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (chat_id, log_id, sender_id, type_code, (korean, english)[index], attachment, sent_at),
            )
            connection.execute(
                "UPDATE NTChatRoom SET lastUpdatedAt = ?, lastLogId = ? WHERE chatId = ?", (sent_at, log_id, chat_id)
            )
        connection.execute(
            "INSERT INTO NTEvent VALUES (0, 103, ?, '', '', ?, ?, 0)",
            (("중간발표", "Midterm presentation")[index], now + 40 * HOUR, now + 41 * HOUR),
        )
