from elin_testing import expr, fails, run, run_one


class TestArrayInsert:
    def test_insert_at_the_start(self):
        assert run_one("numbers = [2, 3]\nnumbers.insert(0, 1)\nout(numbers)") == "[1, 2, 3]"

    def test_insert_in_the_middle(self):
        assert run_one("numbers = [1, 3]\nnumbers.insert(1, 2)\nout(numbers)") == "[1, 2, 3]"

    def test_insert_at_the_end(self):
        assert run_one("numbers = [1, 2]\nnumbers.insert(2, 3)\nout(numbers)") == "[1, 2, 3]"

    def test_position_outside_the_array_fails(self):
        error = fails("numbers = [1, 2]\nnumbers.insert(5, 3)")
        assert error.error_name == "IndexError"

    def test_position_must_be_a_whole_number(self):
        error = fails('numbers = [1, 2]\nnumbers.insert("a", 3)')
        assert error.error_name == "TypeError"


class TestArrayContains:
    def test_finds_a_value(self):
        assert run_one("numbers = [1, 2, 3]\nout(numbers.contains(2))") == "true"

    def test_missing_value_is_false(self):
        assert run_one("numbers = [1, 2, 3]\nout(numbers.contains(9))") == "false"

    def test_works_on_text(self):
        assert run_one('names = ["Ada", "Lin"]\nout(names.contains("Lin"))') == "true"


class TestArraySort:
    def test_sorts_numbers(self):
        assert run_one("numbers = [3, 1, 2]\nnumbers.sort()\nout(numbers)") == "[1, 2, 3]"

    def test_sorts_text(self):
        assert run_one('names = ["Lin", "Ada"]\nnames.sort()\nout(names)') == '["Ada", "Lin"]'

    def test_empty_array_sorts_quietly(self):
        assert run_one("numbers = []\nnumbers.sort()\nout(numbers.length())") == "0"

    def test_mixed_contents_cannot_be_sorted(self):
        error = fails('items = [1, "a"]\nitems.sort()')
        assert error.error_name == "TypeError"


class TestTextMethods:
    def test_split(self):
        assert run_one('parts = "a,b,c".split(",")\nout(parts.length())') == "3"

    def test_split_result_can_be_indexed(self):
        assert run_one('out("red green".split(" ")[1])') == "green"

    def test_split_needs_a_separator(self):
        error = fails('parts = "abc".split("")')
        assert error.error_name == "ValueError"

    def test_trim(self):
        assert run_one('out("[" + "  hi  ".trim() + "]")') == "[hi]"

    def test_replace(self):
        assert run_one('out("cat sat".replace("at", "og"))') == "cog sog"

    def test_replace_needs_text(self):
        error = fails('out("abc".replace(1, "x"))')
        assert error.error_name == "TypeError"

    def test_upper_and_lower(self):
        assert run_one('out("Hello".upper())') == "HELLO"
        assert run_one('out("Hello".lower())') == "hello"

    def test_length_still_works(self):
        assert run_one('out("four".length())') == "4"
