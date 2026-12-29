"""react: add a reaction to one message. A press must never take one away, so unsure means nothing is pressed."""

import time
from dataclasses import dataclass, replace

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.reaction_catalog import FALLBACK_REACTION, bare_name, build_keys, find_matches
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import ROOM_KIND_SELF
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.assistant_grants import remember_screen_title
from pro_katalk.services.automatic_login import log_in_if_asked
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.confirmation_policy import ACTION_REACT, load_confirmation_policy
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token
from pro_katalk.services.data_freshness import SIGN_IN_NEXT_STEP, describe_freshness
from pro_katalk.services.reaction_counting import ReactionState, find_ids_by_name, read_reaction_state
from pro_katalk.services.reaction_listing import require_cached_catalog
from pro_katalk.services.reaction_preferences import (
    load_cached_catalog,
    load_learned_id,
    save_catalog,
    save_learned_id,
)
from pro_katalk.services.reaction_target import (
    ReactionTarget,
    load_target,
    pick_verified_room,
    recall_title_for,
    resolve_screen_room,
)
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.speaking_styles import load_speaking_styles, resolve_chat_style

PURPOSE = "react"
# The database's name for some reactions, which tells nothing apart
GENERIC_NAME = "이모티콘"
# KakaoTalk writes what it syncs for a room a moment after the room opens
ROOM_SYNC_SECONDS = 1.5
CONFIRM_WAIT_SECONDS = 8.0
CONFIRM_POLL_SECONDS = 0.5
# Refusals before any press that a second look can get past
NOTHING_PRESSED_CODES = ("reaction_target_moved", "message_menu_not_opened", "reaction_picker_not_opened")
PRESS_ATTEMPTS = 3
PRESS_RETRY_SECONDS = 1.0
# Refusals in a window kept open after which the room is opened the usual way
KEPT_WINDOW_FALL_BACK_CODES = (*NOTHING_PRESSED_CODES, "title_proof_too_weak", "reaction_target_uncertain")


@dataclass(frozen=True)
class ReactRequest:
    chat_selector: str
    log_id: int
    reaction: str | None = None  # None means the default reaction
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
        hints=["Add --confirm only with the user's yes to this preview, or their order in this request that already "
               "named this message and this reaction (see the skill)"],
    )


def _ensure_receiving(database: ChatDatabase) -> None:
    """A signed-out app syncs nothing, so what the database says about reactions may be old"""
    freshness = describe_freshness(database, is_quiet_included=False)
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


@dataclass(frozen=True)
class ReactionPlan:
    """One exact reaction for one message, decided before anything is shown or moved"""

    request: ReactRequest
    chat_id: int
    room_name: str | None
    key: str
    set_name: str
    set_descriptions: list[str]
    wanted_id: tuple | None
    wanted_name: str
    set_start: float  # where the set begins in the saved list, 0 to 1


def plan_reaction(database: ChatDatabase, chat_id: int, room_name: str | None, request: ReactRequest) -> ReactionPlan:
    """The room's style reaction unless one was named; a yes is for this key, not for the words"""
    style = resolve_chat_style(database, chat_id, load_speaking_styles())
    query = request.reaction or style.reaction
    cached = require_cached_catalog()
    index = _resolve_wanted(cached, query, request.reaction is None)
    key, set_name = build_keys(cached)[index], cached[index][0]
    return ReactionPlan(
        request, chat_id, room_name, key, set_name, _descriptions_of_set(cached, set_name),
        _find_wanted_id(database, cached, key), bare_name(cached[index][1]),
        [name for name, _ in cached].index(set_name) / len(cached),
    )


def press_in_open_chat(
    database: ChatDatabase, chat, plan: ReactionPlan, is_kept_window: bool = False
) -> CommandResult:
    """A busy room moves the message while the picker opens: nothing was pressed then, so look again"""
    for _ in range(PRESS_ATTEMPTS - 1):
        try:
            return _press_once(database, chat, plan, is_kept_window)
        except ProKaTalkError as error:
            if error.code not in NOTHING_PRESSED_CODES:
                raise
            time.sleep(PRESS_RETRY_SECONDS)
    return _press_once(database, chat, plan, is_kept_window)


def _press_once(database: ChatDatabase, chat, plan: ReactionPlan, is_kept_window: bool) -> CommandResult:
    """Check again > press > confirm, in a chat window that is already proven to be the room"""
    request = plan.request
    # A window that stayed open is already in step; a room just opened is not yet
    if not is_kept_window:
        time.sleep(ROOM_SYNC_SECONDS)
    _ensure_receiving(database)
    # Read again: the room may have moved on, and opening it syncs its reactions
    target = load_target(database, plan.chat_id, plan.room_name, request.log_id)
    state = read_reaction_state(database, plan.chat_id, request.log_id)
    answer = _answer_without_pressing(state, plan.wanted_id, request, plan.wanted_name)
    if answer:
        return answer

    def should_still_press() -> bool:
        return read_reaction_state(database, plan.chat_id, request.log_id).own == state.own

    # A window found by its record alone must also prove itself by its rows, as one named by --title does
    is_room_unproven = request.screen_title is not None or is_kept_window
    with chat.open_reaction_picker(target.history, target.index, is_room_unproven) as picker:
        # Only the wanted set: reading every set takes longer than the reaction may
        entries = picker.list_set(plan.set_name, plan.set_start)
        if _descriptions_of_set(entries, plan.set_name) != plan.set_descriptions:
            entries = picker.list_reactions()
            save_catalog(entries)
        if _descriptions_of_set(entries, plan.set_name) != plan.set_descriptions:
            raise ProKaTalkError(
                "reaction_list_changed",
                "The reactions of this set changed since the list was read; no reaction was changed",
                ["Run react again without --confirm and show the user the new preview"],
            )
        picker.press_reaction(build_keys(entries).index(plan.key), should_still_press)
    confirmed_id = _wait_for_result(
        database, plan.chat_id, request.log_id, state, plan.wanted_id, plan.wanted_name)
    if confirmed_id is None:
        return CommandResult(
            is_ok=False,
            code="reaction_not_confirmed",
            summary="The reaction was pressed but the database does not show it as added",
            data={"reaction": plan.key},
            next_steps=["Ask the user to look at the message in KakaoTalk. Do not run react for it again"],
        )
    save_learned_id(plan.key, confirmed_id)
    return _result("reacted", "The reaction was added", reaction=plan.key)


def _react_in_kept_window(database: ChatDatabase, plan: ReactionPlan) -> CommandResult | None:
    """None: the window is not usable now, so the room is opened the usual way"""
    with hold_screen_lock(), select_chat_screen_provider().kept_chat(plan.chat_id) as chat:
        if chat is None:
            return None
        try:
            return press_in_open_chat(database, chat, plan, is_kept_window=True)
        except ProKaTalkError as error:
            if error.code in KEPT_WINDOW_FALL_BACK_CODES:
                return None
            raise


def react_to_message(request: ReactRequest, is_granted: bool = False, is_window_kept: bool = False) -> CommandResult:
    """is_granted: the assistant's time-limited yes for this room covers this reaction.
    is_window_kept: the user chose to keep this room's window open, so it is used and left open"""
    database = open_database()
    send_preferences = load_send_preferences()
    if request.screen_title is None and request.chat_selector.isdecimal():
        title = recall_title_for(database, int(request.chat_selector))
        request = replace(request, screen_title=title)
    chat_id, room_name = resolve_screen_room(request.chat_selector, request.screen_title, database, send_preferences)
    target = load_target(database, chat_id, room_name, request.log_id)
    # A fresh setup has no saved list. Under the assistant's yes it is read below, once nothing is left to ask
    is_list_to_be_read = is_granted and not load_cached_catalog()
    plan = None if is_list_to_be_read else plan_reaction(database, chat_id, room_name, request)
    state = read_reaction_state(database, chat_id, request.log_id)
    if plan and state.own:
        answer = _answer_without_pressing(state, plan.wanted_id, request, plan.wanted_name)
        if answer:
            return answer

    # A reaction that will ask first does not log in (judged by the database name, before the app is looked at)
    granted = (ACTION_REACT,) if is_granted else ()
    policy = load_confirmation_policy().allowing(chat_id, room_name is None, granted)
    is_asking_first = request.confirm_token is None and policy.needs_confirmation(
        ACTION_REACT, room_name or "", room_name is None, chat_id=chat_id)
    # A room that asks is not opened for the list: without it there is nothing to ask about
    if is_list_to_be_read and (is_asking_first or request.confirm_token is not None):
        require_cached_catalog()
    may_use_kept_window = (
        is_window_kept and plan is not None and request.confirm_token is None and not is_asking_first
        and not send_preferences.should_always_confirm_room(request.screen_title or room_name or "")
    )
    if may_use_kept_window:
        result = _react_in_kept_window(database, plan)
        if result is not None:
            return result
    log_in_if_asked(is_only_asking=is_asking_first)
    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        picked = pick_verified_room(screen, chat_id, room_name, request.screen_title, send_preferences)
        identity = picked.identity
        is_self_chat = picked.row.is_self or bool(identity and identity.kind == ROOM_KIND_SELF)
        needs_confirmation = picked.should_always_confirm or policy.needs_confirmation(
            ACTION_REACT, picked.row.name, is_self_chat,
            is_title_shared=picked.shared_title_proof is not None, chat_id=chat_id,
        )
        if needs_confirmation or request.confirm_token is not None:
            if plan is None:
                require_cached_catalog()
            preview = _ask_first(request, plan.key, plan.set_descriptions, picked.row.name, target)
            if preview:
                return preview
        # A room that shares its title, or asked first, is not kept: its window could not be trusted later
        keeps = is_window_kept and not needs_confirmation and picked.shared_title_proof is None
        keep_arguments = {"should_keep_open": True, "kept_chat_id": chat_id} if keeps else {}
        with screen.open_chat(picked.row, **keep_arguments) as chat:
            if plan is None:
                with chat.open_reaction_picker(
                    target.history, target.index, request.screen_title is not None
                ) as picker:
                    save_catalog(picker.list_reactions())
                plan = plan_reaction(database, chat_id, room_name, request)
            result = press_in_open_chat(database, chat, plan)
    # Only a press proved the rows: an answer without one says nothing about the title
    if request.screen_title is not None and result.code == "reacted":
        remember_screen_title(chat_id, request.screen_title)
    return result
