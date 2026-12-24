"""Reactions in the database: how many each message got, and which are the user's own."""

import json
from dataclasses import dataclass

from pro_katalk.core.chat_models import ChatMessage
from pro_katalk.services.chat_directory import open_database

# NTChatLogMeta.type of the reaction list
REACTION_META_TYPE = 2


def _count_reactions(content: str | None) -> int:
    try:
        return sum(reaction.get("c", 0) for reaction in json.loads(content or "")["rx"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0


@dataclass(frozen=True)
class ReactionState:
    """Reactions of one message; an id is (kind, emoticon id)"""

    counts: dict[tuple, int]
    names: dict[tuple, str]
    own: frozenset | None  # None when this computer cannot tell which are the user's


def read_reaction_state(database, chat_id: int, log_id: int) -> ReactionState:
    """content lists everyone's reactions; extra.myRx the user's own, valid while extraRevision keeps up"""
    row = database.connection.execute(
        "SELECT content, extra, revision, extraRevision FROM NTChatLogMeta WHERE chatId = ? AND logId = ? AND type = ?",
        (chat_id, log_id, REACTION_META_TYPE),
    ).fetchone()
    if row is None:
        return ReactionState({}, {}, frozenset())
    content, extra, revision, extra_revision = row
    try:
        listed = [reaction for reaction in json.loads(content)["rx"] if reaction.get("c", 0) > 0]
        counts = {(reaction["k"], reaction["o"]): reaction["c"] for reaction in listed}
        names = {(reaction["k"], reaction["o"]): (reaction.get("a") or {}).get("ko", "") for reaction in listed}
    except (ValueError, KeyError, TypeError, AttributeError):
        return ReactionState({}, {}, None)
    if not counts:
        return ReactionState({}, {}, frozenset())
    if not extra or extra_revision != revision:
        return ReactionState(counts, names, None)
    try:
        own = frozenset((reaction["k"], reaction["o"]) for reaction in json.loads(extra)["myRx"])
    except (ValueError, KeyError, TypeError):
        own = None
    return ReactionState(counts, names, own)


def find_ids_by_name(database, name: str) -> set[tuple]:
    """Ids this computer has seen under that name"""
    rows = database.connection.execute("SELECT content FROM NTChatLogMeta WHERE type = ?", (REACTION_META_TYPE,))
    found = set()
    for (content,) in rows:
        try:
            found.update((r["k"], r["o"]) for r in json.loads(content)["rx"] if (r.get("a") or {}).get("ko") == name)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return found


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
