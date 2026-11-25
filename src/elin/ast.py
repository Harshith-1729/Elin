"""Abstract syntax tree nodes.

Every node records the line and column it started at, so any error raised
while running it can be shown against the line the person wrote.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Union


@dataclass
class Node:
    line: int = field(default=0, kw_only=True)
    col: int = field(default=0, kw_only=True)


class Expr(Node):
    """Anything that produces a value."""


class Stmt(Node):
    """Anything executed for its effect."""


# ---------------------------------------------------------- expressions


@dataclass
class Literal(Expr):
    value: object = None
    type_name: str = "integer"


@dataclass
class Name(Expr):
    name: str = ""


@dataclass
class ArrayLiteral(Expr):
    items: list[Expr] = field(default_factory=list)


@dataclass
class Binary(Expr):
    op: str = "+"
    left: Expr = None  # type: ignore[assignment]
    right: Expr = None  # type: ignore[assignment]
    #: The English spelling, when one was used, for error messages.
    phrase: Optional[str] = None


@dataclass
class Unary(Expr):
    op: str = "-"
    operand: Expr = None  # type: ignore[assignment]


@dataclass
class Logical(Expr):
    """and / or, kept separate because they stop early."""

    op: str = "and"
    left: Expr = None  # type: ignore[assignment]
    right: Expr = None  # type: ignore[assignment]


@dataclass
class Call(Expr):
    callee: Expr = None  # type: ignore[assignment]
    args: list[Expr] = field(default_factory=list)


@dataclass
class Index(Expr):
    target: Expr = None  # type: ignore[assignment]
    index: Expr = None  # type: ignore[assignment]


@dataclass
class Field(Expr):
    target: Expr = None  # type: ignore[assignment]
    name: str = ""


#: Anything that can appear on the left of an =.
Target = Union[Name, Field, Index]


# ----------------------------------------------------------- statements


@dataclass
class Program(Node):
    body: list[Stmt] = field(default_factory=list)


@dataclass
class Assign(Stmt):
    target: Target = None  # type: ignore[assignment]
    value: Expr = None  # type: ignore[assignment]
    #: Set when the statement declared a type: ``age: integer = 16``.
    declared_type: Optional[str] = None


@dataclass
class ExpressionStatement(Stmt):
    expression: Expr = None  # type: ignore[assignment]


@dataclass
class Use(Stmt):
    module: str = ""


@dataclass
class If(Stmt):
    condition: Expr = None  # type: ignore[assignment]
    body: list[Stmt] = field(default_factory=list)
    else_body: Optional[list[Stmt]] = None


@dataclass
class ForEach(Stmt):
    variable: str = ""
    iterable: Expr = None  # type: ignore[assignment]
    body: list[Stmt] = field(default_factory=list)


@dataclass
class ForRange(Stmt):
    variable: str = ""
    start: Expr = None  # type: ignore[assignment]
    end: Expr = None  # type: ignore[assignment]
    descending: bool = False
    body: list[Stmt] = field(default_factory=list)


@dataclass
class While(Stmt):
    condition: Expr = None  # type: ignore[assignment]
    body: list[Stmt] = field(default_factory=list)


@dataclass
class RepeatTimes(Stmt):
    count: Expr = None  # type: ignore[assignment]
    body: list[Stmt] = field(default_factory=list)


@dataclass
class RepeatUntil(Stmt):
    condition: Expr = None  # type: ignore[assignment]
    body: list[Stmt] = field(default_factory=list)


@dataclass
class Param(Node):
    name: str = ""
    type_name: Optional[str] = None


@dataclass
class FunctionDef(Stmt):
    name: str = ""
    params: list[Param] = field(default_factory=list)
    return_type: Optional[str] = None
    body: list[Stmt] = field(default_factory=list)


@dataclass
class Give(Stmt):
    value: Optional[Expr] = None


@dataclass
class FieldDef(Node):
    name: str = ""
    type_name: Optional[str] = None
    default: Optional[Expr] = None


@dataclass
class TypeDef(Stmt):
    name: str = ""
    fields: list[FieldDef] = field(default_factory=list)
    methods: list[FunctionDef] = field(default_factory=list)


@dataclass
class CatchClause(Node):
    error_name: Optional[str] = None
    body: list[Stmt] = field(default_factory=list)


@dataclass
class Try(Stmt):
    body: list[Stmt] = field(default_factory=list)
    catches: list[CatchClause] = field(default_factory=list)
