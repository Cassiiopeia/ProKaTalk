"""Room notices and Talk board posts from the local database."""

from datetime import datetime

from pro_katalk.core.board_content import parse_board_notices, parse_post_attachment
from pro_katalk.services.chat_directory import ChatDirectory, build_filter, describe_moment, open_database

# NTChatMeta.type of the notice a room shows on top
NOTICE_META_TYPE = 1
# NTChatMessage.type whose attachment holds board parts: 14 poll, 24 post, 97 and 98 post updates
POST_TYPE_CODES = (14, 24, 97, 98)


def _board_time(created_at: str | None) -> int:
    """ISO time in UTC > epoch seconds; 0 when unreadable"""
    try:
        return int(datetime.fromisoformat((created_at or "").replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


def _notice_entry(directory: ChatDirectory, chat_id: int, created_at: int, author_id: int, **fields) -> dict:
    return {
        "chat_id": chat_id,
        "chat": directory.room_name(chat_id),
        "by": directory.user_name(author_id),
        **describe_moment(created_at),
        "sent_at": created_at,
        **fields,
    }


def _board_notices(directory: ChatDirectory, condition: str, parameters: list) -> list[dict]:
    """Notices the board (talk calendar and posts) keeps with each room"""
    rows = directory.database.connection.execute(
        f"SELECT chatId, extra FROM NTChatRoom WHERE extra LIKE '%moimMetaData%' AND {condition}", parameters
    ).fetchall()
    return [
        _notice_entry(
            directory, chat_id, _board_time(notice.get("created_at")), notice.get("owner_id") or 0,
            kind=(notice.get("type") or "text").lower(), text=notice.get("content") or "", is_current=notice["is_current"],
        )
        for chat_id, extra in rows
        for notice in parse_board_notices(extra)
    ]


def _old_style_notices(directory: ChatDirectory, condition: str, parameters: list) -> list[dict]:
    """Notices set the old way (before the board); used only for rooms the board has none for"""
    rows = directory.database.connection.execute(
        "SELECT chatId, authorId, updatedAt, coalesce(nullif(noticeText, ''), content) FROM NTChatMeta "
        f"WHERE type = ? AND {condition}",
        (NOTICE_META_TYPE, *parameters),
    ).fetchall()
    return [
        _notice_entry(directory, chat_id, updated_at or 0, author_id, kind="text", text=text or "", is_current=True)
        for chat_id, author_id, updated_at, text in rows
    ]


def list_notices(chat_selector: str | None, limit: int, has_history: bool) -> list[dict]:
    """Newest first; only the notice on top of each room unless has_history"""
    database = open_database()
    directory = ChatDirectory(database)
    condition, parameters = build_filter(database, "chatId", "0", chat_selector)
    notices = _board_notices(directory, condition, parameters)
    board_chat_ids = {notice["chat_id"] for notice in notices}
    notices += [
        notice for notice in _old_style_notices(directory, condition, parameters) if notice["chat_id"] not in board_chat_ids
    ]
    if not has_history:
        notices = [notice for notice in notices if notice["is_current"]]
    notices.sort(key=lambda notice: notice["sent_at"], reverse=True)
    for notice in notices:
        del notice["sent_at"]
    return notices[:limit] if limit > 0 else notices


def list_posts(
    chat_selector: str | None, limit: int, since: str | None, until: str | None, query: str | None
) -> list[dict]:
    """Newest first; a post shared again (poll closed, edited) is listed once, in its newest form"""
    database = open_database()
    directory = ChatDirectory(database)
    condition, parameters = build_filter(database, "chatId", "sentAt", chat_selector, since, until)
    marks = ", ".join("?" * len(POST_TYPE_CODES))
    cursor = database.connection.execute(
        f"SELECT chatId, logId, authorId, sentAt, message, attachment FROM NTChatMessage "
        f"WHERE type IN ({marks}) AND {condition} ORDER BY sentAt DESC",
        (*POST_TYPE_CODES, *parameters),
    )
    posts, seen_post_urls = [], set()
    for chat_id, log_id, author_id, sent_at, message_text, attachment_text in cursor:
        post = parse_post_attachment(attachment_text)
        if post is None or (post["post_url"] and post["post_url"] in seen_post_urls):
            continue
        seen_post_urls.add(post["post_url"])
        writer_user_id = post.pop("writer_user_id") or author_id
        post["text"] = post["text"] or message_text or ""
        if query and query.casefold() not in f"{post['title']} {post['text']} {post['poll']}".casefold():
            continue
        posts.append({
            "chat_id": chat_id,
            "chat": directory.room_name(chat_id),
            "log_id": log_id,
            "by": directory.user_name(writer_user_id),
            **describe_moment(sent_at),
            **post,
        })
        if 0 < limit <= len(posts):
            break
    return posts
