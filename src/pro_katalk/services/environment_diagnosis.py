"""Environment diagnosis: run the OS probe and turn failed checks into a ready/not-ready verdict."""

import subprocess

from pro_katalk.core.command_result import CommandResult
from pro_katalk.platform.platform_selection import select_environment_probe

# Facts that hold on every system; each system's own facts live in its probe
SHARED_DOCTOR_HINTS = [
    "ready means this computer's prerequisites are met, not that every feature works here; run pro-katalk features for that",
    "Sending and screen control need KakaoTalk running and logged in; a closed KakaoTalk does not make ready into not_ready",
]


def diagnose_environment(should_open_settings: bool = False) -> CommandResult:
    probe = select_environment_probe()
    checks = probe.run_checks()
    failed_checks = [check for check in checks if not check.is_ok]
    # A closed KakaoTalk is a state to change when sending, not something this computer lacks
    missing_checks = [check for check in failed_checks if check.is_required]
    # Only the user can flip a permission switch; this just puts the right screen in front of them
    if should_open_settings:
        for check in failed_checks:
            if check.settings_url:
                subprocess.run(["open", check.settings_url], check=False)
    return CommandResult(
        is_ok=not missing_checks,
        code="ready" if not missing_checks else "not_ready",
        summary=(
            f"{len(missing_checks)} of {len(checks)} checks failed"
            if missing_checks
            else "Everything this computer needs is in place"
            if not failed_checks
            else "Everything this computer needs is in place; see the checks that are not ok before sending"
        ),
        data={
            "platform": probe.platform_name,
            "checks": [
                {"name": check.name, "ok": check.is_ok, "detail": check.detail} for check in checks
            ],
            "permission_requests": [check.permission_request for check in failed_checks if check.permission_request],
        },
        next_steps=[check.next_step for check in failed_checks if check.next_step],
        hints=[*SHARED_DOCTOR_HINTS, *probe.hints],
    )
