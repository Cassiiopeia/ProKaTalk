"""Send text or files: pick exactly one chat by name, or send nothing and name the close ones."""

from difflib import SequenceMatcher
from pathlib import Path

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import reduce_to_letters
from pro_katalk.platform.chat_screen import ChatRow, ChatScreen
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.room_cache import load_cached_room_names

CANDIDATE_LIMIT = 5
# Shortest search that still narrows the list when the typed name finds nothing
FALLBACK_QUERY_LENGTH = 2


def _find_rows(screen: ChatScreen, chat_name: str) -> list[ChatRow]:
    """Rows to choose from: the search hits, or a shorter search when none has the same letters."""
    letters = reduce_to_letters(chat_name)
    rows = screen.search_chat_rows(chat_name)
    has_same_letters = any(reduce_to_letters(row.name) == letters for row in rows)
    if not has_same_letters and len(letters) >= FALLBACK_QUERY_LENGTH:
        # KakaoTalk search is literal: a missing space or an extra mark finds nothing
        rows = screen.search_chat_rows(letters[:FALLBACK_QUERY_LENGTH])
    return rows


def _find_matching_names(rows: list[ChatRow], chat_name: str) -> list[str]:
    """Every name with the same letters, on screen or cached: the screen search cannot find styled letters."""
    letters = reduce_to_letters(chat_name)
    if not letters:
        return []
    screen_names = [row.name for row in rows if reduce_to_letters(row.name) == letters]
    cached_names = [name for name in load_cached_room_names() if reduce_to_letters(name) == letters]
    # The same room is in both lists; two rooms sharing one name show up twice within a list
    return screen_names + [name for name in cached_names if name not in screen_names]


def _match_rows(screen: ChatScreen, chat_name: str, rows: list[ChatRow]) -> tuple[list[ChatRow], list[str]]:
    """Exact names first, else the one name with the same letters. Returns matched rows and ambiguous names."""
    exact_rows = [row for row in rows if row.name == chat_name]
    if exact_rows:
        return exact_rows, [row.name for row in exact_rows]
    names = _find_matching_names(rows, chat_name)
    if len(names) != 1:
        return [], names
    matched_rows = [row for row in rows if row.name == names[0]]
    # Search again with the real spelling when only the cache knew it
    matched_rows = matched_rows or [row for row in screen.search_chat_rows(names[0]) if row.name == names[0]]
    return matched_rows, [row.name for row in matched_rows]


def _closest_names(names: list[str], chat_name: str) -> list[str]:
    letters = reduce_to_letters(chat_name)
    closeness = lambda name: SequenceMatcher(None, letters, reduce_to_letters(name)).ratio()
    return sorted(set(names), key=closeness, reverse=True)[:CANDIDATE_LIMIT]


def _pick_chat(screen: ChatScreen, chat_name: str | None) -> ChatRow:
    if chat_name is None:
        row = screen.find_self_chat_row()
        if row is None:
            raise ProKaTalkError("self_chat_not_found", "The self chat is not near the top of the list", ["Pin it, then run again"])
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
        + ([] if cached_names else ["pro-katalk rooms --refresh finds names written in special letters"]),
        data={"candidates": _closest_names(cached_names or [row.name for row in rows], chat_name)},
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
