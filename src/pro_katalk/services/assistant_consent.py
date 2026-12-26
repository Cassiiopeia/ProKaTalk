"""What the user says yes to when the assistant is turned on: who may call, by id, and in plain words."""

from datetime import datetime

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.assistant_grants import (
    CALLERS_ANYONE,
    CALLERS_ME,
    CALLERS_PEOPLE,
    MODE_ALL,
    REACT_BOTH,
    REACT_MINE,
    REACT_OTHERS,
)
from pro_katalk.services.assistant_limits import UNASKED_ANSWERS_PER_ROOM_PER_HOUR, read_capped

# The name the user saved first; displayName and nickName are what people choose for themselves
ROOM_WRITERS_SQL = """
SELECT m.authorId, max(m.sentAt),
       max(coalesce(u.friendNickName, '')), max(coalesce(u.displayName, '')), max(coalesce(u.nickName, ''))
FROM NTChatMessage m
LEFT JOIN NTUser u ON u.userId = m.authorId
WHERE m.chatId = ? AND m.authorId != ?
GROUP BY m.authorId
ORDER BY max(m.sentAt) DESC
"""
REACTED_TO = {
    REACT_MINE: ("your calls", "내가 부른 글"),
    REACT_OTHERS: ("every message of other people", "다른 사람의 모든 글"),
    REACT_BOTH: ("your calls and every message of other people", "내가 부른 글과 다른 사람의 모든 글"),
}


def _list_writers(database: ChatDatabase, chat_id: int) -> list[dict]:
    writers = []
    for user_id, last_at, saved_name, display_name, nickname in database.connection.execute(
        ROOM_WRITERS_SQL, (chat_id, database.own_user_id)
    ).fetchall():
        writers.append({
            "id": user_id,
            "name": saved_name or display_name or nickname or "(no name)",
            # False: they chose this name, and can choose anybody's
            "is_saved_friend_name": bool(saved_name),
            "last_message": datetime.fromtimestamp(last_at or 0).isoformat(timespec="minutes"),
            "names": {saved_name, display_name, nickname},
        })
    return writers


def _shown(writer: dict) -> dict:
    return {key: value for key, value in writer.items() if key != "names"}


def parse_callers(database: ChatDatabase, chat_id: int, text: str) -> tuple[str, list[dict]]:
    """"me", "anyone", or sender ids of people who wrote here. A name only lists who it could be: ids decide"""
    if text in (CALLERS_ME, CALLERS_ANYONE):
        return text, []
    words = [part.strip() for part in text.split(",") if part.strip()]
    writers = _list_writers(database, chat_id)
    if not words or not all(word.isdecimal() for word in words):
        candidates = [_shown(w) for w in writers if any(word in w["names"] for word in words)]
        raise ProKaTalkError(
            "assistant_caller_choose",
            "Callers are chosen by id; nothing was changed",
            ["Show the user these people and ask which one, then: --callers <id>,<id>"],
            data={"candidates": candidates or [_shown(w) for w in writers[:10]], "is_name_found": bool(candidates)},
        )
    by_id = {writer["id"]: writer for writer in writers}
    unknown = [word for word in words if int(word) not in by_id]
    if unknown:
        raise ProKaTalkError(
            "assistant_caller_unknown", "An id belongs to nobody who wrote in this room; nothing was changed",
            ["pro-katalk assistant on <chat> --callers <name> --until <time>"], data={"unknown": unknown},
        )
    return CALLERS_PEOPLE, [_shown(by_id[int(word)]) for word in words]


def describe_grant(
    callers: str, people: list[dict], react_to: str, mode: str, call_words: list[str]
) -> tuple[str, str]:
    """(English, Korean) sentences built from the real values, so the yes covers no more than it reads"""
    named = ", ".join(
        person["name"] + ("" if person["is_saved_friend_name"] else " (their own chosen name)") for person in people)
    named_korean = ", ".join(
        person["name"] + ("" if person["is_saved_friend_name"] else "(본인이 지은 이름)") for person in people)
    who, who_korean = {
        CALLERS_ME: ("you", "내가"),
        CALLERS_PEOPLE: (f"you or {named}", f"나나 {named_korean}님이"),
        CALLERS_ANYONE: ("anyone in the room", "이 방의 누구든"),
    }[callers]
    words = ", ".join(call_words)
    minutes = read_capped("assistant.follow_up_minutes")
    per_call = read_capped("assistant.answers_per_call")
    reacted, reacted_korean = REACTED_TO[react_to]
    english = [
        f"Answers right away, without asking, when {who} calls {words}. "
        "A message that only mentions the word is shown to the agent to judge, without a reaction",
        f"Also what you write within {minutes} minutes after an answer, without the word",
        f"Reacts without asking to {reacted}",
        f"Up to {per_call} answers to one message and {UNASKED_ANSWERS_PER_ROOM_PER_HOUR} an hour. "
        "Text, quoted reply and reaction only: no file, forward, delete or edit",
    ]
    korean = [
        f"{who_korean} '{words}'라고 부르면 묻지 않고 바로 답해요. 낱말만 나온 글은 공감 없이 에이전트가 판단해요",
        f"답한 뒤 {minutes}분 안에 내가 쓴 글은 부르는 말이 없어도 받아요",
        f"{reacted_korean}에 묻지 않고 공감해요",
        f"한 글에 답 {per_call}번, 한 시간에 {UNASKED_ANSWERS_PER_ROOM_PER_HOUR}번까지. "
        "글·인용 답장·공감만 하고 파일·전달·삭제·수정은 안 해요",
    ]
    if mode == MODE_ALL:
        english.insert(1, "AND answers what any other person writes here, without being called, whoever may call")
        korean.insert(1, "부르지 않아도 다른 사람 누구의 글에든 묻지 않고 답할 수 있어요")
    return ". ".join(english), ". ".join(korean)
