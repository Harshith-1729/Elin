"""Parser: tokens -> AST.

Expressions use precedence climbing; statements use recursive descent over the
INDENT/DEDENT tokens the lexer produced.

Elin lets a comparison be written either as a symbol or in English, and the
two produce exactly the same tree::

    x > 5
    x is greater than 5

The English words after ``is`` are matched here rather than reserved in the
lexer, so a program may still use ``least``, ``by`` or ``than`` as names.
"""

from __future__ import annotations

from typing import Optional

from . import ast as A
from .errors import ElinSyntaxError
from .lexer import tokenize
from .tokens import T, Token

_COMPARISONS = {
    T.EQ: "==",
    T.NE: "!=",
    T.LT: "<",
    T.GT: ">",
    T.LE: "<=",
    T.GE: ">=",
}

_ADDITIVE = {T.PLUS: "+", T.MINUS: "-"}
_MULTIPLICATIVE = {T.STAR: "*", T.SLASH: "/", T.PERCENT: "%"}

#: is <words...> -> (operator, how it reads back in a message)
_IS_PHRASES: dict[tuple[str, ...], tuple[str, str]] = {
    ("equal", "to"): ("==", "is equal to"),
    ("not", "equal", "to"): ("!=", "is not equal to"),
    ("greater", "than"): (">", "is greater than"),
    ("less", "than"): ("<", "is less than"),
    ("at", "least"): (">=", "is at least"),
    ("at", "most"): ("<=", "is at most"),
    ("in",): ("in", "is in"),
    ("not", "in"): ("not in", "is not in"),
    ("divisible", "by"): ("divisible", "is divisible by"),
}

_PHRASE_LIST = ", ".join(sorted(reading for _, reading in _IS_PHRASES.values()))


class Parser:
    def __init__(self, tokens: list[Token], filename: str = "<input>") -> None:
        self.tokens = tokens
        self.filename = filename
        self.pos = 0
        #: How many function/type bodies deep the parser currently is.
        self.depth = 0
        #: True while reading the members of a type, so its functions are
        #: methods rather than illegal nested functions.
        self.in_type = False

    # -- token helpers ---------------------------------------------------
    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        return self.tokens[min(self.pos + offset, len(self.tokens) - 1)]

    def advance(self) -> Token:
        token = self.tokens[self.pos]
        if token.type is not T.EOF:
            self.pos += 1
        return token

    def check(self, *types: T) -> bool:
        return self.current.type in types

    def match(self, *types: T) -> Optional[Token]:
        if self.check(*types):
            return self.advance()
        return None

    def expect(self, type_: T, what: str, hint: Optional[str] = None) -> Token:
        if self.current.type is type_:
            return self.advance()
        raise self.error(f"Expected {what}, but found {self.current.describe()}.", hint=hint)

    def error(self, message: str, token: Optional[Token] = None,
              hint: Optional[str] = None) -> ElinSyntaxError:
        token = token or self.current
        if token.type in (T.EOF, T.NEWLINE, T.INDENT, T.DEDENT):
            anchor = self._last_content_token()
            if anchor is not None:
                return ElinSyntaxError(
                    message, line=anchor.line,
                    col=anchor.col + len(anchor.lexeme or " "), hint=hint,
                )
        return ElinSyntaxError(
            message, line=token.line, col=token.col,
            length=max(1, len(token.lexeme)), hint=hint,
        )

    def _last_content_token(self) -> Optional[Token]:
        for i in range(min(self.pos, len(self.tokens) - 1), -1, -1):
            token = self.tokens[i]
            if token.type not in (T.EOF, T.NEWLINE, T.INDENT, T.DEDENT):
                return token
        return None

    def end_statement(self) -> None:
        if self.check(T.NEWLINE):
            self.advance()
            return
        if self.check(T.EOF, T.DEDENT):
            return
        raise self.error(
            f"Expected the end of the line, but found {self.current.describe()}.",
            hint="Each Elin statement goes on its own line.",
        )

    # -- entry points ----------------------------------------------------
    def parse_program(self) -> A.Program:
        first = self.current
        body = self.parse_statements()
        if not self.check(T.EOF):
            raise self._unexpected_statement_error()
        return A.Program(body, line=first.line, col=first.col)

    def parse_statements(self) -> list[A.Stmt]:
        statements: list[A.Stmt] = []
        while not self.check(T.EOF, T.DEDENT):
            if self.match(T.NEWLINE):
                continue
            statements.append(self.parse_statement())
        return statements

    def parse_body(self, opener: str) -> list[A.Stmt]:
        """``: NEWLINE INDENT statements DEDENT`` — the body of any block."""
        self.expect(
            T.COLON, f"':' at the end of the {opener} line",
            hint=f"Every {opener} line ends with a colon.",
        )
        if not self.check(T.NEWLINE):
            raise self.error(
                f"The body of the {opener} has to start on the next line.",
                hint="Elin uses indentation for blocks, so put the body underneath, "
                     "indented by four spaces.",
            )
        self.advance()
        if not self.check(T.INDENT):
            raise self.error(
                f"The {opener} has no indented body.",
                hint="Indent the lines that belong to it by four spaces.",
            )
        self.advance()
        statements = self.parse_statements()
        self.expect(T.DEDENT, "the end of the block")
        if not statements:  # pragma: no cover - the lexer cannot produce this
            raise self.error(f"The {opener} has an empty body.")
        return statements

    def _unexpected_statement_error(self) -> ElinSyntaxError:
        token = self.current
        if token.type is T.INDENT:
            return self.error(
                "This line is indented further than the line above it, but nothing "
                "there opens a block.",
                hint="A block only opens after a line that ends with a colon.",
            )
        if token.type is T.ELSE:
            return self.error(
                "This 'else' does not belong to any 'if'.",
                hint="An else must line up with the if it belongs to.",
            )
        if token.type is T.CATCH:
            return self.error("This 'catch' does not belong to any 'try'.")
        if token.type is T.GIVES:
            return self.error(
                "'gives' can only appear in a function definition.",
                hint="For example:  function add(a, b) gives integer:",
            )
        return self.error(f"Expected a statement, but found {token.describe()}.")

    # -- statements ------------------------------------------------------
    def parse_statement(self) -> A.Stmt:
        handler = {
            T.IF: self.parse_if,
            T.FOR: self.parse_for,
            T.WHILE: self.parse_while,
            T.REPEAT: self.parse_repeat,
            T.FUNCTION: self.parse_function,
            T.TYPE: self.parse_type,
            T.USE: self.parse_use,
            T.TRY: self.parse_try,
            T.GIVE: self.parse_give,
        }.get(self.current.type)
        if handler is not None:
            return handler()
        return self.parse_simple_statement()

    def parse_simple_statement(self) -> A.Stmt:
        start = self.current
        if start.type in (T.EOF, T.NEWLINE, T.DEDENT, T.INDENT, T.ELSE, T.CATCH, T.GIVES):
            raise self._unexpected_statement_error()

        expression = self.parse_expression()

        if self.check(T.COLON):
            return self.parse_declaration(expression, start)

        if self.match(T.ASSIGN):
            target = self._as_target(expression, start)
            value = self.parse_expression()
            self.end_statement()
            return A.Assign(target, value, line=start.line, col=start.col)

        if self.check(T.EQ):
            raise self.error(
                "'==' asks whether two things are equal; it does not store a value.",
                hint="To store a value, use a single =.",
            )

        self.end_statement()
        self._require_call(expression, start)
        return A.ExpressionStatement(expression, line=start.line, col=start.col)

    def parse_declaration(self, expression: A.Expr, start: Token) -> A.Stmt:
        if not isinstance(expression, A.Name):
            raise self.error(
                "A type can only be given to a plain name.",
                token=start,
                hint="For example:  age: integer = 16",
            )
        self.advance()  # ':'
        type_name = self.parse_type_name()
        value: Optional[A.Expr] = None
        if self.match(T.ASSIGN):
            value = self.parse_expression()
        self.end_statement()
        return A.Assign(
            A.Name(expression.name, line=start.line, col=start.col),
            value,
            declared_type=type_name,
            line=start.line,
            col=start.col,
        )

    def parse_type_name(self) -> str:
        token = self.current
        if token.type is not T.NAME:
            raise self.error(
                f"Expected a type name, but found {token.describe()}.",
                hint="The built-in types are integer, decimal, string, boolean and array.",
            )
        self.advance()
        return token.lexeme

    def _as_target(self, expression: A.Expr, start: Token) -> A.Target:
        if isinstance(expression, (A.Name, A.Field, A.Index)):
            return expression
        if isinstance(expression, A.Call):
            raise self.error(
                "The result of a call cannot be stored into.",
                token=start,
                hint="Store it in a variable first.",
            )
        raise self.error("This is not something a value can be stored in.", token=start)

    def _require_call(self, expression: A.Expr, start: Token) -> None:
        """A statement that is not an assignment has to *do* something."""
        if isinstance(expression, A.Call):
            return
        if isinstance(expression, A.Field):
            raise self.error(
                f"'{expression.name}' is used here without brackets, so nothing happens.",
                token=start,
                hint=f"Every call in Elin uses brackets. Did you mean "
                     f"{_render(expression)}() ?",
            )
        if isinstance(expression, A.Name):
            raise self.error(
                f"'{expression.name}' on its own does nothing.",
                token=start,
                hint=f"To call it, write {expression.name}(). To store a value in it, "
                     f"write {expression.name} = ...",
            )
        if isinstance(expression, A.Binary) and expression.op in ("==", "!="):
            raise self.error(
                "This line compares two values and then throws the answer away.",
                token=start,
                hint="To store a value, use a single =. To act on the answer, "
                     "put it in an if.",
            )
        raise self.error(
            "This line calculates a value but does nothing with it.",
            token=start,
            hint="Store it in a variable, or pass it to out(...).",
        )

    def parse_use(self) -> A.Use:
        start = self.expect(T.USE, "use")
        name = self.expect(
            T.NAME, "a module name after 'use'", hint="For example:  use math"
        ).lexeme
        self.end_statement()
        return A.Use(name, line=start.line, col=start.col)

    def parse_give(self) -> A.Give:
        start = self.expect(T.GIVE, "give")
        value = None
        if not self.check(T.NEWLINE, T.EOF, T.DEDENT):
            value = self.parse_expression()
        self.end_statement()
        return A.Give(value, line=start.line, col=start.col)

    # -- blocks -----------------------------------------------------------
    def parse_if(self) -> A.If:
        start = self.expect(T.IF, "if")
        condition = self.parse_expression()
        body = self.parse_body("if")
        else_body: Optional[list[A.Stmt]] = None
        if self.check(T.ELSE):
            self.advance()
            if self.check(T.IF):
                else_body = [self.parse_if()]
            else:
                else_body = self.parse_body("else")
        return A.If(condition, body, else_body, line=start.line, col=start.col)

    def parse_for(self) -> A.Stmt:
        start = self.expect(T.FOR, "for")
        if self.match(T.EACH):
            variable = self.expect(
                T.NAME, "a name for each item",
                hint="For example:  for each number in numbers:",
            ).lexeme
            self.expect(
                T.IN, "'in' after the item name",
                hint="For example:  for each number in numbers:",
            )
            iterable = self.parse_expression()
            body = self.parse_body("for each")
            return A.ForEach(variable, iterable, body, line=start.line, col=start.col)

        variable = self.expect(
            T.NAME, "a name for the counter after 'for'",
            hint="Elin has two for loops:  for each item in list:  and  for i from 1 to 10:",
        ).lexeme
        self.expect(
            T.FROM, "'from' after the counter name",
            hint="For example:  for i from 1 to 10:",
        )
        first = self.parse_expression()
        descending = False
        if self.match(T.DOWN):
            descending = True
            self.expect(T.TO, "'to' after 'down'", hint="For example:  for i from 10 down to 1:")
        elif self.match(T.UP):
            self.expect(T.TO, "'to' after 'up'", hint="For example:  for i from 1 up to 10:")
        else:
            self.expect(
                T.TO, "'to' after the starting value",
                hint="For example:  for i from 1 to 10:",
            )
        last = self.parse_expression()
        body = self.parse_body("for")
        return A.ForRange(variable, first, last, descending, body,
                          line=start.line, col=start.col)

    def parse_while(self) -> A.While:
        start = self.expect(T.WHILE, "while")
        condition = self.parse_expression()
        body = self.parse_body("while")
        return A.While(condition, body, line=start.line, col=start.col)

    def parse_repeat(self) -> A.Stmt:
        start = self.expect(T.REPEAT, "repeat")
        if self.match(T.UNTIL):
            condition = self.parse_expression()
            body = self.parse_body("repeat until")
            return A.RepeatUntil(condition, body, line=start.line, col=start.col)
        count = self.parse_expression()
        self.expect(
            T.TIMES, "'times' after the number of repeats",
            hint="Elin has two repeats:  repeat 5 times:  and  repeat until x == 10:",
        )
        body = self.parse_body("repeat")
        return A.RepeatTimes(count, body, line=start.line, col=start.col)

    def parse_try(self) -> A.Try:
        start = self.expect(T.TRY, "try")
        body = self.parse_body("try")
        catches: list[A.CatchClause] = []
        while self.check(T.CATCH):
            catch_token = self.advance()
            error_name: Optional[str] = None
            if self.check(T.NAME):
                error_name = self.advance().lexeme
            clause_body = self.parse_body("catch")
            catches.append(
                A.CatchClause(error_name, clause_body,
                              line=catch_token.line, col=catch_token.col)
            )
            if error_name is None and self.check(T.CATCH):
                raise self.error(
                    "A plain 'catch' already catches everything, so nothing after it "
                    "can ever run.",
                    hint="Put the specific catches first and the plain one last.",
                )
        if not catches:
            raise self.error(
                f"The try started on line {start.line} has no catch.",
                hint="Add a catch block saying what to do when something goes wrong.",
            )
        return A.Try(body, catches, line=start.line, col=start.col)

    # -- functions and types ----------------------------------------------
    def parse_function(self) -> A.FunctionDef:
        start = self.expect(T.FUNCTION, "function")
        if self.depth > 0 and not self.in_type:
            raise self.error(
                "A function cannot be defined inside another function.",
                token=start,
                hint="Define functions one after another at the top level.",
            )
        name = self.expect(
            T.NAME, "a name after 'function'",
            hint="For example:  function add(a, b) gives integer:",
        ).lexeme
        params = self.parse_params(name)
        return_type: Optional[str] = None
        if self.match(T.GIVES):
            return_type = self.parse_type_name()
        was_in_type = self.in_type
        self.in_type = False
        self.depth += 1
        body = self.parse_body(f"function '{name}'")
        self.depth -= 1
        self.in_type = was_in_type
        return A.FunctionDef(name, params, return_type, body, line=start.line, col=start.col)

    def parse_params(self, function_name: str) -> list[A.Param]:
        self.expect(
            T.LPAREN, f"'(' after '{function_name}'",
            hint="Every function has brackets, even when it takes nothing: "
                 f"function {function_name}():",
        )
        params: list[A.Param] = []
        if self.match(T.RPAREN):
            return params
        while True:
            token = self.current
            name = self.expect(T.NAME, "a parameter name").lexeme
            type_name = self.parse_type_name() if self.match(T.COLON) else None
            params.append(A.Param(name, type_name, line=token.line, col=token.col))
            if not self.match(T.COMMA):
                break
        self.expect(T.RPAREN, "')' to close the parameter list")
        return params

    def parse_type(self) -> A.TypeDef:
        start = self.expect(T.TYPE, "type")
        if self.depth > 0:
            raise self.error(
                "A type cannot be defined inside a function or another type.",
                token=start,
            )
        name = self.expect(
            T.NAME, "a name after 'type'", hint="For example:  type Person:"
        ).lexeme
        self.expect(T.COLON, f"':' after 'type {name}'")
        if not self.check(T.NEWLINE):
            raise self.error(
                f"The contents of type {name} must start on the next line.",
                hint="Put the fields and functions underneath, indented.",
            )
        self.advance()
        if not self.check(T.INDENT):
            raise self.error(
                f"Type {name} has no fields or functions.",
                hint="Indent its fields by four spaces.",
            )
        self.advance()

        fields: list[A.FieldDef] = []
        methods: list[A.FunctionDef] = []
        self.depth += 1
        self.in_type = True
        while not self.check(T.DEDENT, T.EOF):
            if self.match(T.NEWLINE):
                continue
            if self.check(T.FUNCTION):
                methods.append(self.parse_function())
                continue
            if self.check(T.TYPE):
                raise self.error(
                    "A type cannot be defined inside another type.",
                    hint="Define it separately, then use its name as a field type.",
                )
            field_token = self.current
            field_name = self.expect(
                T.NAME, f"a field name or a function inside type {name}",
                hint="A field looks like:  name: string",
            ).lexeme
            self.expect(T.COLON, f"':' after the field name '{field_name}'",
                        hint="A field needs a type:  name: string")
            type_name = self.parse_type_name()
            default = self.parse_expression() if self.match(T.ASSIGN) else None
            self.end_statement()
            fields.append(
                A.FieldDef(field_name, type_name, default,
                           line=field_token.line, col=field_token.col)
            )
        self.in_type = False
        self.depth -= 1
        self.expect(T.DEDENT, f"the end of type {name}")
        if not fields and not methods:  # pragma: no cover
            raise self.error(f"Type {name} is empty.")
        return A.TypeDef(name, fields, methods, line=start.line, col=start.col)

    # -- expressions -------------------------------------------------------
    def parse_expression(self) -> A.Expr:
        return self.parse_or()

    def parse_or(self) -> A.Expr:
        left = self.parse_and()
        while self.check(T.OR):
            token = self.advance()
            right = self.parse_and()
            left = A.Logical("or", left, right, line=token.line, col=token.col)
        return left

    def parse_and(self) -> A.Expr:
        left = self.parse_not()
        while self.check(T.AND):
            token = self.advance()
            right = self.parse_not()
            left = A.Logical("and", left, right, line=token.line, col=token.col)
        return left

    def parse_not(self) -> A.Expr:
        if self.check(T.NOT):
            token = self.advance()
            return A.Unary("not", self.parse_not(), line=token.line, col=token.col)
        return self.parse_comparison()

    def parse_comparison(self) -> A.Expr:
        left = self.parse_additive()
        while True:
            if self.current.type in _COMPARISONS:
                token = self.advance()
                right = self.parse_additive()
                left = A.Binary(_COMPARISONS[token.type], left, right,
                                line=token.line, col=token.col)
                continue
            if self.check(T.IS):
                token = self.advance()
                op, phrase = self.parse_is_phrase(token)
                right = self.parse_additive()
                left = A.Binary(op, left, right, phrase=phrase,
                                line=token.line, col=token.col)
                continue
            return left

    def parse_is_phrase(self, is_token: Token) -> tuple[str, str]:
        """Read the words after ``is`` and turn them into an operator."""
        words: list[str] = []
        best: Optional[tuple[str, str]] = None
        consumed = 0
        while len(words) < 3:
            token = self.peek(len(words))
            # 'to', 'in' and 'not' are keywords elsewhere; the rest of the
            # phrase words are ordinary names, so match on the spelling.
            if token.type in (T.NAME, T.TO, T.IN, T.NOT):
                words.append(token.lexeme)
            else:
                break
            found = _IS_PHRASES.get(tuple(words))
            if found is not None:
                best, consumed = found, len(words)
        if best is None:
            raise self.error(
                "'is' has to be followed by one of the comparison phrases.",
                token=is_token,
                hint=f"The phrases are: {_PHRASE_LIST}.",
            )
        for _ in range(consumed):
            self.advance()
        return best

    def parse_additive(self) -> A.Expr:
        left = self.parse_multiplicative()
        while self.current.type in _ADDITIVE:
            token = self.advance()
            right = self.parse_multiplicative()
            left = A.Binary(_ADDITIVE[token.type], left, right,
                            line=token.line, col=token.col)
        return left

    def parse_multiplicative(self) -> A.Expr:
        left = self.parse_unary()
        while self.current.type in _MULTIPLICATIVE:
            token = self.advance()
            right = self.parse_unary()
            left = A.Binary(_MULTIPLICATIVE[token.type], left, right,
                            line=token.line, col=token.col)
        return left

    def parse_unary(self) -> A.Expr:
        if self.check(T.MINUS):
            token = self.advance()
            return A.Unary("-", self.parse_unary(), line=token.line, col=token.col)
        if self.check(T.PLUS):
            self.advance()
            return self.parse_unary()
        return self.parse_postfix()

    def parse_postfix(self) -> A.Expr:
        expression = self.parse_primary()
        while True:
            if self.check(T.LPAREN):
                token = self.advance()
                args: list[A.Expr] = []
                if not self.check(T.RPAREN):
                    args.append(self.parse_expression())
                    while self.match(T.COMMA):
                        args.append(self.parse_expression())
                self.expect(T.RPAREN, "')' to close the arguments")
                expression = A.Call(expression, args, line=token.line, col=token.col)
            elif self.check(T.LBRACKET):
                token = self.advance()
                index = self.parse_expression()
                self.expect(T.RBRACKET, "']' to close the index")
                expression = A.Index(expression, index, line=token.line, col=token.col)
            elif self.check(T.DOT):
                self.advance()
                name_token = self.expect(T.NAME, "a field or function name after '.'")
                expression = A.Field(
                    expression, name_token.lexeme,
                    line=name_token.line, col=name_token.col,
                )
            else:
                return expression

    def parse_primary(self) -> A.Expr:
        token = self.current

        if token.type is T.INTEGER_LIT:
            self.advance()
            return A.Literal(token.value, "integer", line=token.line, col=token.col)
        if token.type is T.DECIMAL_LIT:
            self.advance()
            return A.Literal(token.value, "decimal", line=token.line, col=token.col)
        if token.type is T.STRING_LIT:
            self.advance()
            return A.Literal(token.value, "string", line=token.line, col=token.col)
        if token.type in (T.TRUE, T.FALSE):
            self.advance()
            return A.Literal(token.value, "boolean", line=token.line, col=token.col)

        if token.type is T.NAME:
            self.advance()
            return A.Name(token.lexeme, line=token.line, col=token.col)

        # 'in' is a keyword ("for each x in xs") and also the name of the
        # function that reads a line. A bracket after it settles which is meant.
        if token.type is T.IN and self.peek(1).type is T.LPAREN:
            self.advance()
            return A.Name("in", line=token.line, col=token.col)

        if token.type is T.LPAREN:
            self.advance()
            inner = self.parse_expression()
            self.expect(T.RPAREN, "')' to close the bracket")
            return inner

        if token.type is T.LBRACKET:
            self.advance()
            items: list[A.Expr] = []
            if not self.check(T.RBRACKET):
                items.append(self.parse_expression())
                while self.match(T.COMMA):
                    if self.check(T.RBRACKET):  # a trailing comma is fine
                        break
                    items.append(self.parse_expression())
            self.expect(T.RBRACKET, "']' to close the array")
            return A.ArrayLiteral(items, line=token.line, col=token.col)

        if token.type in (T.NEWLINE, T.EOF, T.DEDENT):
            raise self.error(
                "The line ends where a value was expected.",
                hint="Something is missing at the end of this line.",
            )
        raise self.error(f"Expected a value, but found {token.describe()}.")


def _render(expression: A.Expr) -> str:
    """A short source-like rendering, used in hints."""
    if isinstance(expression, A.Name):
        return expression.name
    if isinstance(expression, A.Field):
        return f"{_render(expression.target)}.{expression.name}"
    if isinstance(expression, A.Index):
        return f"{_render(expression.target)}[...]"
    if isinstance(expression, A.Call):
        return f"{_render(expression.callee)}(...)"
    return "..."


def parse(source: str, filename: str = "<input>") -> A.Program:
    """Read *source* into a :class:`elin.ast.Program`."""
    return Parser(tokenize(source, filename), filename).parse_program()


__all__ = ["Parser", "parse"]
