"""One flow for what wait reads: take unread rows > say what each is > mark them read. Nothing is read twice or lost."""

from pro_katalk.core.assistant_calls import CALL_MAYBE, CALL_SURE
from pro_katalk.core.chat_models import PENDING_LOG_ID, TEXT_MESSAGE_TYPES
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.assistant_grants import ANSWER_LOCK_NAME, Grant, find_grant, hold_lock, update_grant
from pro_katalk.services.assistant_judging import (
    KIND_CALL,
    KIND_FOLLOW_UP,
    KIND_LIMIT_REACHED,
    KIND_MAYBE,
    KIND_MESSAGE,
    Message,
    Voice,
    is_following_up,
    is_from_others_in_all_mode,
    is_over_call_limit,
    judge_message,
)
from pro_katalk.services.chat_reading import MESSAGE_SQL

# More than this waits for the next take
SCAN_LIMIT = 50
# An answer being sent may take this long: what it sent is recorded before it can be read here
CLAIM_WAIT_SECONDS = 120.0


def take_rows(database: ChatDatabase, chat_id: int) -> list[tuple]:
    """The unread rows, marked read in the same locked step: two waits never get one message"""
    with hold_lock(ANSWER_LOCK_NAME, CLAIM_WAIT_SECONDS):
        grant = find_grant(chat_id)
        if grant is None:
            return []
        rows = database.connection.execute(
            f"{MESSAGE_SQL} WHERE m.chatId = ? AND m.logId > ? AND m.logId != ? AND m.type IN {TEXT_MESSAGE_TYPES} "
            f"ORDER BY m.logId LIMIT ?", (chat_id, grant.seen_log_id, PENDING_LOG_ID, SCAN_LIMIT),
        ).fetchall()
        if rows:
            update_grant(chat_id, lambda saved: setattr(saved, "seen_log_id", max(saved.seen_log_id, rows[-1][1])))
        return rows


def to_message(row: tuple, database: ChatDatabase) -> Message:
    return Message(row[1], row[4] or "", row[2] == database.own_user_id, row[5] or 0, row[2])


def classify(grant: Grant, voice: Voice, messages: list[Message]) -> dict[int, str]:
    """log id > kind, for the messages that are for the assistant. The grant given here counts the calls of others
    and notes whose limit was told: save it only for the messages that are handed over"""
    kinds: dict[int, str] = {}
    for message in messages:
        level = judge_message(grant, message, voice)
        if level == CALL_SURE:
            kind = KIND_CALL
        elif is_following_up(grant, message, voice):
            kind = KIND_FOLLOW_UP
        elif level == CALL_MAYBE:
            kind = KIND_MAYBE
        elif is_from_others_in_all_mode(grant, message, voice):
            kind = KIND_MESSAGE
        else:
            continue
        if not message.is_own:
            if is_over_call_limit(grant, message):
                # Told once, so the user can be told somebody is being ignored
                if message.author_id in grant.limit_told_ids:
                    continue
                grant.limit_told_ids.append(message.author_id)
                kind = KIND_LIMIT_REACHED
            else:
                grant.call_times_by_sender.setdefault(str(message.author_id), []).append(message.sent_at)
        kinds[message.log_id] = kind
    return kinds
