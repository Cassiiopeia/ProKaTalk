"""login: log in with a saved login, only when the app shows the login screen."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.login import log_in


def _add_arguments(parser) -> None:
    parser.add_argument("name", nargs="?", help="which saved login, when there are several")


COMMAND = CommandSpec(
    name="login", summary="Log in again when logged out", run=lambda arguments: log_in(name=arguments.name),
    add_arguments=_add_arguments)
