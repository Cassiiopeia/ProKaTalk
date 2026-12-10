"""Command result: the single JSON shape every command prints (ok, code, summary, data, next)."""

from dataclasses import dataclass, field
from typing import Any

# Process exit codes: 0 success, 1 failure the caller can act on, 2 wrong usage
EXIT_CODE_SUCCESS = 0
EXIT_CODE_FAILURE = 1
EXIT_CODE_USAGE_ERROR = 2


@dataclass(frozen=True)
class CommandResult:
    is_ok: bool
    code: str  # machine-readable branch key, decide on this and not on the summary text
    summary: str  # one human sentence
    data: dict[str, Any] = field(default_factory=dict)
    next_steps: list[str] = field(default_factory=list)  # commands or actions to run next
    hints: list[str] = field(default_factory=list)  # facts an agent would otherwise guess wrong

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "ok": self.is_ok,
            "code": self.code,
            "summary": self.summary,
            "data": self.data,
            "next": self.next_steps,
            "hints": self.hints,
        }

    @property
    def exit_code(self) -> int:
        return EXIT_CODE_SUCCESS if self.is_ok else EXIT_CODE_FAILURE
