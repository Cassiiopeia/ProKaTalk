"""Environment diagnosis: run the OS probe and turn failed checks into a ready/not-ready verdict."""

import subprocess

from pro_katalk.core.command_result import CommandResult
from pro_katalk.platform.platform_selection import select_environment_probe

# Facts about what needs what, so an agent does not blame the wrong thing
DOCTOR_HINTS = [
    "ready means this computer's prerequisites are met, not that every feature works here; run pro-katalk features for that",
    "Reading chats needs the database file and sqlcipher3 only; KakaoTalk may be closed or logged out",
    "Sending and screen control need KakaoTalk running, logged in, and the Accessibility permission",
    "The Accessibility permission belongs to the app that runs this command (terminal or agent app), not to pro-katalk",
    "Windows checks list candidate folders only; where Windows KakaoTalk keeps chats is not verified yet",
]


def diagnose_environment(should_open_settings: bool = False) -> CommandResult:
    probe = select_environment_probe()
    checks = probe.run_checks()
    failed_checks = [check for check in checks if not check.is_ok]
    # Only the user can flip a permission switch; this just puts the right screen in front of them
    if should_open_settings:
        for check in failed_checks:
            if check.settings_url:
                subprocess.run(["open", check.settings_url], check=False)
    return CommandResult(
        is_ok=not failed_checks,
        code="ready" if not failed_checks else "not_ready",
        summary=(
            "Everything this computer needs is in place"
            if not failed_checks
            else f"{len(failed_checks)} of {len(checks)} checks failed"
        ),
        data={
            "platform": probe.platform_name,
            "checks": [
                {"name": check.name, "ok": check.is_ok, "detail": check.detail} for check in checks
            ],
            "permission_requests": [check.permission_request for check in failed_checks if check.permission_request],
        },
        next_steps=[check.next_step for check in failed_checks if check.next_step],
        hints=DOCTOR_HINTS,
    )
