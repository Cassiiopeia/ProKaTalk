"""Feature listing: the catalog as a command result for agents (the README and site tables: site/feature_sections.py)."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.feature_catalog import FEATURES, STATUS_WORKS
from pro_katalk.platform.platform_selection import current_platform_name

ENGLISH = "en"
KOREAN = "ko"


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
