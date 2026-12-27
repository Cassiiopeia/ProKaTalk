"""Build the project site: template.html with the texts of each language, and the systems of each example from the catalog.

Usage: PYTHONPATH=src python site/build.py <output folder>
       PYTHONPATH=src python site/build.py --check | --write-readme
"""

import json
import re
import shutil
import sys
from pathlib import Path

from feature_sections import check_guide, features_html, load_guide, readme_drift, settings_html

from pro_katalk.core.feature_catalog import FEATURES, STATUS_WORKS
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.services.feature_listing import ENGLISH, KOREAN

SITE = Path(__file__).resolve().parent
ASSETS = SITE.parent / "assets"
PICTURES = (
    "demo.gif",
    "demo.ko.gif",
    "demo.tall.gif",
    "demo.ko.tall.gif",
    "demo.png",
    "social-preview.png",
    "social-preview.ko.png",
)
PAGE_NAMES = {ENGLISH: "index.html", KOREAN: "ko.html"}
SITE_URL = "https://cassiiopeia.github.io/ProKaTalk/"
# index.html is served at the folder URL, so that is its canonical address
PAGE_URLS = {ENGLISH: SITE_URL, KOREAN: SITE_URL + "ko.html"}
# The link preview picture of each page, drawn by site/render_social.py
SOCIAL_IMAGES = {ENGLISH: SITE_URL + "assets/social-preview.png", KOREAN: SITE_URL + "assets/social-preview.ko.png"}
PLATFORMS = ((PLATFORM_MACOS, "macOS"), (PLATFORM_WINDOWS, "Windows"))
# One install command block per agent, the same commands as the table in README.md.
AGENT_INSTALLS = (
    (
        "Claude Code",
        "claude plugin marketplace add Cassiiopeia/ProKaTalk\n"
        "claude plugin install pro-katalk@pro-katalk-marketplace --scope user",
    ),
    (
        "Codex",
        "codex plugin marketplace add Cassiiopeia/ProKaTalk\ncodex plugin add pro-katalk@pro-katalk-marketplace",
    ),
    ("Antigravity", "npx skills add Cassiiopeia/ProKaTalk -g -a antigravity"),
    ("Gemini CLI", "gemini extensions install https://github.com/Cassiiopeia/ProKaTalk"),
    ("Cursor", "npx skills add Cassiiopeia/ProKaTalk -g -a cursor"),
    ("GitHub Copilot", "npx skills add Cassiiopeia/ProKaTalk -g -a github-copilot"),
    (
        "omp",
        "omp plugin marketplace add Cassiiopeia/ProKaTalk\nomp plugin install pro-katalk@pro-katalk-marketplace",
    ),
    ("pi", "pi install git:github.com/Cassiiopeia/ProKaTalk"),
    ("Qwen Code", "qwen extensions install https://github.com/Cassiiopeia/ProKaTalk:pro-katalk"),
)
ANY_AGENT_INSTALL = "npx skills add Cassiiopeia/ProKaTalk"
PLACEHOLDER = re.compile(r"\{\{(?:(js|chips|block):)?([\w+]+)\}\}")


def platform_chips(feature_keys: str) -> str:
    """The systems one example works on. Progress on the others lives in the README feature table, not on this page.

    "attachments+room_media" is one use done by two commands: a system counts as working when either works there.
    An example that works nowhere stops the build, so the page never shows one.
    """
    features = [next(feature for feature in FEATURES if feature.key == key) for key in feature_keys.split("+")]
    chips = [
        f'<span class="state works">{name}</span>'
        for platform, name in PLATFORMS
        if any(feature.status_by_platform[platform] == STATUS_WORKS for feature in features)
    ]
    if not chips:
        raise SystemExit(f"the page shows an example that works on no system: {feature_keys}")
    return "".join(chips)


def agent_installs(texts: dict[str, str]) -> str:
    """Tabs with one copyable command block per agent. Without scripts every block shows, each with its name."""
    picks, blocks = [], []
    for index, (name, command) in enumerate((*AGENT_INSTALLS, (texts["other_agents"], ANY_AGENT_INSTALL))):
        checked = " checked" if index == 0 else ""
        picks.append(
            f'<label><input type="radio" name="agent-install" value="install-{index}"{checked}><span>{name}</span></label>'
        )
        blocks.append(
            f'<div class="copy dark" id="install-{index}"><code aria-label="{name}">{command}</code>'
            f'<button type="button" data-copy="{command}" aria-label="{name}: {texts["copy_install"]}">'
            f"{texts['copy']}</button></div>"
        )
    return f'<div class="agents-pick" role="radiogroup" aria-label="{texts["start_1"]}">{"".join(picks)}</div>{"".join(blocks)}'


def render(language: str) -> str:
    """Every placeholder has to have a text, and every text a placeholder: a page with a gap is not built."""
    texts = json.loads((SITE / f"texts.{language}.json").read_text(encoding="utf-8"))
    used = {"other_agents", "copy_install"}
    texts["agent_installs"] = agent_installs(texts)
    texts["lang"] = language
    texts["page_url"] = PAGE_URLS[language]
    texts["social_image"] = SOCIAL_IMAGES[language]
    blocks = {"features": features_html(language), "settings": settings_html(language)}

    def fill(match: re.Match) -> str:
        kind, key = match.groups()
        if kind == "chips":
            return platform_chips(key)
        if kind == "block":
            return blocks[key]
        used.add(key)
        return json.dumps(texts[key], ensure_ascii=False) if kind == "js" else texts[key]

    page = PLACEHOLDER.sub(fill, (SITE / "template.html").read_text(encoding="utf-8"))
    unused = set(texts) - used
    if unused:
        raise SystemExit(f"texts.{language}.json has texts the template does not use: {sorted(unused)}")
    return page


def sitemap() -> str:
    """Both language pages, each naming the other, so a search engine can find them without a link."""
    alternates = "".join(
        f'<xhtml:link rel="alternate" hreflang="{language}" href="{url}"/>' for language, url in PAGE_URLS.items()
    )
    urls = "".join(f"<url><loc>{url}</loc>{alternates}</url>\n" for url in PAGE_URLS.values())
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        f"{urls}</urlset>\n"
    )


def check(is_writing_readme: bool) -> None:
    """Stop on words that do not match the code, and on README tables that differ from the generated ones."""
    problems = check_guide(load_guide())
    drifted = readme_drift(is_writing_readme)
    if drifted and not is_writing_readme:
        problems.append(f"out of date, run `PYTHONPATH=src python site/build.py --write-readme`: {', '.join(drifted)}")
    if problems:
        raise SystemExit("\n".join(problems))
    for language in PAGE_NAMES:
        render(language)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if sys.argv[1] in ("--check", "--write-readme"):
        check(sys.argv[1] == "--write-readme")
        return
    problems = check_guide(load_guide())
    if problems:
        raise SystemExit("\n".join(problems))
    output = Path(sys.argv[1])
    (output / "assets").mkdir(parents=True, exist_ok=True)
    for language, page_name in PAGE_NAMES.items():
        (output / page_name).write_text(render(language), encoding="utf-8", newline="\n")
    shutil.copy2(SITE / "style.css", output)
    shutil.copytree(SITE / "fonts", output / "fonts", dirs_exist_ok=True)
    shutil.copytree(SITE / "images", output / "images", dirs_exist_ok=True)
    for picture in PICTURES:
        shutil.copy2(ASSETS / picture, output / "assets")
    (output / "sitemap.xml").write_text(sitemap(), encoding="utf-8", newline="\n")
    (output / ".nojekyll").write_text("", encoding="utf-8")


if __name__ == "__main__":
    main()
