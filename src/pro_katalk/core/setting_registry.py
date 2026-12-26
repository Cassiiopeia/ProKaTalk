"""Every setting of config.json, one entry each: the default config, validation, `config` commands, `config show`
and the settings tables of the documents come from here. Adding a setting is one entry and the place that uses it.
Safety checks (window proof, asking about rooms of one name, one-time tokens) are not settings."""

from dataclasses import dataclass

from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.core.reaction_catalog import DEFAULT_REACTION

KIND_BOOL = "bool"
KIND_CHOICE = "choice"
KIND_INTEGER = "int"
KIND_TEXT = "text"
KIND_LIST = "list"
KIND_MAP = "map"

SCOPE_ALL = "all"
SCOPE_ROOM = "room"
SCOPE_PERSON = "person"

MODE_ASK = "ask"
MODE_AUTO = "auto"
# KakaoTalk help for PC: "개당 최대 300MB" per file (https://cs.kakao.com/helps_html/1073209399?locale=ko)
DEFAULT_MAXIMUM_FILE_MEGABYTES = 300

BOTH_PLATFORMS = (PLATFORM_MACOS, PLATFORM_WINDOWS)
# A new config.json leaves this setting out: absent means the default
NOT_WRITTEN = object()
# A new config.json holds the default itself
SAME_AS_DEFAULT = object()


@dataclass(frozen=True)
class Setting:
    key: str  # path in config.json, parts joined by dots
    kind: str
    default: object  # what an absent value means
    label: str
    label_korean: str
    examples: tuple[str, ...] = ()  # what a user says to change it
    examples_korean: tuple[str, ...] = ()
    command: str = ""  # how it is changed, as written after `pro-katalk`
    new_install_value: object = SAME_AS_DEFAULT  # what `init` and `config reset` write
    choices: tuple[str, ...] = ()
    scopes: tuple[str, ...] = (SCOPE_ALL,)
    platforms: tuple[str, ...] = BOTH_PLATFORMS
    needs_yes_when: str = ""  # which change asks for the confirmation token
    is_strict: bool = True  # False: a wrong value counts as the default instead of stopping the command
    is_blank_allowed: bool = True
    # `config <name> <value>` handled by the generic setter, in this order
    simple_command_name: str = ""
    simple_command_position: int = 0
    saved_texts: tuple[str, ...] = ()  # answer of the generic setter: on and off, or one text
    shown_position: int = 0  # place in `config show`, 0 means not shown

    @property
    def name(self) -> str:
        """Last part of the key: the name in command answers"""
        return self.key.rsplit(".", 1)[-1]


def _confirm_setting(action: str, label: str, label_korean: str, example: str, example_korean: str, **values) -> Setting:
    return Setting(
        f"confirm.{action}", KIND_CHOICE, MODE_ASK, label, label_korean, (example,), (example_korean,),
        command=f"config confirm set {action} <ask|auto|default> [--room <room>]", choices=(MODE_ASK, MODE_AUTO),
        scopes=(SCOPE_ALL, SCOPE_ROOM), platforms=(PLATFORM_MACOS,), needs_yes_when="it asks less",
        **{"new_install_value": NOT_WRITTEN, **values},
    )


# The order is the order of a new config.json
SETTINGS: tuple[Setting, ...] = (
    Setting(
        "assistant.should_look_without_asking", KIND_BOOL, False,
        "Show the briefing without asking first", "묻지 않고 브리핑 보여 주기",
        ("Just look from now on",), ("앞으로는 묻지 말고 봐 줘",), command="config briefing <on|off>",
        is_strict=False, simple_command_name="briefing", simple_command_position=30,
        saved_texts=("The briefing is now shown without asking first", "The briefing is now shown only after asking"),
        shown_position=30,
    ),
    Setting(
        "auto_login.is_enabled", KIND_BOOL, False,
        "Log in again by itself when the login screen shows", "로그인 화면이 뜨면 스스로 다시 로그인",
    ),
    Setting(
        "auto_login.maximum_attempts_per_hour", KIND_INTEGER, 1,
        "Automatic login tries per hour", "시간당 자동 로그인 시도 수",
    ),
    Setting(
        "chat_aliases", KIND_MAP, {}, "Short names for chat ids, for reading", "읽기용 채팅 id 별칭",
        ("Call that room 'dev'",), ("그 방을 '개발'이라고 부를게",), command="config chat-alias <name> <chat_id>",
        shown_position=70,
    ),
    Setting(
        "excluded_chat_ids", KIND_LIST, [], "Chats that are never read", "읽지 않는 채팅",
        ("Never read that room",), ("그 방은 읽지 마",), command="config exclude <chat_id>",
        platforms=(PLATFORM_MACOS,), scopes=(SCOPE_ROOM,), needs_yes_when="a chat becomes readable again",
        shown_position=80,
    ),
    Setting(
        "excluded_room_titles", KIND_LIST, [], "Rooms that are never read (by title)", "읽지 않는 방(제목)",
        ("Never read that room",), ("그 방은 읽지 마",), command="config exclude <room>",
        platforms=(PLATFORM_WINDOWS,), scopes=(SCOPE_ROOM,), needs_yes_when="a room becomes readable again",
        shown_position=90,
    ),
    Setting("export.default_format", KIND_CHOICE, "csv", "Format of an export", "내보내기 형식", choices=("csv", "xlsx")),
    _confirm_setting(
        "react", "Ask before a reaction", "공감 달기 전에 묻기", "Don't ask before reactions", "공감은 묻지 말고 해",
        new_install_value=MODE_AUTO,
    ),
    _confirm_setting("send-text", "Ask before sending text", "글 보내기 전에 묻기",
                     "Stop asking before you send text", "글은 묻지 말고 보내"),
    _confirm_setting("send-file", "Ask before sending files", "파일 보내기 전에 묻기",
                     "Always ask before sending files", "파일은 꼭 물어보고 보내"),
    _confirm_setting("forward", "Ask before forwarding", "전달하기 전에 묻기",
                     "Always ask before forwarding", "전달은 꼭 물어봐"),
    Setting("confirm.rooms", KIND_MAP, {}, "Confirmation settings of single rooms", "방별 확인 설정",
            scopes=(SCOPE_ROOM,), platforms=(PLATFORM_MACOS,), needs_yes_when="a room asks less"),
    Setting(
        "react.default_reaction", KIND_TEXT, DEFAULT_REACTION, "Reaction used when none is named", "기본 공감",
        ("Use the pencil reaction from now on",), ("앞으로 공감은 연필로",), command="config reaction <key>",
        scopes=(SCOPE_ALL, SCOPE_ROOM, SCOPE_PERSON), platforms=(PLATFORM_MACOS,), is_blank_allowed=False,
        shown_position=100,
    ),
    Setting(
        "speaking_styles", KIND_MAP, {"default": {}, "people": {}, "rooms": {}},
        "How messages are written, per person or room", "사람·방별 말투",
        ("Write to Mina the way I would",), ("민아한테는 내 말투로 써 줘",), command="style set",
        scopes=(SCOPE_ALL, SCOPE_ROOM, SCOPE_PERSON), shown_position=110,
    ),
    Setting(
        "send.self_chat_name", KIND_TEXT, "", "Title of your own chat window", "내 채팅방 창 제목",
        ("My own chat is called 'memo'",), ("내 채팅방 이름은 '메모'야",), command="config self-chat <title>",
        platforms=(PLATFORM_WINDOWS,), needs_yes_when="sends to it can go out unasked", shown_position=20,
    ),
    Setting(
        "send.maximum_file_megabytes", KIND_INTEGER, DEFAULT_MAXIMUM_FILE_MEGABYTES,
        "Largest file one send may carry (MB)", "한 번에 보내는 파일 최대 크기(MB)",
        ("Allow files up to 100 MB only",), ("파일은 100MB까지만 보내",), command="config max-file-size <megabytes>",
        simple_command_name="max-file-size", simple_command_position=10,
        saved_texts=("The largest file one send may carry was saved",), shown_position=40,
    ),
    Setting(
        "send.should_try_windows_file_sending", KIND_BOOL, True,
        "Send files on Windows", "Windows 에서 파일 보내기", ("Don't send files on Windows",), ("윈도우에서는 파일 보내지 마",),
        command="config windows-files <on|off>", platforms=(PLATFORM_WINDOWS,),
        simple_command_name="windows-files", simple_command_position=20,
        saved_texts=("File sending on Windows was turned on", "File sending on Windows was turned off"),
        shown_position=50,
    ),
    Setting(
        "send.room_aliases", KIND_MAP, {}, "Room names that send text without asking", "묻지 않고 글을 보내는 방 이름",
        ("From now on 'lunch' means that room",), ("앞으로 '점심'은 그 방이야",), command="alias add <name> <title>",
        scopes=(SCOPE_ROOM,), needs_yes_when="a room starts to be sent to unasked", shown_position=60,
    ),
    # Replaced by confirm.*; still read so an older config.json keeps asking as it did
    Setting("send.requires_confirmation", KIND_BOOL, True, "The old on/off switch", "예전 확인 스위치",
            command="config confirmation <on|off>", new_install_value=NOT_WRITTEN, needs_yes_when="turned off"),
)
SETTINGS_BY_KEY = {setting.key: setting for setting in SETTINGS}
