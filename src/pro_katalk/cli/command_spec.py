"""Command spec: what a command module must expose as COMMAND to be registered."""

import argparse
from collections.abc import Callable
from dataclasses import dataclass

from pro_katalk.core.command_result import CommandResult


@dataclass(frozen=True)
class CommandSpec:
    name: str  # the word typed after pro-katalk
    summary: str  # one line shown in --help
    run: Callable[[argparse.Namespace], CommandResult]
    add_arguments: Callable[[argparse.ArgumentParser], None] = lambda parser: None
    feature_key: str = ""  # the catalog feature this belongs to; empty when a feature's own command has this name
    is_system_independent: bool = False  # True when it never touches KakaoTalk, so it works wherever Python does
