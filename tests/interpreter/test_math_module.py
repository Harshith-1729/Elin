import pytest

from elin_testing import fails, run_one


def maths(expression: str) -> str:
    return run_one(f"use math\nout({expression})")


class TestConstants:
    @pytest.mark.parametrize("name,start", [
        ("pi", "3.14159"),
        ("e", "2.71828"),
        ("tau", "6.28318"),
    ])
    def test_values(self, name, start):
        assert maths(f"math.{name}").startswith(start)

    def test_infinity_reads_as_a_word(self):
        assert maths("math.infinity") == "infinity"

    def test_a_constant_is_not_called(self):
        error = fails("use math\nout(math.pi())")
        assert "is a value, not a function" in error.message


class TestRootsAndPowers:
    @pytest.mark.parametrize("expression,expected", [
        ("math.sqrt(144)", "12.0"),
        ("math.sqrt(0)", "0.0"),
        ("math.root(27, 3)", "3.0"),
        ("math.root(-8, 3)", "-2.0"),
        ("math.root(16, 4)", "2.0"),
        ("math.power(2, 10)", "1024"),
        ("math.power(2, -1)", "0.5"),
        ("math.round(math.exp(1), 5)", "2.71828"),
    ])
    def test_values(self, expression, expected):
        assert maths(expression) == expected

    def test_the_square_root_of_a_negative(self):
        error = fails("use math\nout(math.sqrt(-9))")
        assert error.error_name == "ValueError"
        assert "below zero" in error.message

    def test_an_even_root_of_a_negative(self):
        error = fails("use math\nout(math.root(-8, 2))")
        assert "only odd roots" in error.message

    def test_the_zeroth_root(self):
        error = fails("use math\nout(math.root(8, 0))")
        assert "0th root" in error.message

    def test_zero_to_a_negative_power(self):
        error = fails("use math\nout(math.power(0, -1))")
        assert error.error_name == "ZeroDivisionError"

    def test_a_fractional_power_of_a_negative(self):
        error = fails("use math\nout(math.power(-8, 0.5))")
        assert "no answer among ordinary numbers" in error.message


class TestLogarithms:
    @pytest.mark.parametrize("expression,expected", [
        ("math.log(1000)", "3.0"),
        ("math.log(1)", "0.0"),
        ("math.log(8, 2)", "3.0"),
        ("math.log(81, 3)", "4.0"),
        ("math.ln(1)", "0.0"),
        ("math.round(math.ln(math.e), 10)", "1.0"),
        ("math.log2(1024)", "10.0"),
    ])
    def test_values(self, expression, expected):
        assert maths(expression) == expected

    def test_log_is_base_ten_by_default(self):
        # The one written 'log' in a maths lesson, not the natural logarithm.
        assert maths("math.log(100)") == "2.0"
        assert maths("math.log(100, 10)") == maths("math.log(100)")

    def test_ln_is_the_natural_logarithm(self):
        assert maths("math.round(math.ln(10), 6)") == "2.302585"

    def test_log_of_zero(self):
        error = fails("use math\nout(math.log(0))")
        assert "no answer for 0" in error.message

    def test_log_of_a_negative(self):
        error = fails("use math\nout(math.log(-5))")
        assert "below zero" in error.message

    def test_ln_of_zero(self):
        error = fails("use math\nout(math.ln(0))")
        assert error.error_name == "ValueError"

    def test_a_base_of_one(self):
        error = fails("use math\nout(math.log(8, 1))")
        assert "every power of 1 is 1" in error.message

    def test_a_base_below_zero(self):
        error = fails("use math\nout(math.log(8, -2))")
        assert "above zero" in error.message


class TestTrigonometry:
    @pytest.mark.parametrize("expression,expected", [
        ("math.round(math.sin(math.pi / 2), 10)", "1.0"),
        ("math.round(math.cos(0), 10)", "1.0"),
        ("math.round(math.sin(0), 10)", "0.0"),
        ("math.round(math.tan(math.pi / 4), 10)", "1.0"),
        ("math.round(math.arcsin(1), 6)", "1.570796"),
        ("math.round(math.arccos(1), 6)", "0.0"),
        ("math.round(math.arctan(1), 6)", "0.785398"),
        ("math.round(math.arctan2(1, 1), 6)", "0.785398"),
        ("math.degrees(math.pi)", "180.0"),
        ("math.round(math.radians(180), 6)", "3.141593"),
        ("math.hypotenuse(3, 4)", "5.0"),
    ])
    def test_values(self, expression, expected):
        assert maths(expression) == expected

    def test_degrees_and_radians_undo_each_other(self):
        assert maths("math.round(math.degrees(math.radians(45)), 6)") == "45.0"

    def test_a_school_style_calculation(self):
        # The opposite side of a 30 degree angle in a triangle of hypotenuse 10.
        assert maths("math.round(10 * math.sin(math.radians(30)), 6)") == "5.0"

    @pytest.mark.parametrize("expression", ["math.arcsin(2)", "math.arccos(-1.5)"])
    def test_out_of_range(self, expression):
        error = fails(f"use math\nout({expression})")
        assert "from -1 to 1" in error.message


class TestWholeNumbers:
    @pytest.mark.parametrize("expression,expected", [
        ("math.factorial(0)", "1"),
        ("math.factorial(5)", "120"),
        ("math.factorial(10)", "3628800"),
        ("math.gcd(12, 18)", "6"),
        ("math.gcd(7, 13)", "1"),
        ("math.lcm(4, 6)", "12"),
        ("math.lcm(0, 5)", "0"),
    ])
    def test_values(self, expression, expected):
        assert maths(expression) == expected

    def test_factorial_of_a_negative(self):
        error = fails("use math\nout(math.factorial(-1))")
        assert "below zero" in error.message

    def test_factorial_of_a_decimal(self):
        error = fails("use math\nout(math.factorial(3.5))")
        assert "whole number" in error.message

    def test_a_factorial_too_big_to_work_out(self):
        error = fails("use math\nout(math.factorial(5000))")
        assert "far too large" in error.message


class TestRounding:
    @pytest.mark.parametrize("expression,expected", [
        ("math.abs(-5)", "5"),
        ("math.abs(-5.5)", "5.5"),
        ("math.round(2.4)", "2"),
        ("math.round(2.5)", "3"),
        ("math.round(-2.5)", "-3"),
        ("math.round(3.14159, 2)", "3.14"),
        ("math.floor(1.9)", "1"),
        ("math.floor(-1.1)", "-2"),
        ("math.ceiling(1.1)", "2"),
        ("math.ceiling(-1.9)", "-1"),
        ("math.truncate(1.9)", "1"),
        ("math.truncate(-1.9)", "-1"),
        ("math.sign(-5)", "-1"),
        ("math.sign(0)", "0"),
        ("math.sign(2.5)", "1"),
    ])
    def test_values(self, expression, expected):
        assert maths(expression) == expected

    def test_round_goes_away_from_zero_on_a_half(self):
        # What a maths lesson teaches, rather than Python's round-to-even.
        assert maths("math.round(0.5)") == "1"
        assert maths("math.round(1.5)") == "2"
        assert maths("math.round(2.5)") == "3"

    def test_negative_decimal_places(self):
        error = fails("use math\nout(math.round(1.5, -1))")
        assert "cannot round to -1" in error.message


class TestCollections:
    @pytest.mark.parametrize("expression,expected", [
        ("math.smallest([3, 9, 2])", "2"),
        ("math.largest([3, 9, 2])", "9"),
        ("math.total([1, 2, 3, 4])", "10"),
        ("math.smallest(3, 9, 2)", "2"),
        ("math.largest(3, 9, 2)", "9"),
        ("math.total(1, 2, 3)", "6"),
        ("math.smallest([5])", "5"),
    ])
    def test_values(self, expression, expected):
        assert maths(expression) == expected

    def test_an_empty_array(self):
        error = fails("use math\nout(math.largest([]))")
        assert "empty array" in error.message

    def test_text_in_the_array(self):
        error = fails('use math\nout(math.largest([1, "two"]))')
        assert "has to be a number" in error.message


class TestChance:
    def test_random_is_between_zero_and_one(self):
        assert run_one("""
            use math
            x = math.random()
            out(x >= 0 and x < 1)
        """) == "true"

    def test_random_between_stays_inside_its_range(self):
        assert run_one("""
            use math
            inside = true
            repeat 50 times:
                x = math.random_between(1, 6)
                if x < 1 or x > 6:
                    inside = false
            out(inside)
        """) == "true"

    def test_random_between_the_wrong_way_round(self):
        error = fails("use math\nout(math.random_between(6, 1))")
        assert "wrong way round" in error.message

    def test_random_between_needs_whole_numbers(self):
        error = fails("use math\nout(math.random_between(1.5, 6))")
        assert "whole number" in error.message


class TestFamiliarNamesFromOtherLanguages:
    @pytest.mark.parametrize("wrong,right", [
        ("math.log10(100)", "math.log"),
        ("math.min(1, 2)", "math.smallest"),
        ("math.max(1, 2)", "math.largest"),
        ("math.sum([1, 2])", "math.total"),
        ("math.ceil(1.5)", "math.ceiling"),
        ("math.asin(1)", "math.arcsin"),
        ("math.hypot(3, 4)", "math.hypotenuse"),
        ("math.pow(2, 3)", "math.power"),
        ("math.randint(1, 6)", "math.random_between"),
    ])
    def test_the_hint_gives_the_elin_spelling(self, wrong, right):
        error = fails(f"use math\nout({wrong})")
        assert f"Elin calls that {right}(...)" in (error.hint or "")

    def test_an_unrecognised_name_lists_near_matches(self):
        error = fails("use math\nout(math.rounding(1))")
        assert "math.root" in (error.hint or "") or "math.round" in (error.hint or "")


class TestTypes:
    def test_a_string_is_refused(self):
        error = fails('use math\nout(math.sqrt("nine"))')
        assert "has to be a number" in error.message

    def test_true_is_not_a_number(self):
        error = fails("use math\nout(math.abs(true))")
        assert "has to be a number" in error.message

    def test_the_hint_names_the_call(self):
        error = fails("use math\nout(math.log())")
        assert "math.log(value, base)" in (error.hint or "")
