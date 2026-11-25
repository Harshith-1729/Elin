# Architecture

The rule the project is built around: **each layer knows only about the layer
below it.**

```
  source text
      |  lexer.py        indentation becomes INDENT / DEDENT tokens here
   tokens
      |  parser.py
     AST                 ast.py
      |  interpreter.py
  behaviour
      |
  IOHandler  <-- the terminal today; an editor or a web page later
```

Nothing under `src/elin/` calls `print()` or `input()` except
`runtime.ConsoleIO`, which exists so that everything else does not have to.
`out` and `in` are built from whichever handler the interpreter was given, so a
test can supply prepared input and capture output without a terminal existing.

## Indentation is the lexer's job

The parser never sees whitespace. The lexer reads the file a line at a time,
and at the start of each line that has content it compares the indentation with
a stack:

* deeper than the top of the stack → push, emit `INDENT`
* shallower → pop and emit `DEDENT` until it matches, and refuse the line if it
  matches nothing
* end of a logical line → `NEWLINE`

Two things fall out of doing it here. Blank and comment-only lines can be
skipped entirely, so they never affect a block. And a line inside unclosed
brackets is a continuation, which is what lets an array literal span lines.
The parser is then an ordinary recursive-descent parser over
`: NEWLINE INDENT … DEDENT`.

## English comparisons are matched in the parser, not reserved in the lexer

`is at least`, `is divisible by`, `is not in` and the rest are read after an
`is` token by looking at the following one to three words. They produce exactly
the same AST node as `>=`, `%`, and so on, so the interpreter has one code path
per operator and the English spelling is kept only for error messages
(`'is at least' cannot compare a string with an integer`).

Because the words are matched here rather than reserved, `least`, `by` and
`than` are still usable as variable names.

## A scope carries its own names, decided in advance

`ElinFunction.local_names` is worked out when the function is defined: every
name it assigns anywhere in its body, plus its parameters. Calling it builds an
`Environment` with all of those already present but **unset**.

That one decision produces the error in `docs/decisions.md` §7. Reading a name
that the function assigns later finds it locally and unset, so Elin can say
"this is add()'s own total" instead of quietly reading the global and then
writing a local — Python's `UnboundLocalError`, but explained.

For a method, field names are removed from that set, which is what makes
section 24's implicit `name` work: the name is not a local, so lookup and
assignment both fall through to the object's fields. A parameter of the same
name is added back, so it shadows the field.

An `Environment` looks names up in this order:

    its own values  ->  the object's fields (methods only)  ->  globals

A function's scope is parented to **globals**, never to its caller, so a
function can never see the variables of whoever called it.

## Errors are values the language knows about

`ElinError` subclasses each carry an `error_name` — `ValueError`, `IndexError`
— and `errors.CATCHABLE` maps those names to the classes. That single table is
what `catch ValueError:` matches against and what the "there is no kind of
error called X" message lists. Adding a kind of error means adding one entry.

`GiveSignal`, which `give` raises to unwind out of a function, is deliberately
**not** an `ElinError`, so `catch:` cannot swallow a `give`.

Every AST node carries its line and column, and the interpreter fills them into
any error that does not already have one — innermost node first, so the caret
lands on the sub-expression that actually failed rather than the start of the
statement. Index errors go a step further and take the position of the index
expression, so the caret sits under the `7` in `numbers[7]`.

## Hooks instead of a built-in debugger

`Interpreter.hooks` is a list of callables invoked with `(statement,
environment)` before each statement runs. A step debugger, a variables panel or
an execution visualiser can attach there without the interpreter knowing they
exist. `statement_limit` is the first user of the idea: it stops a runaway loop
and reports it as an ordinary Elin error rather than hanging.

Recursion is bounded by `max_call_depth` and reported the same way. Because one
Elin call costs a dozen Python frames, the interpreter raises Python's own
recursion limit to match, so a deep-but-finite recursion works and a runaway
one gets a sentence rather than a traceback.

## Adding a language feature

1. Add any new keyword to `tokens.py` — it becomes lexable immediately.
2. Add AST nodes to `ast.py`.
3. Add a `parse_*` method to `parser.py` and register it in `parse_statement`.
4. Add an `exec_*` or `eval_*` method to `interpreter.py`. Dispatch is by class
   name, so there is nothing to register.
5. Add tests under `tests/parser/` and `tests/interpreter/`, and an example
   under `examples/` with recorded `.in` / `.out` files.

## What would come next

* **`break` and `continue`** — the two things most likely to be missed. Both
  are signal exceptions like `GiveSignal`, caught by the loop handlers.
* **More modules** — `modules.py` is a dictionary; a `text` or `random` module
  is a few functions.
* **A debugger** — the hooks are already there; it needs a way to pause, which
  means running the interpreter in a thread or turning `execute` into a
  generator.
* **An editor** — supply an `IOHandler`, and reuse `format_error` for the
  message panel. It never needs to know what `repeat until` means.
