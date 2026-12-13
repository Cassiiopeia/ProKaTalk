"""recover-account: find and save the Kakao user id; no login needed, takes about a minute."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.account_recovery import recover_and_save_account_id

COMMAND = CommandSpec(
    name="recover-account",
    summary="Find and save the Kakao user id so chats can be read without login",
    run=lambda arguments: recover_and_save_account_id(),
    feature_key="account_recovery",
)
