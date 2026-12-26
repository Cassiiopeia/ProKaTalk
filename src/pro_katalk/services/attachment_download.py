"""Download one photo or file of a chat from KakaoTalk's own file servers; the link comes from the local database.

Checks before any request (known message, link not expired, size limit, KakaoTalk host over https), again on every redirect.
"""

import contextlib
import http.client
import mimetypes
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.attachment_listing import (
    ATTACHMENT_TYPE_CODES,
    VIDEO_TYPE_CODE,
    _parse_attachment,
    link_expiry_milliseconds,
    pick_single_link,
)
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.chat_reading import _chat_conditions, _open_chat_database

# Hosts that serve KakaoTalk attachments in the local database (photos, multi-photo messages, files)
KAKAOTALK_FILE_HOSTS = ("talk.kakaocdn.net", "dn-m.talk.kakao.com", "dn.talk.kakao.com")
REQUEST_TIMEOUT_SECONDS = 30
READ_CHUNK_BYTES = 64 * 1024
BYTES_PER_MEGABYTE = 1024 * 1024
# The server answers these once it dropped the file, even when the stored expiry date is still ahead
GONE_HTTP_STATUS_CODES = (403, 404, 410)
PARTIAL_FILE_SUFFIX = ".part"
# 메시지 종류 > (파일 이름, 링크에 확장자가 없을 때 쓸 값): 3 동영상, 5 음성
MEDIA_NAMES_BY_TYPE = {3: ("video", ".mp4"), 5: ("voice", ".m4a")}


def _secure_link_or_refuse(link: str) -> str:
    """https link on a KakaoTalk file host; older http links of those hosts are upgraded to https"""
    parsed = urlparse(link)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in KAKAOTALK_FILE_HOSTS:
        raise ProKaTalkError(
            "attachment_host_refused",
            "The link is not on a KakaoTalk file server; nothing was downloaded",
            ["Do not download it"],
        )
    return parsed._replace(scheme="https").geturl()


class _HostCheckingRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect to another host is refused before it is followed"""

    def redirect_request(self, request, response, code, message, headers, new_url):
        return super().redirect_request(request, response, code, message, headers, _secure_link_or_refuse(new_url))


def _open_link(link: str):
    opener = urllib.request.build_opener(_HostCheckingRedirects())
    return opener.open(urllib.request.Request(link, headers={"User-Agent": "pro-katalk"}), timeout=REQUEST_TIMEOUT_SECONDS)


def _safe_file_name(raw_name: str, fallback: str) -> str:
    """Last path part without control characters or separators"""
    cleaned = re.sub(r"[\x00-\x1f/\\:]", "_", Path(raw_name.replace("\\", "/")).name).strip(" .")
    return cleaned or fallback


def _reserve_unique_path(folder: Path, file_name: str) -> Path:
    """Create the target empty and exclusive, so an existing file is never replaced: name, name (2), name (3)"""
    stem, suffix = Path(file_name).stem, Path(file_name).suffix
    for number in range(1, 10_000):
        candidate = folder / (file_name if number == 1 else f"{stem} ({number}){suffix}")
        try:
            os.close(os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, OWNER_ONLY_FILE_MODE))
            return candidate
        except FileExistsError:
            continue
    raise ProKaTalkError("output_exists", "Too many files with this name in the folder", ["Pick another folder"])


def _find_attachment(chat_selector: str, log_id: int, database: ChatDatabase) -> tuple[int, dict]:
    condition, parameters = _chat_conditions(chat_selector, None, None, database)
    type_marks = ", ".join("?" * len(ATTACHMENT_TYPE_CODES))
    row = database.connection.execute(
        f"SELECT m.type, m.attachment FROM NTChatMessage m WHERE {condition} AND m.logId = ? AND m.type IN ({type_marks})",
        (*parameters, log_id, *ATTACHMENT_TYPE_CODES),
    ).fetchone()
    if row is None:
        raise ProKaTalkError(
            "attachment_not_found", "No photo, video or file has this log id in the chat", ["pro-katalk attachments <chat>"]
        )
    return row[0], _parse_attachment(row[1])


def _pick_item(type_code: int, attachment: dict, item_number: int) -> tuple[str, int | None, str]:
    """(link, expected size in bytes, file name) of the item; item_number counts from 1 in a multi-photo message"""
    if type_code == 27:
        links = attachment.get("imageUrls") or []
        sizes = attachment.get("sl") or []
        mimes = attachment.get("mtl") or []
        if not 1 <= item_number <= len(links):
            raise ProKaTalkError("attachment_item_missing", f"This message has {len(links)} photos", ["Use --item 1 to the last"])
        index = item_number - 1
        size = sizes[index] if index < len(sizes) and isinstance(sizes[index], int) else None
        return links[index], size, _photo_name(mimes[index] if index < len(mimes) else "", index + 1)
    if item_number != 1:
        raise ProKaTalkError("attachment_item_missing", "This message has one item", ["Use --item 1"])
    link, size = pick_single_link(type_code, attachment)
    file_name = attachment.get("name") if type_code == 18 else None
    return link, size, _safe_file_name(file_name or "", _default_file_name(type_code, attachment.get("mt", ""), link))


def _default_file_name(type_code: int, mime_type: str, link: str) -> str:
    """Videos and voice messages carry no name or mime type: the extension comes from the link"""
    if type_code not in MEDIA_NAMES_BY_TYPE:
        return _photo_name(mime_type, 1)
    kind, default_extension = MEDIA_NAMES_BY_TYPE[type_code]
    return f"{kind}-1{Path(urlparse(link).path).suffix or default_extension}"


def _photo_name(mime_type: str, item_number: int) -> str:
    return f"photo-{item_number}{mimetypes.guess_extension(mime_type or '') or '.jpg'}"


def _stream_to_part_file(link: str, part_path: Path, maximum_bytes: int) -> int:
    """Written to a .part file, never beyond the size limit; the caller removes it on any failure"""
    written = 0
    with _open_link(link) as response, open(part_path, "wb") as part_file:
        os.chmod(part_path, OWNER_ONLY_FILE_MODE)
        while chunk := response.read(READ_CHUNK_BYTES):
            written += len(chunk)
            if written > maximum_bytes:
                raise ProKaTalkError(
                    "file_too_large",
                    "The download is larger than the size limit; it was stopped",
                    ["pro-katalk config max-file-size <megabytes>"],
                )
            part_file.write(chunk)
    return written


def download_attachment(
    chat_selector: str, log_id: int, item_number: int, destination: str, database: ChatDatabase | None = None
) -> CommandResult:
    """Known message > not expired > size limit > host check > download to .part > size check > unique final name"""
    database = database or _open_chat_database()
    type_code, attachment = _find_attachment(chat_selector, log_id, database)
    link, expected_bytes, file_name = _pick_item(type_code, attachment, item_number)
    maximum_bytes = load_send_preferences().maximum_file_megabytes * BYTES_PER_MEGABYTE
    # The higher-quality video may be over the limit while the standard one still fits: that one is saved, and said
    is_high_quality = type_code == VIDEO_TYPE_CODE and link == attachment.get("urlh")
    is_lowered_for_limit = is_high_quality and expected_bytes > maximum_bytes
    if is_lowered_for_limit:
        is_high_quality = False
        link, expected_bytes = pick_single_link(type_code, {**attachment, "urlh": None})
    expire_milliseconds = link_expiry_milliseconds(attachment, link)
    if expire_milliseconds is not None and expire_milliseconds < time.time() * 1000:
        raise ProKaTalkError(
            "attachment_expired",
            "The download link has expired (photos and videos about 3 days after sending, files 14)",
            ["Ask the user to save it from the chat in the KakaoTalk app"],
        )
    if expected_bytes is not None and expected_bytes > maximum_bytes:
        raise ProKaTalkError(
            "file_too_large",
            "The file is larger than the size limit; nothing was downloaded",
            ["pro-katalk config max-file-size <megabytes>"],
        )
    secure_link = _secure_link_or_refuse(link)
    folder = Path(destination).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    target_path = _reserve_unique_path(folder, file_name)
    part_path = target_path.with_name(target_path.name + PARTIAL_FILE_SUFFIX)
    try:
        written = _stream_to_part_file(secure_link, part_path, maximum_bytes)
        if expected_bytes is not None and written != expected_bytes:
            raise ProKaTalkError(
                "attachment_incomplete", "The download is not complete; it was removed", ["Run the command again"]
            )
        os.replace(part_path, target_path)
    except ProKaTalkError:
        _remove_leftovers(part_path, target_path)
        raise
    except urllib.error.HTTPError as error:
        _remove_leftovers(part_path, target_path)
        if error.code in GONE_HTTP_STATUS_CODES:
            raise ProKaTalkError(
                "attachment_expired",
                "The download link has expired",
                ["Ask the user to save it from the chat in the KakaoTalk app"],
            ) from None
        raise ProKaTalkError(
            "attachment_download_failed", "The download failed; it was removed", ["Run the command again"]
        ) from None
    except (OSError, urllib.error.URLError, http.client.HTTPException) as error:
        # The message is left out on purpose: it can carry the link
        _remove_leftovers(part_path, target_path)
        raise ProKaTalkError(
            "attachment_download_failed", "The download failed; it was removed", ["Run the command again"]
        ) from error
    except BaseException:
        # Ctrl+C included: no empty or half file under the real name
        _remove_leftovers(part_path, target_path)
        raise
    data, hints = {"path": str(target_path), "size_bytes": written}, []
    if type_code == VIDEO_TYPE_CODE:
        data["video_quality"] = "high" if is_high_quality else "standard"
        if is_lowered_for_limit:
            hints.append("A higher-quality copy is over the size limit: raise it with config max-file-size to get that one")
    return CommandResult(is_ok=True, code="attachment_saved", summary="The attachment was saved", data=data, hints=hints)


def download_all_items(
    chat_selector: str, log_id: int, destination: str, database: ChatDatabase | None = None
) -> CommandResult:
    """Every photo of a multi-photo message in order, or the one item of any other; stops at the first failure"""
    database = database or _open_chat_database()
    type_code, attachment = _find_attachment(chat_selector, log_id, database)
    item_count = len(attachment.get("imageUrls") or []) if type_code == 27 else 1
    saved = []
    for item_number in range(1, item_count + 1):
        try:
            saved.append(download_attachment(chat_selector, log_id, item_number, destination, database).data)
        except ProKaTalkError as error:
            error.data["saved"] = saved
            error.data["failed_item"] = item_number
            raise
    return CommandResult(
        is_ok=True, code="attachment_saved", summary=f"{len(saved)} item(s) saved", data={"items": saved}
    )


def _remove_leftovers(part_path: Path, target_path: Path) -> None:
    for path in (part_path, target_path):
        with contextlib.suppress(OSError):
            path.unlink()
