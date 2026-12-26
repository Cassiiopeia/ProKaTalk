"""Speaking style: the one table of its values, how templates are filled, and which level wins."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.core.reaction_catalog import DEFAULT_REACTION

MODE_ASSISTANT = "assistant"
MODE_ME = "me"
TEMPLATE_VARIABLES = ("assistant_name", "owner_name", "room_name", "person_name")
VARIABLE_PATTERN = re.compile(r"\{(" + "|".join(TEMPLATE_VARIABLES) + r")\}")


@dataclass(frozen=True)
class StyleField:
    name: str
    default: str
    help_text: str
    maximum_characters: int
    is_template: bool = False
    choices: tuple[str, ...] = ()
    is_hidden_in_me_mode: bool = False  # part of the assistant only: never shown when writing as the user
    # What the documents call it and what a user says to change it
    title: str = ""
    title_korean: str = ""
    say: str = ""
    say_korean: str = ""
    platforms: tuple[str, ...] = (PLATFORM_MACOS, PLATFORM_WINDOWS)
    unverified_platforms: tuple[str, ...] = ()  # code exists, never run on that system


# A new value is added here only: config, commands and output follow this table
STYLE_FIELDS: tuple[StyleField, ...] = (
    StyleField("mode", MODE_ASSISTANT, "assistant (clearly an AI) or me (the user's own way, nothing added)", 10,
               choices=(MODE_ASSISTANT, MODE_ME),
               title="As an assistant or as you", title_korean="비서로 쓰기 / 나처럼 쓰기",
               say="Write as me from now on", say_korean="이제 내가 쓴 것처럼 보내"),
    StyleField("assistant_name", "AI 비서", "what the assistant is called; empty for none", 50, is_hidden_in_me_mode=True,
               title="Assistant name", title_korean="비서 이름",
               say="Call the assistant 'Sprout'", say_korean="비서 이름은 ‘새싹’으로 해"),
    StyleField("owner_name", "", "the user's name as templates use it", 50, is_hidden_in_me_mode=True,
               title="Your name", title_korean="내 이름",
               say="Use 'Alex' as my name", say_korean="내 이름은 ‘민수’로 써"),
    StyleField("opening", "{assistant_name}입니다!", "first line of an assistant message; empty for none", 200,
               is_template=True, is_hidden_in_me_mode=True,
               title="Opening line", title_korean="첫 인사",
               say="Start with 'Replying for Alex'", say_korean="첫 줄에 ‘대신 답해요’를 넣어"),
    StyleField("message_mark", "", "put before an assistant message, such as an emoji; empty for none", 50,
               is_template=True, is_hidden_in_me_mode=True,
               title="Mark before a message", title_korean="앞에 붙이는 표시",
               say="Put 🌱 before messages", say_korean="보낼 때 앞에 🌱를 붙여"),
    StyleField("closing", "", "last line of an assistant message; empty for none", 200,
               is_template=True, is_hidden_in_me_mode=True,
               title="Closing line", title_korean="끝 인사",
               say="End with '(sent by AI)'", say_korean="끝에 ‘(AI가 보냄)’을 넣어"),
    StyleField("tone_note", "polite, short", "short note on tone, words to use or avoid", 500,
               title="Tone note", title_korean="말투 메모",
               say="Keep it short and polite", say_korean="짧고 정중하게 써"),
    StyleField("reaction", DEFAULT_REACTION, "reaction react gives without a name: a key from react --list", 100,
               title="Reaction per room or person", title_korean="방·사람별 리액션",
               say="Use a thumbs-up in this room", say_korean="이 방에서는 엄지로 눌러", platforms=(PLATFORM_MACOS,)),
    # Empty: the general setting (config reply-reaction) decides
    StyleField("reply_reaction", "", "react before an assistant reply here: on or off; empty follows config", 3,
               choices=("on", "off"), is_hidden_in_me_mode=True,
               title="Reaction before a reply per room or person", title_korean="방·사람별 답장 전 공감",
               say="No reaction before replies to Mina", say_korean="민아한테는 공감 먼저 달지 마",
               platforms=(PLATFORM_MACOS,), unverified_platforms=(PLATFORM_MACOS,)),
)
FIELD_BY_NAME = {field.name: field for field in STYLE_FIELDS}


def check_style_value(field_name: str, value: str) -> str:
    """The value as it is stored; an unknown field, choice or template variable is refused"""
    field = FIELD_BY_NAME.get(field_name)
    if field is None:
        raise ProKaTalkError(
            "style_invalid", "No style value has this name; nothing was changed", ["pro-katalk style show"],
            data={"fields": list(FIELD_BY_NAME)},
        )
    cleaned = value.strip()
    if field.choices and cleaned not in field.choices:
        raise ProKaTalkError(
            "style_invalid", f"{field.name} is one of: {', '.join(field.choices)}; nothing was changed", ["pro-katalk style show"]
        )
    if len(cleaned) > field.maximum_characters:
        raise ProKaTalkError(
            "style_invalid",
            f"{field.name} is at most {field.maximum_characters} characters; nothing was changed",
            ["Shorten it: a style is a short note, not copied messages"],
        )
    leftover = VARIABLE_PATTERN.sub("", cleaned)
    if field.is_template and ("{" in leftover or "}" in leftover):
        raise ProKaTalkError(
            "style_template_unknown",
            "The template uses an unknown variable or a lone brace; nothing was changed",
            ["Use only the listed variables"],
            data={"variables": [f"{{{name}}}" for name in TEMPLATE_VARIABLES]},
        )
    return cleaned


def render_template(template: str, variables: Mapping[str, str]) -> tuple[str, list[str]]:
    """(text, variables without a value). A line naming a missing value is dropped, never sent with a hole"""
    missing = [name for name in VARIABLE_PATTERN.findall(template) if not variables.get(name)]
    if missing:
        return "", missing
    return VARIABLE_PATTERN.sub(lambda match: variables[match.group(1)], template), []


@dataclass(frozen=True)
class ResolvedStyle:
    values: dict[str, str]
    sources: dict[str, str]  # field -> room, person, default or built_in

    @property
    def is_me(self) -> bool:
        return self.values["mode"] == MODE_ME

    @property
    def reaction(self) -> str:
        return self.values["reaction"]


def resolve_style(levels: list[tuple[str, Mapping[str, str]]]) -> ResolvedStyle:
    """levels are most specific first; each value is looked up on its own, then the built-in one"""
    values, sources = {}, {}
    for field in STYLE_FIELDS:
        source, value = next(
            ((name, level[field.name]) for name, level in levels if field.name in level), ("built_in", field.default)
        )
        values[field.name], sources[field.name] = value, source
    return ResolvedStyle(values, sources)


def describe_style(style: ResolvedStyle, room_name: str, person_name: str) -> dict:
    """What an agent writes with: rendered texts; in Me mode nothing of the assistant is left"""
    values = dict(style.values)
    if style.is_me:
        values.update({field.name: "" for field in STYLE_FIELDS if field.is_hidden_in_me_mode})
        # A tone meant for the assistant (built-in, or a default while the default mode is assistant) is not the user's
        is_own_default = style.sources["mode"] == "default"
        if style.sources["tone_note"] == "built_in" or (style.sources["tone_note"] == "default" and not is_own_default):
            values["tone_note"] = ""
    variables = {
        "assistant_name": values["assistant_name"],
        "owner_name": values["owner_name"],
        "room_name": room_name,
        "person_name": person_name,
    }
    described = {name: values[name] for name in ("mode", "assistant_name", "tone_note", "reaction")}
    missing: list[str] = []
    for field in STYLE_FIELDS:
        if field.is_template:
            described[field.name], unfilled = render_template(values[field.name], variables)
            missing += unfilled
    if missing:
        described["missing_variables"] = sorted(set(missing))
    return described
