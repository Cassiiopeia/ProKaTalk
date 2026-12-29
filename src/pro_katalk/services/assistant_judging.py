"""What one message is for the assistant: a call, a follow-up, or neither. The unasked rule rests on this."""

from dataclasses import dataclass

from pro_katalk.core.assistant_calls import CALL_SURE, judge_call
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
from pro_katalk.services.assistant_members import normalize_name
from pro_katalk.services.chat_directory import ChatDirectory
from pro_katalk.services.setting_values import read_setting
from pro_katalk.services.speaking_styles import describe_room_style, load_speaking_styles, read_room_facts

KIND_CALL = "call"
KIND_FOLLOW_UP = "follow_up"
KIND_MAYBE = "maybe"  # the calling word is there but it may not be a call
KIND_LIMIT_REACHED = "limit_reached"  # somebody else called too often: told once, not answered unasked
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


@dataclass(frozen=True)
class Voice:
    """How the assistant speaks and is called in one room. The name's one home is the speaking style"""

    openings: tuple[str, ...]  # whole first lines of an assistant message
    words: list[str]  # the assistant's name here, then the other calling words


def read_voice(database: ChatDatabase, chat_id: int) -> Voice:
    """A member's name takes no word away: what others call themselves later must not silence the user.
    A collision is refused when turning on and when the assistant is renamed"""
    style = describe_room_style(read_room_facts(ChatDirectory(database), chat_id), load_speaking_styles())
    opening, mark = (style.get("opening") or "").strip(), (style.get("mark") or "").strip()
    name = (style.get("assistant_name") or "").strip()
    words = [name] if name else []
    words += [word for word in read_setting("assistant.call_words") if word not in words]
    # An opening that is only the name is how one calls it, not how its messages start
    bare_names = {normalize_name(word) for word in words}
    openings = tuple(dict.fromkeys(
        line for line in (opening, f"{mark} {opening}".strip())
        if line and normalize_name(line.strip("!?.,~ ")) not in bare_names))
    return Voice(openings, words)


def is_from_assistant(grant: Grant, message: Message, voice: Voice) -> bool:
    """The record of what was sent decides; the opening line only helps where no id could be recorded"""
    if message.log_id in grant.sent_log_ids:
        return True
    first_line = message.text.split("\n", 1)[0].strip()
    return message.is_own and (first_line.startswith(NOTICE_PREFIX) or first_line in voice.openings)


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


def is_from_others_in_all_mode(grant: Grant, message: Message, voice: Voice) -> bool:
    return (
        grant.mode == MODE_ALL
        and not message.is_own
        and message.sent_at >= grant.listens_from(message.is_own)
        and not is_from_assistant(grant, message, voice)
    )


def judge_message(grant: Grant, message: Message, voice: Voice) -> str:
    """call or maybe: written after the grant began, by someone allowed to call, not the assistant's own words"""
    if message.sent_at < grant.listens_from(message.is_own) or not is_allowed_caller(grant, message):
        return ""
    if is_from_assistant(grant, message, voice):
        return ""
    return judge_call(message.text, voice.words, read_setting("assistant.call_forms"))


def is_calling(grant: Grant, message: Message, voice: Voice) -> bool:
    return judge_message(grant, message, voice) == CALL_SURE


def is_asking_to_stop(grant: Grant, message: Message, voice: Voice) -> bool:
    return (
        message.is_own
        and message.sent_at >= grant.listens_from(message.is_own)
        and message.log_id not in grant.sent_log_ids
        and any(phrase in message.text for phrase in STOP_PHRASES)
        and bool(judge_call(message.text, voice.words, read_setting("assistant.call_forms")))
    )


def is_following_up(grant: Grant, message: Message, voice: Voice) -> bool:
    """The user going on without the calling word, a few minutes after an answer"""
    window_seconds = read_capped("assistant.follow_up_minutes") * SECONDS_PER_MINUTE
    return (
        grant.last_answer_at > 0
        and message.is_own
        and grant.listens_from(True) <= message.sent_at <= grant.last_answer_at + window_seconds
        and not is_from_assistant(grant, message, voice)
    )


def may_react_unasked(grant: Grant, message: Message, voice: Voice) -> bool:
    if message.sent_at < grant.listens_from(message.is_own) or is_from_assistant(grant, message, voice):
        return False
    if message.is_own:
        return grant.react_to in (REACT_MINE, REACT_BOTH) and is_calling(grant, message, voice)
    return grant.react_to in (REACT_OTHERS, REACT_BOTH)


def load_message(database: ChatDatabase, chat_id: int, log_id: int) -> Message | None:
    row = database.connection.execute(
        f"SELECT logId, message, authorId, sentAt FROM NTChatMessage WHERE chatId = ? AND logId = ? "
        f"AND type IN {TEXT_MESSAGE_TYPES}", (chat_id, log_id),
    ).fetchone()
    if row is None:
        return None
    return Message(row[0], row[1] or "", row[2] == database.own_user_id, row[3] or 0, row[2])
