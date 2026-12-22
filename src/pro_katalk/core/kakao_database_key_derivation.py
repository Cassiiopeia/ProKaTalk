"""Database file name and encryption key: derived from the computer's platform UUID and the Kakao user id."""

import base64
import hashlib
from functools import lru_cache

PBKDF2_ITERATION_COUNT = 100_000
PBKDF2_OUTPUT_BYTES = 128
DATABASE_FILE_NAME_LENGTH = 78
# Hex offset where the file name starts inside the derived output
DATABASE_FILE_NAME_HEX_OFFSET = 28
KEY_SALT_START_RATIO = 0.3


# PBKDF2 10만 회: 한 명령 안에서 DB를 여러 번 열어도 1번만 계산 (메모리에만 보관)
@lru_cache(maxsize=4)
def _derive_hex(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), PBKDF2_ITERATION_COUNT, dklen=PBKDF2_OUTPUT_BYTES
    ).hex()


# base64(sha1(uuid) + sha256(uuid))
def _hash_platform_uuid(platform_uuid: str) -> str:
    digest_bytes = hashlib.sha1(platform_uuid.encode()).digest() + hashlib.sha256(platform_uuid.encode()).digest()
    return base64.b64encode(digest_bytes).decode()


def derive_database_file_name(platform_uuid: str, user_id: int) -> str:
    hashed_uuid = _hash_platform_uuid(platform_uuid)
    password = ".".join([".", "F", str(user_id), "A", "F", platform_uuid[::-1], ".", "|"])
    derived_hex = _derive_hex(password, hashed_uuid[::-1])
    return derived_hex[DATABASE_FILE_NAME_HEX_OFFSET : DATABASE_FILE_NAME_HEX_OFFSET + DATABASE_FILE_NAME_LENGTH]


def derive_database_key_hex(platform_uuid: str, user_id: int) -> str:
    hashed_uuid = _hash_platform_uuid(platform_uuid)
    password_parts = ["A", hashed_uuid, "|", "F", platform_uuid[:5], "H", str(user_id), "|", platform_uuid[7:]]
    password = "F".join(password_parts)[::-1]
    salt = platform_uuid[int(len(platform_uuid) * KEY_SALT_START_RATIO) :]
    return _derive_hex(password, salt)
