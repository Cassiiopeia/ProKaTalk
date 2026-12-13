"""The user's yes before a send: a one-time token tied to exactly what was shown."""

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

FEATURE_NAME = "send"
CONFIRMATION_LIFETIME_SECONDS = 600
TOKEN_BYTES = 8
TOKEN_PATTERN = re.compile(r"[0-9a-f]{16}")
OWNER_ONLY_FILE_MODE = 0o600


def _token_path(token: str) -> Path:
    return resolve_work_folder(FEATURE_NAME) / f"{token}.pending"


def _digest(room_name: str, text: str | None, file_paths: list[str]) -> str:
    """Only this hash is stored, never the message: a changed room, text or file needs a new yes."""
    files = [[path, Path(path).stat().st_size, Path(path).stat().st_mtime_ns] for path in file_paths]
    payload = json.dumps([room_name, text, files], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _delete_expired() -> None:
    for path in resolve_work_folder(FEATURE_NAME).glob("*.pending"):
        if time.time() - path.stat().st_mtime > CONFIRMATION_LIFETIME_SECONDS:
            path.unlink(missing_ok=True)


def request_confirmation(room_name: str, text: str | None, file_paths: list[str]) -> CommandResult:
    """Nothing is sent: answer with what would be, and the token that sends it."""
    token = secrets.token_hex(TOKEN_BYTES)
    folder = resolve_work_folder(FEATURE_NAME)
    folder.mkdir(parents=True, exist_ok=True)
    _delete_expired()
    _token_path(token).touch(mode=OWNER_ONLY_FILE_MODE)
    _token_path(token).write_text(_digest(room_name, text, file_paths), encoding="ascii")
    return CommandResult(
        is_ok=False,
        code="confirmation_required",
        summary="Nothing was sent: the user has to confirm the room and the content first",
        data={
            "chat": room_name,
            "text": text,
            "files": file_paths,
            "confirm_token": token,
            "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS,
        },
        next_steps=[
            "Show the user the room and the content, and wait for their yes",
            f"Then run the same send command with --confirm {token}",
        ],
        hints=["Never add --confirm without the user's answer to this exact message, and never change the setting yourself"],
    )


def consume_confirmation(token: str, room_name: str, text: str | None, file_paths: list[str]) -> None:
    """Accept a token once, for the same room and content, or raise."""
    refusal = ProKaTalkError(
        "confirmation_invalid",
        "The confirmation is unknown, used, expired or for something else; nothing was sent",
        ["Run send without --confirm, show the user the new preview and ask again"],
    )
    if not TOKEN_PATTERN.fullmatch(token):
        raise refusal
    path = _token_path(token)
    try:
        is_expired = time.time() - path.stat().st_mtime > CONFIRMATION_LIFETIME_SECONDS
        stored_digest = path.read_text(encoding="ascii")
        # Deleting is the claim: of two runs with one token, only one gets past this line
        os.unlink(path)
    except OSError as error:
        raise refusal from error
    if is_expired or stored_digest != _digest(room_name, text, file_paths):
        raise refusal
