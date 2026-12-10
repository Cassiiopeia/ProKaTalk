"""doctor: read-only check of what works on this computer, and what to run when something does not."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.environment_diagnosis import diagnose_environment

COMMAND = CommandSpec(
    name="doctor",
    summary="Check this computer read-only and say what is missing",
    run=lambda arguments: diagnose_environment(),
)
