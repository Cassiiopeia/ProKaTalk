"""Feature listing: the catalog as a command result for agents and as the markdown tables in the READMEs."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.feature_catalog import FEATURES, STATUS_WORKS
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name

ENGLISH = "en"
KOREAN = "ko"

# README 표 칸: 실제 기기에서 확인한 것만 표시, 나머지 상태는 `features` 명령이 알려 줌
WORKS_MARK = "✅"
NOT_COVERED_MARK = "—"
TABLE_HEADERS = {ENGLISH: "| Feature | macOS | Windows |", KOREAN: "| 기능 | macOS | Windows |"}


def list_features() -> CommandResult:
    platform_name = current_platform_name()
    usable_feature_count = sum(
        1 for feature in FEATURES if feature.command and feature.status_by_platform.get(platform_name) == STATUS_WORKS
    )
    return CommandResult(
        is_ok=True,
        code="features_listed",
        summary=f"{len(FEATURES)} features, {usable_feature_count} usable on {platform_name}",
        data={
            "platform": platform_name,
            "features": [
                {"key": feature.key, "summary": feature.summary, "command": feature.command, "status": feature.status_by_platform}
                for feature in FEATURES
            ],
        },
        next_steps=["pro-katalk doctor"],
        hints=[
            "status works = ran on a real machine of that OS; unverified = code exists but never ran there",
            "A feature with an empty command is not available yet; do not promise it to the user",
        ],
    )


def render_features_markdown(language: str) -> str:
    """README 기능 표: 한 OS 에서라도 동작하는 기능만, 칸은 동작 여부"""
    rows = [TABLE_HEADERS[language], "|---|---|---|"]
    for feature in FEATURES:
        statuses = [feature.status_by_platform[name] for name in (PLATFORM_MACOS, PLATFORM_WINDOWS)]
        if STATUS_WORKS not in statuses:
            continue
        summary = feature.summary_korean if language == KOREAN else feature.summary
        title = f"`{feature.command}`: {summary}" if feature.command else summary
        marks = " | ".join(WORKS_MARK if status == STATUS_WORKS else NOT_COVERED_MARK for status in statuses)
        rows.append(f"| {title} | {marks} |")
    return "\n".join(rows)
