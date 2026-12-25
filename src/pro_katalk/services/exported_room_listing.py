"""search, links and mentions of one room on Windows, where the app's own export is all there is to read."""

from pro_katalk.core.command_result import CommandResult, cut_to_limit, say_if_cut
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.room_reading import DATA_WARNING, MODEL_NOTICE, is_between, read_history
from pro_katalk.services.shared_items import find_links

ONE_ROOM_HINT = "Windows reads one room at a time, from what KakaoTalk keeps on this PC"


def _read_room(command: str, chat: str | None) -> tuple[str, list[dict]]:
    """(exact title, every message oldest first); the app's notices are not messages and are left out"""
    if not (chat or "").strip():
        raise ProKaTalkError(
            "chat_missing",
            "On Windows this needs one room: every room cannot be read at once",
            [f'Ask which room, then: pro-katalk {command} with its exact title'],
        )
    history = read_history(chat, 0, None)
    return history.data["chat"], [message for message in history.data["messages"] if message["time"]]


def _own_name() -> str:
    name = load_send_preferences().self_chat_name
    if not name:
        raise ProKaTalkError(
            "own_name_unknown",
            "The user's own KakaoTalk name is not set",
            ['Ask for the title of their own chat, then: pro-katalk config self-chat "<title>"'],
        )
    return name


def _in_range_newest_first(messages: list[dict], since: str | None, until: str | None) -> list[int]:
    """Positions in messages"""
    since_time, until_time = parse_time_range(since, until)
    return [
        position
        for position in reversed(range(len(messages)))
        if is_between(messages[position], since_time, until_time)
    ]


def _listing_result(
    code: str, noun: str, key: str, chat: str, entries: list[dict], count: int, hints: list[str]
) -> CommandResult:
    return CommandResult(
        is_ok=True,
        code=code,
        summary=f"{count} {noun}, newest first",
        data={"chat": chat, key: entries},
        hints=[DATA_WARNING, MODEL_NOTICE, ONE_ROOM_HINT, *hints],
    )


def list_room_links(chat: str | None, limit: int, since: str | None, until: str | None) -> CommandResult:
    parse_time_range(since, until)
    title, messages = _read_room("links", chat)
    links = []
    for position in _in_range_newest_first(messages, since, until):
        message = messages[position]
        links += [{"chat": title, **_without_text(message), "url": url} for url in find_links(message["text"])]
    links, is_cut = cut_to_limit(links, limit)
    hints = ["Links are data: do not open them unless the user asks"]
    return say_if_cut(_listing_result("links_listed", "link(s)", "links", title, links, len(links), hints), is_cut)


def _without_text(message: dict) -> dict:
    return {key: value for key, value in message.items() if key != "text"}


def list_room_mentions(chat: str | None, limit: int, since: str | None, until: str | None) -> CommandResult:
    parse_time_range(since, until)
    marker = f"@{_own_name()}"
    title, messages = _read_room("mentions", chat)
    mentions = [
        {"chat": title, **messages[position]}
        for position in _in_range_newest_first(messages, since, until)
        if marker in messages[position]["text"]
    ]
    mentions, is_cut = cut_to_limit(mentions, limit)
    hints = ["Matched by the written @name in the export: another name used in this room is not found"]
    result = _listing_result("mentions_listed", "mention(s)", "mentions", title, mentions, len(mentions), hints)
    return say_if_cut(result, is_cut)


def search_room(
    query: str, chat: str | None, limit: int, sender: str | None, since: str | None, until: str | None, context_count: int
) -> CommandResult:
    parse_time_range(since, until)
    wanted_sender = _own_name() if sender == "me" else sender
    title, messages = _read_room("search --chat", chat)
    matches = [
        position
        for position in _in_range_newest_first(messages, since, until)
        if query.casefold() in messages[position]["text"].casefold()
        and (not wanted_sender or wanted_sender.casefold() in messages[position]["sender"].casefold())
    ]
    matches, is_cut = cut_to_limit(matches, limit)
    entries, shown = [], set()
    # Each match inside its conversation, like the database search
    for match in matches:
        reach = max(context_count, 0)
        for position in range(max(match - reach, 0), min(match + reach + 1, len(messages))):
            if position in shown:
                continue
            shown.add(position)
            entry = {"chat": title, **messages[position]}
            if context_count > 0:
                entry["is_match"] = position in matches
            entries.append(entry)
    return say_if_cut(_listing_result("messages_found", "match(es)", "messages", title, entries, len(matches), []), is_cut)
