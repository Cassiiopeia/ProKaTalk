"""The site's feature and settings blocks and the README tables: catalog and code say what, feature_guide.json words it."""

import json
import re
from html import escape
from pathlib import Path

from pro_katalk.cli.commands.config import ACTION_VALUES
from pro_katalk.core.feature_catalog import FEATURES, STATUS_WORKS, Feature
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.core.speaking_style import STYLE_FIELDS
from pro_katalk.services.feature_listing import ENGLISH, KOREAN

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
READMES = {ENGLISH: ROOT / "README.md", KOREAN: ROOT / "docs" / "i18n" / "README.ko.md"}
CHIPS = ((PLATFORM_MACOS, "Mac"), (PLATFORM_WINDOWS, "Windows"))
FALLBACK_GROUP = "more"
STYLE_PREFIX = "style."
# config actions said in more than one way: each way has its own sentence
ACTION_WAYS = {"confirm": ("action", "room")}
FEATURE_HEADERS = {ENGLISH: "| Feature | macOS | Windows |", KOREAN: "| 기능 | macOS | Windows |"}
SETTING_HEADERS = {
    ENGLISH: "| Say this | What changes | macOS | Windows |",
    KOREAN: "| 이렇게 말하면 | 바뀌는 것 | macOS | Windows |",
}
EXTRA_GROUP = {ENGLISH: "More", KOREAN: "그 밖에"}
JUMP_LABEL = {ENGLISH: "Feature groups", KOREAN: "기능 묶음"}


def load_guide() -> dict:
    return json.loads((SITE / "feature_guide.json").read_text(encoding="utf-8"))


def listed_features() -> list[Feature]:
    """Features a person can ask for now: they have a command and ran on at least one system."""
    return [feature for feature in FEATURES if feature.command and STATUS_WORKS in feature.status_by_platform.values()]


def setting_names() -> list[str]:
    actions = [
        name for action in ACTION_VALUES if action != "show"
        for name in ([f"{action}.{way}" for way in ACTION_WAYS[action]] if action in ACTION_WAYS else [action])
    ]
    return actions + [STYLE_PREFIX + field.name for field in STYLE_FIELDS]


def setting_entries() -> dict[str, dict]:
    """Every word about a setting, keyed by its name. The one place to change when settings get their own registry."""
    return load_guide()["settings"]


def check_guide(guide: dict) -> list[str]:
    """Words that are missing or left over: every setting needs a sentence to say, and no entry may outlive its key."""
    names, entries = setting_names(), setting_entries()
    problems = [f"feature_guide.json has no words for the setting {name}" for name in names if name not in entries]
    keys = {feature.key for feature in FEATURES}
    stale = [f"setting {name}" for name in entries if name not in names]
    stale += [f"feature {key}" for key in guide["features"] if key not in keys]
    problems += [f"feature_guide.json words what no longer exists: {entry}" for entry in stale]
    return problems


def _words(feature: Feature, guide: dict, language: str) -> dict:
    entry = guide["features"].get(feature.key)
    if entry:
        return entry[language]
    summary = feature.summary_korean if language == KOREAN else feature.summary
    return {"title": feature.command, "line": summary.replace("`", ""), "say": ""}


def _chips(platforms: list[str]) -> str:
    return "".join(f'<span class="state works">{name}</span>' for platform, name in CHIPS if platform in platforms)


def _working_platforms(feature: Feature) -> list[str]:
    return [platform for platform, status in feature.status_by_platform.items() if status == STATUS_WORKS]


def _setting_platforms(entry: dict) -> list[str]:
    return [platform for platform, _ in CHIPS if entry["systems"] in ("both", platform)]


def features_html(language: str) -> str:
    guide = load_guide()
    groups = {**{key: names[language] for key, names in guide["groups"].items()}, FALLBACK_GROUP: EXTRA_GROUP[language]}
    rows: dict[str, list[str]] = {}
    for feature in listed_features():
        words = _words(feature, guide, language)
        say = f'<q class="say">{escape(words["say"])}</q>' if words["say"] else ""
        group = guide["features"].get(feature.key, {}).get("group", FALLBACK_GROUP)
        rows.setdefault(group, []).append(
            f'<li><div><b>{escape(words["title"])}</b><span>{escape(words["line"])}</span></div><div>{say}</div>'
            f'<p class="chips">{_chips(_working_platforms(feature))}</p></li>'
        )
    jumps = "".join(f'<a href="#all-{key}">{title}</a>' for key, title in groups.items() if key in rows)
    return f'<nav class="jumps" aria-label="{JUMP_LABEL[language]}">{jumps}</nav>' + "".join(
        f'<div class="group land" id="all-{key}"><h3>{title}</h3><ul>{"".join(rows[key])}</ul></div>'
        for key, title in groups.items() if key in rows
    )


def settings_html(language: str) -> str:
    items = "".join(
        f'<li><b>{escape(entry[language]["title"])}</b><p class="chips">{_chips(_setting_platforms(entry))}</p>'
        f'<q class="say">{escape(entry[language]["say"])}</q></li>'
        for entry in setting_entries().values()
    )
    return f'<ul class="settings land">{items}</ul>'


def _marks(platforms: list[str]) -> str:
    return " | ".join("✅" if platform in platforms else "—" for platform, _ in CHIPS)


def features_markdown(language: str) -> str:
    """One row per feature that has a command; what ran on neither system is left to `pro-katalk features`."""
    guide = load_guide()
    rows = [FEATURE_HEADERS[language], "|---|---|---|"]
    for feature in listed_features():
        also = guide["features"].get(feature.key, {}).get("also", [])
        commands = ", ".join(f"`{name}`" for name in [feature.command, *also])
        summary = feature.summary_korean if language == KOREAN else feature.summary
        rows.append(f"| {commands}: {summary} | {_marks(_working_platforms(feature))} |")
    return "\n".join(rows)


def settings_markdown(language: str) -> str:
    rows = [SETTING_HEADERS[language], "|---|---|---|---|"]
    for entry in setting_entries().values():
        rows.append(f"| {entry[language]['say']} | {entry[language]['title']} | {_marks(_setting_platforms(entry))} |")
    return "\n".join(rows)


def _with_block(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {name}:start -->\n).*?(\n<!-- {name}:end -->)", re.DOTALL)
    if not pattern.search(text):
        raise SystemExit(f"a README has no {name} markers")
    return pattern.sub(lambda match: match.group(1) + body + match.group(2), text)


def readme_drift(is_writing: bool) -> list[str]:
    """The README files whose generated tables differ; with is_writing they are brought up to date."""
    drifted = []
    for language, path in READMES.items():
        text = path.read_text(encoding="utf-8")
        updated = _with_block(text, "features", features_markdown(language))
        updated = _with_block(updated, "settings", settings_markdown(language))
        if updated != text:
            drifted.append(path.relative_to(ROOT).as_posix())
            if is_writing:
                path.write_text(updated, encoding="utf-8", newline="\n")
    return drifted
