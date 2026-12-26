"""Command result: the single JSON shape every command prints (ok, code, summary, data, next)."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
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
    # Run once the answer is printed: what must not count as done while the process can still be cut off
    after_output: Callable[[], None] | None = field(default=None, compare=False)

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


def ask_one_more(limit: int) -> int:
    """One more than asked for, to tell a list that was cut from one that ends there; 0 or less stays all"""
    return limit + 1 if limit > 0 else limit


def cut_to_limit(items: list, limit: int) -> tuple[list, bool]:
    """(at most limit items, whether some were left out)"""
    if limit > 0 and len(items) > limit:
        return items[:limit], True
    return items, False


def say_if_cut(result: CommandResult, is_cut: bool) -> CommandResult:
    if not is_cut:
        return result
    return replace(
        result,
        summary=f"{result.summary}; there are more (--limit 0 for all)",
        data={**result.data, "has_more": True},
        hints=[*result.hints, "The list was cut at --limit: never tell the user this is all of them"],
    )
