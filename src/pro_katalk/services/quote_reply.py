"""send --quote: the message goes out as KakaoTalk's quoted reply to one message of that chat."""

from dataclasses import dataclass

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import MessageLine
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_chat_preferences
from pro_katalk.services.reaction_target import load_target
from pro_katalk.services.reply_source import read_answered_log_id
from pro_katalk.services.room_identity import RoomIdentity


@dataclass(frozen=True)
class QuotePlan:
    chat_id: int
    log_id: int
    history: list[MessageLine]
    index: int

    def to_shown_dict(self) -> dict:
        return {"log_id": self.log_id, "to_message": self.history[self.index].text}


def plan_quote(log_id: int, identity: RoomIdentity | None) -> QuotePlan:
    if identity is None:
        raise ProKaTalkError(
            "reply_room_not_identified", "The database does not say which chat this is; nothing was sent",
            ["Send without --quote"],
        )
    if identity.chat_id in load_chat_preferences().excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "This chat is on the exclude list", ["pro-katalk config show"])
    target = load_target(
        open_database(), identity.chat_id, identity.name, log_id, "reply", "Send without --quote")
    return QuotePlan(identity.chat_id, log_id, target.history, target.index)


def check_quoted(plan: QuotePlan, delivery: dict) -> dict:
    """Whether the database holds the sent message as a reply to that one"""
    sent_log_id = delivery.get("log_id")
    is_quoted = bool(sent_log_id) and read_answered_log_id(open_database(), plan.chat_id, sent_log_id) == plan.log_id
    return {"log_id": plan.log_id, "is_quote_confirmed": is_quoted}
