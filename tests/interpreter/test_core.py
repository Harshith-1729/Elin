import pytest

from elin_testing import expr, fails, run, run_one, variables


class TestVariables:
    def test_inferred(self):
        assert run_one('name = "Alex"\nout(name)') == "Alex"

    def test_explicit_type(self):
        assert run_one("age: integer = 16\nout(age)") == "16"

    def test_a_declared_variable_keeps_its_type(self):
        error = fails('age: integer = 16\nage = "sixteen"')
        assert "holds an integer" in error.message

    def test_an_inferred_variable_may_change(self):
        assert run_one('x = 1\nx = "text"\nout(x)') == "text"

    def test_a_whole_number_fits_where_a_decimal_is_wanted(self):
        assert run_one("height: decimal = 2\nout(height)") == "2.0"

    def test_a_decimal_does_not_fit_where_an_integer_is_wanted(self):
        error = fails("age: integer = 1.5")
        assert "an integer" in error.message and "decimal" in error.message

    def test_a_declaration_without_a_value_starts_empty(self):
        assert run("""
            total: integer
            name: string
            ready: boolean
            out(total, name, ready)
        """) == ["0  false"]

    def test_names_are_case_sensitive(self):
        error = fails('name = "Alex"\nout(Name)')
        assert "'Name' is not defined" in error.message

    def test_undefined_name(self):
        error = fails("out(missing)")
        assert "'missing' is not defined" in error.message

    def test_state_is_inspectable(self):
        assert variables("a = 2\nb = a * 3")["b"] == 6


class TestTypesOfValue:
    @pytest.mark.parametrize("text,expected", [
        ("42", "42"),
        ("3.14159", "3.14159"),
        ('"Hello"', "Hello"),
        ("true", "true"),
        ("false", "false"),
    ])
    def test_literals(self, text, expected):
        assert expr(text) == expected

    def test_booleans_are_lowercase(self):
        assert expr("1 > 0") == "true"
        assert expr("1 < 0") == "false"

    def test_an_array_shows_its_items(self):
        assert expr('[1, "two", true]') == '[1, "two", true]'


class TestArithmetic:
    @pytest.mark.parametrize("text,expected", [
        ("10 + 3", "13"),
        ("10 - 3", "7"),
        ("10 * 3", "30"),
        ("10 % 3", "1"),
        ("2 + 3 * 4", "14"),
        ("(2 + 3) * 4", "20"),
        ("-5 + 2", "-3"),
        ("1.5 + 1.5", "3.0"),
        ("2 + 1.5", "3.5"),
    ])
    def test_values(self, text, expected):
        assert expr(text) == expected

    def test_division_always_gives_a_decimal(self):
        assert expr("10 / 2") == "5.0"
        assert expr("10 / 4") == "2.5"

    def test_dividing_by_zero(self):
        error = fails("out(1 / 0)")
        assert error.error_name == "ZeroDivisionError"

    def test_remainder_by_zero(self):
        error = fails("out(1 % 0)")
        assert error.error_name == "ZeroDivisionError"

    def test_remainder_needs_whole_numbers(self):
        error = fails("out(7.5 % 2)")
        assert "whole numbers" in error.message

    def test_arithmetic_on_text_is_refused(self):
        error = fails('out("a" - "b")')
        assert "needs two numbers" in error.message


class TestStrings:
    def test_joining(self):
        assert run_one('name = "Alex"\nout("Hello, " + name)') == "Hello, Alex"

    def test_joining_a_number_is_refused_with_a_hint(self):
        error = fails('age = 16\nout("Age: " + age)')
        assert "string(age)" in (error.hint or "")

    def test_indexing(self):
        assert expr('"Hello"[1]') == "e"

    def test_length(self):
        assert expr('"Hello".length()') == "5"

    def test_text_cannot_be_changed_in_place(self):
        error = fails('name = "Alex"\nname[0] = "B"')
        assert "cannot be changed" in error.message

    def test_index_out_of_range(self):
        error = fails('out("abc"[9])')
        assert error.error_name == "IndexError"


class TestComparison:
    @pytest.mark.parametrize("text,expected", [
        ("5 == 5", "true"),
        ("5 != 5", "false"),
        ("5 > 3", "true"),
        ("5 < 3", "false"),
        ("5 >= 5", "true"),
        ("5 <= 4", "false"),
        ('"abc" == "abc"', "true"),
        ('"abc" < "abd"', "true"),
        ("true == true", "true"),
        ("[1, 2] == [1, 2]", "true"),
    ])
    def test_values(self, text, expected):
        assert expr(text) == expected

    @pytest.mark.parametrize("english,symbols", [
        ("5 is equal to 5", "5 == 5"),
        ("5 is not equal to 4", "5 != 4"),
        ("5 is greater than 3", "5 > 3"),
        ("5 is less than 3", "5 < 3"),
        ("5 is at least 5", "5 >= 5"),
        ("5 is at most 4", "5 <= 4"),
    ])
    def test_english_gives_the_same_answer(self, english, symbols):
        assert expr(english) == expr(symbols)

    def test_different_kinds_are_simply_not_equal(self):
        assert expr('1 == "1"') == "false"
        assert expr('1 != "1"') == "true"

    def test_different_kinds_cannot_be_ordered(self):
        error = fails('out(1 < "one")')
        assert "cannot compare" in error.message

    def test_true_and_false_cannot_be_ordered(self):
        error = fails("out(true > false)")
        assert "cannot compare" in error.message


class TestBooleanLogic:
    @pytest.mark.parametrize("text,expected", [
        ("true and false", "false"),
        ("true or false", "true"),
        ("not true", "false"),
        ("not (1 > 2)", "true"),
        ("1 < 2 and 3 < 4", "true"),
    ])
    def test_values(self, text, expected):
        assert expr(text) == expected

    def test_and_stops_early(self):
        assert expr("false and (1 / 0 > 0)") == "false"

    def test_or_stops_early(self):
        assert expr("true or (1 / 0 > 0)") == "true"

    def test_and_needs_true_or_false(self):
        error = fails("out(1 and 2)")
        assert "true or false" in error.message


class TestMembership:
    def test_in_an_array(self):
        assert run_one('names = ["Alex", "Sam"]\nout("Alex" is in names)') == "true"

    def test_not_in_an_array(self):
        assert run_one('names = ["Alex"]\nout("Jo" is not in names)') == "true"

    def test_inside_text(self):
        assert expr('"ell" is in "Hello"') == "true"

    def test_membership_needs_something_to_look_in(self):
        error = fails("out(1 is in 5)")
        assert "looks inside an array or some text" in error.message


class TestDivisibility:
    def test_true_case(self):
        assert expr("10 is divisible by 5") == "true"

    def test_false_case(self):
        assert expr("10 is divisible by 3") == "false"

    def test_by_zero(self):
        error = fails("out(10 is divisible by 0)")
        assert error.error_name == "ZeroDivisionError"

    def test_needs_whole_numbers(self):
        error = fails("out(10.5 is divisible by 2)")
        assert "whole numbers" in error.message


class TestOutAndIn:
    def test_out_joins_its_values_with_spaces(self):
        assert run_one('out("a", 1, true)') == "a 1 true"

    def test_out_with_nothing_writes_a_blank_line(self):
        assert run("out()") == [""]

    def test_in_reads_a_line(self):
        assert run_one("name = in()\nout(name)", ["Alex"]) == "Alex"

    def test_in_can_show_a_prompt(self):
        io_lines = run('name = in("Name? ")\nout("Hi " + name)', ["Alex"])
        assert io_lines == ["Name? Hi Alex"]

    def test_in_always_gives_text(self):
        error = fails("age = in()\nout(age + 1)", ["16"])
        assert "cannot be joined" in error.message or "needs two numbers" in error.message

    def test_running_out_of_input(self):
        error = fails("out(in())", [])
        assert "none left" in error.message


class TestConversion:
    @pytest.mark.parametrize("text,expected", [
        ('integer("42")', "42"),
        ('integer("42") + 1', "43"),
        ("integer(4.9)", "4"),
        ("integer(-4.9)", "-4"),
        ('decimal("3.14")', "3.14"),
        ("decimal(3)", "3.0"),
        ("string(42)", "42"),
        ("string(true)", "true"),
        ('boolean("true")', "true"),
    ])
    def test_values(self, text, expected):
        assert expr(text) == expected

    def test_integer_of_nonsense(self):
        error = fails('out(integer("abc"))')
        assert error.error_name == "ValueError"

    def test_decimal_of_nonsense(self):
        error = fails('out(decimal("abc"))')
        assert error.error_name == "ValueError"

    def test_string_of_an_array(self):
        assert expr("string([1, 2])") == "[1, 2]"


class TestModules:
    def test_pi(self):
        assert run_one("use math\nout(math.pi)").startswith("3.14159")

    def test_sqrt(self):
        assert run_one("use math\nout(math.sqrt(25))") == "5.0"

    def test_a_module_must_be_used_first(self):
        error = fails("out(math.pi)")
        assert "'math' is not defined" in error.message

    def test_an_unknown_module(self):
        error = fails("use magic")
        assert "no module called 'magic'" in error.message

    def test_an_unknown_member(self):
        error = fails("use math\nout(math.cube(2))")
        assert "nothing called 'cube'" in error.message

    def test_a_value_is_not_a_function(self):
        error = fails("use math\nout(math.pi())")
        assert "is a value, not a function" in error.message

    def test_a_function_needs_brackets(self):
        error = fails("use math\nout(math.sqrt)")
        assert "needs brackets" in error.message


class TestEveryCallUsesBrackets:
    """Principle 10 of the handbook."""

    def test_a_function_used_as_a_value(self):
        error = fails("""
            function greet():
                out("hi")
            x = greet
        """)
        assert "needs brackets" in error.message

    def test_a_type_used_as_a_value(self):
        error = fails("""
            type Person:
                name: string
            x = Person
        """)
        assert "is a type, not a value" in error.message

    def test_a_method_used_as_a_value(self):
        error = fails("numbers = [1]\nx = numbers.length")
        assert "needs brackets" in error.message
        assert "numbers.length()" in (error.hint or "")
