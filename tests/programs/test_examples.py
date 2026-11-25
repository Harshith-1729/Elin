"""Every example program must still produce the output recorded beside it.

An ``examples/**/name.elin`` may have a ``name.in`` (lines fed to ``in()``)
and must have a ``name.out`` holding everything the program writes.
"""

from pathlib import Path

import pytest

from elin.interpreter import Interpreter
from elin.parser import parse
from elin.runtime import ScriptedIO

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
PROGRAMS = sorted(EXAMPLES.rglob("*.elin"))


def ident(path: Path) -> str:
    return str(path.relative_to(EXAMPLES).with_suffix(""))


def test_the_examples_are_there():
    assert PROGRAMS, f"no example programs found under {EXAMPLES}"


@pytest.mark.parametrize("program", PROGRAMS, ids=ident)
def test_example_produces_its_recorded_output(program: Path):
    expected = program.with_suffix(".out")
    assert expected.exists(), f"{program.name} has no recorded .out file"

    input_file = program.with_suffix(".in")
    inputs = input_file.read_text().splitlines() if input_file.exists() else []

    io = ScriptedIO(inputs=inputs)
    Interpreter(io, statement_limit=200_000).run(
        parse(program.read_text(), str(program))
    )
    assert io.text == expected.read_text()


@pytest.mark.parametrize("program", PROGRAMS, ids=ident)
def test_example_reads_cleanly(program: Path):
    parse(program.read_text(), str(program))


def test_the_handbooks_complete_example():
    """Section 27 of the handbook, run exactly as written."""
    program = """
use math

type Person:
    name: string
    age: integer

    function greet():
        out("Hello, " + name)

function average(numbers) gives decimal:
    total = 0
    for each number in numbers:
        total = total + number
    give total / numbers.length()

person = Person()
person.name = in("What is your name? ")
person.age = integer(in("What is your age? "))
person.greet()

if person.age >= 18:
    out("Adult")
else:
    out("Minor")

numbers = [3, 5, 8, 10]
for each number in numbers:
    if number is divisible by 2:
        out(number)

out(average(numbers))
"""
    io = ScriptedIO(inputs=["Alex", "16"])
    Interpreter(io, statement_limit=200_000).run(parse(program))
    assert io.lines == [
        "What is your name? What is your age? Hello, Alex",
        "Minor",
        "8",
        "10",
        "6.5",
    ]
