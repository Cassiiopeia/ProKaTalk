"""Entry point: parse the command, run it, print one JSON object, exit with a meaningful code."""

import argparse
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import NoReturn

from pro_katalk.cli.command_discovery import discover_commands
from pro_katalk.core.brief_output import shorten
from pro_katalk.core.command_result import EXIT_CODE_USAGE_ERROR, CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.feature_catalog import find_feature_for_command, is_unavailable_on
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.automatic_login import with_login_note

PACKAGE_NAME = "pro-katalk"


def _installed_version() -> str:
    try:
        return version(PACKAGE_NAME)
    except PackageNotFoundError:
        return "unknown"


def _help_summary(command, platform_name: str) -> str:
    if command.is_system_independent:
        return command.summary
    # The mark comes from the feature catalog, so a status change there changes --help without another edit
    feature = find_feature_for_command(command.name, command.feature_key)
    if feature and is_unavailable_on(feature, platform_name):
        return f"{command.summary} (not available on {platform_name} yet)"
    return command.summary


class _UsageError(Exception):
    def __init__(self, message: str, usage: str) -> None:
        super().__init__(message)
        self.message = message
        self.usage = usage


class _JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message, self.format_usage().strip())


def _build_parser(available_commands) -> argparse.ArgumentParser:
    parser = _JsonArgumentParser(prog=PACKAGE_NAME, description="Read and drive the KakaoTalk desktop app")
    parser.add_argument("--version", action="version", version=f"{PACKAGE_NAME} {_installed_version()}")
    subparsers = parser.add_subparsers(dest="command_name", required=True, parser_class=_JsonArgumentParser)
    platform_name = current_platform_name()
    for command in available_commands.values():
        command_parser = subparsers.add_parser(command.name, help=_help_summary(command, platform_name))
        command.add_arguments(command_parser)
        command_parser.add_argument(
            "--brief", action="store_true", help="short answer: one line per message or room, no empty values"
        )
    return parser


def _run_command(command, arguments: argparse.Namespace) -> CommandResult:
    try:
        return command.run(arguments)
    except ProKaTalkError as error:
        return error.to_command_result()
    except Exception as error:
        # An agent must always get the envelope; the type name only, because messages may hold chat content
        return ProKaTalkError(
            "unexpected_error",
            f"The command stopped unexpectedly ({type(error).__name__}); check the chat before sending again",
            ["pro-katalk doctor", "If it repeats, report the command and this code at the project issues page"],
        ).to_command_result()


def _write_result(result: CommandResult, is_brief: bool = False) -> None:
    # ensure_ascii=False keeps Korean chat and room names readable for people and agents
    # A piped Windows console defaults to a legacy code page that cannot hold emoji
    sys.stdout.reconfigure(encoding="utf-8")
    if is_brief:
        # 한 줄에 항목 하나: 들여쓰기 없이도 읽히도록 목록 항목 사이만 줄바꿈
        text = json.dumps({**result.to_json_dict(), "data": shorten(result.data)}, ensure_ascii=False, separators=(",\n", ":"))
    else:
        text = json.dumps(result.to_json_dict(), ensure_ascii=False, indent=2)
    sys.stdout.write(text + "\n")


def main(argv: list[str] | None = None) -> int:
    available_commands = discover_commands()
    parser = _build_parser(available_commands)
    given_arguments = sys.argv[1:] if argv is None else argv
    if not given_arguments:
        # 처음 온 사람이 가장 먼저 치는 형태: 명령 목록 대신 시작 순서를 안내 (#173)
        _write_result(ProKaTalkError(
            "usage_error", "Give a command. To start, set up and check this computer with init",
            ["pro-katalk init", "pro-katalk features", "pro-katalk --help"],
        ).to_command_result())
        return EXIT_CODE_USAGE_ERROR
    try:
        arguments = parser.parse_args(argv)
    except _UsageError as usage_error:
        result = ProKaTalkError("usage_error", usage_error.message, [usage_error.usage]).to_command_result()
        _write_result(result)
        return EXIT_CODE_USAGE_ERROR
    except SystemExit as usage_exit:
        return usage_exit.code if isinstance(usage_exit.code, int) else EXIT_CODE_USAGE_ERROR
    result = with_login_note(_run_command(available_commands[arguments.command_name], arguments))
    _write_result(result, arguments.brief)
    if result.after_output:
        sys.stdout.flush()
        result.after_output()
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
