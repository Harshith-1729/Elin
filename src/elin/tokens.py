"""Token definitions for Elin."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class T(str, Enum):
    """Token types. The value is how the token is named in a message."""

    # --- layout -------------------------------------------------------
    NEWLINE = "end of line"
    INDENT = "an indented block"
    DEDENT = "the end of a block"
    EOF = "end of file"

    # --- literals and names -------------------------------------------
    NAME = "name"
    INTEGER_LIT = "whole number"
    DECIMAL_LIT = "decimal number"
    STRING_LIT = "text"

    # --- keywords ------------------------------------------------------
    IF = "if"
    ELSE = "else"
    FOR = "for"
    EACH = "each"
    IN = "in"
    FROM = "from"
    TO = "to"
    DOWN = "down"
    UP = "up"
    WHILE = "while"
    REPEAT = "repeat"
    TIMES = "times"
    UNTIL = "until"
    FUNCTION = "function"
    GIVE = "give"
    GIVES = "gives"
    TYPE = "type"
    USE = "use"
    TRY = "try"
    CATCH = "catch"
    AND = "and"
    OR = "or"
    NOT = "not"
    IS = "is"
    TRUE = "true"
    FALSE = "false"

    # --- operators ------------------------------------------------------
    ASSIGN = "="
    EQ = "=="
    NE = "!="
    LT = "<"
    GT = ">"
    LE = "<="
    GE = ">="
    PLUS = "+"
    MINUS = "-"
    STAR = "*"
    SLASH = "/"
    PERCENT = "%"
    COLON = ":"
    COMMA = ","
    DOT = "."
    LPAREN = "("
    RPAREN = ")"
    LBRACKET = "["
    RBRACKET = "]"

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


#: Reserved words. Every Elin keyword is lowercase.
KEYWORDS: dict[str, T] = {
    keyword.value: keyword
    for keyword in (
        T.IF, T.ELSE, T.FOR, T.EACH, T.IN, T.FROM, T.TO, T.DOWN, T.UP,
        T.WHILE, T.REPEAT, T.TIMES, T.UNTIL, T.FUNCTION, T.GIVE, T.GIVES,
        T.TYPE, T.USE, T.TRY, T.CATCH, T.AND, T.OR, T.NOT, T.IS,
        T.TRUE, T.FALSE,
    )
}

#: Words that only mean something inside an English comparison phrase
#: ("is at least", "is divisible by"). They are ordinary names everywhere
#: else, so a program may still have a variable called `by` or `least`.
PHRASE_WORDS = {"equal", "greater", "less", "than", "at", "least", "most", "divisible", "by"}

#: The built-in type names usable in an annotation.
BUILTIN_TYPE_NAMES = {"integer", "decimal", "string", "boolean", "array"}


@dataclass(frozen=True)
class Token:
    type: T
    lexeme: str
    line: int
    col: int
    value: Any = None

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        if self.value is not None:
            return f"{self.type.name}({self.value!r})@{self.line}:{self.col}"
        return f"{self.type.name}@{self.line}:{self.col}"

    def describe(self) -> str:
        """How this token is named in an error message."""
        if self.type is T.EOF:
            return "the end of the file"
        if self.type is T.NEWLINE:
            return "the end of the line"
        if self.type is T.INDENT:
            return "an indented line"
        if self.type is T.DEDENT:
            return "the end of the block"
        if self.type is T.NAME:
            return f"the name '{self.lexeme}'"
        if self.type is T.STRING_LIT:
            return "some text"
        return f"'{self.lexeme}'"
