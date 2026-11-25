from elin_testing import expr, fails, run, run_one


class TestBasics:
    def test_literal_and_index(self):
        assert run("""
            numbers = [3, 4, 7, 12]
            out(numbers[0])
            out(numbers[1])
        """) == ["3", "4"]

    def test_indexing_starts_at_zero(self):
        assert run_one("numbers = [3, 4, 7]\nout(numbers[0])") == "3"

    def test_empty_array(self):
        assert run_one("numbers = []\nout(numbers.length())") == "0"

    def test_mixed_contents_are_allowed(self):
        assert expr('[1, "two", true]') == '[1, "two", true]'

    def test_an_array_may_be_written_over_several_lines(self):
        assert run_one("""
            numbers = [
                1,
                2,
                3,
            ]
            out(numbers.length())
        """) == "3"

    def test_index_by_a_worked_out_value(self):
        assert run_one("""
            numbers = [3, 4, 7]
            i = 1
            out(numbers[i + 1])
        """) == "7"

    def test_storing_into_an_index(self):
        assert run_one("""
            numbers = [3, 4, 7]
            numbers[1] = 99
            out(numbers)
        """) == "[3, 99, 7]"


class TestMethods:
    def test_add(self):
        assert run_one("""
            numbers = [3, 4]
            numbers.add(5)
            out(numbers)
        """) == "[3, 4, 5]"

    def test_remove_takes_the_value_not_the_position(self):
        assert run_one("""
            numbers = [3, 4, 7, 12]
            numbers.remove(4)
            out(numbers)
        """) == "[3, 7, 12]"

    def test_remove_takes_only_the_first_match(self):
        assert run_one("""
            numbers = [1, 2, 1]
            numbers.remove(1)
            out(numbers)
        """) == "[2, 1]"

    def test_removing_something_that_is_not_there(self):
        error = fails("""
            numbers = [1, 2]
            numbers.remove(9)
        """)
        assert "is not in this array" in error.message

    def test_length(self):
        assert run_one("out([3, 4, 7].length())") == "3"

    def test_an_unknown_method(self):
        error = fails("numbers = [1]\nnumbers.shuffle()")
        assert "An array has nothing called 'shuffle'" in error.message
        assert ".add(" in (error.hint or "")


class TestIndexErrors:
    def test_past_the_end(self):
        error = fails("numbers = [1, 2, 3]\nout(numbers[3])")
        assert error.error_name == "IndexError"
        assert "0 to 2" in (error.hint or "")

    def test_a_negative_index(self):
        error = fails("numbers = [1, 2, 3]\nout(numbers[-1])")
        assert error.error_name == "IndexError"

    def test_an_empty_array(self):
        error = fails("numbers = []\nout(numbers[0])")
        assert "empty" in error.message

    def test_an_index_has_to_be_a_whole_number(self):
        error = fails("numbers = [1]\nout(numbers[0.5])")
        assert "whole number" in error.message

    def test_indexing_something_that_is_not_a_collection(self):
        error = fails("x = 5\nout(x[0])")
        assert "cannot be indexed" in error.message

    def test_the_error_points_at_the_index(self):
        error = fails("numbers = [1]\nout(numbers[7])")
        assert error.line == 2


class TestSharing:
    def test_an_array_given_to_a_function_is_the_same_array(self):
        assert run_one("""
            function fill(list):
                list.add(9)

            numbers = [1]
            fill(numbers)
            out(numbers)
        """) == "[1, 9]"

    def test_two_names_can_refer_to_one_array(self):
        assert run_one("""
            a = [1]
            b = a
            b.add(2)
            out(a)
        """) == "[1, 2]"


class TestUsefulPrograms:
    def test_total_and_average(self):
        assert run("""
            function average(numbers) gives decimal:
                total = 0
                for each number in numbers:
                    total = total + number
                give total / numbers.length()

            out(average([3, 5, 8, 10]))
        """) == ["6.5"]

    def test_largest(self):
        assert run_one("""
            numbers = [3, 9, 2, 7]
            largest = numbers[0]
            for each number in numbers:
                if number > largest:
                    largest = number
            out(largest)
        """) == "9"

    def test_building_an_array_in_a_loop(self):
        assert run_one("""
            squares = []
            for i from 1 to 5:
                squares.add(i * i)
            out(squares)
        """) == "[1, 4, 9, 16, 25]"
