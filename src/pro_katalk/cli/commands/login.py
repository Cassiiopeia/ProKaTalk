"""login: log in with the saved login, only when the app shows the login screen."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.login import log_in

COMMAND = CommandSpec(name="login", summary="Log in again when logged out", run=lambda arguments: log_in())
