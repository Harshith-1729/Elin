"""Values, scopes and the outside world.

Nothing in this module prints or reads directly: every ``out`` and ``in`` goes
through an :class:`IOHandler`, so a terminal, a test and a future editor can
each supply their own without the language implementation knowing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Optional, Protocol

from .errors import (
    ElinError,
    ElinIndexError,
    ElinInputExhaustedError,
    ElinNameError,
    ElinTypeError,
    ElinValueError,
)


class _Unset:
    """A name that exists but has not been given a value yet."""

    _instance: Optional["_Unset"] = None

    def __new__(cls) -> "_Unset":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<unset>"

    def __bool__(self) -> bool:
        return False


UNSET = _Unset()

BUILTIN_TYPES = ("integer", "decimal", "string", "boolean", "array")


# ------------------------------------------------------------------ values


class ElinArray:
    """An Elin array. Zero-based, and passed around by reference."""

    def __init__(self, items: Optional[list[Any]] = None) -> None:
        self.items: list[Any] = list(items or [])

    def __len__(self) -> int:
        return len(self.items)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.items)

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, ElinArray) and self.items == other.items

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"ElinArray({self.items!r})"

    def check_index(self, index: Any) -> int:
        if isinstance(index, bool) or not isinstance(index, int):
            raise ElinTypeError(
                f"An array index has to be a whole number, but this is "
                f"{a(type_name(index))}.",
                hint="Use integer(...) if you need to convert it.",
            )
        if not self.items:
            raise ElinIndexError(
                f"Index {index} does not exist because this array is empty.",
                hint="Add something to it first with .add(...).",
            )
        if index < 0 or index >= len(self.items):
            raise ElinIndexError(
                f"Index {index} is outside this array, which has "
                f"{len(self.items)} item{'' if len(self.items) == 1 else 's'}.",
                hint=f"Elin counts from 0, so the valid indices are 0 to "
                     f"{len(self.items) - 1}.",
            )
        return index

    def get(self, index: Any) -> Any:
        return self.items[self.check_index(index)]

    def set(self, index: Any, value: Any) -> None:
        self.items[self.check_index(index)] = value


@dataclass
class ElinType:
    """A user-defined type."""

    name: str
    fields: dict[str, "FieldSpec"] = field(default_factory=dict)
    methods: dict[str, "ElinFunction"] = field(default_factory=dict)
    line: int = 0

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<type {self.name}>"


@dataclass
class FieldSpec:
    name: str
    type_name: Optional[str]
    default: Any = None  # an ast node, evaluated when an instance is made


class ElinObject:
    """An instance of a user-defined type."""

    def __init__(self, type_: ElinType) -> None:
        self.type = type_
        self.fields: dict[str, Any] = {}

    def has_field(self, name: str) -> bool:
        return name in self.type.fields

    def get_field(self, name: str) -> Any:
        value = self.fields.get(name, UNSET)
        if value is UNSET:
            raise ElinNameError(
                f"'{name}' of this {self.type.name} has not been given a value yet.",
                hint=f"Set it first, for example:  person.{name} = ...",
            )
        return value

    def set_field(self, name: str, value: Any) -> None:
        self.fields[name] = value

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<{self.type.name} object>"


@dataclass
class ElinFunction:
    """A function or a method written in Elin."""

    name: str
    params: list  # ast.Param
    return_type: Optional[str]
    body: list
    #: Names assigned anywhere in the body: these are the function's own.
    local_names: frozenset[str] = frozenset()
    owner: Optional[ElinType] = None
    line: int = 0

    @property
    def is_method(self) -> bool:
        return self.owner is not None

    @property
    def signature(self) -> str:
        params = ", ".join(
            p.name if p.type_name is None else f"{p.name}: {p.type_name}"
            for p in self.params
        )
        gives = f" gives {self.return_type}" if self.return_type else ""
        return f"function {self.name}({params}){gives}"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<function {self.name}>"


@dataclass
class BoundMethod:
    """A method with the object it was reached through."""

    function: ElinFunction
    instance: ElinObject

    @property
    def name(self) -> str:
        return self.function.name


@dataclass
class NativeFunction:
    """A function provided by Elin itself, such as out or math.sqrt."""

    name: str
    params: tuple[str, ...]
    call: Callable[..., Any]
    min_args: int = 0
    #: None means "as many as you like".
    max_args: Optional[int] = 0
    gives_value: bool = True

    @property
    def signature(self) -> str:
        return f"{self.name}({', '.join(self.params)})"


@dataclass
class Module:
    name: str
    members: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<module {self.name}>"


Callables = (ElinFunction, BoundMethod, NativeFunction, ElinType)


# ------------------------------------------------------------------- types


def type_name(value: Any) -> str:
    """The Elin name for the kind of thing *value* is."""
    if value is UNSET:
        return "nothing"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "decimal"
    if isinstance(value, str):
        return "string"
    if isinstance(value, ElinArray):
        return "array"
    if isinstance(value, ElinObject):
        return value.type.name
    if isinstance(value, ElinType):
        return "type"
    if isinstance(value, (ElinFunction, BoundMethod, NativeFunction)):
        return "function"
    if isinstance(value, Module):
        return "module"
    return type(value).__name__  # pragma: no cover


def a(word: str) -> str:
    """'an integer' / 'a string' — the messages read badly without it."""
    return f"an {word}" if word[:1].lower() in "aeiou" else f"a {word}"


def default_value(type_name_: str) -> Any:
    """What a field or declared variable holds before anything is stored."""
    return {
        "integer": 0,
        "decimal": 0.0,
        "string": "",
        "boolean": False,
        "array": None,  # a fresh array is made by the caller
    }.get(type_name_, UNSET)


def fits(value: Any, wanted: str) -> bool:
    actual = type_name(value)
    if actual == wanted:
        return True
    # A whole number is acceptable wherever a decimal is wanted.
    return wanted == "decimal" and actual == "integer"


def coerce(value: Any, wanted: str, what: str) -> Any:
    """Check *value* against a declared type, widening integer to decimal."""
    if value is UNSET:
        return value
    actual = type_name(value)
    if actual == wanted:
        return value
    if wanted == "decimal" and actual == "integer":
        return float(value)
    raise ElinTypeError(
        f"{what} holds {a(wanted)}, so {a(actual)} cannot be stored in it.",
        hint=_conversion_hint(actual, wanted),
    )


def _conversion_hint(actual: str, wanted: str) -> Optional[str]:
    if wanted == "integer" and actual == "decimal":
        return "Use integer(...) to drop the part after the decimal point."
    if wanted == "integer" and actual == "string":
        return "Use integer(...) to turn text into a whole number."
    if wanted == "decimal" and actual == "string":
        return "Use decimal(...) to turn text into a decimal."
    if wanted == "string":
        return "Use string(...) to turn a value into text."
    return None


# ------------------------------------------------------------------ scopes


class Environment:
    """A scope.

    A function's scope is created with every name it assigns already present
    but unset, which is what lets Elin say "total is this function's own
    variable and has not been given a value yet" instead of quietly reading a
    global of the same name.
    """

    def __init__(
        self,
        parent: Optional["Environment"] = None,
        label: str = "global",
        instance: Optional[ElinObject] = None,
    ) -> None:
        self.parent = parent
        self.label = label
        self.instance = instance
        self.values: dict[str, Any] = {}
        self.declared: dict[str, str] = {}

    # -- reading ---------------------------------------------------------
    def get(self, name: str) -> Any:
        scope: Optional[Environment] = self
        while scope is not None:
            if name in scope.values:
                value = scope.values[name]
                if value is UNSET:
                    raise ElinNameError(
                        f"'{name}' is used here before it has been given a value.",
                        hint=scope._unset_hint(name),
                    )
                return value
            if scope.instance is not None and scope.instance.has_field(name):
                return scope.instance.get_field(name)
            scope = scope.parent
        raise ElinNameError(f"'{name}' is not defined.")

    def _unset_hint(self, name: str) -> str:
        if self.parent is not None and self.parent.defined(name):
            return (
                f"This is {self.label}'s own '{name}', because {self.label} stores "
                f"something in it. The outer '{name}' is a different variable — pass "
                f"it in as a parameter if you meant that one."
            )
        return f"Store something in it first:  {name} = ..."

    def defined(self, name: str) -> bool:
        scope: Optional[Environment] = self
        while scope is not None:
            if name in scope.values:
                return True
            if scope.instance is not None and scope.instance.has_field(name):
                return True
            scope = scope.parent
        return False

    # -- writing ---------------------------------------------------------
    def set(self, name: str, value: Any) -> None:
        if name in self.values:
            wanted = self.declared.get(name)
            self.values[name] = coerce(value, wanted, f"'{name}'") if wanted else value
            return
        if self.instance is not None and self.instance.has_field(name):
            spec = self.instance.type.fields[name]
            if spec.type_name:
                value = coerce(value, spec.type_name, f"Field '{name}'")
            self.instance.set_field(name, value)
            return
        self.values[name] = value

    def declare(self, name: str, type_name_: str, value: Any) -> None:
        self.declared[name] = type_name_
        self.values[name] = value

    def declared_type(self, name: str) -> Optional[str]:
        scope: Optional[Environment] = self
        while scope is not None:
            if name in scope.values:
                return scope.declared.get(name)
            scope = scope.parent
        return None

    def seed(self, names: frozenset[str]) -> None:
        for name in names:
            self.values.setdefault(name, UNSET)

    def local_items(self) -> Iterator[tuple[str, Any]]:
        yield from self.values.items()


# -------------------------------------------------------------------- i/o


class IOHandler(Protocol):
    """Everything the interpreter needs from the outside world."""

    def write(self, text: str) -> None: ...

    def read_line(self) -> str: ...


@dataclass
class ConsoleIO:
    """Reads and writes the terminal."""

    def write(self, text: str) -> None:
        print(text, end="", flush=True)

    def read_line(self) -> str:
        try:
            return input()
        except EOFError:
            raise ElinInputExhaustedError(
                "The program asked for input, but there is none left.",
                hint="Type a value, or check the loop that keeps reading.",
            )


@dataclass
class ScriptedIO:
    """Supplies prepared input and records everything written.

    Used by the tests and by the command line when input is piped in.
    """

    inputs: list[str] = field(default_factory=list)
    echo_input: bool = False
    buffer: list[str] = field(default_factory=list)

    def write(self, text: str) -> None:
        self.buffer.append(text)

    def read_line(self) -> str:
        if not self.inputs:
            raise ElinInputExhaustedError(
                "The program asked for input, but there is none left.",
                hint="Provide more input lines, or check the loop that keeps reading.",
            )
        value = self.inputs.pop(0)
        if self.echo_input:
            self.buffer.append(value + "\n")
        return value

    @property
    def text(self) -> str:
        return "".join(self.buffer)

    @property
    def lines(self) -> list[str]:
        text = self.text
        return text[:-1].split("\n") if text.endswith("\n") else (
            text.split("\n") if text else []
        )


# ------------------------------------------------------------ formatting


def to_display(value: Any) -> str:
    """How a value looks when passed to out()."""
    if isinstance(value, str):
        return value
    return to_repr(value)


def to_repr(value: Any) -> str:
    """How a value looks inside an array or an object."""
    if value is UNSET:
        return "nothing"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, float):
        if value != value:
            return "not a number"
        if value == float("inf"):
            return "infinity"
        if value == float("-inf"):
            return "-infinity"
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, ElinArray):
        return "[" + ", ".join(to_repr(item) for item in value.items) + "]"
    if isinstance(value, ElinObject):
        parts = [
            f"{name}: {to_repr(value.fields.get(name, UNSET))}"
            for name in value.type.fields
        ]
        return f"{value.type.name}(" + ", ".join(parts) + ")"
    if isinstance(value, ElinType):
        return f"<type {value.name}>"
    if isinstance(value, (ElinFunction, NativeFunction)):
        return f"<function {value.name}>"
    if isinstance(value, BoundMethod):
        return f"<function {value.function.name}>"
    if isinstance(value, Module):
        return f"<module {value.name}>"
    return str(value)  # pragma: no cover


__all__ = [
    "UNSET", "BUILTIN_TYPES", "ElinArray", "ElinType", "FieldSpec", "ElinObject",
    "ElinFunction", "BoundMethod", "NativeFunction", "Module", "Callables",
    "Environment", "IOHandler", "ConsoleIO", "ScriptedIO",
    "type_name", "a", "default_value", "fits", "coerce",
    "to_display", "to_repr", "ElinError",
]
