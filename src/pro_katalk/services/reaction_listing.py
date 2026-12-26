"""The usable reactions: listed by set, or searched with the user's words."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.reaction_catalog import bare_name, build_keys, search_entries
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.automatic_login import log_in_if_asked
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.reaction_preferences import load_cached_catalog, load_reaction_preferences, save_catalog
from pro_katalk.services.reaction_target import load_target, pick_verified_room, resolve_screen_room
from pro_katalk.services.screen_lock import hold_screen_lock


def require_cached_catalog() -> list:
    entries = load_cached_catalog()
    if not entries:
        raise ProKaTalkError(
            "reaction_list_not_read",
            "The reaction list has not been read on this computer yet",
            ["If the user agrees to open that room (marks it read): pro-katalk react <chat> <log_id> --list"],
        )
    return entries


def search_reactions(words: str) -> CommandResult:
    """Candidates for the user's words, from the list read last; the agent or user picks one key"""
    entries = require_cached_catalog()
    keys = build_keys(entries)
    found = [
        # 목록에는 쓸 수 있는 것만 나옴: 잠긴 리액션은 피커의 검색에만 있음
        {"key": keys[index], "set": entries[index][0], "name": bare_name(entries[index][1]), "is_locked": False}
        for index in search_entries(entries, words)
    ]
    next_steps = ["One match: pass its key. Several: ask the user which one, never pick for them"]
    if not found:
        next_steps = ["Try fewer or other words, or show the sets: pro-katalk react --list"]
    return CommandResult(
        is_ok=True,
        code="reactions_found" if found else "reaction_search_empty",
        summary=f"{len(found)} usable reaction(s) match",
        data={"matches": found},
        next_steps=next_steps,
        hints=["Locked reactions are not listed and cannot be used"],
    )


def list_reactions(chat_selector: str | None, log_id: int | None, screen_title: str | None = None) -> CommandResult:
    """The saved list, or with a chat and message a fresh one from that message's picker (nothing is pressed)"""
    if chat_selector is None:
        entries = require_cached_catalog()
    else:
        database = open_database()
        preferences = load_send_preferences()
        chat_id, room_name = resolve_screen_room(chat_selector, screen_title, database, preferences)
        target = load_target(database, chat_id, room_name, log_id)
        log_in_if_asked()
        with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
            picked = pick_verified_room(screen, chat_id, room_name, screen_title, preferences)
            with screen.open_chat(picked.row) as chat, chat.open_reaction_picker(
                target.history, target.index, screen_title is not None
            ) as picker:
                entries = picker.list_reactions()
        save_catalog(entries)
    reactions_by_set: dict[str, list[str]] = {}
    for (set_name, _), key in zip(entries, build_keys(entries), strict=True):
        reactions_by_set.setdefault(set_name, []).append(key.split("/", 1)[1])
    return CommandResult(
        is_ok=True,
        code="reactions_listed",
        summary=f"{len(entries)} usable reaction(s)",
        data={"default_reaction": load_reaction_preferences().default_reaction, "reactions_by_set": reactions_by_set},
        hints=["The key of a reaction is <set>/<name>, for example 기본/체크"],
    )
