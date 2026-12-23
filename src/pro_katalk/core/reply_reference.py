"""The message a reply answers, as KakaoTalk keeps it inside the reply's attachment."""

import json
from dataclasses import dataclass

# NTChatMessage.type of a reply
REPLY_TYPE = 26


@dataclass(frozen=True)
class ReplyReference:
    log_id: int
    author_id: int
    type_code: int
    text: str


def parse_reply_reference(type_code: int, attachment_text: str | None) -> ReplyReference | None:
    """None when the message is not a reply or the attachment cannot be read"""
    if type_code != REPLY_TYPE:
        return None
    try:
        attachment = json.loads(attachment_text or "")
        return ReplyReference(
            int(attachment["src_logId"]),
            int(attachment["src_userId"]),
            int(attachment.get("src_type") or 1),
            str(attachment.get("src_message") or ""),
        )
    except (ValueError, KeyError, TypeError):
        return None
