"""auth: save or remove the login kept in the OS keychain."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.login import clear_login, save_login


def _add_arguments(parser) -> None:
    parser.add_argument("action", choices=("set", "clear"))


COMMAND = CommandSpec(
    name="auth",
    summary="Save or remove the login (set asks in the terminal)",
    run=lambda arguments: save_login() if arguments.action == "set" else clear_login(),
    add_arguments=_add_arguments,
    is_system_independent=True,
)
