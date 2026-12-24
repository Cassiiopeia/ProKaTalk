"""Links people shared, and messages that mention the user."""

import json
import re

from pro_katalk.core.chat_models import TEXT_MESSAGE_TYPES
from pro_katalk.services.chat_directory import ChatDirectory, build_filter, describe_moment, open_database

LINK_PATTERN = re.compile(r"https?://[^\s<>\"']+")
# Punctuation that ends a sentence, not a link
LINK_TRAILING_CHARACTERS = ".,;:!?)]}"


def find_links(text: str) -> list[str]:
    return [found.rstrip(LINK_TRAILING_CHARACTERS) for found in LINK_PATTERN.findall(text)]


def _text_messages(database, chat_selector, since, until, extra_condition: str):
    """Text and reply messages (newest first) matching one more SQL condition"""
    condition, parameters = build_filter(database, "chatId", "sentAt", chat_selector, since, until)
    marks = ", ".join("?" * len(TEXT_MESSAGE_TYPES))
    return database.connection.execute(
        "SELECT chatId, logId, authorId, sentAt, message, attachment FROM NTChatMessage "
        f"WHERE type IN ({marks}) AND {extra_condition} AND {condition} ORDER BY sentAt DESC",
        (*TEXT_MESSAGE_TYPES, *parameters),
    )


def _entry(directory: ChatDirectory, chat_id: int, log_id: int, author_id: int, sent_at: int) -> dict:
    return {
        "chat_id": chat_id,
        "chat": directory.room_name(chat_id),
        "log_id": log_id,
        "sender": directory.user_name(author_id),
        **describe_moment(sent_at),
    }


def list_links(chat_selector: str | None, limit: int, since: str | None, until: str | None) -> list[dict]:
    database = open_database()
    directory = ChatDirectory(database)
    links = []
    for chat_id, log_id, author_id, sent_at, message_text, _attachment in _text_messages(
        database, chat_selector, since, until, "message LIKE '%http%'"
    ):
        for url in find_links(message_text or ""):
            links.append({**_entry(directory, chat_id, log_id, author_id, sent_at), "url": url})
        if 0 < limit <= len(links):
            return links[:limit]
    return links


def mentions_user(attachment_text: str | None, user_id: int) -> bool:
    try:
        mentions = json.loads(attachment_text or "")["mentions"]
        return any(mention.get("user_id") == user_id for mention in mentions)
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def list_mentions(chat_selector: str | None, limit: int, since: str | None, until: str | None) -> list[dict]:
    database = open_database()
    directory = ChatDirectory(database)
    mentions = []
    for chat_id, log_id, author_id, sent_at, message_text, attachment_text in _text_messages(
        database, chat_selector, since, until, "attachment LIKE '%\"mentions\"%'"
    ):
        if not mentions_user(attachment_text, database.own_user_id):
            continue
        mentions.append({**_entry(directory, chat_id, log_id, author_id, sent_at), "text": message_text or ""})
        if 0 < limit <= len(mentions):
            break
    return mentions
