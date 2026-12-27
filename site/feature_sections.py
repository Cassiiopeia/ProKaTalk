"""The site's feature and settings blocks and the README tables: catalog and code say what, feature_guide.json words it."""

import json
import re
from html import escape
from pathlib import Path

from pro_katalk.cli.commands.config import ACTION_VALUES
from pro_katalk.core.feature_catalog import FEATURES, STATUS_UNVERIFIED, STATUS_WORKS, Feature
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.core.setting_documents import STYLE_SAYING_PREFIX, setting_sayings
from pro_katalk.core.speaking_style import STYLE_FIELDS
from pro_katalk.services.feature_listing import ENGLISH, KOREAN

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
READMES = {ENGLISH: ROOT / "README.md", KOREAN: ROOT / "docs" / "i18n" / "README.ko.md"}
CHIPS = ((PLATFORM_MACOS, "Mac"), (PLATFORM_WINDOWS, "Windows"))
FALLBACK_GROUP = "more"
# The old on/off switch still works and is not advertised
UNLISTED_ACTIONS = ("show", "confirmation")
# config actions said in more than one way: each way has its own sentence
ACTION_WAYS = {"confirm": ("action", "room")}
FEATURE_HEADERS = {ENGLISH: "| Feature | macOS | Windows |", KOREAN: "| 기능 | macOS | Windows |"}
SETTING_HEADERS = {
    ENGLISH: "| Say this | What changes | macOS | Windows |",
    KOREAN: "| 이렇게 말하면 | 바뀌는 것 | macOS | Windows |",
}
UNVERIFIED_MARKS = {ENGLISH: "unverified", KOREAN: "미확인"}
EXTRA_GROUP = {ENGLISH: "More", KOREAN: "그 밖에"}
JUMP_LABEL = {ENGLISH: "Feature groups", KOREAN: "기능 묶음"}


def load_guide() -> dict:
    return json.loads((SITE / "feature_guide.json").read_text(encoding="utf-8"))


def listed_features() -> list[Feature]:
    """Features a person can ask for now: they have a command and code on at least one system."""
    asked_for = {STATUS_WORKS, STATUS_UNVERIFIED}
    return [feature for feature in FEATURES if feature.command and asked_for & set(feature.status_by_platform.values())]


def setting_names() -> list[str]:
    actions = [
        name for action in ACTION_VALUES if action not in UNLISTED_ACTIONS
        for name in ([f"{action}.{way}" for way in ACTION_WAYS[action]] if action in ACTION_WAYS else [action])
    ]
    return actions + [STYLE_SAYING_PREFIX + field.name for field in STYLE_FIELDS]


def setting_entries() -> dict:
    """Every way of saying a setting, keyed by its name; the words live in the registry"""
    return {saying.name: saying for saying in setting_sayings()}


def check_guide(guide: dict) -> list[str]:
    """Words that are missing or left over: every setting needs a sentence to say, and no entry may outlive its key."""
    names, entries = setting_names(), setting_entries()
    problems = [f"the setting registry has no words for {name}" for name in names if name not in entries]
    keys = {feature.key for feature in FEATURES}
    stale = [f"setting {name}" for name in entries if name not in names]
    problems += [f"the setting registry words what no longer exists: {entry}" for entry in stale]
    problems += [f"feature_guide.json words what no longer exists: feature {key}"
                 for key in guide["features"] if key not in keys]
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


def _marked_platforms(working: list[str], existing: list[str]) -> list[str]:
    """Where it ran. What exists on one system only is marked there also before it ran, so no row reads as both."""
    return working or (existing if len(existing) == 1 else [])


def _feature_marks(feature: Feature) -> list[str]:
    existing = [name for name, status in feature.status_by_platform.items() if status in (STATUS_WORKS, STATUS_UNVERIFIED)]
    return _marked_platforms(_working_platforms(feature), existing)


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
            f'<p class="chips">{_chips(_feature_marks(feature))}</p></li>'
        )
    jumps = "".join(f'<a href="#all-{key}">{title}</a>' for key, title in groups.items() if key in rows)
    return f'<nav class="jumps" aria-label="{JUMP_LABEL[language]}">{jumps}</nav>' + "".join(
        f'<div class="group land" id="all-{key}"><h3>{title}</h3><ul>{"".join(rows[key])}</ul></div>'
        for key, title in groups.items() if key in rows
    )


def _saying_words(saying, language: str) -> tuple[str, str]:
    """(title, sentence)"""
    if language == KOREAN:
        return saying.title_korean, saying.say_korean
    return saying.title, saying.say


def _working_systems(saying) -> list[str]:
    return [platform for platform in saying.platforms if platform not in saying.unverified_platforms]


def settings_html(language: str) -> str:
    items = ""
    for saying in setting_entries().values():
        title, say = _saying_words(saying, language)
        marks = _marked_platforms(_working_systems(saying), list(saying.platforms))
        items += (f'<li><b>{escape(title)}</b><p class="chips">{_chips(marks)}</p>'
                  f'<q class="say">{escape(say)}</q></li>')
    return f'<ul class="settings land">{items}</ul>'


def _table_marks(language: str, working: list[str], unverified: list[str]) -> str:
    return " | ".join(
        UNVERIFIED_MARKS[language] if platform in unverified else "✅" if platform in working else "—"
        for platform, _ in CHIPS)


def features_markdown(language: str) -> str:
    """One row per feature that has a command; what ran on neither system is left to `pro-katalk features`."""
    guide = load_guide()
    rows = [FEATURE_HEADERS[language], "|---|---|---|"]
    for feature in listed_features():
        also = guide["features"].get(feature.key, {}).get("also", [])
        commands = ", ".join(f"`{name}`" for name in [feature.command, *also])
        summary = feature.summary_korean if language == KOREAN else feature.summary
        unverified = [name for name, status in feature.status_by_platform.items() if status == STATUS_UNVERIFIED]
        rows.append(f"| {commands}: {summary} | {_table_marks(language, _working_platforms(feature), unverified)} |")
    return "\n".join(rows)


def settings_markdown(language: str) -> str:
    rows = [SETTING_HEADERS[language], "|---|---|---|---|"]
    for saying in setting_entries().values():
        title, say = _saying_words(saying, language)
        marks = _table_marks(language, saying.platforms, saying.unverified_platforms)
        rows.append(f"| {say} | {title} | {marks} |")
    notes = [
        f"- {_saying_words(saying, language)[0]}: {saying.warning_korean if language == KOREAN else saying.warning}"
        for saying in setting_entries().values() if saying.warning
    ]
    return "\n".join(rows + (["", *notes] if notes else []))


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
