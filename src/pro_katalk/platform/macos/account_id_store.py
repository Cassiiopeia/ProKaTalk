"""Saved Kakao user id on macOS: the key to the database, kept owner-only in the secrets folder."""

import os
from pathlib import Path

from pro_katalk.core.pro_katalk_paths import resolve_secrets_folder

ACCOUNT_ID_FILE_NAME = "account_id"
# kakaocli keeps the same value here; reading it saves a second recovery run
KAKAOCLI_ACCOUNT_ID_PATH = Path.home() / ".kakaocli" / "user_id"


def _account_id_path() -> Path:
    return resolve_secrets_folder() / ACCOUNT_ID_FILE_NAME


def load_saved_account_id() -> int | None:
    for candidate_path in (_account_id_path(), KAKAOCLI_ACCOUNT_ID_PATH):
        try:
            return int(candidate_path.read_text().strip())
        except (OSError, ValueError):
            continue
    return None


def save_account_id(account_id: int) -> Path:
    path = _account_id_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(file_descriptor, "w") as handle:
        handle.write(str(account_id))
    return path
