"""Command discovery: every module in cli/commands that exposes COMMAND is a command, no list to edit."""

import importlib
import pkgutil

from pro_katalk.cli import commands
from pro_katalk.cli.command_spec import CommandSpec


def discover_commands() -> dict[str, CommandSpec]:
    discovered: dict[str, CommandSpec] = {}
    for module_info in pkgutil.iter_modules(commands.__path__):
        module = importlib.import_module(f"{commands.__name__}.{module_info.name}")
        command = getattr(module, "COMMAND", None)
        if isinstance(command, CommandSpec):
            discovered[command.name] = command
    return dict(sorted(discovered.items()))
