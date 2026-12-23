"""media where the database is readable (macOS): the same questions as Windows, answered from the attachments.

No room is opened and nothing is marked as read. There is no picture sheet: items are listed and numbered.
"""

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.platform.room_archive import MEDIA_TAB_FILES
from pro_katalk.services.attachment_download import download_attachment
from pro_katalk.services.attachment_listing import list_attachments
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.chat_reading import find_self_chat_id, resolve_chat_id
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.media_listing_record import remember_listing, shift_to_current_numbers
from pro_katalk.services.room_reading import DATA_WARNING, prepare_temporary_folder

PAGE_SIZE = 30
PHOTO_TAB_KINDS = ("photo", "multi-photo", "video")
EXPIRED_HINT = "Expired items (photos and videos about 3 days, files 14) have to be saved in the KakaoTalk app"


@dataclass(frozen=True)
class MediaItem:
    """One downloadable thing; a multi-photo message gives one per photo"""

    log_id: int
    item_number: int
    date: str
    time: str
    sender: str
    kind: str
    file_name: str | None
    is_expired: bool

    def to_shown_dict(self, number: int) -> dict:
        shown = {
            "number": number, "date": self.date, "time": self.time, "sender": self.sender,
            "kind": "photo" if self.kind == "multi-photo" else self.kind, "is_expired": self.is_expired,
        }
        return {**shown, "file_name": self.file_name} if self.file_name else shown


@dataclass(frozen=True)
class MediaChat:
    chat_id: int
    title: str
    items: list[MediaItem]  # newest first


def _load_chat(room_name: str, tab: str) -> MediaChat:
    database = open_database()
    alias = load_send_preferences().find_room_alias(room_name)
    if alias and alias.is_self_chat:
        # resolve_chat_id also applies the exclude list to an id
        chat_id = resolve_chat_id(str(find_self_chat_id(database)), database)
    else:
        chat_id = resolve_chat_id(alias.title if alias else room_name, database)
    wanted_kinds = ("file",) if tab == MEDIA_TAB_FILES else PHOTO_TAB_KINDS
    items = []
    for entry in list_attachments(str(chat_id), 0, database):
        if entry["kind"] not in wanted_kinds:
            continue
        moment = datetime.fromtimestamp(entry["sent_at"])
        items += [
            MediaItem(
                entry["log_id"], item_number, f"{moment:%Y-%m-%d}", f"{moment:%H:%M}", entry["sender"], entry["kind"],
                entry["file_name"], entry["is_expired"],
            )
            for item_number in range(1, entry["item_count"] + 1)
        ]
    title = alias.title if alias and alias.title else ChatDirectory(database).room_name(chat_id)
    return MediaChat(chat_id, title, items)


def _numbered(chat: MediaChat, numbers: list[int]) -> list[dict]:
    return [chat.items[number - 1].to_shown_dict(number) for number in numbers]


def _listing_result(data: dict, summary: str) -> CommandResult:
    return with_freshness(CommandResult(
        is_ok=True,
        code="media_listed",
        summary=summary,
        data=data,
        next_steps=["Download with the same command plus --save <numbers>"] if data["items"] else [],
        hints=[DATA_WARNING, EXPIRED_HINT],
    ))


def list_media(room_name: str, tab: str, page: int) -> CommandResult:
    """Numbers run through the whole list, so page 2 starts where page 1 ended"""
    chat = _load_chat(room_name, tab)
    page = max(page, 1)
    remember_listing(prepare_temporary_folder(), chat.title, tab, None, chat.items)
    numbers = list(range(1, len(chat.items) + 1))[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
    data = {"chat": chat.title, "items": _numbered(chat, numbers), "picture": None, "tab": tab, "page": page}
    return _listing_result(data, f"{len(numbers)} of {len(chat.items)} item(s), newest first")


def _numbers_between(chat: MediaChat, since: str, until: str | None) -> list[int]:
    since_time, until_time = parse_time_range(since, until)
    numbers = []
    for number, item in enumerate(chat.items, 1):
        moment = datetime.fromisoformat(f"{item.date}T{item.time}")
        if (since_time is None or moment >= since_time) and (until_time is None or moment < until_time):
            numbers.append(number)
    return numbers


def _items_between(chat: MediaChat, since: str, until: str | None) -> MediaChat:
    """The stretch alone, numbered from 1 as a Windows sheet is"""
    return MediaChat(chat.chat_id, chat.title, [chat.items[number - 1] for number in _numbers_between(chat, since, until)])


def list_media_range(room_name: str, since: str, until: str | None) -> CommandResult:
    started = time.monotonic()
    chat = _items_between(_load_chat(room_name, "photos"), since, until)
    remember_listing(prepare_temporary_folder(), chat.title, since, until, chat.items)
    numbers = list(range(1, len(chat.items) + 1))
    data = {
        "chat": chat.title, "items": _numbered(chat, numbers), "expected": len(numbers), "picture": None,
        "stops": 0, "seconds": round(time.monotonic() - started, 1),
    }
    return _listing_result(data, f"{len(numbers)} item(s) of that time, newest first")


def _download(chat: MediaChat, numbers: list[int], destination_folder: str | None) -> CommandResult:
    """Every asked item; expired ones are named, not an error for the rest"""
    started = time.monotonic()
    if not numbers or not all(1 <= number <= len(chat.items) for number in numbers):
        raise ProKaTalkError(
            "media_number_invalid", f"The list has {len(chat.items)} item(s); nothing was downloaded", ["List them first"]
        )
    folder = destination_folder or str(prepare_temporary_folder())
    saved_paths, expired_numbers = [], []
    for number in numbers:
        item = chat.items[number - 1]
        try:
            result = download_attachment(str(chat.chat_id), item.log_id, item.item_number, folder)
        except ProKaTalkError as error:
            if error.code != "attachment_expired":
                raise
            expired_numbers.append(number)
        else:
            saved_paths.append(result.data["path"])
    data = {
        "chat": chat.title, "files": saved_paths, "requested": len(numbers), "expired": expired_numbers,
        "seconds": round(time.monotonic() - started, 1),
    }
    if not saved_paths:
        return CommandResult(
            is_ok=False,
            code="attachment_expired",
            summary="Every asked item has expired; nothing was downloaded",
            data=data,
            next_steps=["Ask the user to save it from the chat in the KakaoTalk app"],
            hints=[EXPIRED_HINT],
        )
    expired_note = f"; {len(expired_numbers)} expired" if expired_numbers else ""
    return CommandResult(
        is_ok=True,
        code="media_saved",
        summary=f"{len(saved_paths)} file(s) downloaded{expired_note}",
        data=data,
        hints=[DATA_WARNING, "Never run a received file or open it with anything that executes it"],
    )


def save_media(room_name: str, tab: str, numbers: list[int], destination_folder: str | None) -> CommandResult:
    chat = _load_chat(room_name, tab)
    numbers = shift_to_current_numbers(prepare_temporary_folder(), chat.title, tab, None, numbers, chat.items)
    return _download(chat, sorted(set(numbers)), destination_folder)


def save_media_range(
    room_name: str, since: str, until: str | None, numbers: list[int] | None, destination_folder: str | None
) -> CommandResult:
    """numbers are those of the listing; None means every item of the stretch"""
    chat = _items_between(_load_chat(room_name, "photos"), since, until)
    if numbers is not None:
        numbers = shift_to_current_numbers(prepare_temporary_folder(), chat.title, since, until, numbers, chat.items)
    return _download(chat, sorted(set(numbers)) if numbers is not None else list(range(1, len(chat.items) + 1)), destination_folder)
