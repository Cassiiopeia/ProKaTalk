"""Errors that carry a machine-readable code and what to do next, so an agent can recover."""

from pro_katalk.core.command_result import CommandResult


class ProKaTalkError(Exception):
    def __init__(self, code: str, summary: str, next_steps: list[str] | None = None, data: dict | None = None):
        super().__init__(summary)
        self.code = code
        self.summary = summary
        self.next_steps = next_steps or []
        self.data = data or {}

    def to_command_result(self) -> CommandResult:
        return CommandResult(
            is_ok=False,
            code=self.code,
            summary=self.summary,
            data=self.data,
            next_steps=self.next_steps,
        )
