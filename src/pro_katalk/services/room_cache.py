"""Room names cached from the app's chat list: found in an instant, and needs no database access."""

import json
import time
from collections import Counter

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.core.room_name_matching import does_room_name_contain
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.screen_lock import hold_screen_lock

CACHE_FEATURE_NAME = "cache"
CACHE_FILE_NAME = "room_names.json"
OWNER_ONLY_FILE_MODE = 0o600


def _cache_path():
    return resolve_work_folder(CACHE_FEATURE_NAME) / CACHE_FILE_NAME


def load_cached_rooms() -> list[dict]:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))["rooms"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def load_cached_room_names() -> list[str]:
    return [room["name"] for room in load_cached_rooms()]


def refresh_room_cache() -> list[dict]:
    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        rooms = [{"name": room.name, "kind": room.kind} for room in screen.list_all_rooms()]
    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=OWNER_ONLY_FILE_MODE, exist_ok=True)
    path.write_text(json.dumps({"saved_at": int(time.time()), "rooms": rooms}, ensure_ascii=False), encoding="utf-8")
    return rooms


def list_rooms(query: str | None, should_refresh: bool) -> CommandResult:
    rooms = refresh_room_cache() if should_refresh else load_cached_rooms()
    if not rooms:
        return CommandResult(
            is_ok=False,
            code="room_cache_empty",
            summary="No room names are cached yet",
            next_steps=["pro-katalk rooms --refresh (reads the whole chat list, takes a few minutes)"],
        )
    matched_rooms = [room for room in rooms if not query or does_room_name_contain(room["name"], query)]
    name_counts = Counter(room["name"] for room in rooms)
    return CommandResult(
        is_ok=True,
        code="rooms_listed",
        summary=f"{len(matched_rooms)} of {len(rooms)} room(s)",
        data={
            "rooms": matched_rooms,
            "count_by_kind": dict(Counter(room["kind"] for room in matched_rooms)),
            # Sending to one of these is refused until it is renamed
            "duplicate_names": sorted({r["name"] for r in matched_rooms if name_counts[r["name"]] > 1}),
        },
        hints=["Names come from the cache; use --refresh after joining or renaming rooms"],
    )
