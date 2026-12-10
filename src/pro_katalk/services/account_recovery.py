"""Find the Kakao user id once and save it, so chat reading needs no login afterwards."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.platform.platform_selection import select_account_id_recovery_provider


def recover_and_save_account_id() -> CommandResult:
    saved_path = select_account_id_recovery_provider().recover_and_save_account_id()
    return CommandResult(
        is_ok=True,
        code="account_id_saved",
        summary="Kakao user id recovered and saved (owner-only file)",
        data={"saved_to": str(saved_path)},
        next_steps=["pro-katalk chats"],
    )
