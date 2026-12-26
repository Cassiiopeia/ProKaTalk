#!/usr/bin/env bash
# 버전 1개 > 플러그인 매니페스트와 스킬의 버전 줄 (#373: 태그 전 검사와 버전 맞춤 워크플로의 공통 원본)
set -euo pipefail
VERSION="$1"
SKILL=skills/pro-katalk/SKILL.md

set_version() {  # file, jq filter
  [ -f "$1" ] || { echo "skip: $1 not found"; return 0; }
  jq --arg v "$VERSION" "$2" "$1" > "$1.tmp" && mv "$1.tmp" "$1"
  echo "synced: $1 -> $VERSION"
}
set_version .claude-plugin/plugin.json '.version = $v'
set_version .claude-plugin/marketplace.json '.plugins[].version = $v'
set_version .codex-plugin/plugin.json '.version = $v'
set_version gemini-extension.json '.version = $v'
# 스킬은 이 버전의 CLI 를 그대로 설치 (줄이 없으면 실패)
sed -i.bak -E "s/^Skill version: \`[^\`]*\`/Skill version: \`$VERSION\`/" "$SKILL" && rm "$SKILL.bak"
grep -qF "Skill version: \`$VERSION\`" "$SKILL" || { echo "::error::No 'Skill version' line in $SKILL"; exit 1; }
