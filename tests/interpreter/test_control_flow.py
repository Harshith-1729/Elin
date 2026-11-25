from elin_testing import fails, run, run_one


class TestIf:
    def test_true_branch(self):
        assert run_one("""
            if 5 > 3:
                out("yes")
        """) == "yes"

    def test_false_branch_does_nothing(self):
        assert run("""
            if 3 > 5:
                out("yes")
        """) == []

    def test_else(self):
        assert run_one("""
            if 3 > 5:
                out("yes")
            else:
                out("no")
        """) == "no"

    def test_else_if_chain(self):
        program = """
            score = {}
            if score >= 90:
                out("A")
            else if score >= 80:
                out("B")
            else:
                out("Try again")
        """
        assert run_one(program.format(95)) == "A"
        assert run_one(program.format(85)) == "B"
        assert run_one(program.format(10)) == "Try again"

    def test_nested(self):
        assert run_one("""
            age = 20
            if age >= 18:
                if age is less than 65:
                    out("working age")
        """) == "working age"

    def test_english_conditions(self):
        assert run_one("""
            age = 15
            if age is at least 13 and age is less than 18:
                out("Teenager")
        """) == "Teenager"


class TestForEach:
    def test_over_an_array(self):
        assert run("""
            numbers = [3, 4, 7]
            for each number in numbers:
                out(number)
        """) == ["3", "4", "7"]

    def test_over_text(self):
        assert run("""
            for each letter in "abc":
                out(letter)
        """) == ["a", "b", "c"]

    def test_over_an_empty_array(self):
        assert run("""
            for each item in []:
                out(item)
        """) == []

    def test_the_variable_stays_afterwards(self):
        assert run_one("""
            for each n in [1, 2, 3]:
                last = n
            out(last)
        """) == "3"

    def test_changing_the_array_during_the_loop_is_safe(self):
        assert run("""
            numbers = [1, 2]
            for each n in numbers:
                numbers.add(n)
            out(numbers)
        """) == ["[1, 2, 1, 2]"]

    def test_something_that_cannot_be_gone_through(self):
        error = fails("""
            for each n in 5:
                out(n)
        """)
        assert "goes through an array or some text" in error.message


class TestForRange:
    def test_counting_up_includes_both_ends(self):
        assert run("""
            for i from 1 to 4:
                out(i)
        """) == ["1", "2", "3", "4"]

    def test_counting_down(self):
        assert run("""
            for i from 3 down to 1:
                out(i)
        """) == ["3", "2", "1"]

    def test_up_to_reads_the_same_as_to(self):
        assert run("for i from 1 up to 3:\n    out(i)") == run(
            "for i from 1 to 3:\n    out(i)"
        )

    def test_a_single_step(self):
        assert run("""
            for i from 2 to 2:
                out(i)
        """) == ["2"]

    def test_backwards_bounds_do_nothing(self):
        assert run("""
            for i from 5 to 1:
                out(i)
        """) == []

    def test_nested(self):
        assert run("""
            for i from 1 to 2:
                for j from 1 to 2:
                    out(string(i) + "," + string(j))
        """) == ["1,1", "1,2", "2,1", "2,2"]

    def test_the_bounds_are_worked_out_once(self):
        assert run("""
            limit = 3
            for i from 1 to limit:
                limit = 10
                out(i)
        """) == ["1", "2", "3"]

    def test_the_counter_has_to_be_a_whole_number(self):
        error = fails("""
            for i from 1 to 2.5:
                out(i)
        """)
        assert "whole number" in error.message


class TestWhile:
    def test_the_condition_is_checked_first(self):
        assert run("""
            x = 0
            while x > 0:
                out("never")
        """) == []

    def test_counting(self):
        assert run("""
            x = 3
            while x > 0:
                out(x)
                x = x - 1
        """) == ["3", "2", "1"]

    def test_english_condition(self):
        assert run_one("""
            x = 0
            while x is less than 3:
                x = x + 1
            out(x)
        """) == "3"

    def test_the_condition_has_to_be_true_or_false(self):
        error = fails("""
            while 1:
                out("x")
        """)
        assert "true or false" in error.message

    def test_an_endless_loop_is_stopped(self):
        error = fails("""
            x = 1
            while x > 0:
                x = x + 1
        """)
        assert "was stopped" in error.message


class TestRepeat:
    def test_repeat_times(self):
        assert run("""
            repeat 3 times:
                out("Hello")
        """) == ["Hello", "Hello", "Hello"]

    def test_repeat_zero_times(self):
        assert run("""
            repeat 0 times:
                out("Hello")
        """) == []

    def test_the_count_can_be_worked_out(self):
        assert run("""
            n = 2
            repeat n * 2 times:
                out("x")
        """) == ["x", "x", "x", "x"]

    def test_a_negative_count_is_refused(self):
        error = fails("""
            repeat -1 times:
                out("x")
        """)
        assert "cannot be repeated" in error.message

    def test_repeat_until_runs_at_least_once(self):
        assert run("""
            x = 10
            repeat until x >= 10:
                out("once")
                x = x + 1
        """) == ["once"]

    def test_repeat_until_stops_when_true(self):
        assert run_one("""
            x = 0
            repeat until x == 3:
                x = x + 1
            out(x)
        """) == "3"

    def test_while_and_repeat_until_differ(self):
        while_program = """
            x = 5
            while x < 5:
                out("body")
        """
        repeat_program = """
            x = 5
            repeat until x >= 5:
                out("body")
        """
        assert run(while_program) == []
        assert run(repeat_program) == ["body"]
