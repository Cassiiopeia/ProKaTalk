"""macOS chat database: derive the file name and key, then open the SQLCipher file read-only."""

import re
import subprocess

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.kakao_database_key_derivation import derive_database_file_name, derive_database_key_hex
from pro_katalk.core.platform_names import PLATFORM_MACOS
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.macos.account_id_store import load_saved_account_id
from pro_katalk.platform.macos.kakaotalk_locations import DATABASE_FOLDER, list_kakaotalk_folder

PLATFORM_UUID_PATTERN = re.compile(r'"IOPlatformUUID" = "([0-9A-F-]{36})"')
# Older SQLCipher defaults first: KakaoTalk's file uses version 3 settings
CIPHER_COMPATIBILITY_VERSIONS = (3, 4)


def _read_platform_uuid() -> str:
    ioreg_output = subprocess.check_output(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], text=True)
    match = PLATFORM_UUID_PATTERN.search(ioreg_output)
    if match is None:
        raise ProKaTalkError("platform_uuid_not_found", "Cannot read this Mac's hardware UUID", ["Run doctor"])
    return match.group(1)


def _import_sqlcipher():
    try:
        import sqlcipher3
    except ImportError as error:
        raise ProKaTalkError(
            "sqlcipher_missing",
            "The sqlcipher3 module is not installed",
            ["brew install sqlcipher", "pip install sqlcipher3"],
        ) from error
    return sqlcipher3


class MacosChatDatabaseProvider:
    platform_name = PLATFORM_MACOS
    # 읽기 전용 연결은 한 명령 동안 재사용 (본문 조회 + 최신성 확인이 각각 열면 SQLCipher 키 계산이 두 번)
    _connections_by_path: dict[str, object] = {}

    def open_chat_database(self) -> ChatDatabase:
        account_id = load_saved_account_id()
        if account_id is None:
            raise ProKaTalkError(
                "account_id_unknown",
                "The Kakao user id is not saved yet",
                ["Run: pro-katalk recover-account (takes about a minute, needs no login)"],
            )
        platform_uuid = _read_platform_uuid()
        database_path = DATABASE_FOLDER / derive_database_file_name(platform_uuid, account_id)
        # Listing first: a blocked folder must not be reported as a missing file or a wrong key
        if database_path.name not in list_kakaotalk_folder(DATABASE_FOLDER):
            raise ProKaTalkError(
                "database_not_found",
                "No chat database for this account on this Mac",
                ["Run doctor", "If the saved id is for another account, run: pro-katalk recover-account"],
            )
        connection = self._connections_by_path.get(str(database_path))
        if connection is None:
            connection = self._open_with_key(str(database_path), derive_database_key_hex(platform_uuid, account_id))
            self._connections_by_path[str(database_path)] = connection
        return ChatDatabase(
            connection=connection,
            own_user_id=account_id,
            file_paths=(str(database_path), f"{database_path}-wal"),
        )

    def _open_with_key(self, database_path: str, key_hex: str):
        sqlcipher3 = _import_sqlcipher()
        for compatibility_version in CIPHER_COMPATIBILITY_VERSIONS:
            connection = sqlcipher3.connect(f"file:{database_path}?mode=ro", uri=True)
            try:
                connection.execute(f"PRAGMA cipher_default_compatibility={compatibility_version}")
                connection.execute(f"PRAGMA key='{key_hex}'")
                connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
                return connection
            except sqlcipher3.DatabaseError:
                connection.close()
        raise ProKaTalkError(
            "database_key_rejected",
            "The database exists but the derived key does not open it",
            ["The saved user id may belong to another account: pro-katalk recover-account"],
        )
