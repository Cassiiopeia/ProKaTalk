"""auth: save, list or remove the logins kept in the OS keychain."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.login import clear_login, list_logins, remove_login, save_login


def _add_arguments(parser) -> None:
    parser.add_argument("action", choices=("set", "list", "remove", "clear"))
    parser.add_argument("name", nargs="?", help="short name of the account")
    parser.add_argument("--confirm", metavar="TOKEN", help="remove, clear: token from the preview, after the user said yes")


def _run(arguments) -> CommandResult:
    if arguments.action == "set":
        return save_login(arguments.name)
    if arguments.action == "list":
        return list_logins()
    if arguments.action == "remove":
        if arguments.name is None:
            raise ProKaTalkError("login_name_needed", "Say which one; nothing was changed", ["pro-katalk auth list"])
        return remove_login(arguments.name, arguments.confirm)
    # clear removes every one: a name given with it was meant for remove
    if arguments.name is not None:
        raise ProKaTalkError(
            "login_name_not_used", "clear removes every saved login; nothing was changed",
            [f"pro-katalk auth remove {arguments.name}"])
    return clear_login(arguments.confirm)


COMMAND = CommandSpec(
    name="auth",
    summary="Save, list or remove logins (set asks in the terminal)",
    run=_run,
    add_arguments=_add_arguments,
    is_system_independent=True,
)
