"""Feature listing: turn the catalog into a command result an agent can read."""

import sys

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.feature_catalog import FEATURES, STATUS_WORKS


def list_features() -> CommandResult:
    current_platform = "macos" if sys.platform == "darwin" else "windows" if sys.platform == "win32" else sys.platform
    features = [
        {
            "key": feature.key,
            "summary": feature.summary,
            "command": feature.command,
            "macos": feature.macos_status,
            "windows": feature.windows_status,
        }
        for feature in FEATURES
    ]
    usable_command_count = sum(
        1 for feature in FEATURES if feature.command and getattr(feature, f"{current_platform}_status", "") == STATUS_WORKS
    )
    return CommandResult(
        is_ok=True,
        code="features_listed",
        summary=f"{len(FEATURES)} features, {usable_command_count} usable on {current_platform}",
        data={"platform": current_platform, "features": features},
        next_steps=["pro-katalk doctor"],
        hints=[
            "status works = ran on a real machine of that OS; unverified = code exists but never ran there",
            "A feature with an empty command is not available yet; do not promise it to the user",
        ],
    )
