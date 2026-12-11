"""Send text or files: pick exactly one chat by name, or send nothing and name the close ones."""

from difflib import SequenceMatcher
from pathlib import Path

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ChatRow, ChatScreen
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.room_cache import load_cached_room_names

CANDIDATE_LIMIT = 5
# Shortest search that still narrows the list when the typed name finds nothing
FALLBACK_QUERY_LENGTH = 2


def _loose_form(name: str) -> str:
    return "".join(character for character in name.lower() if character.isalnum())


def _find_rows(screen: ChatScreen, chat_name: str) -> list[ChatRow]:
    """Rows to choose from: the search hits, or a shorter search when none has the same letters."""
    letters = _loose_form(chat_name)
    rows = screen.search_chat_rows(chat_name)
    has_same_letters = any(_loose_form(row.name) == letters for row in rows)
    if not has_same_letters and len(letters) >= FALLBACK_QUERY_LENGTH:
        # KakaoTalk search is literal: a missing space or an extra mark finds nothing
        rows = screen.search_chat_rows(letters[:FALLBACK_QUERY_LENGTH])
    return rows


def _match_rows(rows: list[ChatRow], chat_name: str) -> list[ChatRow]:
    """Exact names first, else names that differ only in spaces, punctuation or emoji."""
    exact_rows = [row for row in rows if row.name == chat_name]
    letters = _loose_form(chat_name)
    return exact_rows or [row for row in rows if letters and _loose_form(row.name) == letters]


def _closest_names(names: list[str], chat_name: str) -> list[str]:
    letters = _loose_form(chat_name)
    closeness = lambda name: SequenceMatcher(None, letters, _loose_form(name)).ratio()
    return sorted(set(names), key=closeness, reverse=True)[:CANDIDATE_LIMIT]


def _pick_chat(screen: ChatScreen, chat_name: str | None) -> ChatRow:
    if chat_name is None:
        row = screen.find_self_chat_row()
        if row is None:
            raise ProKaTalkError("self_chat_not_found", "The self chat is not near the top of the list", ["Pin it, then run again"])
        return row
    rows = _find_rows(screen, chat_name)
    matched_rows = _match_rows(rows, chat_name)
    if len(matched_rows) == 1:
        return matched_rows[0]
    if matched_rows:
        raise ProKaTalkError(
            "chat_name_ambiguous",
            f"{len(matched_rows)} chats match this name; nothing was sent",
            ["Ask the user which one, then send with the exact name"],
            data={"candidates": [row.name for row in matched_rows]},
        )
    raise ProKaTalkError(
        "chat_not_found",
        "No chat has this name; nothing was sent",
        ["Ask the user which candidate they mean, then send with that name"],
        data={"candidates": _closest_names(load_cached_room_names() or [row.name for row in rows], chat_name)},
    )


def send_message(chat_name: str | None, text: str | None, file_paths: list[str], is_dry_run: bool) -> CommandResult:
    """Validate > pick one chat > (dry run stops here) > open it > send files, then text. None = self chat."""
    if not text and not file_paths:
        raise ProKaTalkError("nothing_to_send", "Give a text, --file, or both", ["pro-katalk send --help"])
    resolved_paths = [str(Path(path).expanduser().resolve()) for path in file_paths]
    missing_paths = [path for path in resolved_paths if not Path(path).is_file()]
    if missing_paths:
        raise ProKaTalkError("file_not_found", "A file does not exist; nothing was sent", ["Check the path"], data={"missing": missing_paths})

    with select_chat_screen_provider().connect() as screen:
        row = _pick_chat(screen, chat_name)
        plan = {"chat": row.name, "file_count": len(resolved_paths), "has_text": bool(text)}
        if is_dry_run:
            return CommandResult(is_ok=True, code="dry_run", summary="The chat was found; nothing was sent", data=plan)
        with screen.open_chat(row) as chat:
            if resolved_paths:
                chat.send_files(resolved_paths)
            if text:
                chat.send_text(text)
    return CommandResult(
        is_ok=True,
        code="sent",
        summary="Handed to KakaoTalk",
        data=plan,
        hints=["Large files keep uploading in KakaoTalk after this returns: do not quit the app right away"],
    )
