# Decisions the handbook left open

Draft 0.3 fixes the syntax but not every rule an interpreter needs. Each entry
below is a question the handbook does not answer, what this implementation
does, and why. **These are proposals, not facts about Elin** — you designed the
language, so any of them is yours to overrule, and each is a small change.

---

## 1. Missing keywords

The handbook's keyword list omits the words the English comparisons need, yet
section 27 uses `is divisible by`. The full set needed is:

    equal  greater  less  than  at  least  most  divisible  by

**Decision:** they are recognised **only directly after `is`**, and are
ordinary names everywhere else. So a program can still have a variable called
`least`, `by` or `than`, which a beginner might well write. `to`, `in` and
`not` were already keywords.

Add them to the handbook's keyword list, or keep them contextual as here.

## 2. `in` is both a keyword and a function

`for each x in names` uses `in` as a keyword; `name = in()` uses it as the name
of a function. **Decision:** a `(` immediately after `in` settles it. There is
no case where both readings make sense, so nothing is ambiguous — but it is
worth knowing the collision exists. Renaming the function (`ask()`, `read()`)
would remove it.

## 3. What `/` gives

**Decision:** division always gives a **decimal**, so `10 / 2` is `5.0`, not
`5`. This matches Python 3 and keeps `integer` and `decimal` visibly different.
The alternative — whole numbers when they divide evenly — hides the distinction
the language just taught.

`%` works on whole numbers only, and says so when given a decimal.

## 4. Typed variables versus inferred ones

**Decision:** a variable written with a type keeps it. `age: integer = 16`
followed by `age = "sixteen"` is an error. A variable written without a type is
free to change. That makes the annotation mean something rather than being
decoration.

A whole number is accepted wherever a decimal is wanted (`height: decimal = 2`
stores `2.0`); nothing else converts on its own.

## 5. What a field holds before it is set

**Decision:** a field of a built-in type starts at that type's empty value —
`0`, `0.0`, `""`, `false`, `[]` — so `Person()` is immediately usable. A field
whose type is another user-defined type starts empty and says so when read,
because there is no sensible object to invent.

Fields may also be given a default: `name: string = "unknown"`. That is an
addition, not in the handbook.

## 6. What a method can see

Section 24 shows a method using `name` with no prefix, so **a method sees its
own object's fields directly**, and assigning to a field name inside a method
writes the field. A parameter of the same name wins, which is what section 24
does by naming its parameter `other`.

There is no `self` or `this`.

## 7. Scope inside a function

The awkward case: a function assigns to a name that is also a global.

**Decision:** assigning to a name anywhere in a function makes it that
function's own variable, as in Python. But rather than Python's baffling
`UnboundLocalError`, reading it first says exactly what happened:

```
'total' is used here before it has been given a value.
Hint: This is add()'s own 'total', because add() stores something in it.
      The outer 'total' is a different variable — pass it in as a parameter
      if you meant that one.
```

A function can read globals it does not assign to. It cannot see the variables
of whoever called it.

## 8. Every call uses brackets — enforced

Section 10 says `greet` and `numbers.length` are never written. **Decision:**
they are errors, not values. Using a function's name without brackets says so
and shows the corrected line. The cost is that functions cannot be passed
around as values, which the handbook does not ask for.

## 9. Conditions must be true or false

**Decision:** `if 1:` is an error, not "1 is truthy". Elin has a `boolean`
type, and inventing truthiness rules for every other type is exactly the kind
of hidden rule a beginner trips over.

## 10. Comparing different kinds of thing

**Decision:** `1 == "1"` is `false`, not an error — asking whether two things
are equal is reasonable whatever they are. But `1 < "one"` **is** an error,
because there is no honest answer. `true > false` is an error too.

## 11. `out` with several values

The handbook only shows `out(x)`. **Decision:** `out` takes any number of
values and puts a space between them, so `out("Total:", 42)` works. Remove it
if you want `+` to be the only way to combine.

`in(prompt)` writes the prompt with no newline after it, then reads.

## 12. The kinds of error `catch` can name

Section 26 mentions `ValueError` and nothing else. **Decision:** the set is

    Error  NameError  TypeError  ValueError  IndexError  ZeroDivisionError  RuntimeError

`catch Error:` is the same as a plain `catch:`. Several `catch` clauses may
follow one `try`, tried in order, and a plain `catch` has to come last —
anything after it could never run. There is no way to raise an error on
purpose, because the handbook does not describe one.

## 13. `remove` takes a value, not a position

Section 14 does `numbers.remove(4)` on `[3, 4, 7, 12]`, where `4` is a value in
the array but not a valid index. **Decision:** `remove` takes the value, and
removes the first one that matches. Removing something that is not there is an
error rather than a silent no-op.

## 14. Small additions

Things not in the handbook that seemed too useful to leave out. Each is easy to
remove.

* `"text".length()` — text has the same `.length()` arrays do.
* `boolean(x)` alongside `integer`, `decimal` and `string`.
* Text may be indexed: `"Hello"[1]` is `"e"`. It cannot be changed in place.
* `for each letter in "abc"` goes through text.
* Single quotes work for text as well as double.
* `\n`, `\t`, `\\`, `\"` and `\'` inside text.
* A trailing comma in an array literal, and an array literal spread over
  several lines.
* The `math` module beyond `pi` and `sqrt` — see §17 below.

## 15. Things deliberately left out

* **Nested functions and types.** A `function` inside a `function` is refused,
  with a message saying where it belongs. Nothing in the handbook needs it.
* **A `nothing` / `null` value.** A function with no `gives` returns nothing,
  and *using* that nothing is an error rather than a value that spreads
  through the program.
* **Truthiness, `elif`, `+=`, `break`, `continue`, iterating a range
  backwards with a step.** None appear in the handbook. `break` and
  `continue` are the two most likely to be wanted next.

## 16. What `math.log` means

The handbook fixes only `math.pi` and `math.sqrt`. Logarithms need a decision
that has no safe default, because the two audiences disagree:

* In a maths lesson, `log x` means **base 10** and `ln x` is the natural one.
* In most programming languages, a bare `log` means the **natural** logarithm.

**Decision:** Elin follows the maths lesson, because that is who it is for.

    math.log(1000)     ->  3.0        base 10
    math.log(8, 2)     ->  3.0        any base
    math.ln(math.e)    ->  1.0        natural
    math.log2(1024)    -> 10.0

Someone reaching for `math.log10` is told `Elin calls that math.log(...)`,
so the habit from another language does not silently give a wrong answer.

If you would rather follow the programming convention, swap the bodies of
`_log` and `_ln` in `modules.py` and the tests will tell you what else moved.

## 17. What is in the math module

Everything except `pi` and `sqrt` is a proposal. Names are plain English words
rather than the abbreviations other languages use, which is why it is
`math.ceiling` and not `math.ceil`, and `math.hypotenuse` rather than
`math.hypot`. Familiar-but-wrong spellings are recognised and corrected in the
error message rather than silently failing.

| | |
|---|---|
| constants | `pi` `e` `tau` `infinity` |
| roots and powers | `sqrt` `root(value, degree)` `power` `exp` |
| logarithms | `log(value)` `log(value, base)` `ln` `log2` |
| trigonometry | `sin` `cos` `tan` `arcsin` `arccos` `arctan` `arctan2` `degrees` `radians` `hypotenuse` |
| whole numbers | `factorial` `gcd` `lcm` |
| rounding | `abs` `round(value)` `round(value, places)` `floor` `ceiling` `truncate` `sign` |
| lists of numbers | `smallest` `largest` `total` |
| chance | `random()` `random_between(low, high)` |

Two details worth knowing:

* **`math.round` goes away from zero on a half**, so `round(2.5)` is `3` and
  `round(-2.5)` is `-3` — what a maths lesson teaches. Python rounds halves to
  the nearest even number, which surprises people.
* **`smallest`, `largest` and `total` take either an array or several
  numbers**, so both `math.largest(readings)` and `math.largest(3, 9, 2)`
  work.

Every one of these refuses impossible input with an explanation rather than a
strange number: the square root of a negative, the logarithm of zero, an even
root of a negative, `arcsin` outside -1 to 1, a factorial of a decimal.

## 18. Layout rules

* Tabs advance to the next multiple of four. A file that indents with **both**
  tabs and spaces is refused, because the difference is invisible.
* A block's body must be on the following lines: `if x: out(1)` on one line is
  refused, since "indentation defines blocks" is a stated principle.
* Blank lines and comment-only lines never affect indentation.
* A line inside unclosed `(` or `[` continues onto the next line.
