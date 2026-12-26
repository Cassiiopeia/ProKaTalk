"""What the documents say about settings, from the setting registry and the speaking style fields. The site and the
README tables read `setting_sayings` (site/build.py); the Skill table and config.sample.json are written by
site/render_settings.py."""

import json
import re
from dataclasses import dataclass

from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.core.setting_registry import COMMAND_SAYINGS, SETTINGS
from pro_katalk.core.speaking_style import STYLE_FIELDS

PLATFORM_LABELS = {PLATFORM_MACOS: "macOS", PLATFORM_WINDOWS: "Windows"}
STYLE_SAYING_PREFIX = "style."
BLOCK_PATTERN = re.compile(r"(<!-- settings:start -->\n).*?(<!-- settings:end -->)", re.DOTALL)
SAMPLE_CONFIG_PATH = "config.sample.json"
SKILL_PATH = "skills/pro-katalk/SKILL.md"
GENERATED_PATHS = (SAMPLE_CONFIG_PATH, SKILL_PATH)


@dataclass(frozen=True)
class Saying:
    """One way a user changes a setting by saying it"""

    name: str  # the config command, "confirm.<way>" or "style.<field>"
    title: str
    title_korean: str
    say: str
    say_korean: str
    command: str
    platforms: tuple[str, ...]
    unverified_platforms: tuple[str, ...] = ()
    warning: str = ""  # said before turning it on
    warning_korean: str = ""


def setting_sayings() -> list[Saying]:
    """In document order; a setting without an example sentence never shows"""
    placed = [
        (setting.say_position, Saying(
            setting.say_name, setting.label, setting.label_korean, setting.examples[0], setting.examples_korean[0],
            setting.command, setting.say_platforms or setting.platforms, setting.unverified_platforms,
            setting.turn_on_warning, setting.turn_on_warning_korean))
        for setting in SETTINGS if setting.say_name and setting.examples
    ]
    placed += [(position, saying) for position, saying in (
        (position, Saying(*fields)) for position, *fields in COMMAND_SAYINGS)]
    style_sayings = [
        Saying(STYLE_SAYING_PREFIX + field.name, field.title, field.title_korean, field.say, field.say_korean,
               f"style set {field.name} <value> [--room <room> | --person <name>]", field.platforms,
               field.unverified_platforms)
        for field in STYLE_FIELDS if field.say
    ]
    return [saying for _, saying in sorted(placed, key=lambda pair: pair[0])] + style_sayings


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def skill_table() -> str:
    rows = ["| The user says | What it changes | Command | System |", "|---|---|---|---|"]
    for saying in setting_sayings():
        systems = ", ".join(
            PLATFORM_LABELS[platform] + (" (unverified)" if platform in saying.unverified_platforms else "")
            for platform in saying.platforms)
        cells = (f'"{saying.say}" / "{saying.say_korean}"', saying.title, f"`{saying.command}`", systems)
        rows.append("| " + " | ".join(_cell(cell) for cell in cells) + " |")
    notes = [f'- "{saying.title}": {saying.warning} / {saying.warning_korean}' for saying in setting_sayings() if saying.warning]
    return "\n".join(rows) + "\n" + ("\n" + "\n".join(notes) + "\n" if notes else "")


def render_document(path: str, current_text: str) -> str:
    """The file as it should be: the sample config whole, the Skill with its settings block replaced"""
    if path == SAMPLE_CONFIG_PATH:
        return json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n"
    table = skill_table()
    return BLOCK_PATTERN.sub(lambda found: found[1] + table + found[2], current_text)
