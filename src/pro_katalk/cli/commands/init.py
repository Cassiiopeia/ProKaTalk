"""init: first-time setup of ~/.pro-katalk, then the same checks as doctor."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.home_initialization import initialize_home


def _add_arguments(parser) -> None:
    parser.add_argument("--dry-run", action="store_true", help="Show what would be created without writing anything")


COMMAND = CommandSpec(
    name="init",
    summary="First-time setup: create ~/.pro-katalk and check this computer",
    run=lambda arguments: initialize_home(is_dry_run=arguments.dry_run),
    add_arguments=_add_arguments,
)
