"""Every setting of config.json, one entry each: the default config, validation, `config` commands, `config show`
and the settings tables of the documents come from here. Adding a setting is one entry and the place that uses it.
Safety checks (window proof, asking about rooms of one name, one-time tokens) are not settings."""

from collections.abc import Callable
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


# Which change makes the tool ask less, guard less or read more. Such a change takes the confirmation token
def never_loosens(before: object, after: object) -> bool:
    return False


def loosens_when_turned_on(before: object, after: object) -> bool:
    return bool(after) and not before


def loosens_when_turned_off(before: object, after: object) -> bool:
    return bool(before) and not after


def loosens_from_ask_to_auto(before: object, after: object) -> bool:
    return before == MODE_ASK and after == MODE_AUTO


def loosens_when_an_item_goes(before: object, after: object) -> bool:
    return any(item not in after for item in before)


def loosens_when_it_grows(before: object, after: object) -> bool:
    return after > before


def loosens_when_an_item_is_added(before: object, after: object) -> bool:
    return any(item not in before for item in after)


def decided_by_its_command(before: object, after: object) -> bool:
    """Depends on other settings or the room: the command of this setting works it out and takes the token"""
    raise NotImplementedError("this setting has its own command for loosening")


# The one action a new install may do unasked
AUTO_ON_NEW_INSTALL_KEYS = ("confirm.react",)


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
    loosens: Callable[[object, object], bool] | None = None  # required for every setting with a command
    is_saved_login_needed: bool = False  # turning it on without a saved login does nothing yet
    # A setting said in the documents: the name of its way of saying it, and its place among them
    say_name: str = ""
    say_position: int = 0
    unverified_platforms: tuple[str, ...] = ()  # code exists, never run on that system
    say_platforms: tuple[str, ...] = ()  # where the sentence works, when wider than this stored value
    is_strict: bool = True  # False: a wrong value counts as the default instead of stopping the command
    is_blank_allowed: bool = True
    # `config <name> <value>` handled by the generic setter, in this order
    simple_command_name: str = ""
    simple_command_position: int = 0
    saved_texts: tuple[str, ...] = ()  # answer of the generic setter: on and off, or one text
    shown_position: int = 0  # place in `config show`, 0 means not shown
    shown_name: str = ""  # when the last part of the key says too little in command answers
    turn_on_warning: str = ""  # said when turning it on asks for the user's yes, and in the documents
    turn_on_warning_korean: str = ""
    replaces_key: str = ""  # an older key that never took effect: removed when this one is set by its command

    def __post_init__(self):
        """A wrong entry stops the program here instead of quietly asking less"""
        if self.command and self.loosens is None:
            raise ValueError(f"{self.key}: say which change loosens it (never_loosens when none does)")
        if self.simple_command_name and self.loosens is decided_by_its_command:
            raise ValueError(f"{self.key}: the generic command needs a rule it can ask")
        if self.new_install_value == MODE_AUTO and self.key not in AUTO_ON_NEW_INSTALL_KEYS:
            raise ValueError(f"{self.key}: only {AUTO_ON_NEW_INSTALL_KEYS} may be unasked on a new install")

    @property
    def name(self) -> str:
        """The name in command answers: shown_name, else the last part of the key"""
        return self.shown_name or self.key.rsplit(".", 1)[-1]


def _confirm_setting(action: str, label: str, label_korean: str, example: str, example_korean: str, **values) -> Setting:
    return Setting(
        f"confirm.{action}", KIND_CHOICE, MODE_ASK, label, label_korean, (example,), (example_korean,),
        command=f"config confirm set {action} <ask|auto|default> [--room <room>]", choices=(MODE_ASK, MODE_AUTO),
        scopes=(SCOPE_ALL, SCOPE_ROOM), loosens=loosens_from_ask_to_auto,
        **{"new_install_value": NOT_WRITTEN, "platforms": (PLATFORM_MACOS,), **values},
    )


def _hidden_number(key: str, default: int, label: str, label_korean: str) -> Setting:
    """A tuning number: read from config.json when written there, offered by no command"""
    return Setting(
        key, KIND_INTEGER, default, label, label_korean,
        new_install_value=NOT_WRITTEN, platforms=(PLATFORM_MACOS,), is_strict=False,
    )


# The order is the order of a new config.json
SETTINGS: tuple[Setting, ...] = (
    _hidden_number("receiving.no_connection_seconds", 120,
                   "Seconds without a connection before a wait ends", "연결이 없으면 기다리기를 끝내는 시간(초)"),
    _hidden_number("receiving.no_response_seconds", 60,
                   "Seconds without an answer before a wait ends", "응답이 없으면 기다리기를 끝내는 시간(초)"),
    _hidden_number("receiving.usual_quiet_days", 14,
                   "Days of messages that show how long quiet usually lasts", "평소 조용한 시간을 보는 기간(일)"),
    _hidden_number("receiving.response_seconds", 5,
                   "Seconds KakaoTalk has to answer before it counts as not answering", "카톡이 응답해야 하는 시간(초)"),
    _hidden_number("receiving.usual_messages_while_quiet", 10,
                   "Messages these hours usually bring before quiet is mentioned", "이 시간대에 평소 오는 글 수"),
    _hidden_number("receiving.quiet_notice_minutes", 60,
                   "Quiet shorter than this is never mentioned", "이보다 짧은 조용함은 알리지 않는 시간(분)"),
    Setting(
        "assistant.should_look_without_asking", KIND_BOOL, False,
        "Briefing without asking", "브리핑을 바로 보기",
        ("Brief me without asking",), ("챙길 것은 묻지 말고 바로 알려 줘",),
        command="config briefing <on|off>", say_name="briefing", say_position=40,
        loosens=never_loosens,
        # `briefing` itself is not on Windows, so the sentence has nothing to skip the question for there
        platforms=(PLATFORM_MACOS,),
        is_strict=False, simple_command_name="briefing", simple_command_position=30,
        saved_texts=("The briefing is now shown without asking first", "The briefing is now shown only after asking"),
        shown_position=30,
    ),
    Setting(
        "assistant.should_react_before_reply", KIND_BOOL, True,
        "React to a message before answering it", "답장 전에 먼저 공감",
        ("Don't react before you answer", "No reaction before replies to Mina"),
        ("답장할 때 공감은 달지 마", "민아한테는 공감 먼저 달지 마"),
        command="config reply-reaction <on|off>", scopes=(SCOPE_ALL, SCOPE_ROOM, SCOPE_PERSON),
        # The reaction itself still follows the react confirmation, so turning this on asks nothing less
        loosens=never_loosens, say_name="reply-reaction", say_position=35,
        platforms=(PLATFORM_MACOS,), is_strict=False, simple_command_name="reply-reaction",
        simple_command_position=25,
        saved_texts=("A message the assistant answers gets a reaction first",
                     "A message the assistant answers gets no reaction"),
        shown_position=35,
    ),
    Setting(
        "auto_login.is_turned_on", KIND_BOOL, False, "Logging in again", "로그아웃되면 다시 로그인",
        ("Log in again by yourself when KakaoTalk logs out",), ("카톡이 로그아웃되면 알아서 다시 로그인해",),
        command="config auto-login <on|off>",
        loosens=loosens_when_turned_on,
        say_name="auto-login", say_position=125, unverified_platforms=BOTH_PLATFORMS,
        shown_position=45, shown_name="is_auto_login_enabled", replaces_key="auto_login.is_enabled",
        turn_on_warning="If KakaoTalk is in use on another computer, that one may be logged out. With several saved logins it "
        "uses the one this tool used last, even if you signed in with another by hand",
        turn_on_warning_korean=(
            "다른 컴퓨터에서 카톡을 쓰는 중이면 그쪽이 로그아웃될 수 있어요. "
            "로그인을 여러 개 저장했다면, 손으로 다른 계정에 로그인했어도 이 도구가 마지막으로 쓴 계정으로 로그인해요"
        ),
        is_saved_login_needed=True, simple_command_name="auto-login", simple_command_position=40,
        saved_texts=("Logging in again by itself was turned on", "Logging in again by itself was turned off"),
    ),
    # Did nothing until the key above replaced it, so a true here was never a yes to logging in
    Setting(
        "auto_login.is_enabled", KIND_BOOL, False, "Old logging-in switch without effect", "효과 없는 옛 자동 로그인 값",
        new_install_value=NOT_WRITTEN,
    ),
    Setting(
        "chat_aliases", KIND_MAP, {},
        "Room nickname", "방 별칭",
        ("Call this room 'lunch'",), ("이 방을 ‘점심방’이라고 부를게",),
        command="config chat-alias <name> <chat_id>", say_name="chat-alias", say_position=70,
        loosens=never_loosens,
        shown_position=70,
    ),
    Setting(
        "excluded_chat_ids", KIND_LIST, [],
        "Rooms to leave out", "보지 않을 방",
        ("Leave the family room out",), ("가족방은 보지 마",),
        command="config exclude <room>", say_name="exclude", say_position=50,
        loosens=loosens_when_an_item_goes,
        platforms=(PLATFORM_MACOS,), say_platforms=BOTH_PLATFORMS, scopes=(SCOPE_ROOM,),
        shown_position=80,
    ),
    Setting(
        "excluded_room_titles", KIND_LIST, [], "Rooms that are never read (by title)", "읽지 않는 방(제목)",
        ("Never read that room",), ("그 방은 읽지 마",), command="config exclude <room>",
        loosens=loosens_when_an_item_goes,
        platforms=(PLATFORM_WINDOWS,), scopes=(SCOPE_ROOM,),
        shown_position=90,
    ),
    Setting("export.default_format", KIND_CHOICE, "csv", "Format of an export", "내보내기 형식", choices=("csv", "xlsx")),
    _confirm_setting(
        "react", "Ask before a reaction", "공감 달기 전에 묻기", "Don't ask before reactions", "공감은 묻지 말고 해",
        new_install_value=MODE_AUTO,
    ),
    _confirm_setting("send-text", "Ask before sending text", "글 보내기 전에 묻기",
                     "Stop asking before you send text", "글은 묻지 말고 보내",
                     platforms=BOTH_PLATFORMS, unverified_platforms=(PLATFORM_WINDOWS,)),
    _confirm_setting("send-file", "Ask before sending files", "파일 보내기 전에 묻기",
                     "Always ask before sending files", "파일은 꼭 물어보고 보내",
                     platforms=BOTH_PLATFORMS, unverified_platforms=(PLATFORM_WINDOWS,)),
    _confirm_setting("edit", "Ask before changing a sent message", "보낸 글 고치기 전에 묻기",
                     "Always ask before editing a message", "글 고칠 땐 꼭 물어봐"),
    _confirm_setting("delete", "Ask before deleting a message", "메시지 지우기 전에 묻기",
                     "Always ask before deleting a message", "지울 땐 꼭 물어봐"),
    _confirm_setting("reply", "Ask before a quoted reply", "답장(인용) 보내기 전에 묻기",
                     "Always ask before replying with a quote", "인용 답장은 꼭 물어봐"),
    _confirm_setting("forward", "Ask before forwarding", "전달하기 전에 묻기",
                     "Always ask before forwarding", "전달은 꼭 물어봐"),
    Setting("confirm.rooms", KIND_MAP, {}, "Confirmation settings of single rooms", "방별 확인 설정",
            scopes=(SCOPE_ROOM,), platforms=(PLATFORM_MACOS,)),
    Setting(
        "react.default_reaction", KIND_TEXT, DEFAULT_REACTION,
        "Default reaction", "기본 리액션",
        ("Use a heart as my reaction",), ("리액션은 하트로 해",),
        command="config reaction <key>", say_name="reaction", say_position=110,
        loosens=never_loosens,
        scopes=(SCOPE_ALL, SCOPE_ROOM, SCOPE_PERSON), platforms=(PLATFORM_MACOS,), is_blank_allowed=False,
        shown_position=100,
    ),
    Setting(
        "speaking_styles", KIND_MAP, {"default": {}, "people": {}, "rooms": {}},
        "How messages are written, per person or room", "사람·방별 말투",
        ("Write to Mina the way I would",), ("민아한테는 내 말투로 써 줘",), command="style set",
        loosens=never_loosens,
        scopes=(SCOPE_ALL, SCOPE_ROOM, SCOPE_PERSON), shown_position=110,
    ),
    Setting(
        "send.self_chat_name", KIND_TEXT, "",
        "Name of your own chat", "나와의 채팅 이름",
        ("My own chat is called 'Memo'",), ("내 채팅방 이름은 ‘메모’야",),
        command="config self-chat <title>", say_name="self-chat", say_position=100,
        loosens=decided_by_its_command,
        platforms=(PLATFORM_WINDOWS,), shown_position=20,
    ),
    Setting(
        "send.maximum_file_megabytes", KIND_INTEGER, DEFAULT_MAXIMUM_FILE_MEGABYTES,
        "Largest file to send", "보낼 파일 크기",
        ("Send files up to 100 MB only",), ("파일은 100MB까지만 보내",),
        command="config max-file-size <megabytes>", say_name="max-file-size", say_position=90,
        loosens=never_loosens,
        simple_command_name="max-file-size", simple_command_position=10,
        saved_texts=("The largest file one send may carry was saved",), shown_position=40,
    ),
    Setting(
        "send.should_try_windows_file_sending", KIND_BOOL, True,
        "File sending on Windows", "Windows 파일 보내기",
        ("Do not send files",), ("파일 보내기는 하지 마",),
        command="config windows-files <on|off>", platforms=(PLATFORM_WINDOWS,), say_name="windows-files", say_position=120,
        loosens=never_loosens,
        simple_command_name="windows-files", simple_command_position=20,
        saved_texts=("File sending on Windows was turned on", "File sending on Windows was turned off"),
        shown_position=50,
    ),
    Setting(
        "send.should_zip_refused_files", KIND_BOOL, True,
        "Zip files KakaoTalk refuses", "거절되는 파일 압축해서 보내기",
        ("Do not zip my files",), ("파일은 압축하지 말고 보내",),
        command="config zip-refused-files <on|off>", say_name="zip-refused-files", say_position=121,
        loosens=never_loosens,
        simple_command_name="zip-refused-files", simple_command_position=21,
        saved_texts=("Zipping refused files was turned on", "Zipping refused files was turned off"),
        shown_position=55,
    ),
    Setting(
        "send.room_aliases", KIND_MAP, {}, "Room names that send text without asking", "묻지 않고 글을 보내는 방 이름",
        ("From now on 'lunch' means that room",), ("앞으로 '점심'은 그 방이야",), command="alias add <name> <title>",
        loosens=decided_by_its_command,
        scopes=(SCOPE_ROOM,), shown_position=60,
    ),
    # Replaced by confirm.*; still read so an older config.json keeps asking as it did
    Setting("send.requires_confirmation", KIND_BOOL, True, "The old on/off switch", "예전 확인 스위치",
            command="config confirmation <on|off>", new_install_value=NOT_WRITTEN, loosens=loosens_when_turned_off),
    Setting(
        "assistant.call_words", KIND_LIST, ["비서", "AI비서"],
        "Words that call the assistant besides its name", "이름 말고 비서를 부르는 말",
        ("Answer when I say 'assistant'",), ("내가 '비서'라고 부르면 답해",),
        command="config call-words <word,word|none>", loosens=loosens_when_an_item_is_added,
        platforms=(PLATFORM_MACOS,), say_name="call-words", say_position=130, shown_position=120,
    ),
    Setting(
        "assistant.call_forms", KIND_LIST, ["야", "아", "얌", "님", "년", "년아", ",", "!", "~"],
        "Endings that make the name a call", "이름 뒤에 붙으면 부름이 되는 꼴",
        ("Count 'hey Mori?' as a call too",), ("'모리?' 도 부른 걸로 해",),
        command="config call-forms <forms>", loosens=loosens_when_an_item_is_added,
        platforms=(PLATFORM_MACOS,), say_name="call-forms", say_position=137, shown_position=127,
    ),
    Setting(
        "assistant.call_reaction", KIND_TEXT, "auto",
        "Reaction the moment the assistant is called", "부르면 바로 다는 공감",
        ("Put a check on my call right away", "No reaction when I call you"),
        ("부르면 바로 체크 달아", "부를 때 공감은 달지 마"),
        command="config call-reaction <key|auto|off>", loosens=never_loosens, is_blank_allowed=False,
        platforms=(PLATFORM_MACOS,), say_name="call-reaction", say_position=131, shown_position=121,
    ),
    Setting(
        "assistant.answers_per_call", KIND_INTEGER, 3,
        "Unasked answers to one call", "부름 하나에 바로 보내는 답의 수",
        ("Answer one call up to 5 times",), ("한 번 부르면 답은 5개까지",),
        command="config answers-per-call <number>", loosens=loosens_when_it_grows,
        platforms=(PLATFORM_MACOS,), say_name="answers-per-call", say_position=132,
        simple_command_name="answers-per-call", simple_command_position=50,
        saved_texts=("The number of answers to one call was saved",), shown_position=122,
    ),
    Setting(
        "assistant.calls_per_person", KIND_INTEGER, 5,
        "Calls of one other person heard in 10 minutes", "다른 사람 한 명이 10분 안에 부를 수 있는 횟수",
        ("Let others call you 3 times in ten minutes",), ("다른 사람은 10분에 3번까지만 부를 수 있게 해",),
        command="config calls-per-person <number>", loosens=loosens_when_it_grows,
        platforms=(PLATFORM_MACOS,), say_name="calls-per-person", say_position=135,
        simple_command_name="calls-per-person", simple_command_position=55,
        saved_texts=("The call limit for other people was saved",), shown_position=125,
    ),
    Setting(
        "assistant.answer_within_minutes", KIND_INTEGER, 10,
        "How old a call may be and still be answered without asking (minutes)", "묻지 않고 답하는 부름의 나이(분)",
        ("Answer calls up to 30 minutes old",), ("30분 안에 부른 것까지는 바로 답해",),
        command="config answer-within-minutes <minutes>", loosens=loosens_when_it_grows,
        platforms=(PLATFORM_MACOS,), say_name="answer-within-minutes", say_position=136,
        simple_command_name="answer-within-minutes", simple_command_position=65,
        saved_texts=("The age limit of a call was saved",), shown_position=126,
    ),
    Setting(
        "assistant.follow_up_minutes", KIND_INTEGER, 3,
        "Minutes a follow-up is heard without the calling word", "부르는 말 없이 이어 말해도 듣는 시간(분)",
        ("Keep listening for 5 minutes after you answer",), ("답한 뒤 5분은 그냥 말해도 들어",),
        command="config follow-up-minutes <minutes>", loosens=loosens_when_it_grows,
        platforms=(PLATFORM_MACOS,), say_name="follow-up-minutes", say_position=133,
        simple_command_name="follow-up-minutes", simple_command_position=60,
        saved_texts=("The follow-up time was saved",), shown_position=123,
    ),
    Setting(
        "assistant.should_say_it_is_working", KIND_BOOL, False,
        "Say 'checking' when an answer takes over a minute", "답이 1분 넘게 걸리면 '확인하고 있어요' 보내기",
        ("Tell them you are checking if it takes long",), ("오래 걸리면 확인하고 있다고 말해",),
        command="config working-note <on|off>", loosens=loosens_when_turned_on,
        platforms=(PLATFORM_MACOS,), say_name="working-note", say_position=134,
        simple_command_name="working-note", simple_command_position=70,
        saved_texts=("A long answer is now announced first", "A long answer is no longer announced"),
        shown_position=124,
    ),
)
SETTINGS_BY_KEY = {setting.key: setting for setting in SETTINGS}

# Ways of saying it that are not one setting: (place, name, title, Korean title, sentence, Korean sentence, command,
# systems, unverified systems)
COMMAND_SAYINGS: tuple[tuple, ...] = (
    (20, "confirm.action", "Confirmation per kind of send", "보내기 종류별 확인",
     "Send photos without asking", "사진은 묻지 말고 보내",
     "config confirm set <action> <ask|auto|default>", BOTH_PLATFORMS, (PLATFORM_WINDOWS,)),
    (30, "confirm.room", "Confirmation per room", "방별 확인",
     "Always ask me for this room", "이 방은 꼭 물어봐",
     "config confirm set <action> <ask|auto|default> --room <room>", BOTH_PLATFORMS, (PLATFORM_WINDOWS,)),
    (60, "include", "Bring a room back", "뺀 방 되돌리기",
     "Include the family room again", "가족방 다시 봐도 돼",
     "config include <room>", BOTH_PLATFORMS),
    (80, "remove-chat-alias", "Remove a nickname", "별칭 지우기",
     "Forget the nickname 'lunch'", "‘점심방’ 별칭 지워 줘",
     "config remove-chat-alias <name>", BOTH_PLATFORMS),
    (130, "reset", "Reset settings", "설정 초기화",
     "Reset my settings", "설정 처음으로 돌려 줘",
     "config reset", BOTH_PLATFORMS),
)
