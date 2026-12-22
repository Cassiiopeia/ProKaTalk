"""Send text or files: pick exactly one chat by name, or send nothing and name the close ones."""

from difflib import SequenceMatcher
from pathlib import Path

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import is_same_room_name, reduce_to_comparison_key, reduce_to_letters
from pro_katalk.platform.chat_screen import ChatRow, ChatScreen
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.chat_preferences import RoomAlias, SendPreferences, load_send_preferences
from pro_katalk.services.room_cache import load_cached_room_names
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.send_confirmation import consume_confirmation, request_confirmation

CANDIDATE_LIMIT = 5
# Shortest search that still narrows the list when the typed name finds nothing
FALLBACK_QUERY_LENGTH = 2


def _find_rows(screen: ChatScreen, chat_name: str) -> list[ChatRow]:
    """Rows to choose from: the search hits, or a shorter search when none has the same letters."""
    letters = reduce_to_letters(chat_name)
    rows = screen.search_chat_rows(chat_name)
    has_matching_name = any(is_same_room_name(chat_name, row.name) for row in rows)
    if not has_matching_name and len(letters) >= FALLBACK_QUERY_LENGTH:
        # KakaoTalk search is literal: a missing space or an extra mark finds nothing
        rows = screen.search_chat_rows(letters[:FALLBACK_QUERY_LENGTH])
    return rows


def _find_matching_names(rows: list[ChatRow], chat_name: str) -> list[str]:
    """Every name with the same comparison key, on screen or cached: the screen search cannot find styled letters."""
    screen_names = [row.name for row in rows if is_same_room_name(chat_name, row.name)]
    cached_names = [name for name in load_cached_room_names() if is_same_room_name(chat_name, name)]
    # The same room is in both lists; two rooms sharing one name show up twice within a list
    return screen_names + [name for name in cached_names if name not in screen_names]


def _match_rows(screen: ChatScreen, chat_name: str, rows: list[ChatRow]) -> tuple[list[ChatRow], list[str]]:
    """Exact names first, else the one name with the same letters. Returns matched rows and ambiguous names.

    Without the full room list only exact names count: a room that is not open could be the one meant.
    """
    exact_rows = [row for row in rows if row.name == chat_name]
    if exact_rows:
        return exact_rows, [row.name for row in exact_rows]
    if not screen.can_list_unopened_rooms:
        return [], []
    names = _find_matching_names(rows, chat_name)
    if len(names) != 1:
        return [], names
    matched_rows = [row for row in rows if row.name == names[0]]
    # Search again with the real spelling when only the cache knew it
    matched_rows = matched_rows or [row for row in screen.search_chat_rows(names[0]) if row.name == names[0]]
    return matched_rows, [row.name for row in matched_rows]


def _closest_names(names: list[str], chat_name: str) -> list[str]:
    key = reduce_to_comparison_key(chat_name)

    def closeness(name: str) -> float:
        return SequenceMatcher(None, key, reduce_to_comparison_key(name)).ratio()

    return sorted(set(names), key=closeness, reverse=True)[:CANDIDATE_LIMIT]


def _pick_chat(screen: ChatScreen, chat_name: str | None, preferences: SendPreferences) -> ChatRow:
    if chat_name is None:
        row = screen.find_self_chat_row(preferences.self_chat_name)
        if row is None:
            next_step = "Pin it, then run again" if screen.can_list_unopened_rooms else screen.missing_room_next_step
            raise ProKaTalkError("self_chat_not_found", "The self chat was not found; nothing was sent", [next_step])
        return row
    rows = _find_rows(screen, chat_name)
    matched_rows, matched_names = _match_rows(screen, chat_name, rows)
    if len(matched_rows) == 1:
        return matched_rows[0]
    if len(matched_names) > 1:
        raise ProKaTalkError(
            "chat_name_ambiguous",
            f"{len(matched_names)} chats match this name; nothing was sent",
            ["Ask the user which one, then send with the exact name"],
            data={"candidates": matched_names},
        )
    cached_names = load_cached_room_names()
    raise ProKaTalkError(
        "chat_not_found",
        "No chat has this name; nothing was sent",
        ["Ask the user which candidate they mean, then send with that name"]
        + ([] if cached_names else [screen.missing_room_next_step]),
        data={"candidates": _closest_names(cached_names or [row.name for row in rows], chat_name)},
    )


def _pick_aliased_chat(screen: ChatScreen, chat_name: str, alias: RoomAlias) -> ChatRow:
    """The one room with exactly the alias's title, and no other room that is called like the alias itself."""
    rival_names = [name for name in _find_matching_names(screen.search_chat_rows(chat_name), chat_name) if name != alias.title]
    # Searched last: a searching screen can only open rows of its latest search
    rows = [row for row in _find_rows(screen, alias.title) if row.name == alias.title]
    if len(rows) > 1 or (rows and rival_names):
        raise ProKaTalkError(
            "chat_name_ambiguous",
            "More than one room could be meant; nothing was sent",
            ["Ask the user which one. If another room is called like this alias, rename the alias"],
            data={"candidates": [row.name for row in rows] + rival_names},
        )
    if not rows:
        raise ProKaTalkError(
            "chat_not_found",
            "No room has the title saved for this alias; nothing was sent",
            [screen.missing_room_next_step, "If the room was renamed: ask the user, then pro-katalk alias add --replace"],
            data={"alias": chat_name, "title": alias.title},
        )
    return rows[0]


def _files_sent_but_not_text(file_paths: list[str], error: Exception) -> ProKaTalkError:
    """Saying "nothing was sent" here would make the retry send the files a second time."""
    reason = error.code if isinstance(error, ProKaTalkError) else type(error).__name__
    # Unconfirmed means Enter was pressed: the text may or may not be in the chat
    text_state = "unknown" if reason == "send_not_confirmed" else "not_sent"
    return ProKaTalkError(
        "partly_sent",
        f"{len(file_paths)} file(s) were sent; the text was {'not confirmed' if text_state == 'unknown' else 'not sent'}",
        ["Tell the user, and check the chat", "To send the text, run send again WITHOUT --file, so no file goes twice"],
        data={"sent_files": file_paths, "text_state": text_state, "reason": reason},
    )


BYTES_PER_MEGABYTE = 1024 * 1024


def _refuse_files_over_limit(file_paths: list[str], maximum_megabytes: int) -> None:
    """Files above the limit (config max-file-size) are refused before any chat is opened"""
    too_large = [path for path in file_paths if Path(path).stat().st_size > maximum_megabytes * BYTES_PER_MEGABYTE]
    if too_large:
        raise ProKaTalkError(
            "file_too_large",
            f"A file is larger than {maximum_megabytes} MB; nothing was sent",
            ["Send a smaller file, or raise the limit with: pro-katalk config max-file-size <megabytes>"],
            data={"too_large": too_large, "maximum_megabytes": maximum_megabytes},
        )


def send_message(
    chat_name: str | None, text: str | None, file_paths: list[str], is_dry_run: bool, confirm_token: str | None = None
) -> CommandResult:
    """Validate > pick one chat > (dry run stops) > the user's yes > open it > send files, then text. None = self chat."""
    # An empty name matches every room, so it could send to the only open one
    if chat_name is not None and not chat_name.strip():
        raise ProKaTalkError("chat_missing", "The room name is empty; nothing was sent", ["pro-katalk send --help"])
    if not text and not file_paths:
        raise ProKaTalkError("nothing_to_send", "Give a text, --file, or both", ["pro-katalk send --help"])
    resolved_paths = [str(Path(path).expanduser().resolve()) for path in file_paths]
    missing_paths = [path for path in resolved_paths if not Path(path).is_file()]
    if missing_paths:
        raise ProKaTalkError(
            "file_not_found", "A file does not exist; nothing was sent", ["Check the path"], data={"missing": missing_paths}
        )
    preferences = load_send_preferences()
    _refuse_files_over_limit(resolved_paths, preferences.maximum_file_megabytes)

    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        if resolved_paths and not screen.can_send_files and not preferences.should_try_windows_file_sending:
            raise ProKaTalkError(
                "files_not_supported_on_windows",
                "Sending files on Windows was turned off in the settings; nothing was sent",
                ["Send text only, or turn it back on: pro-katalk config windows-files on"],
            )
        alias = preferences.find_room_alias(chat_name) if chat_name is not None else None
        row = _pick_aliased_chat(screen, chat_name, alias) if alias else _pick_chat(screen, chat_name, preferences)
        # always-confirm rooms ask even when confirmation is off
        needs_confirmation = preferences.should_always_confirm_room(row.name) or (
            preferences.requires_confirmation and alias is None
        )
        plan = {"chat": row.name, "file_count": len(resolved_paths), "has_text": bool(text), "is_alias": alias is not None}
        if is_dry_run:
            plan["needs_confirmation"] = needs_confirmation
            return CommandResult(is_ok=True, code="dry_run", summary="The chat was found; nothing was sent", data=plan)
        if needs_confirmation:
            if confirm_token is None:
                return request_confirmation(row.name, text, resolved_paths)
            consume_confirmation(confirm_token, row.name, text, resolved_paths)
        with screen.open_chat(row) as chat:
            if resolved_paths:
                try:
                    chat.send_files(resolved_paths)
                except ProKaTalkError as error:
                    if text:
                        error.data["text_state"] = "not_sent"
                        error.next_steps.append("The text was not sent")
                    raise
            if text:
                try:
                    chat.send_text(text)
                except Exception as error:
                    if not resolved_paths:
                        raise
                    raise _files_sent_but_not_text(resolved_paths, error) from error
    return CommandResult(
        is_ok=True,
        code="sent",
        summary="Handed to KakaoTalk",
        data=plan,
        hints=["Large files keep uploading in KakaoTalk after this returns: do not quit the app right away"],
    )
