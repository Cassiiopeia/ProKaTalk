#!/usr/bin/env python3
"""
changelog_manager.py

Unified changelog manager script.

Subcommands:
  - update-from-summary: parse CodeRabbit Summary Markdown and update CHANGELOG.json
  - generate-md        : regenerate CHANGELOG.md from CHANGELOG.json
  - export             : build release notes for one version and write to stdout or a file
  - classify-bump      : decide the semver bump (major/minor/patch) from a list of commit subjects

Usage:
  python3 changelog_manager.py update-from-summary
  python3 changelog_manager.py generate-md
  python3 changelog_manager.py export --version 0.0.2 --output release_notes.txt

Input files:
  - pr_body.md: GitHub PR body (Markdown)
"""

from __future__ import annotations

import argparse
import html
import io
import json
import os
import re
import sys
import traceback

# Keep emoji output from crashing a cp949 console
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# Used in the release step, so it must not crash on old installs without the i18n folder.
# In that case it keeps the old Korean headers.
try:
    from i18n.messages import resolve_language, t
except ImportError:  # pragma: no cover
    def resolve_language():
        return "ko"

    def t(key, lang=None, **values):
        return {"changelog.current_version": "현재 버전", "changelog.last_updated": "마지막 업데이트"}.get(key, key)


# ----------------------------- Common utilities -----------------------------

def _normalize_text(text: str) -> str:
    """Normalize text: decode HTML entities and tidy whitespace."""
    return html.unescape(text).strip()


# Fenced block or one-line code span: angle brackets inside are text, not HTML
_CODE_SPAN_RE = re.compile(r'```.*?```|(?<!`)(`{1,2})(?!`)[^\n]+?(?<!`)\1(?!`)', re.DOTALL)
_HTML_TAG_RE = re.compile(r'<[^>]+>')


def _strip_html_tags(text: str) -> str:
    """Remove HTML tags outside code; code spans and fenced blocks stay as written."""
    pieces, end = [], 0
    for code in _CODE_SPAN_RE.finditer(text):
        pieces.append(_HTML_TAG_RE.sub('', text[end:code.start()]))
        pieces.append(code.group(0))
        end = code.end()
    pieces.append(_HTML_TAG_RE.sub('', text[end:]))
    return ''.join(pieces)


def _clean_summary_noise(text: str) -> str:
    """
    Remove noise from the Summary text.

    Removed:
    1. HTML comments (<!-- ... -->)
    2. CodeRabbit Tip messages
    3. Leftover HTML tags
    4. Runs of blank lines
    """
    if not text:
        return text

    # 1. Remove HTML comments
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)

    # 2. Remove CodeRabbit Tip lines
    text = re.sub(r'^.*?✏️\s*Tip:.*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'<sub>.*?Tip:.*?</sub>', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'^\s*Tip:.*$', '', text, flags=re.MULTILINE | re.IGNORECASE)

    # 3. Remove leftover HTML tags
    text = _strip_html_tags(text)

    # 4. Collapse blank lines (3 or more -> 2)
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


# ----------------------- Per-language store notes ------------------------------
#
# Translation drafts are appended to the end of the PR body in this block. The Korean parser (_parse_summary_markdown)
# and _clean_summary_noise strip HTML comments/tags and read items into categories,
# so **this block must be cut off before parsing** or the translated lines leak into Korean categories.
#
#   <!-- projectops:store-notes -->
#   <details><summary>Store release notes (translations)</summary>
#
#   **en-US**
#   - Improved alerts
#
#   **ja-JP**
#   - 通知を改善
#
#   </details>
#   <!-- /projectops:store-notes -->
STORE_NOTES_BLOCK_RE = re.compile(r'<!--\s*projectops:store-notes\s*-->(.*?)<!--\s*/projectops:store-notes\s*-->', re.DOTALL)
STORE_NOTES_LOCALE_RE = re.compile(r'^\*\*([a-z]{2,3}(?:-[A-Za-z0-9]+)*)\*\*\s*$')


def extract_store_notes(content: str) -> tuple[str, dict]:
    """Cut the per-language notes block from the body: (body without block, {language: text}). No block -> body unchanged."""
    if not content or 'projectops:store-notes' not in content:
        return content, {}
    notes: dict[str, str] = {}
    for m in STORE_NOTES_BLOCK_RE.finditer(content):
        inner = re.sub(r'</?details>|<summary>.*?</summary>', '', m.group(1), flags=re.DOTALL | re.IGNORECASE)
        current, buf = None, []

        def flush():
            text = "\n".join(buf).strip()
            if current and text:
                notes[current] = text

        for line in inner.splitlines():
            head = STORE_NOTES_LOCALE_RE.match(line.strip())
            if head:
                flush()
                current, buf = head.group(1), []
            elif current is not None:
                buf.append(line.rstrip())
        flush()
    return STORE_NOTES_BLOCK_RE.sub('', content).strip() + "\n", notes


def _make_safe_key(title: str, idx: int) -> str:
    """Category title -> safe key."""
    safe_key = re.sub(r'[^a-zA-Z0-9가-힣]', '_', title.lower()).strip('_')
    return safe_key if safe_key else f"category_{idx}"


# ----------------------- Markdown parser (unified) -----------------------

# Marker and end of the release notes block of a release PR
CODERABBIT_MARKER = "Summary by CodeRabbit"
_SUMMARY_END = "<!-- end of auto-generated comment"

_BULLET_RE = re.compile(r'^(\s*)(?:[*+-]|\d+\.)\s+(.*)$')
_BOLD_TITLE_RE = re.compile(r'^\*\*((?:(?!\*\*).)+)\*\*\s*:?$')
# Frame of the release notes block, not notes
_FRAME_LINE_RE = re.compile(r'^\s*(?:#+\s*(?:summary by coderabbit(?:\.ai)?|release notes)\s*$|(?:-{3,}|\*{3,})\s*$)', re.IGNORECASE)


def _note_lines(md_content: str) -> list[str]:
    """Lines that are release notes: the marker block (whole text without one), no comments, tags or frame."""
    start = md_content.find(CODERABBIT_MARKER)
    if start >= 0:
        md_content = md_content[start + len(CODERABBIT_MARKER):].split(_SUMMARY_END, 1)[0]
    return [line.rstrip() for line in _clean_summary_noise(md_content).split('\n')
            if line.strip() and not _FRAME_LINE_RE.match(line)]


def _parse_summary_markdown(md_content: str) -> dict:
    """
    Release notes -> {key: {title, items}}; every note line becomes a title or an item.
    Title: heading, bold line or bullet with indented bullets. Items before any title: empty title
    """
    lines = _note_lines(md_content)
    groups: list[tuple[str, list[str]]] = []
    for index, line in enumerate(lines):
        bullet = _BULLET_RE.match(line)
        is_indented = line[:1].isspace()
        text = (bullet.group(2) if bullet else line).strip()
        bold = _BOLD_TITLE_RE.match(text)
        following = _BULLET_RE.match(lines[index + 1]) if index + 1 < len(lines) else None
        if not is_indented and (bold or text.startswith('#')):
            groups.append((bold.group(1).strip() if bold else text.lstrip('# '), []))
        elif bullet and not is_indented and following and following.group(1):
            groups.append((text, []))
        elif not bullet and is_indented and groups and groups[-1][1]:
            groups[-1][1][-1] += ' ' + text
        else:
            if not groups:
                groups.append(('', []))
            groups[-1][1].append(text)

    detected: dict[str, dict] = {}
    for title, items in groups:
        key = _make_safe_key(title, len(detected))
        if key in detected and detected[key]['title'] != title:
            key = f"{key}_{len(detected)}"
        detected.setdefault(key, {'title': title, 'items': []})['items'].extend(items)
    return detected


def _missing_note_lines(md_content: str, categories: dict) -> list[str]:
    """Note lines that reached neither a title nor an item."""
    kept = '\n'.join(text for group in categories.values() for text in [group['title'], *group['items']])
    missing = []
    for line in _note_lines(md_content):
        bullet = _BULLET_RE.match(line)
        text = (bullet.group(2) if bullet else line).strip()
        bold = _BOLD_TITLE_RE.match(text)
        text = bold.group(1).strip() if bold else text.lstrip('# ')
        if text not in kept:
            missing.append(text)
    return missing


# ------------------------ Subcommand implementations ------------------------

def cmd_update_from_summary() -> int:
    """Parse Markdown from pr_body.md and update CHANGELOG.json."""
    version = os.environ.get('VERSION')
    project_type = os.environ.get('PROJECT_TYPE')
    # Multi-type: PROJECT_TYPES (csv) env -> array, else fall back to the singular key
    project_types_csv = os.environ.get('PROJECT_TYPES', '')
    project_types = [t.strip() for t in project_types_csv.split(',') if t.strip()]
    if not project_types and project_type:
        project_types = [project_type]
    # Recording without VERSION leaves a version: null release that taints every later decision
    if not version:
        print("❌ The VERSION environment variable is required", file=sys.stderr)
        return 1
    today = os.environ.get('TODAY')
    pr_number_raw = os.environ.get('PR_NUMBER')
    timestamp = os.environ.get('TIMESTAMP')

    try:
        pr_number = int(pr_number_raw) if pr_number_raw else None
    except ValueError:
        pr_number = None

    # Find the input file.
    # Check PR_BODY_PATH first: the workflow puts the temp file outside the working tree
    # ($RUNNER_TEMP). At the repo root it would ride along with the release commit's git add -A
    # and pollute the repo. Without the env, look in cwd as before (backward compatible).
    candidates = []
    env_path = os.environ.get('PR_BODY_PATH')
    if env_path:
        candidates.append(env_path)
    candidates += ['pr_body.md', 'summary_section.html']

    input_file = next((f for f in candidates if os.path.isfile(f)), None)

    if not input_file:
        print(f"❌ Input file not found (paths checked: {', '.join(candidates)})")
        return 1

    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()

        print(f"📄 Input file: {input_file}")
        print(f"📝 File size: {len(content)} bytes")

        # Cut the per-language notes block before the Korean parser sees it
        content, store_notes = extract_store_notes(content)
        if store_notes:
            print(f"🌐 Store notes by language: {', '.join(store_notes)}")

        # Parse Markdown (unified)
        print("\n🔍 Parsing Markdown...")
        categories = _parse_summary_markdown(content)

        parse_method = 'markdown' if categories else 'markdown_failed'
        if categories:
            print(f"✅ Parsed: {len(categories)} categories")
        else:
            print("⚠️ Parsing failed, saving raw_summary only")
        missing = _missing_note_lines(content, categories) if categories else []
        if missing:
            # Shown on the workflow run page, so a lost line is noticed on release day
            print(f"::warning title=Release notes::{len(missing)} line(s) missing from the CHANGELOG, first: {missing[0][:120]}")

        # Build raw_summary (noise removed)
        raw_summary = _clean_summary_noise(content)

        # Build release data
        new_release = {
            "version": version,
            "project_type": project_type,      # old singular key, kept (backward compatible)
            "project_types": project_types,    # new multi-type array
            "date": today,
            "pr_number": pr_number,
            "raw_summary": raw_summary,
            "parsed_changes": categories or {},
            "parse_method": parse_method,
        }
        # Add the key only when translations exist; otherwise CHANGELOG.json keeps its current shape
        if store_notes:
            new_release["store_notes"] = store_notes

        # Print parse result
        print("\n📊 Parse result:")
        print(f"  - Parse method: {parse_method}")
        print(f"  - raw_summary length: {len(raw_summary)} characters")
        print(f"  - Parsed categories: {len(categories)}")
        for key, value in categories.items():
            title = value.get('title', key)
            items_count = len(value.get('items', []))
            print(f"    • {title}: {items_count} items")

        # Update CHANGELOG.json
        try:
            with open('CHANGELOG.json', 'r', encoding='utf-8') as f:
                changelog_data = json.load(f)
        except json.JSONDecodeError as e:
            # Overwriting a broken file with an empty structure would erase history; stop so a person fixes it
            print(f"❌ CHANGELOG.json is corrupted, not updating it (repair it manually): {e}", file=sys.stderr)
            return 1
        except FileNotFoundError:
            changelog_data = {
                "metadata": {
                    "lastUpdated": timestamp,
                    "currentVersion": version,
                    "projectType": project_type,
                    "projectTypes": project_types,
                    "totalReleases": 0,
                },
                "releases": [],
            }

        if not isinstance(changelog_data.get("metadata"), dict) or not isinstance(changelog_data.get("releases", []), list):
            print("❌ CHANGELOG.json has an invalid structure, not updating it", file=sys.stderr)
            return 1

        changelog_data["metadata"]["lastUpdated"] = timestamp
        changelog_data["metadata"]["currentVersion"] = version
        changelog_data["metadata"]["projectType"] = project_type
        changelog_data["metadata"]["projectTypes"] = project_types
        # Replace the same version so reruns and PR updates give the same result (idempotent)
        releases = [r for r in changelog_data.get("releases", [])
                    if not (isinstance(r, dict) and str(r.get("version")) == str(version))]
        releases.insert(0, new_release)
        changelog_data["releases"] = releases
        changelog_data["metadata"]["totalReleases"] = len(releases)

        with open('CHANGELOG.json', 'w', encoding='utf-8') as f:
            json.dump(changelog_data, f, indent=2, ensure_ascii=False)

        print("\n✅ CHANGELOG.json updated!")
        return 0

    except Exception as e:
        print(f"❌ update-from-summary failed: {e}")
        traceback.print_exc()
        return 1


def cmd_generate_md() -> int:
    """Regenerate CHANGELOG.md from CHANGELOG.json."""
    try:
        with open('CHANGELOG.json', 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Build everything in memory and write once so a mid-way exception does not truncate CHANGELOG.md
        with io.StringIO() as f:
            f.write("# Changelog\n\n")

            metadata = data.get('metadata', {})
            current_version = metadata.get('currentVersion', 'Unknown')
            last_updated = metadata.get('lastUpdated', 'Unknown')

            lang = resolve_language()
            f.write(f"**{t('changelog.current_version', lang)}:** {current_version}  \n")
            f.write(f"**{t('changelog.last_updated', lang)}:** {last_updated}  \n\n")
            f.write("---\n\n")

            for release in data.get('releases', []):
                version = release.get('version', 'Unknown')
                date = release.get('date', 'Unknown')
                pr_number = release.get('pr_number')

                f.write(f"## [{version}] - {date}\n\n")

                if pr_number is not None:
                    f.write(f"**PR:** #{pr_number}  \n\n")

                parsed = release.get('parsed_changes') or {}

                if parsed:
                    # Structured data output
                    for _, items in parsed.items():
                        if not items:
                            continue
                        if isinstance(items, dict) and 'items' in items:
                            actual_items = items.get('items') or []
                            title = items.get('title') or ''
                        else:
                            actual_items = items
                            title = _normalize_text(_)

                        if title:
                            f.write(f"**{title}**\n")
                        for item in actual_items:
                            f.write(f"- {item}\n")
                        f.write("\n")
                else:
                    # Parse failed: print raw_summary
                    raw_summary = release.get('raw_summary', '').strip()
                    if raw_summary:
                        raw_summary = _clean_summary_noise(raw_summary)
                        if raw_summary:
                            f.write(raw_summary + "\n\n")
                        else:
                            f.write("*변경사항 정보 없음*\n\n")
                    else:
                        f.write("*변경사항 정보 없음*\n\n")

                f.write("---\n\n")

            with open('CHANGELOG.md', 'w', encoding='utf-8') as out:
                out.write(f.getvalue())

        print("✅ CHANGELOG.md regenerated!")
        return 0

    except Exception as e:
        print(f"❌ Failed to generate CHANGELOG.md: {e}")
        traceback.print_exc()
        return 1


def cmd_export_release_notes(version: str, output_path: str | None) -> int:
    """Build the release notes for a version from CHANGELOG."""
    notes_text = ""

    # 1) Try CHANGELOG.json
    try:
        if os.path.isfile('CHANGELOG.json'):
            with open('CHANGELOG.json', 'r', encoding='utf-8') as f:
                changelog = json.load(f)
            releases = changelog.get('releases') or []
            matched = next((r for r in releases if str(r.get('version')) == str(version)), None)
            if matched:
                header = f"버전 {matched.get('version')} 업데이트\n\n"
                parsed_changes = matched.get('parsed_changes') or {}
                if parsed_changes:
                    category_blocks: list[str] = []
                    for _, value in parsed_changes.items():
                        title = (value.get('title') or '').strip()
                        items = [it for it in (value.get('items') or []) if it]
                        heading = [f"**{title}**"] if title else []
                        if heading or items:
                            category_blocks.append("\n".join(heading + ["- " + it for it in items]))
                    body = "\n\n".join(category_blocks) if category_blocks else (matched.get('raw_summary') or '').strip()
                else:
                    body = (matched.get('raw_summary') or '').strip()
                notes_text = (header + (body or "")).strip()
    except Exception as e:
        # Swallowing it hides the fallback reason; log only the reason to stderr and try the next path
        print(f"[warn] Could not build notes from CHANGELOG.json, falling back: {e}", file=sys.stderr)

    # 2) Fall back to CHANGELOG.md
    if not notes_text and os.path.isfile('CHANGELOG.md'):
        try:
            with open('CHANGELOG.md', 'r', encoding='utf-8') as f:
                md = f.read()
            pattern = re.compile(rf"^## \[{re.escape(str(version))}\].*$", re.MULTILINE)
            m = pattern.search(md)
            if m:
                start = m.end()
                next_m = re.search(r"^## \[", md[start:], re.MULTILINE)
                section = md[start: start + next_m.start()] if next_m else md[start:]
                body = section.strip()
                # Section separators (---) are not needed in store release notes
                body = re.sub(r'\n*-{3,}\s*$', '', body).strip()
                notes_text = (f"버전 {version} 업데이트\n\n" + body).strip()
        except Exception as e:
            print(f"[warn] Could not build notes from CHANGELOG.md, falling back: {e}", file=sys.stderr)

    # 3) Final fallback
    if not notes_text:
        notes_text = f"버전 {version} 업데이트\n앱 안정성 및 사용자 경험이 개선되었습니다."

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(notes_text)
    else:
        sys.stdout.write(notes_text + "\n")
    return 0


# --------------------- semver bump decision ----------------------------------
#
# Separate from release-notes rendering (the changelog_providers ladder). This only decides
# "major, minor or patch" without building buckets or polishing text. Merging the two paths
# would split release-note generation in two and cause drift.
#
# Looks only at the commit subject line (collection uses %s, so the body is unavailable). Conventional Commits item
# 13 accepts the `!` marker alone as a breaking marker, so not supporting a BREAKING CHANGE footer is
# a subset the standard allows.

# tier-1: projectops convention "title : type[!] : text [URL]".
# The colon before the type must be preceded by a space, so bare colons in the title ("v1:2") do not split it.
_BUMP_TIER1_RE = re.compile(
    r'^.+?\s:\s*(feat|fix|chore|docs|refactor|test)(!)?\s*:\s*.+$', re.IGNORECASE
)
# tier-2: Conventional Commits "type(scope)[!]: text".
_BUMP_TIER2_RE = re.compile(
    r'^(feat|fix|chore|docs|refactor|test|perf|style|build|ci)(?:\([^)]*\))?(!)?:\s*.+$', re.IGNORECASE
)


def classify_bump_level(lines: list[str]) -> str:
    """Decide the semver bump from commit subjects by rule (deterministic, no AI).

    - `!` marker after the type (both conventions) -> major (decided at once)
    - feat type -> minor
    - anything else (no match, free-form) -> patch
    """
    level = 'patch'

    for raw_line in lines:
        line = raw_line.strip()
        if not line or '[skip ci]' in line or line.startswith('Merge '):
            continue

        # Try tier-1 first: our convention with the title in front wins.
        matched = _BUMP_TIER1_RE.match(line)
        if matched:
            commit_type, breaking = matched.group(1), matched.group(2)
        else:
            matched = _BUMP_TIER2_RE.match(line)
            if not matched:
                continue
            commit_type, breaking = matched.group(1), matched.group(2)

        if breaking:
            return 'major'  # highest level, no need to look further
        if commit_type.lower() == 'feat':  # case-insensitive
            level = 'minor'

    return level


def cmd_classify_bump(commits_file: str) -> int:
    """Read the commit list file and print the bump on the last stdout line.

    If the file cannot be read it falls back to patch, so a failed decision never blocks a release.
    """
    try:
        with open(commits_file, 'r', encoding='utf-8') as f:
            commit_lines = [line.rstrip('\n').rstrip('\r') for line in f]
    except Exception as e:
        print(f"[warn] Could not read the commit list ({e}) — treating it as patch", file=sys.stderr)
        commit_lines = []

    print(classify_bump_level(commit_lines))
    return 0


# ------------------------------- CLI -------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='changelog_manager',
        description='Unified changelog manager',
        add_help=True
    )
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('update-from-summary', help='Update CHANGELOG.json from the PR body')
    sub.add_parser('generate-md', help='Generate CHANGELOG.md from CHANGELOG.json')

    p_export = sub.add_parser('export', help='Export release notes for a specific version')
    p_export.add_argument('--version', required=True, help='Version number')
    p_export.add_argument('--output', help='Output file path (stdout if omitted)')

    p_classify_bump = sub.add_parser(
        'classify-bump', help='Decide the semver bump (major/minor/patch) from a commit list')
    p_classify_bump.add_argument(
        '--commits-file', required=True, help='File of commit subjects (one per line)')

    args = parser.parse_args(argv)

    if args.command == 'update-from-summary':
        return cmd_update_from_summary()
    if args.command == 'generate-md':
        return cmd_generate_md()
    if args.command == 'export':
        return cmd_export_release_notes(args.version, args.output)
    if args.command == 'classify-bump':
        return cmd_classify_bump(args.commits_file)
    return 2


if __name__ == '__main__':
    sys.exit(main())
