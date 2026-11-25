"""Shared test helpers."""

from __future__ import annotations

import textwrap

import pytest

from elin.errors import ElinError
from elin.interpreter import Interpreter
from elin.parser import parse
from elin.runtime import ScriptedIO


def source(text: str) -> str:
    """Let a test write a program as an indented triple-quoted string."""
    return textwrap.dedent(text).strip("\n")


def run(program: str, inputs: list[str] | None = None) -> list[str]:
    """Run *program* and return the lines it wrote."""
    io = ScriptedIO(inputs=list(inputs or []))
    Interpreter(io, statement_limit=200_000).run(parse(source(program)))
    return io.lines


def run_one(program: str, inputs: list[str] | None = None) -> str:
    lines = run(program, inputs)
    assert len(lines) == 1, f"expected one line of output, got {lines!r}"
    return lines[0]


def expr(expression: str) -> str:
    """Evaluate a bare expression by writing it out."""
    return run_one(f"out({expression})")


def variables(program: str, inputs: list[str] | None = None) -> dict:
    io = ScriptedIO(inputs=list(inputs or []))
    interpreter = Interpreter(io, statement_limit=200_000)
    interpreter.run(parse(source(program)))
    return dict(interpreter.globals.local_items())


def fails(program: str, inputs: list[str] | None = None) -> ElinError:
    """Run *program*, assert it fails, and return the error."""
    with pytest.raises(ElinError) as caught:
        run(program, inputs)
    return caught.value
