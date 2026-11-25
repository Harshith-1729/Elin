"""Modules reachable with ``use``.

    use math
    out(math.pi)
    out(math.sqrt(25))
    out(math.log(1000))

The handbook fixes ``math.pi`` and ``math.sqrt``; the rest is a proposal, kept
to plain English words so it reads like the rest of Elin.

One naming decision worth knowing: ``math.log(x)`` is the **base 10** logarithm,
the one written ``log`` in a maths lesson, and ``math.ln(x)`` is the natural
one. ``math.log(x, base)`` takes any base. Most programming languages make a
bare ``log`` mean the natural logarithm, so this differs on purpose — see
docs/decisions.md.
"""

from __future__ import annotations

import math as _math
import random as _random
from typing import Any

from .errors import ElinTypeError, ElinValueError, ElinZeroDivisionError
from .runtime import ElinArray, Module, NativeFunction, a, type_name


def _number(value: Any, function: str, position: str = "value") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ElinTypeError(
            f"The {position} given to {function} has to be a number, but it is "
            f"{a(type_name(value))}.",
            hint="Use integer(...) or decimal(...) to convert it.",
        )
    return value


def _whole(value: Any, function: str, position: str = "value") -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ElinTypeError(
            f"The {position} given to {function} has to be a whole number, but it is "
            f"{a(type_name(value))}.",
            hint="Use integer(...) to convert it.",
        )
    return value


# ------------------------------------------------------------ roots and powers


def _sqrt(value: Any) -> float:
    number = _number(value, "math.sqrt()")
    if number < 0:
        raise ElinValueError(
            f"math.sqrt() cannot take the square root of {number}, because it is "
            "below zero.",
            hint="Check the value first, or take the square root of math.abs(...).",
        )
    return _math.sqrt(number)


def _root(value: Any, degree: Any) -> float:
    number = _number(value, "math.root()")
    n = _number(degree, "math.root()", "second value")
    if n == 0:
        raise ElinValueError("math.root() cannot take the 0th root of anything.")
    if number < 0:
        whole = isinstance(n, int) or float(n).is_integer()
        if not (whole and int(n) % 2 == 1):
            raise ElinValueError(
                f"math.root({number}, {n}) has no answer, because only odd roots of "
                "a negative number exist.",
            )
        return -((-number) ** (1.0 / n))
    return number ** (1.0 / n)


def _power(base: Any, exponent: Any) -> Any:
    left = _number(base, "math.power()", "first value")
    right = _number(exponent, "math.power()", "second value")
    if left == 0 and right < 0:
        raise ElinZeroDivisionError(
            "math.power(0, ...) with a negative power would divide by zero."
        )
    result = left ** right
    if isinstance(result, complex):
        raise ElinValueError(
            f"math.power({left}, {right}) has no answer among ordinary numbers.",
            hint="A negative number raised to a fractional power is not a real number.",
        )
    return result


def _exp(value: Any) -> float:
    number = _number(value, "math.exp()")
    try:
        return _math.exp(number)
    except OverflowError:
        raise ElinValueError(f"math.exp({number}) is too large for Elin to hold.")


# ------------------------------------------------------------------ logarithms


def _check_log_input(number: float, function: str) -> None:
    if number == 0:
        raise ElinValueError(
            f"{function} has no answer for 0.",
            hint="A logarithm is only defined for numbers above zero.",
        )
    if number < 0:
        raise ElinValueError(
            f"{function} has no answer for {number}, because it is below zero.",
            hint="A logarithm is only defined for numbers above zero.",
        )


def _log(value: Any, *base: Any) -> float:
    """math.log(x) is base 10; math.log(x, b) is base b."""
    number = _number(value, "math.log()")
    _check_log_input(number, "math.log()")
    if not base:
        return _math.log10(number)
    which = _number(base[0], "math.log()", "base")
    if which <= 0:
        raise ElinValueError(
            f"math.log() cannot use {which} as a base, because a base has to be "
            "above zero."
        )
    if which == 1:
        raise ElinValueError(
            "math.log() cannot use 1 as a base, because every power of 1 is 1."
        )
    return _math.log(number, which)


def _ln(value: Any) -> float:
    number = _number(value, "math.ln()")
    _check_log_input(number, "math.ln()")
    return _math.log(number)


def _log2(value: Any) -> float:
    number = _number(value, "math.log2()")
    _check_log_input(number, "math.log2()")
    return _math.log2(number)


# ---------------------------------------------------------------- trigonometry


def _trig(function, name: str):
    def call(value: Any) -> float:
        number = _number(value, f"math.{name}()")
        result = function(number)
        if abs(result) > 1e15:  # tan of a right angle, in effect
            raise ElinValueError(
                f"math.{name}({number}) has no answer.",
                hint="The tangent of a quarter turn goes off to infinity.",
            )
        return result
    return call


def _inverse_trig(function, name: str):
    def call(value: Any) -> float:
        number = _number(value, f"math.{name}()")
        if not -1 <= number <= 1:
            raise ElinValueError(
                f"math.{name}({number}) has no answer, because it only works on "
                "numbers from -1 to 1.",
            )
        return function(number)
    return call


def _arctan(value: Any) -> float:
    return _math.atan(_number(value, "math.arctan()"))


def _arctan2(rise: Any, run: Any) -> float:
    y = _number(rise, "math.arctan2()", "first value")
    x = _number(run, "math.arctan2()", "second value")
    return _math.atan2(y, x)


def _degrees(value: Any) -> float:
    return _math.degrees(_number(value, "math.degrees()"))


def _radians(value: Any) -> float:
    return _math.radians(_number(value, "math.radians()"))


def _hypotenuse(first: Any, second: Any) -> float:
    a_side = _number(first, "math.hypotenuse()", "first side")
    b_side = _number(second, "math.hypotenuse()", "second side")
    return _math.hypot(a_side, b_side)


# ------------------------------------------------------------- whole numbers


def _factorial(value: Any) -> int:
    number = _whole(value, "math.factorial()")
    if number < 0:
        raise ElinValueError(
            f"math.factorial({number}) has no answer, because it is below zero."
        )
    if number > 2000:
        raise ElinValueError(
            f"math.factorial({number}) is far too large to work out.",
            hint="Factorials grow enormously; try a number below 2000.",
        )
    return _math.factorial(number)


def _gcd(first: Any, second: Any) -> int:
    return _math.gcd(
        _whole(first, "math.gcd()", "first value"),
        _whole(second, "math.gcd()", "second value"),
    )


def _lcm(first: Any, second: Any) -> int:
    left = _whole(first, "math.lcm()", "first value")
    right = _whole(second, "math.lcm()", "second value")
    if left == 0 or right == 0:
        return 0
    return abs(left * right) // _math.gcd(left, right)


# ------------------------------------------------------------------- rounding


def _abs(value: Any) -> Any:
    return abs(_number(value, "math.abs()"))


def _round(value: Any, *places: Any) -> Any:
    number = _number(value, "math.round()")
    if not places:
        # Half goes away from zero, which is what a maths lesson teaches.
        return int(_math.floor(number + 0.5)) if number >= 0 else int(
            _math.ceil(number - 0.5)
        )
    digits = _whole(places[0], "math.round()", "number of decimal places")
    if digits < 0:
        raise ElinValueError(
            f"math.round() cannot round to {digits} decimal places."
        )
    return round(float(number), digits)


def _floor(value: Any) -> int:
    return _math.floor(_number(value, "math.floor()"))


def _ceiling(value: Any) -> int:
    return _math.ceil(_number(value, "math.ceiling()"))


def _truncate(value: Any) -> int:
    return _math.trunc(_number(value, "math.truncate()"))


def _sign(value: Any) -> int:
    number = _number(value, "math.sign()")
    return 0 if number == 0 else (1 if number > 0 else -1)


# -------------------------------------------------------------- collections


def _gather(values: tuple[Any, ...], function: str) -> list[Any]:
    """Accept either one array or several numbers."""
    if len(values) == 1 and isinstance(values[0], ElinArray):
        items = list(values[0])
        if not items:
            raise ElinValueError(f"{function} cannot work on an empty array.")
    else:
        items = list(values)
        if not items:
            raise ElinValueError(f"{function} needs some numbers to work on.")
    for item in items:
        _number(item, function, "array")
    return items


def _smallest(*values: Any) -> Any:
    return min(_gather(values, "math.smallest()"))


def _largest(*values: Any) -> Any:
    return max(_gather(values, "math.largest()"))


def _total(*values: Any) -> Any:
    return sum(_gather(values, "math.total()"))


# ------------------------------------------------------------------- chance


def _chance() -> float:
    return _random.random()


def _random_between(low: Any, high: Any) -> int:
    first = _whole(low, "math.random_between()", "first value")
    second = _whole(high, "math.random_between()", "second value")
    if first > second:
        raise ElinValueError(
            f"math.random_between({first}, {second}) has its values the wrong way round."
        )
    return _random.randint(first, second)


def _native(name: str, params: tuple[str, ...], call, min_args: int,
            max_args) -> NativeFunction:
    return NativeFunction(f"math.{name}", params, call, min_args, max_args)


MATH = Module(
    "math",
    {
        # constants
        "pi": _math.pi,
        "e": _math.e,
        "tau": _math.tau,
        "infinity": _math.inf,

        # roots and powers
        "sqrt": _native("sqrt", ("value",), _sqrt, 1, 1),
        "root": _native("root", ("value", "degree"), _root, 2, 2),
        "power": _native("power", ("base", "exponent"), _power, 2, 2),
        "exp": _native("exp", ("value",), _exp, 1, 1),

        # logarithms
        "log": _native("log", ("value", "base"), _log, 1, 2),
        "ln": _native("ln", ("value",), _ln, 1, 1),
        "log2": _native("log2", ("value",), _log2, 1, 1),

        # trigonometry
        "sin": _native("sin", ("radians",), _trig(_math.sin, "sin"), 1, 1),
        "cos": _native("cos", ("radians",), _trig(_math.cos, "cos"), 1, 1),
        "tan": _native("tan", ("radians",), _trig(_math.tan, "tan"), 1, 1),
        "arcsin": _native("arcsin", ("value",),
                          _inverse_trig(_math.asin, "arcsin"), 1, 1),
        "arccos": _native("arccos", ("value",),
                          _inverse_trig(_math.acos, "arccos"), 1, 1),
        "arctan": _native("arctan", ("value",), _arctan, 1, 1),
        "arctan2": _native("arctan2", ("rise", "run"), _arctan2, 2, 2),
        "degrees": _native("degrees", ("radians",), _degrees, 1, 1),
        "radians": _native("radians", ("degrees",), _radians, 1, 1),
        "hypotenuse": _native("hypotenuse", ("side", "side"), _hypotenuse, 2, 2),

        # whole numbers
        "factorial": _native("factorial", ("value",), _factorial, 1, 1),
        "gcd": _native("gcd", ("first", "second"), _gcd, 2, 2),
        "lcm": _native("lcm", ("first", "second"), _lcm, 2, 2),

        # rounding and signs
        "abs": _native("abs", ("value",), _abs, 1, 1),
        "round": _native("round", ("value", "places"), _round, 1, 2),
        "floor": _native("floor", ("value",), _floor, 1, 1),
        "ceiling": _native("ceiling", ("value",), _ceiling, 1, 1),
        "truncate": _native("truncate", ("value",), _truncate, 1, 1),
        "sign": _native("sign", ("value",), _sign, 1, 1),

        # collections of numbers
        "smallest": _native("smallest", ("numbers",), _smallest, 1, None),
        "largest": _native("largest", ("numbers",), _largest, 1, None),
        "total": _native("total", ("numbers",), _total, 1, None),

        # chance
        "random": _native("random", (), _chance, 0, 0),
        "random_between": _native("random_between", ("low", "high"),
                                  _random_between, 2, 2),
    },
)

MODULES: dict[str, Module] = {"math": MATH}

#: Names people reach for that Elin spells differently.
ALIASES = {
    "log10": "log",
    "logarithm": "log",
    "asin": "arcsin",
    "acos": "arccos",
    "atan": "arctan",
    "atan2": "arctan2",
    "atan_2": "arctan2",
    "square_root": "sqrt",
    "squareroot": "sqrt",
    "min": "smallest",
    "minimum": "smallest",
    "max": "largest",
    "maximum": "largest",
    "sum": "total",
    "ceil": "ceiling",
    "trunc": "truncate",
    "absolute": "abs",
    "fabs": "abs",
    "hypot": "hypotenuse",
    "randint": "random_between",
    "pow": "power",
}


def lookup(name: str) -> Module | None:
    return MODULES.get(name)
