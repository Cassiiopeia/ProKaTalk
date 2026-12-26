"""What one message is for the assistant: a call, a follow-up, or neither. The unasked rule rests on this."""

from dataclasses import dataclass

from pro_katalk.core.assistant_calls import is_call
from pro_katalk.core.chat_models import TEXT_MESSAGE_TYPES
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.assistant_grants import (
    CALLERS_ANYONE,
    CALLERS_PEOPLE,
    MODE_ALL,
    REACT_BOTH,
    REACT_MINE,
    REACT_OTHERS,
    Grant,
)
from pro_katalk.services.assistant_limits import read_capped
from pro_katalk.services.chat_directory import ChatDirectory
from pro_katalk.services.setting_values import read_setting
from pro_katalk.services.speaking_styles import describe_room_style, load_speaking_styles, read_room_facts

KIND_CALL = "call"
KIND_FOLLOW_UP = "follow_up"
KIND_MESSAGE = "message"  # mode all: something somebody else wrote, with no calling word
SECONDS_PER_MINUTE = 60
CALL_LIMIT_WINDOW_SECONDS = 10 * SECONDS_PER_MINUTE
# The first word of the tool's own notice to the user's chat
NOTICE_PREFIX = "[pro-katalk]"
# Said by the user with a calling word, in the room itself: the tool turns the assistant off, no agent needed
STOP_PHRASES = ("그만 봐", "그만봐", "비서 꺼", "assistant off")


@dataclass(frozen=True)
class Message:
    log_id: int
    text: str
    is_own: bool
    sent_at: int
    author_id: int = 0


def read_openings(database: ChatDatabase, chat_id: int) -> tuple[str, ...]:
    """How an assistant message starts here: such a message is never a call, whoever's account sent it"""
    style = describe_room_style(read_room_facts(ChatDirectory(database), chat_id), load_speaking_styles())
    return tuple(part for part in (style.get("opening"), style.get("mark")) if part)


def is_from_assistant(grant: Grant, message: Message, openings: tuple[str, ...]) -> bool:
    return message.log_id in grant.sent_log_ids or message.text.startswith((NOTICE_PREFIX, *openings))


def is_allowed_caller(grant: Grant, message: Message) -> bool:
    if message.is_own or grant.callers == CALLERS_ANYONE:
        return True
    return grant.callers == CALLERS_PEOPLE and message.author_id in grant.caller_ids


def is_over_call_limit(grant: Grant, message: Message) -> bool:
    """One other person asking again and again stops being heard for a while"""
    if message.is_own:
        return False
    recent = [
        at for at in grant.call_times_by_sender.get(str(message.author_id), [])
        if message.sent_at - at < CALL_LIMIT_WINDOW_SECONDS
    ]
    return len(recent) >= read_capped("assistant.calls_per_person")


def is_from_others_in_all_mode(grant: Grant, message: Message, openings: tuple[str, ...]) -> bool:
    return (
        grant.mode == MODE_ALL
        and not message.is_own
        and message.sent_at >= grant.started_at
        and not is_from_assistant(grant, message, openings)
    )


def is_calling(grant: Grant, message: Message, openings: tuple[str, ...]) -> bool:
    """A call: after the grant began, by someone allowed to call, not the assistant's own words"""
    return (
        message.sent_at >= grant.started_at
        and is_allowed_caller(grant, message)
        and not is_from_assistant(grant, message, openings)
        and is_call(message.text, read_setting("assistant.call_words"))
    )


def is_asking_to_stop(grant: Grant, message: Message, openings: tuple[str, ...]) -> bool:
    return (
        message.is_own
        and is_calling(grant, message, openings)
        and any(phrase in message.text for phrase in STOP_PHRASES)
    )


def is_following_up(grant: Grant, message: Message, openings: tuple[str, ...]) -> bool:
    """The user going on without the calling word, a few minutes after an answer"""
    window_seconds = read_capped("assistant.follow_up_minutes") * SECONDS_PER_MINUTE
    return (
        grant.last_answer_at > 0
        and message.is_own
        and grant.started_at <= message.sent_at <= grant.last_answer_at + window_seconds
        and not is_from_assistant(grant, message, openings)
    )


def may_react_unasked(grant: Grant, message: Message, openings: tuple[str, ...]) -> bool:
    if message.sent_at < grant.started_at or is_from_assistant(grant, message, openings):
        return False
    if message.is_own:
        return grant.react_to in (REACT_MINE, REACT_BOTH) and is_calling(grant, message, openings)
    return grant.react_to in (REACT_OTHERS, REACT_BOTH)


def load_message(database: ChatDatabase, chat_id: int, log_id: int) -> Message | None:
    row = database.connection.execute(
        f"SELECT logId, message, authorId, sentAt FROM NTChatMessage WHERE chatId = ? AND logId = ? "
        f"AND type IN {TEXT_MESSAGE_TYPES}", (chat_id, log_id),
    ).fetchone()
    if row is None:
        return None
    return Message(row[0], row[1] or "", row[2] == database.own_user_id, row[3] or 0, row[2])
