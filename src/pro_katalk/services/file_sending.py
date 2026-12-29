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
# The rows each kind of paste turns into: a late row of one paste must not prove another
FILE_ROW_TYPE = 18
ROW_TYPES_BY_KIND = {"photo": (2, 27), "video": (3,), "file": (5, FILE_ROW_TYPE)}
SEVERAL_PHOTOS_TYPE = 27
FILE_CHECK_WAIT_SECONDS = 15.0
# A long video is compressed before its row appears: bigger batches get longer, up to the limit
FILE_CHECK_BYTES_PER_SECOND = 2 * 1024 * 1024
FILE_CHECK_WAIT_LIMIT_SECONDS = 120.0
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
STATE_UNCONFIRMED = "unconfirmed"  # handed over without a failure, but not in the chat yet


def group_by_kind(file_paths: list[str]) -> dict[str, list[str]]:
    """Photos together (they arrive as one bubble) > videos > other files, in the order each kind first appears"""
    batches: dict[str, list[str]] = {}
    for path in file_paths:
        suffix = Path(path).suffix.lower()
        kind = "photo" if suffix in PHOTO_EXTENSIONS else "video" if suffix in VIDEO_EXTENSIONS else "file"
        batches.setdefault(kind, []).append(path)
    return batches


def _row_types(kind: str, kinds_of_this_send) -> tuple[int, ...]:
    """A video KakaoTalk takes as a plain file counts too, only when no plain file is in the same send"""
    is_file_row_free = kind == "video" and "file" not in kinds_of_this_send
    return (*ROW_TYPES_BY_KIND[kind], FILE_ROW_TYPE) if is_file_row_free else ROW_TYPES_BY_KIND[kind]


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

    def find(self, file_count: int, wait_seconds: float, row_types: tuple[int, ...] = SENT_FILE_TYPES) -> str:
        deadline = time.monotonic() + wait_seconds
        while True:
            new_rows = [row for row in self._rows() if row[0] not in self.log_ids_before and row[1] in row_types]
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


def _wait_seconds(batch: list[str]) -> float:
    size = sum(Path(path).stat().st_size for path in batch if Path(path).is_file())
    return min(FILE_CHECK_WAIT_SECONDS + size / FILE_CHECK_BYTES_PER_SECOND, FILE_CHECK_WAIT_LIMIT_SECONDS)


def _split_by_proof(handed_over: list[tuple]) -> tuple[list[str], list[str]]:
    """Earlier pastes after a failure > (finished in the chat, not known). Looked at again: an upload that was still
    running may never finish, and without a database nothing is known"""
    sent, uncertain = [], []
    for batch, check, row_types in handed_over:
        is_finished = bool(check) and check.find(len(batch), 0, row_types) == STATE_SENT
        (sent if is_finished else uncertain).extend(batch)
    return sent, uncertain


def _stopped_partway(
    error: Exception, is_app_closed: bool, handed_over: list[tuple], batch: list[str], later: list[str],
    batch_state: str
) -> ProKaTalkError:
    """What went, what may have and what did not. "Did not" only where nothing was pressed: a wrong "did not" gets
    the same file sent twice"""
    is_nothing_pressed = (
        not is_app_closed and isinstance(error, ProKaTalkError) and error.data.get("is_nothing_pressed", False)
        and batch_state in (STATE_MISSING, STATE_UNVERIFIED))
    if is_app_closed:
        error = ProKaTalkError(
            "app_closed_while_sending", "KakaoTalk closed while the files were being sent",
            ["Open KakaoTalk and look at the chat with the user; it may ask to log in again"])
    elif not isinstance(error, ProKaTalkError):
        error = ProKaTalkError(
            "send_not_confirmed", "Sending the files stopped unexpectedly", ["Check the chat"],
            data={"reason": type(error).__name__})
    sent, uncertain = _split_by_proof(handed_over)
    if batch_state == STATE_SENT:
        sent += batch
    elif not is_nothing_pressed:
        uncertain += batch
    error.data.pop("is_nothing_pressed", None)
    # The window only knows its own paste: "nothing was sent" may be untrue for the whole command
    if sent or uncertain:
        what_is_known = "earlier files of this send had already gone" if sent else "it is not known whether files went"
        error.summary = f"{error.summary.removesuffix('; nothing was sent')}; {what_is_known}"
    error.data.update(
        sent_files=sent, uncertain_files=uncertain, not_sent_files=[*batch, *later] if is_nothing_pressed else later)
    error.next_steps.append("Never send again by yourself: tell the user which files went, may have and did not")
    return error


def send_files_by_kind(chat, file_paths: list[str], chat_id: int | None) -> tuple[str, list[str], list[str]]:
    """(weakest state of the batches, files handed over but not in the chat yet, files a refusal could not be ruled
    out for). A closed app or a failure raises; a batch that only has not appeared yet does not stop the next one"""
    batches_by_kind = group_by_kind(file_paths)
    batches = list(batches_by_kind.values())
    states, unconfirmed, unproven, handed_over = [], [], [], []
    for number, (kind, batch) in enumerate(batches_by_kind.items()):
        check = prepare_sent_file_check(chat_id) if chat_id is not None else None
        row_types = _row_types(kind, batches_by_kind)
        later = [path for later_batch in batches[number + 1:] for path in later_batch]
        try:
            unproven += chat.send_files(batch) or []
            state = check.find(len(batch), _wait_seconds(batch), row_types) if check else STATE_UNVERIFIED
            if not chat.is_app_running():
                raise ProKaTalkError("app_closed_while_sending", "KakaoTalk closed while the files were being sent")
        except Exception as error:
            is_app_closed = not chat.is_app_running()
            # What the database holds decides, also after a failure; without it nothing is known
            state = check.find(len(batch), 0, row_types) if check else STATE_UNVERIFIED
            raise _stopped_partway(error, is_app_closed, handed_over, batch, later, state) from error
        if state == STATE_MISSING:
            state = STATE_UNCONFIRMED
            unconfirmed += batch
        handed_over.append((batch, check, row_types))
        states.append(state)
    weakest = next((s for s in (STATE_UNCONFIRMED, STATE_UPLOADING, STATE_UNVERIFIED) if s in states), STATE_SENT)
    return weakest, unconfirmed, unproven
