"""Recover the Kakao user id without logging in: the app keeps only its SHA-512 in a preferences file."""

import fnmatch
import hashlib
import multiprocessing
import plistlib
import sys
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_MACOS
from pro_katalk.platform.macos.account_id_store import load_saved_account_id, save_account_id
from pro_katalk.platform.macos.kakaotalk_locations import (
    KAKAOTALK_BUNDLE_IDENTIFIER,
    PREFERENCES_FOLDER,
    list_kakaotalk_folder,
)

PREFERENCES_FILE_PATTERN = f"{KAKAOTALK_BUNDLE_IDENTIFIER}.*.plist"
ACTIVE_ACCOUNT_KEY_PREFIX = "DESIGNATEDFRIENDSREVISION:"
# SHA-512("0"): placeholder the app stores when no account is signed in
EMPTY_ACCOUNT_HASH = hashlib.sha512(b"0").hexdigest()
# Kakao user ids stay below this; the search walks 0 up to it
SEARCH_UPPER_BOUND = 4_000_000_000
SEARCH_CHUNK_SIZE = 1_000_000


def find_account_hash() -> bytes | None:
    for file_name in fnmatch.filter(list_kakaotalk_folder(PREFERENCES_FOLDER), PREFERENCES_FILE_PATTERN):
        preferences_path = PREFERENCES_FOLDER / file_name
        try:
            with open(preferences_path, "rb") as handle:
                preferences = plistlib.load(handle)
        except (OSError, plistlib.InvalidFileException):
            continue
        for key, value in preferences.items():
            if key.startswith(ACTIVE_ACCOUNT_KEY_PREFIX) and value:
                account_hash = key[len(ACTIVE_ACCOUNT_KEY_PREFIX) :]
                if account_hash != EMPTY_ACCOUNT_HASH:
                    return bytes.fromhex(account_hash)
    return None


def _search_chunk(chunk_start_and_target: tuple[int, bytes]) -> int | None:
    chunk_start, target_digest = chunk_start_and_target
    for candidate in range(chunk_start, chunk_start + SEARCH_CHUNK_SIZE):
        if hashlib.sha512(b"%d" % candidate).digest() == target_digest:
            return candidate
    return None


def recover_account_id() -> int:
    target_digest = find_account_hash()
    if target_digest is None:
        raise ProKaTalkError(
            "account_hash_not_found",
            "KakaoTalk has no saved account on this Mac",
            ["Open KakaoTalk and sign in once, then run recover-account again"],
        )
    chunks = ((start, target_digest) for start in range(0, SEARCH_UPPER_BOUND, SEARCH_CHUNK_SIZE))
    with multiprocessing.Pool() as pool:
        for found_id in pool.imap(_search_chunk, chunks):
            if found_id is not None:
                pool.terminate()
                return found_id
    raise ProKaTalkError(
        "account_id_not_found",
        "No user id below the search bound matches the saved account",
        ["Run doctor and report the result in an issue"],
    )


def load_or_recover_account_id() -> int:
    """Saved id, or found once from KakaoTalk's own files and saved"""
    account_id = load_saved_account_id()
    if account_id is None:
        # stderr: stdout carries the JSON answer only
        print("First read on this Mac: finding your Kakao user id, up to a minute, only once", file=sys.stderr)
        account_id = recover_account_id()
        save_account_id(account_id)
    return account_id


class MacosAccountIdRecoveryProvider:
    platform_name = PLATFORM_MACOS

    def recover_and_save_account_id(self) -> Path:
        return save_account_id(recover_account_id())
