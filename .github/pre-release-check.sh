#!/usr/bin/env bash
# 릴리스 태그가 새 버전의 스킬·매니페스트를 담도록, 태그가 생기기 전에 release head 에 먼저 커밋 (#373)
# 버전 계산은 릴리스 워크플로와 같은 스크립트를 씀 (다르게 나와도 버전 맞춤 워크플로가 기본 브랜치를 다시 맞춤)
set -euo pipefail
SCRIPTS=.github/scripts
BASE_REF=main

git fetch --quiet origin "$BASE_REF"
COMMITS_FILE="$(mktemp)"
git log --pretty=%s "origin/${BASE_REF}..HEAD" > "$COMMITS_FILE"
BUMP="patch"
if [ "$(python3 "$SCRIPTS/version_manager.py" get-option semver_auto true)" = "true" ]; then
  BUMP="$(python3 "$SCRIPTS/changelog_manager.py" classify-bump --commits-file "$COMMITS_FILE" | tail -n 1)"
fi
rm "$COMMITS_FILE"
CURRENT="$(sed -nE 's/^version = "([^"]+)"/\1/p' pyproject.toml)"
NEXT="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from version_manager import increment_version; print(increment_version(sys.argv[2], sys.argv[3]))' "$SCRIPTS" "$CURRENT" "$BUMP")"

bash "$SCRIPTS/stamp_plugin_versions.sh" "$NEXT"
git add .claude-plugin .codex-plugin gemini-extension.json skills/pro-katalk/SKILL.md
if git diff --staged --quiet; then
  exit 0
fi
# [skip ci] 금지: release PR head 에 있으면 PR 을 다시 열어도 릴리스 워크플로가 돌지 않음 (GITHUB_TOKEN 푸시는 원래 워크플로를 깨우지 않음)
git -c user.name="GitHub Action" -c user.email="action@github.com" commit --quiet -m "Set plugin versions to $NEXT before the release tag"
git push --quiet origin "HEAD:${PRE_RELEASE_HEAD_REF:-develop}"
