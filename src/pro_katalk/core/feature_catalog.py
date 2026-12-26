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
    _feature("init", "Create ~/.pro-katalk, then check this computer", "`~/.pro-katalk` 만들고 이 컴퓨터 점검", "init", STATUS_WORKS, STATUS_WORKS),
    _feature("doctor", "Check what is missing on this computer", "이 컴퓨터에 없는 것 점검", "doctor", STATUS_WORKS, STATUS_WORKS),
    _feature("features", "List every feature and where it runs", "기능 목록과 OS별 지원", "features", STATUS_WORKS, STATUS_WORKS),
    _feature("account_recovery", "Find and save the Kakao user id so chats can be read without login", "로그인 없이 읽도록 카카오 사용자 ID 찾아 저장", "recover-account", STATUS_WORKS, STATUS_PLANNED),
    _feature("read_messages", "Read a chat's messages, older ones included", "채팅방 메시지 읽기 (과거 메시지 포함)", "read", STATUS_WORKS, STATUS_WORKS),
    _feature("read_chats", "List chats, open chats", "채팅방 목록, 오픈채팅", "chats", STATUS_WORKS, STATUS_PLANNED),
    _feature("search", "Search messages (Windows: one room at a time)", "메시지 검색 (Windows는 방 하나씩)", "search", STATUS_WORKS, STATUS_WORKS),
    _feature("board", "Room notices, Talk board posts and polls", "채팅방 공지, 톡게시판 글과 투표", "notices", STATUS_WORKS, STATUS_PLANNED),
    _feature("digest", "Unread messages", "안 읽은 메시지", "unread", STATUS_WORKS, STATUS_PLANNED),
    _feature("links_and_mentions", "Shared links and mentions (Windows: one room at a time)", "공유된 링크, 나를 언급한 메시지 (Windows는 방 하나씩)", "links", STATUS_WORKS, STATUS_WORKS),
    _feature("watch", "Wait for new messages and see who has not answered", "새 메시지 기다리기, 답 없는 방 보기", "watch", STATUS_WORKS, STATUS_PLANNED),
    _feature("assistant", "Answer when you call it in a room you turned it on for, until a time", "켜 둔 방에서 부르면 답하기 (기한까지)", "assistant", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("briefing", "A short briefing of what needs you, for the agent to talk through", "지금 챙길 것만 모은 짧은 브리핑", "briefing", STATUS_WORKS, STATUS_PLANNED),
    _feature("room_records", "Room members, call history and schedules", "참여자 목록, 통화 기록, 일정", "members", STATUS_WORKS, STATUS_PLANNED),
    _feature("attachments", "Photos and files in chats", "대화 속 사진과 파일", "attachments", STATUS_WORKS, STATUS_PLANNED),
    _feature("export", "Export to CSV and Excel", "CSV, 엑셀 내보내기", "export", STATUS_WORKS, STATUS_WORKS),
    _feature("aliases_and_exclusions", "Chat aliases, name cache and exclude list", "채팅방 별칭, 이름 캐시, 제외 목록", "chats", STATUS_WORKS, STATUS_WORKS),
    _feature("send", "Send text and files to a verified chat", "검증한 채팅방에 글과 파일 보내기", "send", STATUS_WORKS, STATUS_WORKS),
    _feature("forward", "Forward messages to another room with KakaoTalk's share", "카카오톡 공유로 다른 방에 전달하기", "forward", STATUS_WORKS, STATUS_PLANNED),
    _feature("reactions", "Add a reaction to a message", "메시지에 리액션 달기", "react", STATUS_WORKS, STATUS_PLANNED),
    _feature("quote_reply", "Answer one message as KakaoTalk's quoted reply", "메시지 하나를 골라 답장(인용)하기", "send --quote", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("edit_message", "Change the text of a message you sent", "내가 보낸 글 고치기", "edit", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("delete_message", "Delete your own message: on this computer only, or for everyone in the chat", "내 메시지 지우기: 이 컴퓨터에서만, 또는 대화방의 모두에게서", "delete", STATUS_UNVERIFIED, STATUS_PLANNED),
    _feature("delete_for_everyone", "Delete a sent message for everyone (needs checking in a chat with others)", "모두에게서 삭제 (확인 필요)", "", STATUS_RESEARCHING, STATUS_RESEARCHING),
    _feature("speaking_style", "Say how messages are written, per person or room (Windows: default style only): as an assistant or as you", "사람·방마다 말투 정하기 (Windows는 기본 말투만): 비서로 또는 나처럼", "style", STATUS_WORKS, STATUS_WORKS),
    _feature("room_aliases", "Name rooms, then send to them without confirming each time", "방에 별칭을 붙이고 매번 확인 없이 보내기", "alias", STATUS_WORKS, STATUS_WORKS),
    _feature("settings", "Change settings by asking, without editing files", "파일을 고치지 않고 설정 바꾸기", "config", STATUS_WORKS, STATUS_WORKS),
    _feature("room_reading", "Open a room and take pictures of its window", "방 열기와 방 화면 캡처", "view", STATUS_WORKS, STATUS_WORKS),
    _feature("room_media", "Download a room's photos, videos and files", "방의 사진, 동영상, 파일 내려받기", "media", STATUS_WORKS, STATUS_WORKS),
    _feature("room_names", "Cached room names from the app screen", "화면에서 읽은 방 이름 캐시", "rooms", STATUS_WORKS, STATUS_PLANNED),
    _feature("auto_login", "Log in again: asked for, one login with a login saved in the OS keychain (several can be saved by name)", "다시 로그인: 말하면 저장해 둔 정보로 한 번 로그인 (OS 키체인, 여러 계정을 이름으로 저장)", "login", STATUS_WORKS, STATUS_WORKS),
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
