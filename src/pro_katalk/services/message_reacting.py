"""react: add a reaction to one message. A press must never take one away, so unsure means nothing is pressed."""

import time
from dataclasses import dataclass

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.reaction_catalog import FALLBACK_REACTION, bare_name, build_keys, find_matches
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token
from pro_katalk.services.data_freshness import SIGN_IN_NEXT_STEP, describe_freshness
from pro_katalk.services.reaction_counting import ReactionState, find_ids_by_name, read_reaction_state
from pro_katalk.services.reaction_listing import require_cached_catalog
from pro_katalk.services.reaction_preferences import (
    load_cached_catalog,
    load_learned_id,
    load_reaction_preferences,
    save_catalog,
    save_learned_id,
)
from pro_katalk.services.reaction_target import ReactionTarget, load_target, pick_verified_room, resolve_screen_room
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.speaking_styles import is_auto_reaction_allowed, load_speaking_styles, resolve_chat_style

PURPOSE = "react"
# The database's name for some reactions, which tells nothing apart
GENERIC_NAME = "이모티콘"
# KakaoTalk writes what it syncs for a room a moment after the room opens
ROOM_SYNC_SECONDS = 1.5
CONFIRM_WAIT_SECONDS = 8.0
CONFIRM_POLL_SECONDS = 0.5


@dataclass(frozen=True)
class ReactRequest:
    chat_selector: str
    log_id: int
    reaction: str | None = None  # None means the default reaction
    should_remove: bool = False
    confirm_token: str | None = None
    screen_title: str | None = None  # only for a chat whose title the database does not store


def _result(code: str, summary: str, is_ok: bool = True, **data) -> CommandResult:
    next_steps = [] if is_ok else ["Tell the user, and check the message in KakaoTalk before trying again"]
    return CommandResult(is_ok=is_ok, code=code, summary=summary, data=data, next_steps=next_steps)


def _resolve_wanted(entries: list, query: str, is_default: bool) -> int:
    """Index of the one reaction meant, or a refusal that names the choices"""
    matches = find_matches(entries, query)
    keys = build_keys(entries)
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ProKaTalkError(
            "reaction_name_ambiguous",
            f"{len(matches)} reactions have this name; no reaction was changed",
            ["Ask the user which one, then pass its key"],
            data={"candidates": [keys[index] for index in matches]},
        )
    if is_default:
        raise ProKaTalkError(
            "default_reaction_unavailable",
            "The default reaction is not usable on this account (missing or locked); no reaction was changed",
            [
                f'Ask the user whether to use the basic check: pass "{FALLBACK_REACTION}"',
                f'To keep it as the default, only if they ask: pro-katalk config reaction "{FALLBACK_REACTION}"',
            ],
            data={"default_reaction": query, "choice": FALLBACK_REACTION},
        )
    raise ProKaTalkError(
        "reaction_not_available",
        "No usable reaction has this name (locked ones are never pressed); no reaction was changed",
        ["pro-katalk react --list"],
        data={"reaction": query},
    )


def _find_wanted_id(database: ChatDatabase, entries: list, query: str) -> tuple | None:
    """The id of the wanted reaction, only when it is certain"""
    matches = find_matches(entries, query)
    key = build_keys(entries)[matches[0]] if len(matches) == 1 else query
    learned = load_learned_id(key)
    if learned or len(matches) != 1:
        return learned
    name = bare_name(entries[matches[0]][1])
    if sum(bare_name(description) == name for _, description in entries) != 1:
        return None
    seen_ids = find_ids_by_name(database, name)
    return next(iter(seen_ids)) if len(seen_ids) == 1 else None


def _is_surely_beside(state: ReactionState, wanted_id: tuple, wanted_name: str) -> bool:
    """Every own reaction has a readable name other than the wanted one, so the press cannot take one away"""
    names = [bare_name(state.names.get(reaction_id) or "") for reaction_id in state.own]
    unsure_names = ("", GENERIC_NAME)
    return (
        wanted_id not in state.own
        and wanted_name not in unsure_names
        and all(name not in (*unsure_names, wanted_name) for name in names)
    )


def _answer_without_pressing(
    state: ReactionState, wanted_id: tuple | None, request: ReactRequest, wanted_name: str
) -> CommandResult | None:
    """None means pressing is right: the press can only add, never take away one of the user's"""
    if state.own is None:
        return _result(
            "own_reaction_unknown",
            "Others reacted and this computer cannot tell whether the user did too; nothing was changed",
            is_ok=False,
        )
    if not state.own:
        return None
    if wanted_id in state.own:
        return _result("already_reacted", "The reaction is already there and was kept")
    # KakaoTalk keeps several own reactions; one more is added only when it was named, never for the default
    if request.reaction is not None and wanted_id and _is_surely_beside(state, wanted_id, wanted_name):
        return None
    return _result(
        "own_reaction_exists",
        "The user already has a reaction on this message; nothing was changed",
        is_ok=False,
        own_reactions=[state.names.get(reaction_id, "") for reaction_id in state.own],
    )


def _answer_remove(state: ReactionState, wanted_id: tuple | None, query: str) -> CommandResult:
    """The picker only adds; taking one away needs a tap on its chip, which the app does not expose"""
    if state.own is not None and (not state.own or (wanted_id and wanted_id not in state.own)):
        return _result("reaction_not_there", "The user has not placed this reaction; nothing was changed")
    return CommandResult(
        is_ok=False,
        code="reaction_remove_not_available",
        summary="This tool cannot take a reaction away yet; nothing was changed",
        data={"reaction": query},
        next_steps=["Ask the user to tap that reaction under the message in KakaoTalk"],
    )


def _descriptions_of_set(entries: list, set_name: str) -> list[str]:
    return [description for name, description in entries if name == set_name]


def _ask_first(
    request: ReactRequest, key: str, set_descriptions: list[str], room_name: str, target: ReactionTarget
) -> CommandResult | None:
    """The same one-time yes as a send, bound to the chat, title, message, full key and that key's set"""
    text = target.history[target.index].text
    shown = [target.chat_id, request.log_id, key, set_descriptions, request.screen_title, text]
    if request.confirm_token is not None:
        if claim_token(PURPOSE, request.confirm_token, shown):
            return None
        raise ProKaTalkError(
            "confirmation_invalid",
            "The confirmation is unknown, used, expired or for something else; no reaction was changed",
            ["Run react without --confirm, show the user and ask again"],
        )
    token = issue_token(PURPOSE, shown)
    return CommandResult(
        is_ok=False,
        code="confirmation_required",
        summary="Nothing was changed: the user has to confirm the message and the reaction first",
        data={
            "chat": room_name,
            "message": text,
            "reaction": key,
            "confirm_token": token,
            "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS,
        },
        next_steps=[
            "Show the user the room, the message and the reaction; wait for their yes",
            f"Then run the same react command with --confirm {token}",
        ],
        hints=["Never add --confirm without the user's answer to this exact reaction"],
    )


def _ensure_receiving(database: ChatDatabase) -> None:
    """A signed-out app syncs nothing, so what the database says about reactions may be old"""
    freshness = describe_freshness(database)
    if freshness and (freshness["warning"] or freshness["is_signed_in"] is False):
        raise ProKaTalkError("not_receiving", "KakaoTalk is not receiving; no reaction was changed", [SIGN_IN_NEXT_STEP])


def _wait_for_result(
    database: ChatDatabase, chat_id: int, log_id: int, before: ReactionState, wanted_id: tuple | None, wanted_name: str
):
    """The wanted id, once added to the user's own; None when it never shows, or one of theirs went away.
    Another reaction arriving meanwhile (a phone) is not taken for it"""
    deadline = time.monotonic() + CONFIRM_WAIT_SECONDS
    while True:
        state = read_reaction_state(database, chat_id, log_id)
        if state.own is not None:
            if before.own - state.own:
                return None
            for added_id in state.own - before.own:
                if added_id == wanted_id or bare_name(state.names.get(added_id) or "") == wanted_name:
                    return added_id
        if time.monotonic() >= deadline:
            return None
        time.sleep(CONFIRM_POLL_SECONDS)


def react_to_message(request: ReactRequest) -> CommandResult:
    """Resolve the key > answer if nothing is to press > the user's yes > open > check again > press > confirm"""
    database = open_database()
    send_preferences, reaction_preferences = load_send_preferences(), load_reaction_preferences()
    chat_id, room_name = resolve_screen_room(request.chat_selector, request.screen_title, database, send_preferences)
    target = load_target(database, chat_id, room_name, request.log_id)
    style = resolve_chat_style(database, chat_id, load_speaking_styles())
    query = request.reaction or style.reaction
    is_default = request.reaction is None
    state = read_reaction_state(database, chat_id, request.log_id)
    if request.should_remove:
        return _answer_remove(state, _find_wanted_id(database, load_cached_catalog(), query), query)

    # One exact key before anything is shown or moved: the yes is for this key, not for the words
    cached = require_cached_catalog()
    index = _resolve_wanted(cached, query, is_default)
    key, set_name = build_keys(cached)[index], cached[index][0]
    wanted_name = bare_name(cached[index][1])
    set_descriptions = _descriptions_of_set(cached, set_name)
    wanted_id = _find_wanted_id(database, cached, key)
    if state.own:
        answer = _answer_without_pressing(state, wanted_id, request, wanted_name)
        if answer:
            return answer

    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        picked = pick_verified_room(screen, chat_id, room_name, request.screen_title, send_preferences)
        # The automatic reaction covers only the default one, added to another person's message
        is_automatic = (
            is_auto_reaction_allowed(chat_id, reaction_preferences.auto_chat_ids, style)
            and (is_default or query == style.reaction)
            and not target.history[target.index].is_own
        )
        is_exempt_as_alias_or_setting = picked.alias is not None or not send_preferences.requires_confirmation
        # A Me room with automatic reaction on: this call cannot be told from an automatic one, so it asks
        is_held_back_by_me_mode = (style.is_me or style.has_me_member) and chat_id in reaction_preferences.auto_chat_ids
        needs_confirmation = (
            picked.should_always_confirm or is_held_back_by_me_mode or not (is_exempt_as_alias_or_setting or is_automatic)
        )
        # Only the automatic setting spares the question here, so it has to hold until the press
        is_allowed_by_automatic = not needs_confirmation and not is_exempt_as_alias_or_setting
        if needs_confirmation:
            preview = _ask_first(request, key, set_descriptions, picked.row.name, target)
            if preview:
                return preview
        with screen.open_chat(picked.row) as chat:
            time.sleep(ROOM_SYNC_SECONDS)
            _ensure_receiving(database)
            # Read again: the room may have moved on, and opening it syncs its reactions
            target = load_target(database, chat_id, room_name, request.log_id)
            state = read_reaction_state(database, chat_id, request.log_id)
            answer = _answer_without_pressing(state, wanted_id, request, wanted_name)
            if answer:
                return answer

            def should_still_press() -> bool:
                if is_allowed_by_automatic:
                    latest = load_reaction_preferences()
                    latest_style = resolve_chat_style(database, chat_id, load_speaking_styles())
                    is_still_allowed = is_auto_reaction_allowed(chat_id, latest.auto_chat_ids, latest_style)
                    if not is_still_allowed or latest_style.reaction != query:
                        return False
                return read_reaction_state(database, chat_id, request.log_id).own == state.own

            with chat.open_reaction_picker(target.history, target.index, request.screen_title is not None) as picker:
                entries = picker.list_reactions()
                save_catalog(entries)
                if _descriptions_of_set(entries, set_name) != set_descriptions:
                    raise ProKaTalkError(
                        "reaction_list_changed",
                        "The reactions of this set changed since the list was read; no reaction was changed",
                        ["Run react again without --confirm and show the user the new preview"],
                    )
                picker.press_reaction(build_keys(entries).index(key), should_still_press)
            confirmed_id = _wait_for_result(database, chat_id, request.log_id, state, wanted_id, wanted_name)

    if confirmed_id is None:
        return CommandResult(
            is_ok=False,
            code="reaction_not_confirmed",
            summary="The reaction was pressed but the database does not show it as added",
            data={"reaction": key},
            next_steps=["Ask the user to look at the message in KakaoTalk. Do not run react for it again"],
        )
    save_learned_id(key, confirmed_id)
    return _result("reacted", "The reaction was added", reaction=key)
