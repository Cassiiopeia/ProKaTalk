"""The second step for a setting change that loosens safety: show it, then apply it with a one-time token."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token

PURPOSE = "config"


def check_loosening(change: dict, confirm_token: str | None) -> CommandResult | None:
    """None means the user approved this exact change and it can be written."""
    if confirm_token is not None:
        if claim_token(PURPOSE, confirm_token, change):
            return None
        raise ProKaTalkError(
            "confirmation_invalid",
            "The confirmation is unknown, used, expired or for another change; nothing was changed",
            ["Run the command without --confirm, show the user the change and ask again"],
        )
    token = issue_token(PURPOSE, change)
    return CommandResult(
        is_ok=False,
        code="change_confirmation_required",
        summary="Nothing was changed: this loosens a safety setting, so the user has to confirm it",
        data={"change": change, "confirm_token": token, "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS},
        next_steps=[
            "Show the user what changes, and wait for their yes",
            f"Then run the same command with --confirm {token}",
        ],
        hints=["Only do this because the user explicitly asked for this change, never to get a send through"],
    )
