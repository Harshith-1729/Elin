"""The interpreter: walks the AST and makes the program happen.

It never touches the terminal itself — everything goes through the
:class:`~elin.runtime.IOHandler` it was given — and it calls every hook in
``self.hooks`` before each statement, so a debugger or an editor can watch a
program run without this module knowing they exist.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import Any, Callable, Optional

from . import ast as A
from .builtins import make_globals
from .errors import (
    CATCHABLE,
    ElinError,
    ElinIndexError,
    ElinInputExhaustedError,
    ElinNameError,
    ElinRuntimeError,
    ElinTypeError,
    ElinValueError,
    ElinZeroDivisionError,
)
from .modules import ALIASES, MODULES
from .parser import parse
from .runtime import (
    BUILTIN_TYPES,
    BoundMethod,
    ConsoleIO,
    ElinArray,
    ElinFunction,
    ElinObject,
    ElinType,
    Environment,
    FieldSpec,
    IOHandler,
    Module,
    NativeFunction,
    ScriptedIO,
    UNSET,
    a,
    coerce,
    default_value,
    to_display,
    type_name,
)


class GiveSignal(Exception):
    """Raised by ``give`` to leave a function with a value."""

    def __init__(self, value: Any) -> None:
        super().__init__("give")
        self.value = value


class _Nothing:
    """The result of a call that gives nothing back."""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "nothing"


NOTHING = _Nothing()

_NUMBERS = ("integer", "decimal")

#: Methods every array understands.
ARRAY_METHODS = ("add", "remove", "length", "insert", "contains", "sort")
#: Methods every piece of text understands.
STRING_METHODS = ("length", "split", "trim", "replace", "upper", "lower")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _text_argument(value: Any, function: str, position: str) -> str:
    if not isinstance(value, str):
        raise ElinTypeError(
            f"The {position} for .{function} has to be text, but this is "
            f"{a(type_name(value))}.",
            hint='Put the text in quotes, such as "a".',
        )
    return value


class Interpreter:
    max_call_depth = 300

    def __init__(
        self,
        io: Optional[IOHandler] = None,
        *,
        statement_limit: Optional[int] = None,
    ) -> None:
        self.io: IOHandler = io if io is not None else ScriptedIO()
        self.globals = Environment(label="the program")
        self.env = self.globals
        self.statement_limit = statement_limit
        self.statements_run = 0
        self.call_stack: list[str] = []
        self.hooks: list[Callable[[A.Stmt, Environment], None]] = []
        #: The one call allowed to give nothing back, because it is a statement.
        self._void_call: Optional[A.Call] = None
        for name, function in make_globals(self.io).items():
            self.globals.values[name] = function
        needed = self.max_call_depth * 25 + 1000
        if sys.getrecursionlimit() < needed:
            sys.setrecursionlimit(needed)

    # -- entry points ----------------------------------------------------
    def run(self, program: A.Program) -> None:
        for statement in program.body:
            if isinstance(statement, A.FunctionDef):
                self.define_function(statement)
            elif isinstance(statement, A.TypeDef):
                self.define_type(statement)
        main = [s for s in program.body if not isinstance(s, (A.FunctionDef, A.TypeDef))]
        self.execute_block(main)

    def execute_block(self, statements: list[A.Stmt]) -> None:
        for statement in statements:
            self.execute(statement)

    # -- dispatch --------------------------------------------------------
    def execute(self, node: A.Stmt) -> None:
        self.statements_run += 1
        if self.statement_limit is not None and self.statements_run > self.statement_limit:
            raise ElinRuntimeError(
                f"The program ran more than {self.statement_limit} steps and was stopped.",
                line=node.line, col=node.col,
                hint="This usually means a loop never reaches its stopping point.",
            )
        for hook in self.hooks:
            hook(node, self.env)
        method = getattr(self, f"exec_{type(node).__name__}", None)
        if method is None:  # pragma: no cover
            raise ElinRuntimeError(
                f"Internal error: no handler for {type(node).__name__}.",
                line=node.line, col=node.col,
            )
        try:
            method(node)
        except ElinError as error:
            self._locate(error, node)
            raise

    def evaluate(self, node: A.Expr) -> Any:
        method = getattr(self, f"eval_{type(node).__name__}", None)
        if method is None:  # pragma: no cover
            raise ElinRuntimeError(
                f"Internal error: no handler for {type(node).__name__}.",
                line=node.line, col=node.col,
            )
        try:
            return method(node)
        except ElinError as error:
            self._locate(error, node)
            raise

    @contextmanager
    def _index_position(self, index_node: A.Expr):
        """Point an out-of-range error at the index, not the bracket."""
        try:
            yield
        except ElinIndexError as error:
            self._locate(error, index_node)
            error.length = _written_width(index_node)
            raise

    @staticmethod
    def _locate(error: ElinError, node: A.Node) -> None:
        if error.line is None:
            error.line = node.line
            error.col = node.col

    # -- definitions ------------------------------------------------------
    def define_function(self, node: A.FunctionDef, owner: Optional[ElinType] = None) -> ElinFunction:
        params = {p.name for p in node.params}
        assigned = collect_assigned(node.body)
        if owner is not None:
            assigned -= set(owner.fields)
        function = ElinFunction(
            node.name, node.params, node.return_type, node.body,
            frozenset(assigned | params), owner, node.line,
        )
        for param in node.params:
            self._check_type_name(param.type_name, param, f"parameter '{param.name}'")
        self._check_type_name(node.return_type, node, f"function '{node.name}'")
        if owner is None:
            existing = self.globals.values.get(node.name)
            if isinstance(existing, NativeFunction):
                raise ElinNameError(
                    f"'{node.name}' is one of Elin's own functions and cannot be replaced.",
                    line=node.line, col=node.col,
                    hint="Choose a different name.",
                )
            self.globals.values[node.name] = function
        return function

    def define_type(self, node: A.TypeDef) -> ElinType:
        type_ = ElinType(node.name, line=node.line)
        for field in node.fields:
            self._check_type_name(field.type_name, field, f"field '{field.name}'")
            type_.fields[field.name] = FieldSpec(field.name, field.type_name, field.default)
        for method in node.methods:
            if method.name in type_.fields:
                raise ElinNameError(
                    f"Type {node.name} has both a field and a function called "
                    f"'{method.name}'.",
                    line=method.line, col=method.col,
                )
            type_.methods[method.name] = self.define_function(method, owner=type_)
        self.globals.values[node.name] = type_
        return type_

    def _check_type_name(self, name: Optional[str], node: A.Node, what: str) -> None:
        if name is None or name in BUILTIN_TYPES:
            return
        if isinstance(self.globals.values.get(name), ElinType):
            return
        raise ElinTypeError(
            f"The type of {what} is written as '{name}', which is not a type Elin knows.",
            line=node.line, col=node.col,
            hint="The built-in types are " + ", ".join(BUILTIN_TYPES) +
                 ", or the name of a type you defined.",
        )

    def exec_FunctionDef(self, node: A.FunctionDef) -> None:
        if node.name not in self.globals.values:
            self.define_function(node)

    def exec_TypeDef(self, node: A.TypeDef) -> None:
        if node.name not in self.globals.values:
            self.define_type(node)

    # -- simple statements -------------------------------------------------
    def exec_Use(self, node: A.Use) -> None:
        module = MODULES.get(node.module)
        if module is None:
            raise ElinNameError(
                f"There is no module called '{node.module}'.",
                line=node.line, col=node.col,
                hint="The modules are: " + ", ".join(sorted(MODULES)) + ".",
            )
        self.globals.values[node.module] = module

    def exec_Assign(self, node: A.Assign) -> None:
        if node.declared_type is not None:
            self._declare(node)
            return
        value = self.evaluate(node.value)
        self.assign_to(node.target, value)

    def _declare(self, node: A.Assign) -> None:
        name = node.target.name  # type: ignore[union-attr]
        wanted = node.declared_type
        assert wanted is not None
        self._check_type_name(wanted, node, f"'{name}'")
        if node.value is None:
            value = ElinArray() if wanted == "array" else default_value(wanted)
        else:
            value = coerce(self.evaluate(node.value), wanted, f"'{name}'")
        if self.env is self.globals or name in self.env.values:
            self.env.declare(name, wanted, value)
        else:  # pragma: no cover - the name is always seeded first
            self.env.declare(name, wanted, value)

    def assign_to(self, target: A.Target, value: Any) -> None:
        if isinstance(target, A.Name):
            self.env.set(target.name, value)
            return
        if isinstance(target, A.Field):
            owner = self.evaluate(target.target)
            if isinstance(owner, ElinObject):
                if not owner.has_field(target.name):
                    raise ElinNameError(
                        f"A {owner.type.name} has no field called '{target.name}'.",
                        line=target.line, col=target.col,
                        hint=_field_hint(owner.type),
                    )
                spec = owner.type.fields[target.name]
                if spec.type_name:
                    value = coerce(value, spec.type_name, f"Field '{target.name}'")
                owner.set_field(target.name, value)
                return
            raise ElinTypeError(
                f"{a(type_name(owner))} has no fields to store into.",
                line=target.line, col=target.col,
            )
        if isinstance(target, A.Index):
            container = self.evaluate(target.target)
            index = self.evaluate(target.index)
            if isinstance(container, ElinArray):
                with self._index_position(target.index):
                    container.set(index, value)
                return
            if isinstance(container, str):
                raise ElinTypeError(
                    "Text cannot be changed one character at a time.",
                    line=target.line, col=target.col,
                    hint="Build a new piece of text instead.",
                )
            raise ElinTypeError(
                f"{a(type_name(container))} cannot be indexed.",
                line=target.line, col=target.col,
            )
        raise ElinRuntimeError(  # pragma: no cover
            "This is not something a value can be stored in.",
            line=target.line, col=target.col,
        )

    def exec_ExpressionStatement(self, node: A.ExpressionStatement) -> None:
        previous = self._void_call
        if isinstance(node.expression, A.Call):
            self._void_call = node.expression
        try:
            self.evaluate(node.expression)
        finally:
            self._void_call = previous

    def exec_Give(self, node: A.Give) -> None:
        if not self.call_stack:
            raise ElinRuntimeError(
                "'give' can only be used inside a function.",
                line=node.line, col=node.col,
            )
        value = self.evaluate(node.value) if node.value is not None else NOTHING
        raise GiveSignal(value)

    # -- blocks -------------------------------------------------------------
    def exec_If(self, node: A.If) -> None:
        if self._condition(node.condition, "an if"):
            self.execute_block(node.body)
        elif node.else_body is not None:
            self.execute_block(node.else_body)

    def exec_While(self, node: A.While) -> None:
        while self._condition(node.condition, "a while"):
            self.execute_block(node.body)

    def exec_RepeatUntil(self, node: A.RepeatUntil) -> None:
        while True:
            self.execute_block(node.body)
            if self._condition(node.condition, "a repeat until"):
                return

    def exec_RepeatTimes(self, node: A.RepeatTimes) -> None:
        count = self.evaluate(node.count)
        if isinstance(count, bool) or not isinstance(count, int):
            raise ElinTypeError(
                f"'repeat ... times' needs a whole number, but this is "
                f"{a(type_name(count))}.",
                line=node.count.line, col=node.count.col,
                hint="For example:  repeat 5 times:",
            )
        if count < 0:
            raise ElinValueError(
                f"A block cannot be repeated {count} times.",
                line=node.count.line, col=node.count.col,
            )
        for _ in range(count):
            self.execute_block(node.body)

    def exec_ForRange(self, node: A.ForRange) -> None:
        start = self._whole_number(node.start, "The starting value of a for loop")
        end = self._whole_number(node.end, "The final value of a for loop")
        step = -1 if node.descending else 1
        counter = start
        while (counter >= end) if node.descending else (counter <= end):
            self.env.set(node.variable, counter)
            self.execute_block(node.body)
            counter += step

    def _whole_number(self, expr: A.Expr, what: str) -> int:
        value = self.evaluate(expr)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ElinTypeError(
                f"{what} has to be a whole number, but this is {a(type_name(value))}.",
                line=expr.line, col=expr.col,
            )
        return value

    def exec_ForEach(self, node: A.ForEach) -> None:
        collection = self.evaluate(node.iterable)
        if isinstance(collection, ElinArray):
            items: list[Any] = list(collection.items)
        elif isinstance(collection, str):
            items = list(collection)
        else:
            raise ElinTypeError(
                f"'for each' goes through an array or some text, but this is "
                f"{a(type_name(collection))}.",
                line=node.iterable.line, col=node.iterable.col,
                hint="To count instead, use:  for i from 1 to 10:",
            )
        for item in items:
            self.env.set(node.variable, item)
            self.execute_block(node.body)

    def exec_Try(self, node: A.Try) -> None:
        for clause in node.catches:
            if clause.error_name is not None and clause.error_name not in CATCHABLE:
                raise ElinNameError(
                    f"There is no kind of error called '{clause.error_name}'.",
                    line=clause.line, col=clause.col,
                    hint="The kinds are: " + ", ".join(sorted(CATCHABLE)) + ".",
                )
        try:
            self.execute_block(node.body)
        except ElinError as error:
            if isinstance(error, ElinInputExhaustedError):
                raise  # the program cannot answer its own missing input, so no catch applies
            for clause in node.catches:
                wanted = CATCHABLE[clause.error_name] if clause.error_name else ElinError
                if isinstance(error, wanted):
                    self.execute_block(clause.body)
                    return
            raise

    def _condition(self, expr: A.Expr, what: str) -> bool:
        value = self.evaluate(expr)
        if not isinstance(value, bool):
            raise ElinTypeError(
                f"{what[0].upper()}{what[1:]} needs something that is true or false, "
                f"but this is {a(type_name(value))}.",
                line=expr.line, col=expr.col,
                hint="Compare something, for example:  count < 10",
            )
        return value

    # -- expressions ---------------------------------------------------------
    def eval_Literal(self, node: A.Literal) -> Any:
        return node.value

    def eval_Name(self, node: A.Name) -> Any:
        value = self.env.get(node.name)
        return self._reject_bare_callable(value, node.name, node)

    def _reject_bare_callable(self, value: Any, name: str, node: A.Node) -> Any:
        """Principle 10: every call uses brackets, so a bare name is a mistake."""
        if isinstance(value, (ElinFunction, NativeFunction, BoundMethod)):
            raise ElinTypeError(
                f"'{name}' is a function, so it needs brackets.",
                line=node.line, col=node.col,
                hint=f"Write {name}() to call it.",
            )
        if isinstance(value, ElinType):
            raise ElinTypeError(
                f"'{name}' is a type, not a value.",
                line=node.line, col=node.col,
                hint=f"Write {name}() to make one.",
            )
        return value

    def eval_ArrayLiteral(self, node: A.ArrayLiteral) -> ElinArray:
        return ElinArray([self.evaluate(item) for item in node.items])

    def eval_Index(self, node: A.Index) -> Any:
        container = self.evaluate(node.target)
        index = self.evaluate(node.index)
        if isinstance(container, ElinArray):
            with self._index_position(node.index):
                return container.get(index)
        if isinstance(container, str):
            if isinstance(index, bool) or not isinstance(index, int):
                raise ElinTypeError(
                    f"An index has to be a whole number, but this is "
                    f"{a(type_name(index))}.",
                    line=node.index.line, col=node.index.col,
                )
            if index < 0 or index >= len(container):
                raise ElinIndexError(
                    f"Index {index} is outside this text, which has "
                    f"{len(container)} character{'' if len(container) == 1 else 's'}.",
                    line=node.index.line, col=node.index.col,
                    hint=f"Elin counts from 0, so the valid indices are 0 to "
                         f"{max(0, len(container) - 1)}.",
                )
            return container[index]
        raise ElinTypeError(
            f"{a(type_name(container))} cannot be indexed with [ ].",
            line=node.line, col=node.col,
            hint="Only arrays and text can be indexed.",
        )

    def eval_Field(self, node: A.Field) -> Any:
        target = self.evaluate(node.target)
        member = self._member(target, node.name, node, for_call=False)
        return member

    def eval_Unary(self, node: A.Unary) -> Any:
        value = self.evaluate(node.operand)
        if node.op == "-":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ElinTypeError(
                    f"A minus sign needs a number, but this is {a(type_name(value))}.",
                    line=node.line, col=node.col,
                )
            return -value
        if not isinstance(value, bool):
            raise ElinTypeError(
                f"'not' needs something that is true or false, but this is "
                f"{a(type_name(value))}.",
                line=node.line, col=node.col,
            )
        return not value

    def eval_Logical(self, node: A.Logical) -> bool:
        left = self._boolean_operand(node.left, node.op)
        if node.op == "and" and not left:
            return False
        if node.op == "or" and left:
            return True
        return self._boolean_operand(node.right, node.op)

    def _boolean_operand(self, expr: A.Expr, op: str) -> bool:
        value = self.evaluate(expr)
        if not isinstance(value, bool):
            raise ElinTypeError(
                f"'{op}' joins two things that are true or false, but this is "
                f"{a(type_name(value))}.",
                line=expr.line, col=expr.col,
            )
        return value

    def eval_Binary(self, node: A.Binary) -> Any:
        left = self.evaluate(node.left)
        right = self.evaluate(node.right)
        op = node.op
        written = node.phrase or f"'{op}'"

        if op in ("in", "not in"):
            found = self._membership(left, right, node)
            return found if op == "in" else not found
        if op == "divisible":
            return self._divisible(left, right, node)
        if op in ("==", "!="):
            same = self._equal(left, right)
            return same if op == "==" else not same
        if op in ("<", ">", "<=", ">="):
            return self._order(op, left, right, node, written)
        return self._arithmetic(op, left, right, node, written)

    def _equal(self, left: Any, right: Any) -> bool:
        left_kind, right_kind = type_name(left), type_name(right)
        if left_kind != right_kind and not (
            left_kind in _NUMBERS and right_kind in _NUMBERS
        ):
            # Different kinds of thing are simply not equal.
            return False
        if isinstance(left, ElinObject):
            return left is right
        return bool(left == right)

    def _order(self, op: str, left: Any, right: Any, node: A.Binary, written: str) -> bool:
        left_kind, right_kind = type_name(left), type_name(right)
        comparable = (
            (left_kind in _NUMBERS and right_kind in _NUMBERS)
            or (left_kind == "string" and right_kind == "string")
        )
        if not comparable:
            raise ElinTypeError(
                f"{written} cannot compare {a(left_kind)} with {a(right_kind)}.",
                line=node.line, col=node.col,
                hint="Only numbers can be ordered, and text against text."
                if "boolean" in (left_kind, right_kind)
                else "Convert one of them first.",
            )
        return {
            "<": left < right,
            ">": left > right,
            "<=": left <= right,
            ">=": left >= right,
        }[op]

    def _membership(self, needle: Any, haystack: Any, node: A.Binary) -> bool:
        if isinstance(haystack, ElinArray):
            return any(self._equal(needle, item) for item in haystack.items)
        if isinstance(haystack, str):
            if not isinstance(needle, str):
                raise ElinTypeError(
                    f"Only text can be looked for inside text, but this is "
                    f"{a(type_name(needle))}.",
                    line=node.line, col=node.col,
                )
            return needle in haystack
        raise ElinTypeError(
            f"'is in' looks inside an array or some text, but this is "
            f"{a(type_name(haystack))}.",
            line=node.line, col=node.col,
        )

    def _divisible(self, left: Any, right: Any, node: A.Binary) -> bool:
        for value, which in ((left, "left"), (right, "right")):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ElinTypeError(
                    f"'is divisible by' works with whole numbers, but the {which} "
                    f"one is {a(type_name(value))}.",
                    line=node.line, col=node.col,
                    hint="Use integer(...) to convert it.",
                )
        if right == 0:
            raise ElinZeroDivisionError(
                "Nothing is divisible by zero.",
                line=node.line, col=node.col,
            )
        return left % right == 0

    def _arithmetic(self, op: str, left: Any, right: Any, node: A.Binary,
                    written: str) -> Any:
        left_kind, right_kind = type_name(left), type_name(right)

        if op == "+" and left_kind == "string" and right_kind == "string":
            return left + right
        if op == "+" and "string" in (left_kind, right_kind):
            other = right_kind if left_kind == "string" else left_kind
            raise ElinTypeError(
                f"Text and {a(other)} cannot be joined with +.",
                line=node.line, col=node.col,
                hint='Convert it first, for example:  "Age: " + string(age)',
            )

        if left_kind not in _NUMBERS or right_kind not in _NUMBERS:
            raise ElinTypeError(
                f"{written} needs two numbers, but it was given {a(left_kind)} "
                f"and {a(right_kind)}.",
                line=node.line, col=node.col,
                hint="Text is joined with +, and only when both sides are text.",
            )

        if op == "/":
            if right == 0:
                raise ElinZeroDivisionError(
                    "A number cannot be divided by zero.",
                    line=node.line, col=node.col,
                    hint="Check the divisor before dividing.",
                )
            return left / right  # division always gives a decimal
        if op == "%":
            if left_kind != "integer" or right_kind != "integer":
                raise ElinTypeError(
                    "% gives the remainder of whole numbers, but it was given "
                    f"{a(left_kind)} and {a(right_kind)}.",
                    line=node.line, col=node.col,
                    hint="Use integer(...) to convert them.",
                )
            if right == 0:
                raise ElinZeroDivisionError(
                    "There is no remainder when dividing by zero.",
                    line=node.line, col=node.col,
                )
            return left % right
        return {"+": left + right, "-": left - right, "*": left * right}[op]

    # -- calls ----------------------------------------------------------------
    def eval_Call(self, node: A.Call) -> Any:
        callee = self._resolve_callee(node.callee)
        args = [self.evaluate(argument) for argument in node.args]
        result = self.call(callee, args, node)
        if result is NOTHING and node is not self._void_call:
            name = getattr(callee, "name", "This call")
            raise ElinTypeError(
                f"{name}() does not give a value back, so there is nothing to use here.",
                line=node.line, col=node.col,
                hint=f"Add 'gives <type>' to {name} and a 'give' inside it if it should.",
            )
        return result

    def _resolve_callee(self, node: A.Expr) -> Any:
        """Like evaluate(), but a function found here is meant to be called."""
        if isinstance(node, A.Name):
            return self.env.get(node.name)
        if isinstance(node, A.Field):
            target = self.evaluate(node.target)
            return self._member(target, node.name, node, for_call=True)
        return self.evaluate(node)

    def _member(self, target: Any, name: str, node: A.Node, *, for_call: bool) -> Any:
        if isinstance(target, ElinObject):
            if name in target.type.methods:
                method = BoundMethod(target.type.methods[name], target)
                return method if for_call else self._needs_brackets(name, node)
            if target.has_field(name):
                return target.get_field(name)
            raise ElinNameError(
                f"A {target.type.name} has no field or function called '{name}'.",
                line=node.line, col=node.col,
                hint=_field_hint(target.type),
            )
        if isinstance(target, Module):
            if name not in target.members:
                raise ElinNameError(
                    f"The {target.name} module has nothing called '{name}'.",
                    line=node.line, col=node.col,
                    hint=_module_hint(target, name),
                )
            member = target.members[name]
            if isinstance(member, NativeFunction):
                return member if for_call else self._needs_brackets(
                    f"{target.name}.{name}", node
                )
            if for_call:
                raise ElinTypeError(
                    f"{target.name}.{name} is a value, not a function.",
                    line=node.line, col=node.col,
                    hint=f"Write {target.name}.{name} without brackets.",
                )
            return member
        if isinstance(target, ElinArray):
            if name in ARRAY_METHODS:
                return (self._array_method(target, name) if for_call
                        else self._needs_brackets(name, node))
            raise ElinNameError(
                f"An array has nothing called '{name}'.",
                line=node.line, col=node.col,
                hint="Arrays have .add(...), .remove(...), .insert(...), "
                     ".contains(...), .sort() and .length().",
            )
        if isinstance(target, str):
            if name in STRING_METHODS:
                return (self._string_method(target, name) if for_call
                        else self._needs_brackets(name, node))
            raise ElinNameError(
                f"Text has nothing called '{name}'.",
                line=node.line, col=node.col,
                hint="Text has .length(), .split(...), .trim(), "
                     ".replace(...), .upper() and .lower().",
            )
        raise ElinTypeError(
            f"{a(type_name(target))} has no fields or functions.",
            line=node.line, col=node.col,
        )

    @staticmethod
    def _needs_brackets(name: str, node: A.Node) -> Any:
        written = _source_name(node) or name
        raise ElinTypeError(
            f"'{name}' is a function, so it needs brackets.",
            line=node.line, col=node.col,
            hint=f"Write {written}() to call it.",
        )

    def _array_method(self, array: ElinArray, name: str) -> NativeFunction:
        if name == "add":
            return NativeFunction(
                "add", ("value",), lambda value: array.items.append(value), 1, 1,
                gives_value=False,
            )
        if name == "remove":
            def remove(value: Any) -> None:
                for index, item in enumerate(array.items):
                    if self._equal(value, item):
                        del array.items[index]
                        return
                raise ElinValueError(
                    f"{to_display(value)} is not in this array, so it cannot be removed.",
                    hint="Check with 'is in' first.",
                )
            return NativeFunction("remove", ("value",), remove, 1, 1, gives_value=False)
        if name == "insert":
            def insert(position: Any, value: Any) -> None:
                if isinstance(position, bool) or not isinstance(position, int):
                    raise ElinTypeError(
                        f"The position for .insert has to be a whole number, but this is "
                        f"{a(type_name(position))}.",
                        hint="Use integer(...) if you need to convert it.",
                    )
                if position < 0 or position > len(array.items):
                    raise ElinIndexError(
                        f"Position {position} is outside this array, which has "
                        f"{len(array.items)} item{'' if len(array.items) == 1 else 's'}.",
                        hint=f"Positions run from 0 to {len(array.items)}. The new item "
                             "goes in front of the item at that position.",
                    )
                array.items.insert(position, value)
            return NativeFunction("insert", ("position", "value"), insert, 2, 2, gives_value=False)
        if name == "contains":
            return NativeFunction(
                "contains", ("value",),
                lambda value: any(self._equal(value, item) for item in array.items), 1, 1,
            )
        if name == "sort":
            def sort() -> None:
                items = array.items
                if all(_is_number(item) for item in items) or all(isinstance(item, str) for item in items):
                    items.sort()
                    return
                raise ElinTypeError(
                    "This array cannot be sorted because it mixes numbers and text.",
                    hint="Sort an array that holds only numbers, or only text.",
                )
            return NativeFunction("sort", (), sort, 0, 0, gives_value=False)
        return NativeFunction("length", (), lambda: len(array), 0, 0)

    def _string_method(self, text: str, name: str) -> NativeFunction:
        if name == "split":
            def split(separator: Any) -> ElinArray:
                separator = _text_argument(separator, "split", "separator")
                if separator == "":
                    raise ElinValueError(
                        "The separator for .split cannot be empty.",
                        hint='Split on something such as a space, " " or a comma, ",".',
                    )
                return ElinArray(text.split(separator))
            return NativeFunction("split", ("separator",), split, 1, 1)
        if name == "trim":
            return NativeFunction("trim", (), lambda: text.strip(), 0, 0)
        if name == "replace":
            def replace(old: Any, new: Any) -> str:
                old = _text_argument(old, "replace", "old text")
                new = _text_argument(new, "replace", "new text")
                if old == "":
                    raise ElinValueError(
                        "The text to replace cannot be empty.",
                        hint='Give the text to find, such as "cat".',
                    )
                return text.replace(old, new)
            return NativeFunction("replace", ("old", "new"), replace, 2, 2)
        if name == "upper":
            return NativeFunction("upper", (), lambda: text.upper(), 0, 0)
        if name == "lower":
            return NativeFunction("lower", (), lambda: text.lower(), 0, 0)
        return NativeFunction("length", (), lambda: len(text), 0, 0)

    def call(self, callee: Any, args: list[Any], node: A.Node) -> Any:
        if isinstance(callee, NativeFunction):
            self._check_native_arity(callee, args, node)
            result = callee.call(*args)
            return NOTHING if not callee.gives_value else result
        if isinstance(callee, ElinType):
            return self._make_instance(callee, args, node)
        if isinstance(callee, BoundMethod):
            return self._call_function(callee.function, args, node, callee.instance)
        if isinstance(callee, ElinFunction):
            return self._call_function(callee, args, node, None)
        raise ElinTypeError(
            f"{a(type_name(callee))} cannot be called.",
            line=node.line, col=node.col,
            hint="Only functions and types are called with brackets.",
        )

    @staticmethod
    def _check_native_arity(callee: NativeFunction, args: list[Any], node: A.Node) -> None:
        if len(args) < callee.min_args or (
            callee.max_args is not None and len(args) > callee.max_args
        ):
            wanted = (
                f"{callee.min_args}" if callee.min_args == callee.max_args
                else f"{callee.min_args} to {callee.max_args}"
            )
            raise ElinTypeError(
                f"{callee.name}() takes {wanted} value(s), but {len(args)} were given.",
                line=node.line, col=node.col,
                hint=f"It is used like:  {callee.signature}",
            )

    def _make_instance(self, type_: ElinType, args: list[Any], node: A.Node) -> ElinObject:
        if args:
            raise ElinTypeError(
                f"{type_.name}() is made with no values.",
                line=node.line, col=node.col,
                hint=f"Make it first, then set its fields:  thing = {type_.name}()",
            )
        instance = ElinObject(type_)
        for name, spec in type_.fields.items():
            if spec.default is not None:
                value = self.evaluate(spec.default)
                if spec.type_name:
                    value = coerce(value, spec.type_name, f"Field '{name}'")
            elif spec.type_name == "array":
                value = ElinArray()
            elif spec.type_name in BUILTIN_TYPES:
                value = default_value(spec.type_name)
            else:
                value = UNSET
            instance.fields[name] = value
        return instance

    def _call_function(self, function: ElinFunction, args: list[Any], node: A.Node,
                       instance: Optional[ElinObject]) -> Any:
        if len(args) != len(function.params):
            owner = f"{function.owner.name}." if function.owner else ""
            raise ElinTypeError(
                f"{owner}{function.name}() takes {len(function.params)} value(s), "
                f"but {len(args)} were given.",
                line=node.line, col=node.col,
                hint=f"It is defined as:  {function.signature}",
            )
        if len(self.call_stack) >= self.max_call_depth:
            raise ElinRuntimeError(
                f"{function.name}() has called itself more than "
                f"{self.max_call_depth} times without stopping.",
                line=node.line, col=node.col,
                hint="Check that there is a case where it stops calling itself.",
            )

        local = Environment(parent=self.globals, label=f"{function.name}()",
                            instance=instance)
        local.seed(function.local_names)
        for param, value in zip(function.params, args):
            if param.type_name:
                value = coerce(value, param.type_name, f"Parameter '{param.name}'")
                local.declared[param.name] = param.type_name
            local.values[param.name] = value

        previous = self.env
        self.env = local
        self.call_stack.append(function.name)
        try:
            self.execute_block(function.body)
        except GiveSignal as given:
            return self._given_value(function, given.value, node)
        except RecursionError:  # pragma: no cover - backstop
            raise ElinRuntimeError(
                f"{function.name}() nested too deeply to continue.",
                line=node.line, col=node.col,
            ) from None
        finally:
            self.call_stack.pop()
            self.env = previous

        if function.return_type is not None:
            raise ElinRuntimeError(
                f"{function.name}() promises to give {a(function.return_type)}, but it "
                "reached the end without a 'give'.",
                line=node.line, col=node.col,
                hint="Every way through the function has to end with 'give'.",
            )
        return NOTHING

    def _given_value(self, function: ElinFunction, value: Any, node: A.Node) -> Any:
        if function.return_type is None:
            if value is NOTHING:
                return NOTHING
            raise ElinTypeError(
                f"{function.name}() gives a value back, but it does not say what kind.",
                line=node.line, col=node.col,
                hint=f"Add 'gives <type>':  function {function.name}(...) gives "
                     f"{type_name(value)}:",
            )
        if value is NOTHING:
            raise ElinRuntimeError(
                f"{function.name}() promises to give {a(function.return_type)}, but this "
                "'give' has no value after it.",
                line=node.line, col=node.col,
            )
        try:
            return coerce(value, function.return_type, f"{function.name}()")
        except ElinTypeError as error:
            raise ElinTypeError(
                f"{function.name}() promises to give {a(function.return_type)}, but it "
                f"gave {a(type_name(value))}.",
                line=node.line, col=node.col,
                hint=error.hint,
            ) from None


def _module_hint(module: Module, wanted: str) -> str:
    """Point at the Elin spelling when the name is one people reach for."""
    instead = ALIASES.get(wanted)
    if instead is not None and instead in module.members:
        return f"Elin calls that {module.name}.{instead}(...)."
    close = [name for name in sorted(module.members) if name.startswith(wanted[:3])]
    if close:
        return f"Did you mean {', '.join(module.name + '.' + n for n in close)}?"
    return f"It has: {', '.join(sorted(module.members))}."


def _written_width(node: A.Expr) -> int:
    """Roughly how wide an expression is on the page, for the caret."""
    if isinstance(node, A.Literal):
        return len(to_display(node.value))
    if isinstance(node, A.Name):
        return len(node.name)
    return 1


def _source_name(node: A.Node) -> Optional[str]:
    """Render an expression roughly as it was written, for hints."""
    if isinstance(node, A.Name):
        return node.name
    if isinstance(node, A.Field):
        target = _source_name(node.target)
        return f"{target}.{node.name}" if target else node.name
    if isinstance(node, A.Index):
        target = _source_name(node.target)
        return f"{target}[...]" if target else None
    if isinstance(node, A.Call):
        target = _source_name(node.callee)
        return f"{target}(...)" if target else None
    return None


def _field_hint(type_: ElinType) -> str:
    names = list(type_.fields) + [f"{name}()" for name in type_.methods]
    if not names:  # pragma: no cover
        return f"{type_.name} has nothing in it."
    return f"A {type_.name} has: {', '.join(names)}."


def collect_assigned(body: list[A.Stmt]) -> set[str]:
    """Every name a block stores something in — the function's own variables."""
    found: set[str] = set()

    def walk(statements: list[A.Stmt]) -> None:
        for statement in statements:
            if isinstance(statement, A.Assign) and isinstance(statement.target, A.Name):
                found.add(statement.target.name)
            elif isinstance(statement, A.ForEach):
                found.add(statement.variable)
                walk(statement.body)
            elif isinstance(statement, A.ForRange):
                found.add(statement.variable)
                walk(statement.body)
            elif isinstance(statement, A.If):
                walk(statement.body)
                walk(statement.else_body or [])
            elif isinstance(statement, (A.While, A.RepeatTimes, A.RepeatUntil)):
                walk(statement.body)
            elif isinstance(statement, A.Try):
                walk(statement.body)
                for clause in statement.catches:
                    walk(clause.body)

    walk(body)
    return found


def run_source(
    source: str,
    io: Optional[IOHandler] = None,
    filename: str = "<input>",
    statement_limit: Optional[int] = None,
) -> Interpreter:
    """Read and run *source*, returning the interpreter so state can be checked."""
    program = parse(source, filename)
    interpreter = Interpreter(io, statement_limit=statement_limit)
    interpreter.run(program)
    return interpreter
