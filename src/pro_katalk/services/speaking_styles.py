"""The speaking styles in config.json, and the style one room gets."""

from dataclasses import dataclass, field, replace

from pro_katalk.core.chat_models import UNNAMED_CHAT_NAME
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.speaking_style import MODE_ME, ResolvedStyle, check_style_value, describe_style, resolve_style
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import ChatDirectory
from pro_katalk.services.chat_preferences import is_chat_id_text
from pro_katalk.services.chat_reading import read_member_ids
from pro_katalk.services.config_file import invalid_config, read_config
from pro_katalk.services.reaction_preferences import load_reaction_preferences

SETTINGS_KEY = "speaking_styles"
# A person's style reaches only the user and that person
LARGEST_ROOM_WITH_PERSON_STYLE = 2
# The name the person chose for themselves first: the user's own label for them must not be shown to them
PERSON_OWN_NAME_SQL = (
    "SELECT coalesce(nullif(nickName, ''), nullif(displayName, ''), nullif(friendNickName, '')) "
    "FROM NTUser WHERE userId = ? ORDER BY rowid LIMIT 1"
)


@dataclass(frozen=True)
class SpeakingStyles:
    default: dict[str, str] = field(default_factory=dict)
    people: dict[int, dict[str, str]] = field(default_factory=dict)  # by account id
    rooms: dict[int, dict[str, str]] = field(default_factory=dict)  # by chat id


@dataclass(frozen=True)
class RoomFacts:
    chat_id: int | None = None  # None on Windows, which has no chat ids
    room_name: str = ""
    person_id: int | None = None  # the other person, only in a room of two or fewer
    person_name: str = ""
    member_ids: tuple[int, ...] = ()  # as listed for the room; a large room may list only some


def _parse_level(entry) -> dict[str, str]:
    """Strict: a misspelled mode would silently speak as the assistant and react on its own"""
    if not isinstance(entry, dict) or not all(isinstance(value, str) for value in entry.values()):
        raise invalid_config()
    try:
        return {name: check_style_value(name, value) for name, value in entry.items()}
    except ProKaTalkError as error:
        raise invalid_config() from error


def _parse_levels(entries) -> dict[int, dict[str, str]]:
    if not isinstance(entries, dict) or not all(is_chat_id_text(str(key)) for key in entries):
        raise invalid_config()
    return {int(key): _parse_level(entry) for key, entry in entries.items()}


def load_speaking_styles() -> SpeakingStyles:
    """The default level of reaction lives in react.default_reaction, not in this block"""
    config = read_config()
    block = config.get(SETTINGS_KEY, {})
    if not isinstance(block, dict) or not set(block) <= {"default", "people", "rooms"}:
        raise invalid_config()
    default = _parse_level(block.get("default", {}))
    if "reaction" in default:
        raise invalid_config()
    preferences = load_reaction_preferences()
    if "default_reaction" in config.get("react", {}):
        default["reaction"] = preferences.default_reaction
    return SpeakingStyles(default, _parse_levels(block.get("people", {})), _parse_levels(block.get("rooms", {})))


def read_room_facts(directory: ChatDirectory, chat_id: int) -> RoomFacts:
    database = directory.database
    row = database.connection.execute(
        "SELECT activeMembersCount, directChatMemberUserId, displayMemberIds FROM NTChatRoom WHERE chatId = ?", (chat_id,)
    ).fetchone()
    name = directory.room_name(chat_id)
    room_name = "" if name == UNNAMED_CHAT_NAME else name
    member_count, direct_user_id, member_ids = (row[0] or 0, row[1] or 0, row[2]) if row else (0, 0, None)
    person_id = None
    if member_count <= LARGEST_ROOM_WITH_PERSON_STYLE:
        person_id = direct_user_id or (_find_only_other_member(database, member_ids) if member_count else None)
    person_name = ""
    if person_id:
        found = database.connection.execute(PERSON_OWN_NAME_SQL, (person_id,)).fetchone()
        person_name = (found[0] if found else None) or ""
    return RoomFacts(chat_id, room_name, person_id, person_name, tuple(read_member_ids(member_ids)))


def _find_only_other_member(database: ChatDatabase, member_ids_plist: bytes | None) -> int | None:
    """A group room of two has no direct member column: the other current member is in the shown member list"""
    others = [member_id for member_id in read_member_ids(member_ids_plist) if member_id != database.own_user_id]
    return others[0] if len(others) == 1 else None


def resolve_room_style(facts: RoomFacts, styles: SpeakingStyles) -> ResolvedStyle:
    """room > person > default > built-in, value by value"""
    levels = [
        ("room", styles.rooms.get(facts.chat_id, {})),
        ("person", styles.people.get(facts.person_id, {})),
        ("default", styles.default),
    ]
    style = resolve_style(levels)
    # A third person joining must not bring back automatic reactions to someone in Me mode
    has_me_member = style.sources["mode"] != "room" and any(
        styles.people.get(member_id, {}).get("mode") == MODE_ME for member_id in facts.member_ids
    )
    return replace(style, has_me_member=has_me_member)


def resolve_chat_style(database: ChatDatabase, chat_id: int, styles: SpeakingStyles) -> ResolvedStyle:
    return resolve_room_style(read_room_facts(ChatDirectory(database), chat_id), styles)


def is_auto_reaction_allowed(chat_id: int | None, auto_chat_ids: frozenset[int], style: ResolvedStyle) -> bool:
    """The one place that decides it: Me mode wins over a room's automatic reaction"""
    return chat_id in auto_chat_ids and not style.is_me and not style.has_me_member


def describe_room_style(facts: RoomFacts, styles: SpeakingStyles) -> dict:
    """The block watch, read and preview answer with"""
    style = resolve_room_style(facts, styles)
    auto_chat_ids = load_reaction_preferences().auto_chat_ids
    return {
        **describe_style(style, facts.room_name, facts.person_name),
        "is_auto_reaction_on": is_auto_reaction_allowed(facts.chat_id, auto_chat_ids, style),
    }
