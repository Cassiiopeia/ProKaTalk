"""What needs the user, in one read: candidates grouped by fixed rules, for the agent to judge and talk through."""

import time
from datetime import datetime, timedelta

from pro_katalk.core.board_content import parse_post_attachment
from pro_katalk.core.briefing_rules import has_date_or_time, is_plain_reaction, looks_like_promise
from pro_katalk.core.chat_models import (
    CHAT_KIND_DIRECT,
    DELETED_TYPE_FLAG,
    PENDING_LOG_ID,
    SYSTEM_EVENT_TYPE,
    is_deleted_type,
    label_message_type,
    sent_condition,
)
from pro_katalk.services.board_reading import POST_TYPE_CODES, list_notices
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_reading import (
    CHAT_SUMMARY_SQL,
    SELF_CHAT_ROOM_TYPE,
    _readable_text,
    _to_chat_summary,
    exclusion_condition,
)
from pro_katalk.services.reply_source import REPLY_TYPE_LABEL, add_reply_sources
from pro_katalk.services.room_filters import list_quiet_chat_ids
from pro_katalk.services.room_records import list_events
from pro_katalk.services.shared_items import mentions_user

# Kept small on purpose: the answer must stay under 3,000 tokens
ANSWER_LIMIT = 8
PROMISE_LIMIT = 5
COMING_LIMIT = 6
WAITING_LIMIT = 4
TEXT_LIMIT = 70
# How far back a room's messages are looked at, and how far ahead a schedule counts
MESSAGES_PER_ROOM = 30
SCHEDULE_AHEAD_DAYS = 7
NOTICE_AGE_DAYS = 3

ROOM_MESSAGES_SQL = (
    "SELECT logId, authorId, type, message, attachment, sentAt FROM NTChatMessage "
    # Delivered messages only: an unsent or deleted one answers nobody and promises nothing
    f"WHERE chatId = ? AND type != ? AND {sent_condition()} AND logId != ? ORDER BY logId DESC LIMIT ?"
)


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= TEXT_LIMIT else f"{text[:TEXT_LIMIT]}…"


def _moment(epoch_seconds: int) -> str:
    return f"{datetime.fromtimestamp(epoch_seconds):%m-%d %H:%M}"


def _text_of(row: tuple) -> str:
    _, _, type_code, message_text, _, _ = row
    text = _readable_text(type_code, message_text)
    label = label_message_type(type_code)
    return text if label in ("text", "reply") else f"[{label}] {text}".strip()


def _read_back_to_own_message(database, chat_id: int, since: int) -> list[tuple]:
    """Newest first. A mention can lie under many later messages: read on until my own last one or the start of the window"""
    count = MESSAGES_PER_ROOM
    while True:
        rows = database.connection.execute(
            ROOM_MESSAGES_SQL, (chat_id, SYSTEM_EVENT_TYPE, DELETED_TYPE_FLAG, PENDING_LOG_ID, count)
        ).fetchall()
        has_own = any(row[1] == database.own_user_id for row in rows)
        if has_own or len(rows) < count or rows[-1][5] < since:
            return rows
        count *= 4


class RoomScan:
    """The newest messages of one active room, read once"""

    def __init__(self, database, directory: ChatDirectory, summary_row: tuple, since: int):
        self.database = database
        self.directory = directory
        summary = _to_chat_summary(summary_row, database)
        self.chat_id, self.name, self.kind = summary.chat_id, summary.name, summary.kind
        self.unread_count = summary.unread_count
        # Newest first
        self.rows = _read_back_to_own_message(database, self.chat_id, since)
        own = database.own_user_id
        self.has_own_message = any(row[1] == own for row in self.rows)
        # Theirs after my last message, newest first
        self.unanswered = []
        for row in self.rows:
            if row[1] == own:
                break
            self.unanswered.append(row)

    def find_message_to_answer(self) -> tuple[str, tuple] | None:
        """(why, row): a mention or a reply to me, else the newest message of a direct chat that says something"""
        own = self.database.own_user_id
        # One the user deleted here is not brought up again
        shown = [row for row in self.unanswered if not is_deleted_type(row[2])]
        for row in shown:
            if mentions_user(row[4], own):
                return "mention", row
            if self._is_reply_to_me(row):
                return "reply", row
        if self.kind != CHAT_KIND_DIRECT:
            return None
        for row in shown:
            if not is_plain_reaction(row[2], row[3] or ""):
                return "direct", row
        return None

    def _is_reply_to_me(self, row: tuple) -> bool:
        if label_message_type(row[2]) != REPLY_TYPE_LABEL:
            return False
        entry = {"chat_id": self.chat_id, "log_id": row[0], "type_label": REPLY_TYPE_LABEL}
        return add_reply_sources(self.database, [entry])[0].get("reply_to", {}).get("is_own_message", False)

    def item(self, row: tuple, **extra) -> dict:
        author_id = row[1]
        return {
            "chat_id": self.chat_id,
            "chat": self.name,
            "from": self.directory.user_name(author_id),
            "at": _moment(row[5]),
            "text": _short(_text_of(row)),
            **extra,
        }


def _scan_rooms(database, directory: ChatDirectory, since: int) -> list[RoomScan]:
    condition, excluded_parameters = exclusion_condition("r.chatId")
    rows = database.connection.execute(
        f"{CHAT_SUMMARY_SQL} WHERE {condition} AND r.lastUpdatedAt >= ? AND r.type != ? ORDER BY r.lastUpdatedAt DESC",
        (*excluded_parameters, since, SELF_CHAT_ROOM_TYPE),
    ).fetchall()
    quiet_chat_ids = list_quiet_chat_ids(database)
    return [RoomScan(database, directory, row, since) for row in rows if row[0] not in quiet_chat_ids]


def _capped(items: list[dict], limit: int) -> tuple[list[dict], int]:
    return items[:limit], max(len(items) - limit, 0)


def _is_still_ahead(event: dict, now: datetime) -> bool:
    """Going on counts; an all-day one lasts until its last day is over, whatever time is stored"""
    start, end = event["start"], event["end"]
    if not start["date"]:
        return False
    last = end if end["date"] else start
    if event["is_all_day"]:
        return max(start["date"], last["date"]) >= f"{now:%Y-%m-%d}"
    return f"{last['date']} {last['time']}" >= f"{now:%Y-%m-%d %H:%M}"


def _list_coming_up(since: int, scans: list[RoomScan], listed_chat_ids: set[int]) -> list[dict]:
    """Schedules ahead, then recent notices and polls, then group messages that name a day or a time"""
    now = datetime.now()
    coming = []
    for event in reversed(list_events(0, None, f"{now + timedelta(days=SCHEDULE_AHEAD_DAYS):%Y-%m-%dT%H:%M}")):
        if not _is_still_ahead(event, now):
            continue
        start = event["start"]
        at = f"{start['date'][5:]} {'(all day)' if event['is_all_day'] else start['time']}"
        coming.append({"kind": "schedule", "chat": event["chat"], "at": at, "text": _short(event["title"])})
    notice_since = f"{now - timedelta(days=NOTICE_AGE_DAYS):%Y-%m-%d}"
    watched = {scan.chat_id for scan in scans}
    for notice in list_notices(None, 0, False):
        if (notice["date"] or "") >= notice_since and notice["chat_id"] in watched:
            coming.append({
                "kind": "notice", "chat_id": notice["chat_id"], "chat": notice["chat"], "from": notice["by"],
                "at": f"{notice['date'][5:]} {notice['time']}", "text": _short(notice["text"]),
            })
    for scan in scans:
        # The rows already read: asking for posts across all chats would scan every message
        for row in scan.rows:
            post = parse_post_attachment(row[4]) if row[2] in POST_TYPE_CODES and row[5] >= since else None
            if post and post["poll"]:
                coming.append(scan.item(row, kind="poll", text=_short(post["poll"]["title"] or post["title"] or "")))
                break
    for scan in scans:
        if scan.kind == CHAT_KIND_DIRECT or not scan.has_own_message or scan.chat_id in listed_chat_ids:
            continue
        for row in scan.rows:
            if row[5] >= since and row[1] != scan.database.own_user_id and has_date_or_time(row[3] or ""):
                coming.append(scan.item(row, kind="message"))
                break
    return coming


def build_briefing(since: int | None) -> dict:
    """Groups in the order to talk about them; every item carries its chat id and a number to answer by"""
    database = open_database()
    directory = ChatDirectory(database)
    since = since if since is not None else int(time.time()) - 24 * 60 * 60
    scans = _scan_rooms(database, directory, since)
    needs_answer, promises, waiting = [], [], []
    listed_chat_ids = set()
    for scan in scans:
        found = scan.find_message_to_answer()
        if found and found[1][5] >= since:
            why, row = found
            needs_answer.append(scan.item(row, why=why, unanswered=len(scan.unanswered)))
            listed_chat_ids.add(scan.chat_id)
        own = database.own_user_id
        for row in scan.rows:
            if row[1] == own and row[5] >= since and looks_like_promise(row[3] or "") and has_date_or_time(row[3] or ""):
                promises.append(scan.item(row))
                break
        newest = scan.rows[0] if scan.rows else None
        is_promise_listed = bool(promises) and promises[-1]["chat_id"] == scan.chat_id
        if newest and newest[1] == own and scan.kind == CHAT_KIND_DIRECT and newest[5] >= since and not is_promise_listed:
            waiting.append(scan.item(newest))
    # Mentions first, then direct chats; the newest of each first (rooms came newest first)
    needs_answer.sort(key=lambda item: item["why"] == "direct")
    other_unread_rooms = sum(1 for scan in scans if scan.unread_count and scan.chat_id not in listed_chat_ids)
    groups, more = {}, {}
    number = 0
    for name, items, limit in (
        ("needs_answer", needs_answer, ANSWER_LIMIT),
        ("i_promised", promises, PROMISE_LIMIT),
        ("coming_up", _list_coming_up(since, scans, listed_chat_ids), COMING_LIMIT),
        ("waiting_for_them", waiting, WAITING_LIMIT),
    ):
        shown, hidden = _capped(items, limit)
        for item in shown:
            number += 1
            item["number"] = number
        groups[name] = shown
        if hidden:
            more[name] = hidden
    return {
        **groups,
        "more": more,
        "other_unread_rooms": other_unread_rooms,
        "since": _moment(since),
        "now": f"{datetime.now():%Y-%m-%d %H:%M (%a)}",
    }
