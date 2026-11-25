"""Command line front end.

    elin run program.elin            run a program
    elin run program.elin -i in.txt  run it with input read from a file
    elin check program.elin          look for mistakes without running
    elin tokens program.elin         show the token stream
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .errors import ElinError, format_error
from .interpreter import Interpreter
from .lexer import tokenize
from .parser import parse
from .runtime import ConsoleIO, ScriptedIO


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"elin: cannot read {path}: {exc.strerror}", file=sys.stderr)
        raise SystemExit(2)


def _report(error: ElinError, source: str, filename: str) -> int:
    print("", file=sys.stderr)
    print(format_error(error, source, Path(filename).name), file=sys.stderr)
    print("", file=sys.stderr)
    return 1


def cmd_run(args: argparse.Namespace) -> int:
    source = _read(args.file)
    if args.input:
        io = ScriptedIO(inputs=_read(args.input).splitlines(), echo_input=True)
    elif not sys.stdin.isatty():
        io = ScriptedIO(inputs=sys.stdin.read().splitlines(), echo_input=True)
    else:
        io = ConsoleIO()

    def flush() -> None:
        if isinstance(io, ScriptedIO):
            print(io.text, end="")

    try:
        program = parse(source, args.file)
        Interpreter(io, statement_limit=args.limit).run(program)
    except ElinError as error:
        flush()
        return _report(error, source, args.file)
    except KeyboardInterrupt:  # pragma: no cover
        print("\nStopped.", file=sys.stderr)
        return 130
    flush()
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    source = _read(args.file)
    try:
        parse(source, args.file)
    except ElinError as error:
        return _report(error, source, args.file)
    print(f"OK  {args.file} reads correctly.")
    return 0


def cmd_tokens(args: argparse.Namespace) -> int:
    source = _read(args.file)
    try:
        for token in tokenize(source, args.file):
            shown = token.lexeme if token.lexeme else ""
            print(f"{token.line:>4}:{token.col:<4} {token.type.name:<12} {shown!r}")
    except ElinError as error:
        return _report(error, source, args.file)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="elin", description="The Elin interpreter")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="run a program")
    run.add_argument("file")
    run.add_argument("-i", "--input", help="a file to read in() lines from")
    run.add_argument("--limit", type=int, default=2_000_000,
                     help="stop after this many steps (guards against endless loops)")
    run.set_defaults(func=cmd_run)

    check = subparsers.add_parser("check", help="check a program without running it")
    check.add_argument("file")
    check.set_defaults(func=cmd_check)

    tokens = subparsers.add_parser("tokens", help="print the token stream")
    tokens.add_argument("file")
    tokens.set_defaults(func=cmd_tokens)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
