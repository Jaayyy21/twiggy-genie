from collections.abc import Mapping, Sequence
from typing import Any


class AppError(Exception):
    """A business failure the caller can act on. REST and MCP both show the same fields."""

    def __init__(
        self,
        code: str,
        message: str,
        next_step: str,
        http_status: int = 409,
        details: dict[str, str | int] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step
        self.http_status = http_status
        self.details = details or {}

    def as_dict(self) -> dict[str, str | int]:
        return {
            "code": self.code,
            "message": self.message,
            "next_step": self.next_step,
            **self.details,
        }


def unusable_text() -> AppError:
    """For a DataError: Postgres refused a value before it ran the query."""
    return AppError(
        "INVALID_INPUT",
        "The text has a character that cannot be stored, such as a null character.",
        "Remove it and try again.",
        http_status=422,
    )


def invalid_input(problems: Sequence[Mapping[str, Any]]) -> AppError:
    """Names the wrong fields. The values are left out, because they may be passwords."""
    text = "; ".join(
        f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}"
        for problem in problems
    )
    return AppError("INVALID_INPUT", text, "Fix these fields and try again.", http_status=422)
