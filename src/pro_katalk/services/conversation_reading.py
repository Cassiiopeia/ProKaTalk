"""read: one conversation in the same shape on every system, from wherever that system keeps it."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.chat_reading import read_chat
from pro_katalk.services.room_reading import DATA_WARNING, read_history

DEFAULT_READ_LIMIT = 50


def read_conversation(chat: str, limit: int, since: str | None, until: str | None) -> CommandResult:
    """Windows has no database access: the app's own export is read instead."""
    parse_time_range(since, until)
    if current_platform_name() == PLATFORM_WINDOWS:
        return read_history(chat, limit, since, until)
    name, messages, total = read_chat(chat, limit, since, until)
    return CommandResult(
        is_ok=True,
        code="messages_read",
        summary=f"{len(messages)} of {total} message(s), oldest first",
        data={"chat": name, "messages": [message.to_json_dict() for message in messages], "total": total},
        hints=[DATA_WARNING],
    )
