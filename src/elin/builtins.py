"""The functions every Elin program can use without importing anything.

    out(...)        write a line
    in()            read a line of text
    integer(x)      convert to a whole number
    decimal(x)      convert to a decimal
    string(x)       convert to text
    boolean(x)      convert to true or false

Everything else lives in a module and is reached with ``use``.
"""

from __future__ import annotations

from typing import Any

from .errors import ElinTypeError, ElinValueError
from .runtime import (
    ElinArray,
    IOHandler,
    NativeFunction,
    a,
    to_display,
    type_name,
)


def make_globals(io: IOHandler) -> dict[str, NativeFunction]:
    """Build the global functions, bound to one input/output handler."""

    def _out(*values: Any) -> None:
        io.write(" ".join(to_display(value) for value in values) + "\n")

    def _in(*prompt: Any) -> str:
        if prompt:
            if not isinstance(prompt[0], str):
                raise ElinTypeError(
                    f"The prompt for in(...) has to be text, but this is "
                    f"{a(type_name(prompt[0]))}.",
                    hint="Use string(...) to turn it into text.",
                )
            io.write(prompt[0])
        return io.read_line()

    return {
        "out": NativeFunction("out", ("value", "..."), _out, 0, None, gives_value=False),
        "in": NativeFunction("in", ("prompt",), _in, 0, 1),
        "integer": NativeFunction("integer", ("value",), _integer, 1, 1),
        "decimal": NativeFunction("decimal", ("value",), _decimal, 1, 1),
        "string": NativeFunction("string", ("value",), _string, 1, 1),
        "boolean": NativeFunction("boolean", ("value",), _boolean, 1, 1),
    }


def _integer(value: Any) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)  # towards zero, so integer(4.9) is 4
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            try:
                # "3.9" is a number, just not a whole one.
                return int(float(text))
            except ValueError:
                raise ElinValueError(
                    f'integer(...) cannot read a number out of "{value}".',
                    hint="Check what was typed, or handle it with try / catch.",
                )
    raise ElinTypeError(
        f"integer(...) cannot convert {a(type_name(value))}.",
        hint="It converts text and decimals.",
    )


def _decimal(value: Any) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            raise ElinValueError(
                f'decimal(...) cannot read a number out of "{value}".',
                hint="Check what was typed, or handle it with try / catch.",
            )
    raise ElinTypeError(
        f"decimal(...) cannot convert {a(type_name(value))}.",
        hint="It converts text and whole numbers.",
    )


def _string(value: Any) -> str:
    return to_display(value)


def _boolean(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "yes"):
            return True
        if text in ("false", "no"):
            return False
        raise ElinValueError(
            f'boolean(...) cannot read true or false out of "{value}".',
            hint='It understands "true" and "false".',
        )
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, ElinArray):
        return len(value) > 0
    raise ElinTypeError(f"boolean(...) cannot convert {a(type_name(value))}.")
