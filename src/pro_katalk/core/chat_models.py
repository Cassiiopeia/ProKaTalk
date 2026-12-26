"""Chat room and message shapes shared by every layer; no database or OS types in here."""

from dataclasses import asdict, dataclass
from datetime import datetime

CHAT_KIND_DIRECT = "direct"
CHAT_KIND_GROUP = "group"
CHAT_KIND_OPEN = "open"
UNNAMED_CHAT_NAME = "(unnamed)"
UNKNOWN_SENDER_NAME = "(unknown)"
OWN_SENDER_NAME = "me"

# Set on top of the original type when a message was deleted or hidden; the old text stays in the row
DELETED_TYPE_FLAG = 16384
DELETED_TYPE_LABEL = "deleted"
DELETED_MESSAGE_TEXT = "(deleted message)"
SYSTEM_EVENT_TYPE = 0
# logId of a row the server has not accepted yet: replaced by the real id once it has (int64 maximum)
PENDING_LOG_ID = 2**63 - 1

# NTChatMessage.type > readable label; text messages keep their own text
MESSAGE_TYPE_LABELS = {
    0: "system",
    1: "text",
    2: "photo",
    3: "video",
    4: "contact",
    5: "voice",
    6: "emoticon",
    12: "emoticon",
    14: "poll",
    16: "location",
    17: "profile",
    18: "file",
    20: "emoticon",
    23: "search-result",
    24: "post",
    25: "emoticon",
    26: "reply",
    27: "multi-photo",
    51: "call",
    52: "live-talk",
    71: "link-card",
    72: "notification",
    73: "card-list",
    97: "post",
    98: "post",
    100: "card",
}
TEXT_MESSAGE_TYPES = (1, 26)
# NTChatMessage.status of a message deleted on this computer only ("나에게서만 삭제"): the row stays in the database
DELETED_HERE_STATUS = 2
# Bit of NTChatMessage.type of a message deleted for everyone ("모두에게서 삭제")
DELETED_FOR_EVERYONE_TYPE_FLAG = 16384


def not_deleted_here_condition(status_column: str = "status") -> str:
    """SQL condition; name the table in a joined query"""
    return f"coalesce({status_column}, 0) != {DELETED_HERE_STATUS}"


def sent_condition(table: str = "") -> str:
    """SQL condition for who has answered: not deleted for everyone. One deleted on this computer only is still
    with the other side, so it counts, though its content is hidden. Takes DELETED_TYPE_FLAG as its parameter"""
    return f"({table}type < ? OR coalesce({table}status, 0) = {DELETED_HERE_STATUS})"


def cut_long_text(message_fields: dict, maximum_characters: int) -> dict:
    """The same message with a long text cut and marked; read shows it whole"""
    text = message_fields["text"]
    if len(text) <= maximum_characters:
        return message_fields
    return {**message_fields, "text": f"{text[:maximum_characters]}… (cut)"}


def is_deleted_type(type_code: int) -> bool:
    return type_code >= DELETED_TYPE_FLAG


def label_message_type(type_code: int) -> str:
    if is_deleted_type(type_code):
        return DELETED_TYPE_LABEL
    return MESSAGE_TYPE_LABELS.get(type_code, f"type-{type_code}")


@dataclass(frozen=True)
class ChatSummary:
    chat_id: int
    kind: str
    name: str
    member_count: int
    unread_count: int
    last_updated_at: int  # epoch seconds
    is_favorite: bool = False
    is_pinned: bool = False

    def to_json_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ChatMessage:
    chat_id: int
    log_id: int
    sender_name: str
    is_own_message: bool
    type_label: str
    text: str
    sent_at: int  # epoch seconds
    is_unsent: bool = False  # KakaoTalk has not accepted it: nobody else has it

    def to_json_dict(self) -> dict:
        """date, time and sender are the keys every system answers with."""
        moment = datetime.fromtimestamp(self.sent_at)
        # sent_at·sender_name은 date/time·sender와 같은 값이라 싣지 않음 (메시지 50개면 출력의 1/4)
        fields = {key: value for key, value in asdict(self).items() if key not in ("sent_at", "sender_name")}
        if not self.is_unsent:
            del fields["is_unsent"]
        return {**fields, "date": f"{moment:%Y-%m-%d}", "time": f"{moment:%H:%M}", "sender": self.sender_name}
