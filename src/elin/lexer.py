"""Lexer: Elin source text -> tokens.

Elin uses indentation for blocks, so the lexer does the work that makes a
plain recursive-descent parser possible: it turns leading whitespace into
INDENT and DEDENT tokens and ends each logical line with NEWLINE.

Details that matter:

* Blank lines and comment-only lines produce no tokens at all, so you can
  space a program out however you like.
* A line inside unclosed brackets continues onto the next line, which is what
  lets a long array literal be written over several lines.
* Tabs advance to the next multiple of four. Mixing tabs and spaces in the
  indentation of one file is refused, because it is invisible and its effect
  depends on the editor.
"""

from __future__ import annotations

import re
from typing import Optional

from .errors import ElinSyntaxError
from .tokens import KEYWORDS, T, Token

_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER_RE = re.compile(r"\d+(\.\d+)?")

_TWO_CHAR = {"==": T.EQ, "!=": T.NE, "<=": T.LE, ">=": T.GE}

_ONE_CHAR = {
    "=": T.ASSIGN,
    "<": T.LT,
    ">": T.GT,
    "+": T.PLUS,
    "-": T.MINUS,
    "*": T.STAR,
    "/": T.SLASH,
    "%": T.PERCENT,
    ":": T.COLON,
    ",": T.COMMA,
    ".": T.DOT,
    "(": T.LPAREN,
    ")": T.RPAREN,
    "[": T.LBRACKET,
    "]": T.RBRACKET,
}

_OPENERS = {"(": T.LPAREN, "[": T.LBRACKET}
_CLOSERS = {")", "]"}

_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}

#: Word-processor substitutions, accepted so that pasted code still runs.
_SPACES = "      "
_STRING_QUOTES = {'"': '"”', "“": '"”', "'": "'’", "‘": "'’"}
_TAB_WIDTH = 4


class Lexer:
    def __init__(self, source: str, filename: str = "<input>") -> None:
        self.source = source.replace("\r\n", "\n").replace("\r", "\n")
        self.filename = filename
        self.tokens: list[Token] = []
        self.indents: list[int] = [0]
        self.bracket_depth = 0
        self.line_text = ""
        self.line = 0
        self.pos = 0
        self._indent_style: Optional[str] = None

    # -- helpers ---------------------------------------------------------
    def _add(self, type_: T, lexeme: str, col: int, value=None) -> None:
        self.tokens.append(Token(type_, lexeme, self.line, col, value))

    def _error(self, message: str, col: int, length: int = 1,
               hint: Optional[str] = None) -> ElinSyntaxError:
        return ElinSyntaxError(message, line=self.line, col=col, length=length, hint=hint)

    @property
    def _at_line_end(self) -> bool:
        return self.pos >= len(self.line_text)

    def _peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.line_text[i] if i < len(self.line_text) else ""

    # -- main loop -------------------------------------------------------
    def tokenize(self) -> list[Token]:
        for number, text in enumerate(self.source.split("\n"), start=1):
            self.line = number
            self.line_text = text
            self.pos = 0
            if self.bracket_depth == 0:
                if not self._start_logical_line():
                    continue
            self._tokenize_rest_of_line()
            if self.bracket_depth == 0 and self._line_produced_tokens():
                self._add(T.NEWLINE, "", len(self.line_text) + 1)

        if self.bracket_depth > 0:
            raise self._error(
                "A bracket was opened but never closed.",
                max(1, len(self.line_text)),
                hint="Check for a missing ) or ].",
            )
        self.line = max(1, len(self.source.split("\n")))
        while len(self.indents) > 1:
            self.indents.pop()
            self._add(T.DEDENT, "", 1)
        self._add(T.EOF, "", 1)
        return self.tokens

    def _line_produced_tokens(self) -> bool:
        return bool(self.tokens) and self.tokens[-1].type not in (T.NEWLINE, T.INDENT, T.DEDENT)

    def _start_logical_line(self) -> bool:
        """Handle indentation. Returns False if the line has no content."""
        width = self._measure_indent()
        if self._at_line_end or self._peek() == "#":
            return False  # blank or comment-only: no tokens, no indent change

        if width > self.indents[-1]:
            self.indents.append(width)
            self._add(T.INDENT, "", 1)
        else:
            while width < self.indents[-1]:
                self.indents.pop()
                self._add(T.DEDENT, "", width + 1)
            if width != self.indents[-1]:
                raise self._error(
                    "This line is indented to a level that does not match any block.",
                    width + 1,
                    hint="Line up the indentation with the lines around it.",
                )
        return True

    def _measure_indent(self) -> int:
        width = 0
        while not self._at_line_end and self._peek() in ("\t", *_SPACES):
            char = self.line_text[self.pos]
            style = "tab" if char == "\t" else "space"
            if self._indent_style is None:
                self._indent_style = style
            elif self._indent_style != style:
                raise self._error(
                    "This file indents with both tabs and spaces.",
                    self.pos + 1,
                    hint="Pick one and use it everywhere — four spaces is the usual choice.",
                )
            width = (width // _TAB_WIDTH + 1) * _TAB_WIDTH if char == "\t" else width + 1
            self.pos += 1
        return width

    def _tokenize_rest_of_line(self) -> None:
        while not self._at_line_end:
            char = self._peek()
            col = self.pos + 1

            if char in _SPACES or char == "\t":
                self.pos += 1
                continue

            if char == "#":
                return

            if _NAME_RE.match(char):
                self._read_word()
                continue

            if char.isdigit():
                self._read_number()
                continue

            if char in _STRING_QUOTES:
                self._read_string(_STRING_QUOTES[char])
                continue

            two = self.line_text[self.pos: self.pos + 2]
            if two in _TWO_CHAR:
                self.pos += 2
                self._add(_TWO_CHAR[two], two, col)
                continue

            if char in _ONE_CHAR:
                self.pos += 1
                if char in _OPENERS:
                    self.bracket_depth += 1
                elif char in _CLOSERS:
                    if self.bracket_depth == 0:
                        raise self._error(
                            f"There is a '{char}' here with no matching opening bracket.", col
                        )
                    self.bracket_depth -= 1
                self._add(_ONE_CHAR[char], char, col)
                continue

            self.pos += 1
            raise self._error(
                f"Elin does not know what to do with the character {char!r}.",
                col,
                hint=self._character_hint(char),
            )

    @staticmethod
    def _character_hint(char: str) -> Optional[str]:
        return {
            "!": "To test 'not equal', write != or 'is not equal to'.",
            "&": "Elin joins text with +, and combines conditions with 'and'.",
            "|": "Elin combines conditions with 'or'.",
            ";": "Elin does not use semicolons — put each statement on its own line.",
            "{": "Elin uses indentation for blocks, not curly brackets.",
            "}": "Elin uses indentation for blocks, not curly brackets.",
        }.get(char)

    # -- readers ---------------------------------------------------------
    def _read_word(self) -> None:
        col = self.pos + 1
        match = _NAME_RE.match(self.line_text, self.pos)
        assert match is not None
        text = match.group(0)
        self.pos += len(text)

        keyword = KEYWORDS.get(text)
        if keyword is T.TRUE:
            self._add(T.TRUE, text, col, True)
        elif keyword is T.FALSE:
            self._add(T.FALSE, text, col, False)
        elif keyword is not None:
            self._add(keyword, text, col)
        else:
            self._add(T.NAME, text, col, text)

    def _read_number(self) -> None:
        col = self.pos + 1
        match = _NUMBER_RE.match(self.line_text, self.pos)
        assert match is not None
        text = match.group(0)
        self.pos += len(text)
        if self._peek() == "." and self._peek(1).isdigit():
            raise self._error(
                "A number can only have one decimal point.", col, length=len(text) + 1
            )
        if "." in text:
            self._add(T.DECIMAL_LIT, text, col, float(text))
        else:
            self._add(T.INTEGER_LIT, text, col, int(text))

    def _read_string(self, closers: str) -> None:
        col = self.pos + 1
        self.pos += 1
        chars: list[str] = []
        while True:
            if self._at_line_end:
                raise self._error(
                    "This text is never closed before the end of the line.",
                    col,
                    hint='Add a closing " to the end of the text.',
                )
            char = self.line_text[self.pos]
            self.pos += 1
            if char in closers:
                break
            if char == "\\" and not self._at_line_end:
                escape = self.line_text[self.pos]
                if escape in _ESCAPES:
                    chars.append(_ESCAPES[escape])
                    self.pos += 1
                    continue
                raise self._error(
                    f"\\{escape} is not an escape Elin understands.",
                    self.pos,
                    length=2,
                    hint="The escapes are \\n, \\t, \\\\, \\\" and \\'.",
                )
            chars.append(char)
        self._add(T.STRING_LIT, "".join(chars), col, "".join(chars))


def tokenize(source: str, filename: str = "<input>") -> list[Token]:
    """Convenience wrapper around :class:`Lexer`."""
    return Lexer(source, filename).tokenize()
