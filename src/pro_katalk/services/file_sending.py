"""Files of one send: one paste per kind > is the app still there > is the batch in the chat. Nothing is resent."""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import _open_chat_database

PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".heic", ".bmp", ".webp")
VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm")
# NTChatMessage.type of what a paste can turn into: photo, video, voice, file, several photos
SENT_FILE_TYPES = (2, 3, 5, 18, 27)
SEVERAL_PHOTOS_TYPE = 27
FILE_CHECK_WAIT_SECONDS = 15.0
FILE_CHECK_POLL_SECONDS = 0.5
# Pending rows included: an upload that is still running has no final log id yet
NEW_FILE_ROWS_SQL = (
    "SELECT logId, type, attachment FROM NTChatMessage WHERE chatId = ? AND authorId = ? AND sentAt >= ? "
    f"AND type IN ({', '.join('?' * len(SENT_FILE_TYPES))})"
)
PENDING_LOG_ID_FLOOR = 2**62

STATE_SENT = "sent"
STATE_UPLOADING = "uploading"
STATE_MISSING = "missing"
STATE_UNVERIFIED = "unverified"  # no database: Windows, or no permission to read it


def group_by_kind(file_paths: list[str]) -> list[list[str]]:
    """Photos together (they arrive as one bubble) > videos > other files, in the order each kind first appears"""
    batches: dict[str, list[str]] = {}
    for path in file_paths:
        suffix = Path(path).suffix.lower()
        kind = "photo" if suffix in PHOTO_EXTENSIONS else "video" if suffix in VIDEO_EXTENSIONS else "file"
        batches.setdefault(kind, []).append(path)
    return list(batches.values())


def _item_count(type_code: int, attachment_text: str | None) -> int:
    if type_code != SEVERAL_PHOTOS_TYPE:
        return 1
    try:
        return len(json.loads(attachment_text or "").get("imageUrls") or []) or 1
    except (ValueError, AttributeError):
        return 1


@dataclass(frozen=True)
class SentFileCheck:
    """Taken before the paste, so only rows that appear afterwards count"""

    database: ChatDatabase
    chat_id: int
    started_at: int
    log_ids_before: frozenset

    def _rows(self) -> list[tuple]:
        parameters = (self.chat_id, self.database.own_user_id, self.started_at, *SENT_FILE_TYPES)
        return [tuple(row) for row in self.database.connection.execute(NEW_FILE_ROWS_SQL, parameters).fetchall()]

    def find(self, file_count: int, wait_seconds: float) -> str:
        deadline = time.monotonic() + wait_seconds
        while True:
            new_rows = [row for row in self._rows() if row[0] not in self.log_ids_before]
            finished = sum(_item_count(row[1], row[2]) for row in new_rows if row[0] < PENDING_LOG_ID_FLOOR)
            if finished >= file_count:
                return STATE_SENT
            if time.monotonic() >= deadline:
                return STATE_UPLOADING if new_rows else STATE_MISSING
            time.sleep(FILE_CHECK_POLL_SECONDS)


def prepare_sent_file_check(chat_id: int) -> SentFileCheck | None:
    try:
        database = _open_chat_database()
        check = SentFileCheck(database, chat_id, int(time.time()) - 1, frozenset())
        return SentFileCheck(database, chat_id, check.started_at, frozenset(row[0] for row in check._rows()))
    except Exception:  # noqa: BLE001 — cannot tell: the send then has no proof
        return None


def _stopped_partway(
    error: Exception, is_app_closed: bool, sent: list[str], batch: list[str], not_sent: list[str], batch_state: str
) -> ProKaTalkError:
    """What went, what may have and what did not; the retry is the user's decision"""
    if is_app_closed:
        error = ProKaTalkError(
            "app_closed_while_sending", "KakaoTalk closed while the files were being sent",
            ["Open KakaoTalk and look at the chat with the user; it may ask to log in again"])
    elif not isinstance(error, ProKaTalkError):
        error = ProKaTalkError(
            "send_not_confirmed", "Sending the files stopped unexpectedly", ["Check the chat"],
            data={"reason": type(error).__name__})
    is_batch_possible = batch_state in (STATE_SENT, STATE_UPLOADING)
    error.data.update(
        sent_files=sent, uncertain_files=batch if is_batch_possible else [],
        not_sent_files=not_sent if is_batch_possible else [*batch, *not_sent])
    error.next_steps.append("Never send again by yourself: tell the user which files went, may have and did not")
    return error


def send_files_by_kind(chat, file_paths: list[str], chat_id: int | None) -> str:
    """The weakest state of the batches: sent, uploading or unverified. Anything missing raises"""
    batches = group_by_kind(file_paths)
    states, sent = [], []
    for number, batch in enumerate(batches):
        check = prepare_sent_file_check(chat_id) if chat_id is not None else None
        not_sent = [path for later in batches[number + 1:] for path in later]
        try:
            chat.send_files(batch)
            state = check.find(len(batch), FILE_CHECK_WAIT_SECONDS) if check else STATE_UNVERIFIED
            if not chat.is_app_running() or state == STATE_MISSING:
                raise ProKaTalkError(
                    "send_not_confirmed", "The files are not in the chat", ["Check the chat before sending again"])
        except Exception as error:
            is_app_closed = not chat.is_app_running()
            # What the database holds decides, also after a failure
            state = check.find(len(batch), 0) if check else STATE_MISSING
            raise _stopped_partway(error, is_app_closed, sent, batch, not_sent, state) from error
        states.append(state)
        sent += batch
    return next((state for state in (STATE_UPLOADING, STATE_UNVERIFIED) if state in states), STATE_SENT)
