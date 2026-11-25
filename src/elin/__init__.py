"""Elin — a beginner-friendly, English-inspired programming language.

The implementation is layered so that no layer knows about the one above it::

    lexer  ->  parser  ->  interpreter
                              |
                          IOHandler   (terminal, tests, an editor later)
"""

from .errors import ElinError, format_error  # noqa: F401
from .lexer import Lexer, tokenize  # noqa: F401
from .parser import Parser, parse  # noqa: F401
from .interpreter import Interpreter, run_source  # noqa: F401

__version__ = "0.3.0"
