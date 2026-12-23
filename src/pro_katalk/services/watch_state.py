"""What watch already reported: message numbers only, never content."""

import json
import os
from dataclasses import dataclass, field

from pro_katalk.core.pro_katalk_paths import resolve_work_folder

STATE_FILE_NAME = "reported.json"


@dataclass
class WatchState:
    # Newest message number when --all first ran: rooms without their own entry start here
    all_rooms_start_log_id: int | None = None
    reported_log_id_by_chat_id: dict[int, int] = field(default_factory=dict)

    def mark_reported(self, chat_id: int, log_id: int) -> None:
        self.reported_log_id_by_chat_id[chat_id] = max(log_id, self.reported_log_id_by_chat_id.get(chat_id, 0))


def _state_path():
    return resolve_work_folder("watch") / STATE_FILE_NAME


def load_watch_state() -> WatchState:
    """A missing or unreadable file starts over from now rather than failing every watch"""
    try:
        saved = json.loads(_state_path().read_text(encoding="utf-8"))
        rooms = {int(chat_id): int(log_id) for chat_id, log_id in saved["rooms"].items()}
        start = saved.get("all_rooms_start_log_id")
        return WatchState(None if start is None else int(start), rooms)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return WatchState()


def save_watch_state(state: WatchState) -> None:
    """Merged with what another watch saved meanwhile, then swapped in whole"""
    saved = load_watch_state()
    for chat_id, log_id in saved.reported_log_id_by_chat_id.items():
        state.mark_reported(chat_id, log_id)
    if state.all_rooms_start_log_id is None:
        state.all_rooms_start_log_id = saved.all_rooms_start_log_id
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f"{path.name}.{os.getpid()}.new")
    temporary_path.write_text(
        json.dumps({
            "all_rooms_start_log_id": state.all_rooms_start_log_id,
            "rooms": state.reported_log_id_by_chat_id,
        }),
        encoding="utf-8",
    )
    os.replace(temporary_path, path)
