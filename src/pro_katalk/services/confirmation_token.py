"""One-time tokens for a step the user has to approve: tied to a purpose and to exactly what was shown."""

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

CONFIRMATION_LIFETIME_SECONDS = 600
TOKEN_BYTES = 8
TOKEN_PATTERN = re.compile(r"[0-9a-f]{16}")


def _token_path(purpose: str, token: str) -> Path:
    return resolve_work_folder(purpose) / f"{token}.pending"


def _digest(shown) -> str:
    """Only this hash is stored, never what was shown."""
    return hashlib.sha256(json.dumps(shown, ensure_ascii=False).encode("utf-8")).hexdigest()


def _delete_expired(purpose: str) -> None:
    for path in resolve_work_folder(purpose).glob("*.pending"):
        if time.time() - path.stat().st_mtime > CONFIRMATION_LIFETIME_SECONDS:
            path.unlink(missing_ok=True)


def issue_token(purpose: str, shown) -> str:
    token = secrets.token_hex(TOKEN_BYTES)
    resolve_work_folder(purpose).mkdir(parents=True, exist_ok=True)
    _delete_expired(purpose)
    _token_path(purpose, token).touch(mode=OWNER_ONLY_FILE_MODE)
    _token_path(purpose, token).write_text(_digest(shown), encoding="ascii")
    return token


def claim_token(purpose: str, token: str, shown) -> bool:
    """True once, for the same purpose and content, within the lifetime."""
    if not TOKEN_PATTERN.fullmatch(token):
        return False
    path = _token_path(purpose, token)
    try:
        is_expired = time.time() - path.stat().st_mtime > CONFIRMATION_LIFETIME_SECONDS
        stored_digest = path.read_text(encoding="ascii")
        # Deleting is the claim: of two runs with one token, only one gets past this line
        os.unlink(path)
    except OSError:
        return False
    return not is_expired and stored_digest == _digest(shown)
