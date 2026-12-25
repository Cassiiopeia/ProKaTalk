"""Windows chat database: not readable, see "Windows: reading through the app" in docs/architecture/DATA_ACCESS.md."""

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.chat_database_provider import ChatDatabase


def database_unavailable_error() -> ProKaTalkError:
    """What every command that needs the database answers on Windows: the reason, then what does work"""
    return ProKaTalkError(
        "not_implemented_on_windows",
        "Not available on Windows: it needs KakaoTalk's database, and no key for it can be derived there",
        [
            "Tell the user this one is macOS only for now",
            "For one room, if it helps (this marks it as read): pro-katalk read, search --chat, links or mentions "
            "with its exact title, view or media for what the window shows",
            "pro-katalk features",
        ],
    )


class WindowsChatDatabaseProvider:
    platform_name = PLATFORM_WINDOWS

    def open_chat_database(self) -> ChatDatabase:
        raise database_unavailable_error()
