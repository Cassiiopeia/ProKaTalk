"""Speaking style: the one table of its values, how templates are filled, and which level wins."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from pro_katalk.core.errors import ProKaTalkError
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


# A new value is added here only: config, commands and output follow this table
STYLE_FIELDS: tuple[StyleField, ...] = (
    StyleField("mode", MODE_ASSISTANT, "assistant (clearly an AI) or me (the user's own way, nothing added)", 10,
               choices=(MODE_ASSISTANT, MODE_ME)),
    StyleField("assistant_name", "AI 비서", "what the assistant is called; empty for none", 50, is_hidden_in_me_mode=True),
    StyleField("owner_name", "", "the user's name as templates use it", 50, is_hidden_in_me_mode=True),
    StyleField("opening", "{assistant_name}입니다!", "first line of an assistant message; empty for none", 200,
               is_template=True, is_hidden_in_me_mode=True),
    StyleField("message_mark", "", "put before an assistant message, such as an emoji; empty for none", 50,
               is_template=True, is_hidden_in_me_mode=True),
    StyleField("closing", "", "last line of an assistant message; empty for none", 200,
               is_template=True, is_hidden_in_me_mode=True),
    StyleField("tone_note", "polite, short", "short note on tone, words to use or avoid", 500),
    StyleField("reaction", DEFAULT_REACTION, "reaction react gives without a name: a key from react --list", 100),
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
    has_me_member: bool = False  # a larger room holding someone in Me mode, and no mode of its own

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
