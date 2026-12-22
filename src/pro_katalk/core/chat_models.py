"""Chat room and message shapes shared by every layer; no database or OS types in here."""

from dataclasses import asdict, dataclass
from datetime import datetime

CHAT_KIND_DIRECT = "direct"
CHAT_KIND_GROUP = "group"
CHAT_KIND_OPEN = "open"
UNNAMED_CHAT_NAME = "(unnamed)"
UNKNOWN_SENDER_NAME = "(unknown)"
OWN_SENDER_NAME = "me"

# NTChatMessage.type > readable label; text messages keep their own text
MESSAGE_TYPE_LABELS = {
    1: "text",
    2: "photo",
    12: "system",
    18: "file",
    20: "emoticon",
    26: "reply",
    27: "multi-photo",
    71: "feed",
    72: "feed",
}
TEXT_MESSAGE_TYPES = (1, 26)


def label_message_type(type_code: int) -> str:
    return MESSAGE_TYPE_LABELS.get(type_code, f"type-{type_code}")


@dataclass(frozen=True)
class ChatSummary:
    chat_id: int
    kind: str
    name: str
    member_count: int
    unread_count: int
    last_updated_at: int  # epoch seconds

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

    def to_json_dict(self) -> dict:
        """date, time and sender are the keys every system answers with."""
        moment = datetime.fromtimestamp(self.sent_at)
        # sent_at·sender_name은 date/time·sender와 같은 값이라 싣지 않음 (메시지 50개면 출력의 1/4)
        fields = {key: value for key, value in asdict(self).items() if key not in ("sent_at", "sender_name")}
        return {**fields, "date": f"{moment:%Y-%m-%d}", "time": f"{moment:%H:%M}", "sender": self.sender_name}
