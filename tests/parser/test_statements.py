import textwrap

import pytest

from elin import ast as A
from elin.errors import ElinSyntaxError
from elin.parser import parse


def body(text: str):
    return parse(textwrap.dedent(text).strip("\n")).body


class TestVariables:
    def test_inferred(self):
        (node,) = body('name = "Alex"')
        assert isinstance(node, A.Assign)
        assert node.declared_type is None
        assert node.target.name == "name"

    def test_explicit_type(self):
        (node,) = body("age: integer = 16")
        assert node.declared_type == "integer"
        assert isinstance(node.value, A.Literal)

    def test_declaration_without_a_value(self):
        (node,) = body("total: integer")
        assert node.declared_type == "integer" and node.value is None

    def test_a_type_needs_a_plain_name(self):
        with pytest.raises(ElinSyntaxError, match="plain name"):
            body("person.age: integer = 16")

    def test_assigning_to_a_field(self):
        (node,) = body('person.name = "Alex"')
        assert isinstance(node.target, A.Field)

    def test_assigning_to_an_index(self):
        (node,) = body("numbers[0] = 5")
        assert isinstance(node.target, A.Index)


class TestBlocks:
    def test_if(self):
        (node,) = body("""
            if x > 1:
                out(1)
        """)
        assert isinstance(node, A.If) and node.else_body is None

    def test_if_else(self):
        (node,) = body("""
            if x > 1:
                out(1)
            else:
                out(2)
        """)
        assert len(node.body) == 1 and len(node.else_body) == 1

    def test_else_if_chain(self):
        (node,) = body("""
            if x > 2:
                out(1)
            else if x > 1:
                out(2)
            else:
                out(3)
        """)
        assert isinstance(node.else_body[0], A.If)
        assert node.else_body[0].else_body is not None

    def test_nested(self):
        (node,) = body("""
            if a:
                if b:
                    out(1)
        """)
        assert isinstance(node.body[0], A.If)

    def test_a_block_needs_a_colon(self):
        with pytest.raises(ElinSyntaxError, match="':' at the end of the if line"):
            body("if x > 1\n    out(1)")

    def test_a_block_needs_an_indented_body(self):
        with pytest.raises(ElinSyntaxError, match="no indented body"):
            body("if x > 1:\nout(1)")

    def test_the_body_may_not_share_the_line(self):
        with pytest.raises(ElinSyntaxError, match="start on the next line"):
            body("if x > 1: out(1)")

    def test_a_stray_else(self):
        with pytest.raises(ElinSyntaxError, match="does not belong to any 'if'"):
            body("out(1)\nelse:\n    out(2)")


class TestLoops:
    def test_for_each(self):
        (node,) = body("""
            for each number in numbers:
                out(number)
        """)
        assert isinstance(node, A.ForEach) and node.variable == "number"

    def test_for_range(self):
        (node,) = body("""
            for i from 1 to 10:
                out(i)
        """)
        assert isinstance(node, A.ForRange) and not node.descending

    def test_for_range_down(self):
        (node,) = body("""
            for i from 10 down to 1:
                out(i)
        """)
        assert node.descending

    def test_for_range_up(self):
        (node,) = body("""
            for i from 1 up to 10:
                out(i)
        """)
        assert isinstance(node, A.ForRange) and not node.descending

    def test_while(self):
        (node,) = body("""
            while x < 10:
                x = x + 1
        """)
        assert isinstance(node, A.While)

    def test_repeat_times(self):
        (node,) = body("""
            repeat 5 times:
                out("Hello")
        """)
        assert isinstance(node, A.RepeatTimes)

    def test_repeat_until(self):
        (node,) = body("""
            repeat until x == 10:
                x = x + 1
        """)
        assert isinstance(node, A.RepeatUntil)

    def test_for_without_from(self):
        with pytest.raises(ElinSyntaxError, match="'from'"):
            body("for i = 1 to 10:\n    out(i)")

    def test_repeat_without_times(self):
        with pytest.raises(ElinSyntaxError, match="'times'"):
            body("repeat 5:\n    out(1)")


class TestFunctions:
    def test_inferred_parameters(self):
        (node,) = body("""
            function add(a, b) gives integer:
                give a + b
        """)
        assert isinstance(node, A.FunctionDef)
        assert [p.name for p in node.params] == ["a", "b"]
        assert [p.type_name for p in node.params] == [None, None]
        assert node.return_type == "integer"

    def test_explicit_parameter_types(self):
        (node,) = body("""
            function add(a: integer, b: integer) gives integer:
                give a + b
        """)
        assert [p.type_name for p in node.params] == ["integer", "integer"]

    def test_no_return_value(self):
        (node,) = body("""
            function greet(name):
                out("Hello, " + name)
        """)
        assert node.return_type is None

    def test_no_parameters(self):
        (node,) = body("""
            function hello():
                out("hi")
        """)
        assert node.params == []

    def test_brackets_are_required(self):
        with pytest.raises(ElinSyntaxError, match=r"'\(' after 'hello'"):
            body("function hello:\n    out(1)")

    def test_functions_cannot_nest(self):
        with pytest.raises(ElinSyntaxError, match="inside another function"):
            body("""
                function outer():
                    function inner():
                        out(1)
            """)


class TestTypes:
    def test_fields_and_methods(self):
        (node,) = body("""
            type Person:
                name: string
                age: integer

                function greet():
                    out("Hello, " + name)
        """)
        assert isinstance(node, A.TypeDef)
        assert [f.name for f in node.fields] == ["name", "age"]
        assert [m.name for m in node.methods] == ["greet"]

    def test_a_field_needs_a_type(self):
        with pytest.raises(ElinSyntaxError, match="':' after the field name"):
            body("type Person:\n    name\n")

    def test_a_field_may_have_a_default(self):
        (node,) = body('type Person:\n    name: string = "unknown"\n')
        assert isinstance(node.fields[0].default, A.Literal)

    def test_types_cannot_nest(self):
        with pytest.raises(ElinSyntaxError, match="cannot be defined inside"):
            body("type A:\n    type B:\n        x: integer\n")


class TestTryCatch:
    def test_plain_catch(self):
        (node,) = body("""
            try:
                out(1)
            catch:
                out(2)
        """)
        assert isinstance(node, A.Try)
        assert node.catches[0].error_name is None

    def test_named_catch(self):
        (node,) = body("""
            try:
                out(1)
            catch ValueError:
                out(2)
        """)
        assert node.catches[0].error_name == "ValueError"

    def test_several_catches(self):
        (node,) = body("""
            try:
                out(1)
            catch ValueError:
                out(2)
            catch:
                out(3)
        """)
        assert len(node.catches) == 2

    def test_a_try_needs_a_catch(self):
        with pytest.raises(ElinSyntaxError, match="has no catch"):
            body("try:\n    out(1)\n")

    def test_a_plain_catch_must_come_last(self):
        with pytest.raises(ElinSyntaxError, match="nothing after it can ever run"):
            body("""
                try:
                    out(1)
                catch:
                    out(2)
                catch ValueError:
                    out(3)
            """)


class TestStatementShape:
    def test_a_bare_name_does_nothing(self):
        with pytest.raises(ElinSyntaxError, match="on its own does nothing"):
            body("greet")

    def test_a_method_without_brackets(self):
        with pytest.raises(ElinSyntaxError, match="without brackets"):
            body("numbers.length")

    def test_a_comparison_alone_on_a_line(self):
        with pytest.raises(ElinSyntaxError, match="throws the answer away"):
            body('name == "Alex"')

    def test_two_statements_on_one_line(self):
        with pytest.raises(ElinSyntaxError, match="end of the line"):
            body("x = 1 y = 2")

    def test_use(self):
        (node,) = body("use math")
        assert isinstance(node, A.Use) and node.module == "math"

    def test_positions_are_recorded(self):
        statements = body("x = 1\ny = 2\nout(x)")
        assert [s.line for s in statements] == [1, 2, 3]
