"""Modules reachable with ``use``.

    use math
    out(math.pi)
    out(math.sqrt(25))

The handbook fixes ``math.pi`` and ``math.sqrt``; the rest of the module is a
proposal, kept to single English words so it reads like the rest of Elin.
"""

from __future__ import annotations

import math as _math
import random as _random
from typing import Any

from .errors import ElinTypeError, ElinValueError
from .runtime import ElinArray, Module, NativeFunction, a, type_name


def _number(value: Any, function: str, position: str = "value") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ElinTypeError(
            f"The {position} given to {function} has to be a number, but it is "
            f"{a(type_name(value))}.",
            hint="Use integer(...) or decimal(...) to convert it.",
        )
    return value


def _sqrt(value: Any) -> float:
    number = _number(value, "math.sqrt()")
    if number < 0:
        raise ElinValueError(
            f"math.sqrt() cannot take the square root of {number}, "
            "because it is below zero."
        )
    return _math.sqrt(number)


def _abs(value: Any) -> Any:
    return abs(_number(value, "math.abs()"))


def _round(value: Any, *places: Any) -> Any:
    number = _number(value, "math.round()")
    if not places:
        return int(_math.floor(number + 0.5)) if number >= 0 else int(_math.ceil(number - 0.5))
    digits = places[0]
    if isinstance(digits, bool) or not isinstance(digits, int):
        raise ElinTypeError("The number of decimal places has to be a whole number.")
    return round(float(number), digits)


def _floor(value: Any) -> int:
    return _math.floor(_number(value, "math.floor()"))


def _ceiling(value: Any) -> int:
    return _math.ceil(_number(value, "math.ceiling()"))


def _power(base: Any, exponent: Any) -> Any:
    left = _number(base, "math.power()", "first value")
    right = _number(exponent, "math.power()", "second value")
    result = left ** right
    if isinstance(result, complex):
        raise ElinValueError("math.power() cannot raise a negative number to that power.")
    return result


def _smallest(collection: Any) -> Any:
    return _extreme(collection, min, "math.smallest()")


def _largest(collection: Any) -> Any:
    return _extreme(collection, max, "math.largest()")


def _extreme(collection: Any, pick, function: str) -> Any:
    if not isinstance(collection, ElinArray):
        raise ElinTypeError(
            f"{function} works on an array, but it was given {a(type_name(collection))}.",
            hint=f"For example:  {function[:-2]}([3, 9, 2])",
        )
    if not len(collection):
        raise ElinValueError(f"{function} cannot work on an empty array.")
    for item in collection:
        _number(item, function, "array")
    return pick(collection.items)


def _random() -> float:
    return _random.random()


def _random_between(low: Any, high: Any) -> int:
    first = _number(low, "math.random_between()", "first value")
    second = _number(high, "math.random_between()", "second value")
    if isinstance(first, float) or isinstance(second, float):
        raise ElinTypeError(
            "math.random_between() works with whole numbers.",
            hint="Use integer(...) to convert them.",
        )
    if first > second:
        raise ElinValueError(
            f"math.random_between({first}, {second}) has its values the wrong way round."
        )
    return _random.randint(int(first), int(second))


def _native(name: str, params: tuple[str, ...], call, min_args: int, max_args) -> NativeFunction:
    return NativeFunction(f"math.{name}", params, call, min_args, max_args)


MATH = Module(
    "math",
    {
        "pi": _math.pi,
        "e": _math.e,
        "sqrt": _native("sqrt", ("value",), _sqrt, 1, 1),
        "abs": _native("abs", ("value",), _abs, 1, 1),
        "round": _native("round", ("value", "places"), _round, 1, 2),
        "floor": _native("floor", ("value",), _floor, 1, 1),
        "ceiling": _native("ceiling", ("value",), _ceiling, 1, 1),
        "power": _native("power", ("base", "exponent"), _power, 2, 2),
        "smallest": _native("smallest", ("numbers",), _smallest, 1, 1),
        "largest": _native("largest", ("numbers",), _largest, 1, 1),
        "random": _native("random", (), _random, 0, 0),
        "random_between": _native("random_between", ("low", "high"), _random_between, 2, 2),
    },
)

MODULES: dict[str, Module] = {"math": MATH}


def lookup(name: str) -> Module | None:
    return MODULES.get(name)
