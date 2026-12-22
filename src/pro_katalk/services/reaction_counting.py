"""How many reactions each message got (which emoji is which is not stored in a readable way)."""

import json

from pro_katalk.core.chat_models import ChatMessage
from pro_katalk.services.chat_directory import open_database

# NTChatLogMeta.type of the reaction list
REACTION_META_TYPE = 2


def _count_reactions(content: str | None) -> int:
    try:
        return sum(reaction.get("c", 0) for reaction in json.loads(content or "")["rx"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0


def with_reaction_counts(messages: list[ChatMessage]) -> list[dict]:
    """Message dicts of one chat; reaction_count only on the messages that have reactions"""
    entries = [message.to_json_dict() for message in messages]
    if not entries:
        return entries
    log_ids = [message.log_id for message in messages]
    database = open_database()
    rows = database.connection.execute(
        "SELECT logId, content FROM NTChatLogMeta WHERE chatId = ? AND type = ? AND logId BETWEEN ? AND ?",
        (messages[0].chat_id, REACTION_META_TYPE, min(log_ids), max(log_ids)),
    ).fetchall()
    counts = {log_id: _count_reactions(content) for log_id, content in rows}
    for entry in entries:
        if counts.get(entry["log_id"]):
            entry["reaction_count"] = counts[entry["log_id"]]
    return entries
