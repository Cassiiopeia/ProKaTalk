"""Room names cached from the app's chat list: found in an instant, and needs no database access."""

import json
import time

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.platform_selection import select_chat_screen_provider

CACHE_FEATURE_NAME = "cache"
CACHE_FILE_NAME = "room_names.json"
OWNER_ONLY_FILE_MODE = 0o600


def _cache_path():
    return resolve_work_folder(CACHE_FEATURE_NAME) / CACHE_FILE_NAME


def load_cached_room_names() -> list[str]:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))["names"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def refresh_room_cache() -> list[str]:
    with select_chat_screen_provider().connect() as screen:
        names = screen.list_all_room_names()
    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=OWNER_ONLY_FILE_MODE, exist_ok=True)
    path.write_text(json.dumps({"saved_at": int(time.time()), "names": names}, ensure_ascii=False), encoding="utf-8")
    return names


def list_rooms(query: str | None, should_refresh: bool) -> CommandResult:
    names = refresh_room_cache() if should_refresh else load_cached_room_names()
    if not names:
        return CommandResult(
            is_ok=False,
            code="room_cache_empty",
            summary="No room names are cached yet",
            next_steps=["pro-katalk rooms --refresh (reads the whole chat list, takes a few minutes)"],
        )
    letters = "".join(character for character in (query or "").lower() if character.isalnum())
    matched_names = [
        name for name in names if letters in "".join(character for character in name.lower() if character.isalnum())
    ]
    return CommandResult(
        is_ok=True,
        code="rooms_listed",
        summary=f"{len(matched_names)} of {len(names)} room(s)",
        data={"rooms": matched_names},
        hints=["Names come from the cache; use --refresh after joining or renaming rooms"],
    )
