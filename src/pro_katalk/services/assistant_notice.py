"""One line to the chat with yourself for every grant, so one the user did not mean to give is seen on the phone."""

from datetime import datetime

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.assistant_grants import (
    CALLERS_ANYONE,
    CALLERS_ME,
    CALLERS_PEOPLE,
    MODE_ALL,
    Grant,
    fingerprint,
)
from pro_katalk.services.assistant_judging import NOTICE_PREFIX
from pro_katalk.services.assistant_log import EVENT_ON, read_log, write_log
from pro_katalk.services.confirmation_policy import ACTION_SEND_TEXT
from pro_katalk.services.message_sending import send_message


def tell_the_user(grant: Grant, room: str) -> str:
    """Logged with the grant's fingerprint first: told once, whether or not the line gets through"""
    write_log(EVENT_ON, grant.chat_id, "announced", grant=fingerprint(grant), until=grant.until, callers=grant.callers,
              caller_ids=grant.caller_ids, react_to=grant.react_to, mode=grant.mode)
    who = {CALLERS_ME: "나만", CALLERS_PEOPLE: "지정한 사람", CALLERS_ANYONE: "누구나"}[grant.callers]
    ending = datetime.fromtimestamp(grant.until).strftime("%m-%d %H:%M")
    text = f"{NOTICE_PREFIX} 비서를 켰어요: {room} · {ending}까지 · 부를 수 있는 사람: {who}"
    text += " · 부르지 않아도 답함" if grant.mode == MODE_ALL else ""
    try:
        result = send_message(None, text, [], False, granted_actions=(ACTION_SEND_TEXT,))
    except Exception as error:  # noqa: BLE001 — the grant stands; the answer says the notice did not go
        code = error.code if isinstance(error, ProKaTalkError) else type(error).__name__
    else:
        code = result.code
    write_log(EVENT_ON, grant.chat_id, f"notice_{code}")
    return "sent" if code == "sent" else f"not_sent ({code}): tell the user yourself that it is on"


def announce_if_unknown(grant: Grant, room: str) -> None:
    """A grant that reached the files some other way than turning on is told before it is first used"""
    if not any(entry.get("grant") == fingerprint(grant) for entry in read_log()):
        tell_the_user(grant, room)
