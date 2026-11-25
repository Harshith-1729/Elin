# Elin

An interpreter for **Elin** — a beginner-friendly, English-inspired language —
built from the Syntax Handbook, draft 0.3.

```
$ elin run examples/basics/odd_even.elin

Enter a number: 17
Odd
```

## Status

Every section of the handbook runs, including the complete example from
section 27, which is part of the test suite. 498 tests pass.

| Handbook section | State |
|---|---|
| 2–8 comments, variables, types, arithmetic, strings, `out`/`in`, conversion | working |
| 9–10 functions, `gives`, `give`, every call uses `()` | working |
| 11–13 `if` / `else if` / `else`, comparisons in symbols **and** English, `and` / `or` / `not` | working |
| 14–15 arrays, `.add()` `.insert()` `.remove()` `.contains()` `.sort()` `.length()`, text `.split()` `.trim()` `.replace()` `.upper()` `.lower()`, field vs method vs index | working |
| 16–20 `for each`, `for … from … to`, `while`, `repeat … times`, `repeat until` | working |
| 21 `is in` / `is not in` | working |
| 22 `use math` | working — see below |
| 23–25 `type`, fields, methods, methods that give a value | working |
| 26 `try` / `catch`, `catch ValueError` | working |

The handbook's keyword list is missing the words the English comparisons need
(`equal`, `greater`, `less`, `than`, `at`, `least`, `most`, `divisible`, `by`)
even though section 27 uses `is divisible by`. They are recognised only
directly after `is`, so a program can still call a variable `least` or `by`.

`docs/decisions.md` lists everything the handbook left open and what this
implementation does about it — worth a read, since some of it is yours to
overrule.

## Install

```bash
git clone <this repo>
cd elin
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Python 3.10 or newer. No dependencies.

## Use

```bash
elin run program.elin              # run it
elin run program.elin -i input.txt # run it with in() reading from a file
elin check program.elin            # look for mistakes without running
elin tokens program.elin           # show the token stream
```

`in()` reads the terminal, or a pipe:

```bash
printf '17\n' | elin run examples/basics/odd_even.elin
```

Without installing, from the project folder:

```bash
PYTHONPATH=src python3 -m elin.cli run examples/basics/odd_even.elin
```

## The language in one page

```
# Comments start with a hash.

name = "Alex"                 # the type is worked out
age: integer = 16             # or written down

out("Hello, " + name)
answer = in("How old are you? ")

if age is at least 18:        # or:  if age >= 18:
    out("Adult")
else if age is at least 13:
    out("Teenager")
else:
    out("Minor")

numbers = [3, 4, 7, 12]
numbers.add(5)
out(numbers[0], numbers.length())

numbers.insert(0, 1)              # put 1 in front of the first item
out(numbers.contains(7))          # true or false
numbers.sort()

words = "red, green, blue".split(", ")
out(words[0].upper())

for each number in numbers:
    if number is divisible by 2:
        out(number)

for i from 1 to 5:
    out(i)

repeat 3 times:
    out("Hello")

function average(numbers) gives decimal:
    total = 0
    for each number in numbers:
        total = total + number
    give total / numbers.length()

type Person:
    name: string
    age: integer

    function greet():
        out("Hello, " + name)      # a method sees its own fields

person = Person()
person.name = "Alex"
person.greet()

try:
    number = integer(in())
catch ValueError:
    out("That is not a number.")
```

## The math module

`use math` gets you rather more than the handbook's `pi` and `sqrt`:

```
use math

math.sqrt(144)          math.root(27, 3)        math.power(2, 10)
math.log(1000)          math.log(8, 2)          math.ln(math.e)
math.sin(x)             math.radians(180)       math.hypotenuse(3, 4)
math.factorial(10)      math.gcd(48, 18)        math.lcm(4, 6)
math.round(x, 2)        math.floor(x)           math.ceiling(x)
math.smallest(list)     math.largest(list)      math.total(list)
math.random()           math.random_between(1, 6)
```

`math.log(x)` is the **base 10** logarithm — the one written `log` in a maths
lesson — and `math.ln(x)` is the natural one. That differs from most
programming languages on purpose; `docs/decisions.md` §16 explains why, and
`math.log10` tells you the Elin spelling rather than failing quietly.

Impossible input is explained rather than returning a strange number:

```
math.log() has no answer for 0.
Hint: A logarithm is only defined for numbers above zero.
```

See `examples/functions/geometry.elin` for it in use.

## Methods on arrays and text

A method belongs to the value it is called on, and is written with a dot and
brackets:

| On an array | What it does |
|---|---|
| `.add(value)` | adds a value to the end |
| `.insert(position, value)` | puts a value in front of the item at `position` (0 to the length) |
| `.remove(value)` | removes the first matching value |
| `.contains(value)` | `true` if the value is in the array |
| `.sort()` | sorts all numbers, or all text, in place |
| `.length()` | how many items there are |

| On text | What it does |
|---|---|
| `.length()` | how many characters there are |
| `.split(separator)` | an array of the pieces between each separator |
| `.trim()` | removes spaces from both ends |
| `.replace(old, new)` | swaps every `old` for `new` |
| `.upper()` and `.lower()` | changes the case |

An array that mixes numbers and text cannot be sorted, and the separator for
`.split` and the text to find for `.replace` cannot be empty. Elin's error
message says which rule was broken.

## Errors

Elin's errors are written for someone learning to program:

```
Error (IndexError) on line 2 of program.elin:

    out(numbers[7])
                ^

Index 7 is outside this array, which has 3 items.
Hint: Elin counts from 0, so the valid indices are 0 to 2.
```

The messages know the language's own rules. Forgetting brackets on a call —
the thing section 10 says never to do — says so directly:

```
'length' is a function, so it needs brackets.
Hint: Write numbers.length() to call it.
```

And a function that quietly shadows a global explains itself rather than
producing a wrong answer:

```
'total' is used here before it has been given a value.
Hint: This is add()'s own 'total', because add() stores something in it.
      The outer 'total' is a different variable — pass it in as a parameter
      if you meant that one.
```

## Layout

```
src/elin/
  tokens.py       token types and the keyword table
  lexer.py        source text  -> tokens, and indentation -> INDENT/DEDENT
  ast.py          AST node definitions
  parser.py       tokens       -> AST
  runtime.py      values, arrays, objects, scopes, the IOHandler interface
  builtins.py     out, in, integer, decimal, string, boolean
  modules.py      what `use math` gets you
  interpreter.py  AST          -> behaviour
  errors.py       the error kinds catch can name, and the diagnostic renderer
  cli.py          the command line

examples/         runnable programs, each with recorded .in / .out files
tests/            lexer, parser, interpreter and end-to-end tests
docs/             architecture notes and the open design questions
```

## Tests

```bash
pytest
```

The examples are part of the suite: each one runs and is compared against its
recorded output, so a change that breaks real Elin code fails the build.
