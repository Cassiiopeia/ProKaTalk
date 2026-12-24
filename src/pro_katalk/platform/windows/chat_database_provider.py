"""Windows chat database: not implemented until where and how Windows KakaoTalk stores chats is verified."""

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.chat_database_provider import ChatDatabase


class WindowsChatDatabaseProvider:
    platform_name = PLATFORM_WINDOWS

    def open_chat_database(self) -> ChatDatabase:
        raise ProKaTalkError(
            "not_implemented_on_windows",
            "Reading chats on Windows is still being researched",
            ["Follow https://github.com/Cassiiopeia/ProKaTalk/issues/210"],
        )
