import pytest

from elin.errors import format_error
from elin_testing import fails, run, run_one


class TestTryCatch:
    def test_a_plain_catch_catches_everything(self):
        assert run_one("""
            try:
                number = integer("not a number")
            catch:
                out("Invalid number.")
        """) == "Invalid number."

    def test_a_named_catch(self):
        assert run_one("""
            try:
                number = integer(in())
            catch ValueError:
                out("Please enter a valid number.")
        """, ["abc"]) == "Please enter a valid number."

    @pytest.mark.parametrize("catch", ["catch ValueError:", "catch:"])
    def test_end_of_input_is_not_caught_as_bad_input(self, catch):
        error = fails(f"""
            try:
                number = integer(in())
            {catch}
                out("Please enter a valid number.")
        """)
        assert error.error_name == "InputExhaustedError"

    def test_the_body_runs_when_nothing_goes_wrong(self):
        assert run("""
            try:
                out("fine")
            catch:
                out("caught")
        """) == ["fine"]

    def test_the_first_matching_catch_wins(self):
        assert run_one("""
            try:
                numbers = [1]
                out(numbers[9])
            catch IndexError:
                out("bad index")
            catch:
                out("something else")
        """) == "bad index"

    def test_a_catch_that_does_not_match_lets_the_error_through(self):
        error = fails("""
            try:
                out(1 / 0)
            catch ValueError:
                out("wrong one")
        """)
        assert error.error_name == "ZeroDivisionError"

    def test_error_catches_everything(self):
        assert run_one("""
            try:
                out(missing)
            catch Error:
                out("caught")
        """) == "caught"

    @pytest.mark.parametrize("program,kind", [
        ('integer("abc")', "ValueError"),
        ("[1][9]", "IndexError"),
        ("1 / 0", "ZeroDivisionError"),
        ("missing", "NameError"),
        ('"a" + 1', "TypeError"),
    ])
    def test_each_kind_of_error_can_be_caught_by_name(self, program, kind):
        assert run_one(f"""
            try:
                out({program})
            catch {kind}:
                out("caught")
        """) == "caught"

    def test_an_unknown_kind_of_error(self):
        error = fails("""
            try:
                out(1)
            catch Whoops:
                out("caught")
        """)
        assert "no kind of error called 'Whoops'" in error.message
        assert "ValueError" in (error.hint or "")

    def test_the_catch_runs_in_the_same_scope(self):
        assert run_one("""
            message = "none"
            try:
                out(1 / 0)
            catch:
                message = "caught"
            out(message)
        """) == "caught"

    def test_a_try_inside_a_function(self):
        assert run_one("""
            function safe(text) gives integer:
                try:
                    give integer(text)
                catch ValueError:
                    give 0

            out(safe("abc"))
        """) == "0"

    def test_a_give_inside_a_try_is_not_caught(self):
        assert run_one("""
            function f() gives integer:
                try:
                    give 1
                catch:
                    give 2

            out(f())
        """) == "1"


class TestDiagnostics:
    def test_an_error_knows_its_line(self):
        error = fails("""
            x = 1
            y = 2
            out(x / 0)
        """)
        assert error.line == 3

    def test_the_report_shows_the_line_and_a_caret(self):
        program = 'numbers = [1, 2, 3]\nout(numbers[7])\n'
        error = fails(program)
        rendered = format_error(error, program, "program.elin")
        assert "out(numbers[7])" in rendered
        assert "^" in rendered
        assert "Hint:" in rendered

    def test_the_caret_sits_under_the_index(self):
        program = 'numbers = [1, 2, 3]\nout(numbers[7])\n'
        rendered = format_error(fails(program), program)
        caret_line = [line for line in rendered.splitlines() if "^" in line][0]
        assert caret_line.index("^") == 4 + len("out(numbers[")

    def test_a_report_works_without_the_source(self):
        assert "not defined" in format_error(fails("out(missing)"))
