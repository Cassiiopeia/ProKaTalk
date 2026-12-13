"""Feature listing: the catalog as a command result for agents and as the markdown tables in the READMEs."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.feature_catalog import FEATURES, STATUS_PLANNED, STATUS_RESEARCHING, STATUS_UNVERIFIED, STATUS_WORKS
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name

ENGLISH = "en"
KOREAN = "ko"

STATUS_LABELS = {
    ENGLISH: {
        STATUS_WORKS: "works",
        STATUS_UNVERIFIED: "not yet run",
        STATUS_PLANNED: "planned",
        STATUS_RESEARCHING: "researching",
    },
    KOREAN: {
        STATUS_WORKS: "동작",
        STATUS_UNVERIFIED: "아직 실행 안 해 봄",
        STATUS_PLANNED: "계획",
        STATUS_RESEARCHING: "조사 중",
    },
}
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
    labels = STATUS_LABELS[language]
    rows = [TABLE_HEADERS[language], "|---|---|---|"]
    for feature in FEATURES:
        summary = feature.summary_korean if language == KOREAN else feature.summary
        title = f"`{feature.command}`: {summary}" if feature.command else summary
        macos_label = labels[feature.status_by_platform[PLATFORM_MACOS]]
        windows_label = labels[feature.status_by_platform[PLATFORM_WINDOWS]]
        rows.append(f"| {title} | {macos_label} | {windows_label} |")
    return "\n".join(rows)
