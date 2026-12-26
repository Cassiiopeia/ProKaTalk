"""What the documents say about settings, built from the setting registry (written by site/render_settings.py)."""

import json
import re

from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.core.setting_registry import SETTINGS, Setting

PLATFORM_LABELS = {PLATFORM_MACOS: "macOS", PLATFORM_WINDOWS: "Windows"}
BLOCK_PATTERN = re.compile(r"(<!-- settings:start -->\n).*?(<!-- settings:end -->)", re.DOTALL)
SAMPLE_CONFIG_PATH = "config.sample.json"
ENGLISH_HEADER = ("| What it changes | You say | Command | System |", "|---|---|---|---|")
KOREAN_HEADER = ("| 바뀌는 것 | 이렇게 말하면 | 명령 | 지원 |", "|---|---|---|---|")
SKILL_HEADER = ("| The user says | What it changes | Command | System |", "|---|---|---|---|")


def _listed_settings() -> list[Setting]:
    """Settings a user changes by asking: the ones with a command"""
    return [setting for setting in SETTINGS if setting.command]


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _platforms(setting: Setting) -> str:
    return ", ".join(PLATFORM_LABELS[platform] for platform in setting.platforms)


def _table(header: tuple[str, str], rows: list[tuple[str, ...]]) -> str:
    return "\n".join((*header, *("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows))) + "\n"


def english_table() -> str:
    return _table(ENGLISH_HEADER, [
        (s.label, " / ".join(f'"{example}"' for example in s.examples), f"`{s.command}`", _platforms(s))
        for s in _listed_settings()
    ])


def korean_table() -> str:
    return _table(KOREAN_HEADER, [
        (s.label_korean, " / ".join(f'"{example}"' for example in s.examples_korean), f"`{s.command}`", _platforms(s))
        for s in _listed_settings()
    ])


def skill_table() -> str:
    return _table(SKILL_HEADER, [
        (" / ".join(f'"{example}"' for example in (*s.examples, *s.examples_korean)), s.label, f"`{s.command}`",
         _platforms(s))
        for s in _listed_settings()
    ])


TABLE_BY_PATH = {
    "README.md": english_table,
    "docs/i18n/README.ko.md": korean_table,
    "skills/pro-katalk/SKILL.md": skill_table,
}


def render_document(path: str, current_text: str) -> str:
    """The file as it should be: the sample config whole, the others with their settings block replaced"""
    if path == SAMPLE_CONFIG_PATH:
        return json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n"
    table = TABLE_BY_PATH[path]()
    return BLOCK_PATTERN.sub(lambda found: found[1] + table + found[2], current_text)
