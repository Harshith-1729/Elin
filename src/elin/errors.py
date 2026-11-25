"""Errors, and the diagnostics that show them to a beginner.

Runtime errors carry a *name* — ValueError, IndexError and so on — because
Elin programs can catch them::

    try:
        number = integer(in())
    catch ValueError:
        out("Please enter a valid number.")

Syntax errors happen before the program starts, so they can never be caught.
"""

from __future__ import annotations

from typing import Optional


class ElinError(Exception):
    """Base class for everything reported to the user.

    ``error_name`` is what a ``catch`` clause writes.
    """

    error_name = "Error"

    def __init__(
        self,
        message: str,
        line: Optional[int] = None,
        col: Optional[int] = None,
        length: int = 1,
        hint: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col
        self.length = max(1, length)
        self.hint = hint

    def __str__(self) -> str:  # pragma: no cover - trivial
        if self.line is None:
            return f"{self.error_name}: {self.message}"
        return f"{self.error_name} on line {self.line}: {self.message}"


class ElinSyntaxError(ElinError):
    """Raised while reading the program, so never catchable by try/catch."""

    error_name = "SyntaxError"


class ElinNameError(ElinError):
    error_name = "NameError"


class ElinTypeError(ElinError):
    error_name = "TypeError"


class ElinValueError(ElinError):
    error_name = "ValueError"


class ElinIndexError(ElinError):
    error_name = "IndexError"


class ElinZeroDivisionError(ElinError):
    error_name = "ZeroDivisionError"


class ElinRuntimeError(ElinError):
    error_name = "RuntimeError"


class ElinInputExhaustedError(ElinError):
    """The program asked for input and there is none left.

    Not listed in CATCHABLE: the program cannot supply the missing answer
    itself, so no catch clause (not even a bare ``catch:``) may handle it.
    """

    error_name = "InputExhaustedError"


#: The names a ``catch`` clause may use. "Error" catches everything.
CATCHABLE: dict[str, type[ElinError]] = {
    "Error": ElinError,
    "NameError": ElinNameError,
    "TypeError": ElinTypeError,
    "ValueError": ElinValueError,
    "IndexError": ElinIndexError,
    "ZeroDivisionError": ElinZeroDivisionError,
    "RuntimeError": ElinRuntimeError,
}


def format_error(error: ElinError, source: str = "", filename: str = "") -> str:
    """Render *error* against *source* as a multi-line diagnostic.

        Error (IndexError) on line 3 of program.elin:

            out(numbers[7])
                        ^

        Index 7 is outside the array, which has 4 items.
        Hint: valid indices run from 0 to 3.
    """
    where = error.error_name
    heading = f"Error ({where})"
    if error.line is not None:
        heading += f" on line {error.line}"
        if filename:
            heading += f" of {filename}"
    parts = [heading + ":", ""]

    snippet = _source_line(source, error.line)
    if snippet is not None:
        parts.append("    " + snippet.rstrip("\n"))
        if error.col is not None:
            prefix = "".join(
                "\t" if ch == "\t" else " " for ch in snippet[: max(0, error.col - 1)]
            )
            parts.append("    " + prefix + "^" * error.length)
        parts.append("")

    parts.append(error.message)
    if error.hint:
        parts.append(f"Hint: {error.hint}")
    return "\n".join(parts)


def _source_line(source: str, line: Optional[int]) -> Optional[str]:
    if not source or line is None or line < 1:
        return None
    lines = source.splitlines()
    if line > len(lines):
        return None
    return lines[line - 1]
