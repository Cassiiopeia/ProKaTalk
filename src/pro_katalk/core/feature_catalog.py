"""Feature catalog: the single list of what ProKaTalk does and how far each OS has got (README tables follow it)."""

from dataclasses import dataclass

from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS

# works: ran on a real machine of that OS. unverified: code exists, never run on that OS.
# planned: not written yet. researching: not sure it is possible.
STATUS_WORKS = "works"
STATUS_UNVERIFIED = "unverified"
STATUS_PLANNED = "planned"
STATUS_RESEARCHING = "researching"


@dataclass(frozen=True)
class Feature:
    key: str
    summary: str
    summary_korean: str
    command: str  # the command that exposes it, empty until it exists
    status_by_platform: dict[str, str]


def _feature(key: str, summary: str, summary_korean: str, command: str, macos_status: str, windows_status: str) -> Feature:
    return Feature(key, summary, summary_korean, command, {PLATFORM_MACOS: macos_status, PLATFORM_WINDOWS: windows_status})


FEATURES: tuple[Feature, ...] = (
    _feature("init", "Create ~/.pro-katalk, then check this computer", "`~/.pro-katalk` 만들고 이 컴퓨터 점검", "init", STATUS_WORKS, STATUS_UNVERIFIED),
    _feature("doctor", "Check what is missing on this computer", "이 컴퓨터에 없는 것 점검", "doctor", STATUS_WORKS, STATUS_WORKS),
    _feature("features", "List every feature and how far each OS has got", "있는 기능과 OS별 진행 상태", "features", STATUS_WORKS, STATUS_UNVERIFIED),
    _feature("account_recovery", "Find and save the Kakao user id so chats can be read without login", "로그인 없이 읽도록 카카오 사용자 ID 찾아 저장", "recover-account", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("read_chats", "List chats, read messages, search, open chats", "채팅방 목록, 메시지 읽기, 검색, 오픈채팅", "chats", STATUS_WORKS, STATUS_PLANNED),
    _feature("attachments", "Photos and files in chats", "대화 속 사진과 파일", "", STATUS_PLANNED, STATUS_PLANNED),
    _feature("export", "Export to CSV and Excel", "CSV, 엑셀 내보내기", "export", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("aliases_and_exclusions", "Chat aliases, name cache and exclude list", "채팅방 별칭, 이름 캐시, 제외 목록", "chats", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("send", "Send text to a verified chat", "검증한 채팅방에 텍스트 보내기", "send", STATUS_WORKS, STATUS_WORKS),
    _feature("send_files", "Send photos, videos and files to a verified chat", "검증한 채팅방에 사진, 동영상, 파일 보내기", "send", STATUS_WORKS, STATUS_PLANNED),
    _feature("room_aliases", "Name rooms, then send to them without confirming each time", "방에 별칭을 붙이고 매번 확인 없이 보내기", "alias", STATUS_UNVERIFIED, STATUS_WORKS),
    _feature("settings", "Change settings by asking, without editing files", "파일을 고치지 않고 설정 바꾸기", "config", STATUS_UNVERIFIED, STATUS_WORKS),
    _feature("room_reading", "Read a room without the database: open it, text with older messages, window captures", "DB 없이 방 읽기: 방 열기, 과거 메시지까지 텍스트, 화면 캡처", "history", STATUS_PLANNED, STATUS_WORKS),
    _feature("room_media", "Download a room's photos, videos and files", "방의 사진, 동영상, 파일 내려받기", "media", STATUS_PLANNED, STATUS_WORKS),
    _feature("room_names", "Cached room names from the app screen", "화면에서 읽은 방 이름 캐시", "rooms", STATUS_WORKS, STATUS_PLANNED),
    _feature("auto_login", "Log in again when logged out, login saved in the OS keychain", "로그아웃 시 다시 로그인 (OS 키체인에 저장)", "login", STATUS_WORKS, STATUS_PLANNED),
    _feature("app_controls", "Profile picture and other app controls", "프로필 사진 등 앱 조작", "", STATUS_RESEARCHING, STATUS_RESEARCHING),
)


def find_feature_for_command(command_name: str, feature_key: str = "") -> Feature | None:
    """The feature a command belongs to: the key it names, else the first feature whose command it is."""
    for feature in FEATURES:
        if feature.key == feature_key if feature_key else feature.command == command_name:
            return feature
    return None


def is_unavailable_on(feature: Feature, platform_name: str) -> bool:
    """True when nothing for this feature exists on that system yet (code that was never run still counts as there)."""
    return feature.status_by_platform.get(platform_name) in (STATUS_PLANNED, STATUS_RESEARCHING)
