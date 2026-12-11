"""doctor: read-only check of what works on this computer and what to run next."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.environment_diagnosis import diagnose_environment


def _add_arguments(parser) -> None:
    parser.add_argument("--open-settings", action="store_true", help="open the settings screen for a missing permission")


COMMAND = CommandSpec(
    name="doctor",
    summary="Check what is missing on this computer",
    run=lambda arguments: diagnose_environment(arguments.open_settings),
    add_arguments=_add_arguments,
)
