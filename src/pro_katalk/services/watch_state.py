"""What watch already reported: message numbers only, never content."""

import json
import os
from dataclasses import dataclass, field

from pro_katalk.core.chat_models import PENDING_LOG_ID
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

STATE_FILE_NAME = "reported.json"
# The --all wait's name among the end times; named rooms use their chat id
ALL_ROOMS_WAIT = "all"
# A run started this soon after the last one continues from it; later it starts from now
RESUME_WINDOW_SECONDS = 15 * 60


@dataclass
class WatchState:
    # Newest message number when --all first ran: rooms without their own entry start here
    all_rooms_start_log_id: int | None = None
    reported_log_id_by_chat_id: dict[int, int] = field(default_factory=dict)

    # When each wait was last alive (epoch seconds): refreshed while it runs, so a killed run counts too
    ended_at_by_wait: dict[str, int] = field(default_factory=dict)

    def is_resumable(self, wait: str, now: float) -> bool:
        return now - self.ended_at_by_wait.get(wait, 0) <= RESUME_WINDOW_SECONDS

    def mark_alive(self, waits: list[str], now: float) -> None:
        for wait in waits:
            self.ended_at_by_wait[wait] = max(int(now), self.ended_at_by_wait.get(wait, 0))

    def mark_reported(self, chat_id: int, log_id: int) -> None:
        self.reported_log_id_by_chat_id[chat_id] = max(log_id, self.reported_log_id_by_chat_id.get(chat_id, 0))


def _state_path():
    return resolve_work_folder("watch") / STATE_FILE_NAME


def load_watch_state() -> WatchState:
    """A missing or unreadable file starts over from now rather than failing every watch"""
    try:
        saved = json.loads(_state_path().read_text(encoding="utf-8"))
        # A pending number saved by an earlier version would keep the room silent for good
        rooms = {int(chat_id): int(log_id) for chat_id, log_id in saved["rooms"].items() if int(log_id) < PENDING_LOG_ID}
        start = saved.get("all_rooms_start_log_id")
        ended = {str(wait): int(at) for wait, at in saved.get("ended_at", {}).items()}
        return WatchState(None if start is None or int(start) >= PENDING_LOG_ID else int(start), rooms, ended)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return WatchState()


def save_watch_state(state: WatchState) -> None:
    """Merged with what another watch saved meanwhile, then swapped in whole"""
    saved = load_watch_state()
    for chat_id, log_id in saved.reported_log_id_by_chat_id.items():
        state.mark_reported(chat_id, log_id)
    starts = [start for start in (state.all_rooms_start_log_id, saved.all_rooms_start_log_id) if start is not None]
    state.all_rooms_start_log_id = max(starts, default=None)
    for wait, ended_at in saved.ended_at_by_wait.items():
        state.mark_alive([wait], ended_at)
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f"{path.name}.{os.getpid()}.new")
    temporary_path.write_text(
        json.dumps({
            "all_rooms_start_log_id": state.all_rooms_start_log_id,
            "rooms": state.reported_log_id_by_chat_id,
            "ended_at": state.ended_at_by_wait,
        }),
        encoding="utf-8",
    )
    os.replace(temporary_path, path)
