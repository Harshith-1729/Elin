import pytest

from elin import ast as A
from elin.errors import ElinSyntaxError
from elin.lexer import tokenize
from elin.parser import Parser


def parse_expression(text: str) -> A.Expr:
    return Parser(tokenize(text)).parse_expression()


def shape(node: A.Expr) -> str:
    """A parenthesised rendering, so precedence is easy to assert on."""
    if isinstance(node, A.Literal):
        return "true" if node.value is True else (
            "false" if node.value is False else str(node.value)
        )
    if isinstance(node, A.Name):
        return node.name
    if isinstance(node, (A.Binary, A.Logical)):
        return f"({shape(node.left)} {node.op} {shape(node.right)})"
    if isinstance(node, A.Unary):
        return f"({node.op} {shape(node.operand)})"
    if isinstance(node, A.Call):
        return f"{shape(node.callee)}({', '.join(shape(x) for x in node.args)})"
    if isinstance(node, A.Index):
        return f"{shape(node.target)}[{shape(node.index)}]"
    if isinstance(node, A.Field):
        return f"{shape(node.target)}.{node.name}"
    if isinstance(node, A.ArrayLiteral):
        return "[" + ", ".join(shape(x) for x in node.items) + "]"
    raise AssertionError(f"unhandled node {node!r}")


class TestPrecedence:
    @pytest.mark.parametrize("text,expected", [
        ("1 + 2 * 3", "(1 + (2 * 3))"),
        ("(1 + 2) * 3", "((1 + 2) * 3)"),
        ("a - b - c", "((a - b) - c)"),
        ("a / b * c", "((a / b) * c)"),
        ("a % b + c", "((a % b) + c)"),
        ("-a * b", "((- a) * b)"),
    ])
    def test_arithmetic(self, text, expected):
        assert shape(parse_expression(text)) == expected

    @pytest.mark.parametrize("text,expected", [
        ("a + 1 > b * 2", "((a + 1) > (b * 2))"),
        ("a == b", "(a == b)"),
        ("a != b", "(a != b)"),
    ])
    def test_comparison_is_looser_than_arithmetic(self, text, expected):
        assert shape(parse_expression(text)) == expected

    @pytest.mark.parametrize("text,expected", [
        ("a and b or c", "((a and b) or c)"),
        ("a or b and c", "(a or (b and c))"),
        ("not a and b", "((not a) and b)"),
        ("a > 1 and a < 5", "((a > 1) and (a < 5))"),
        ("not a == b", "(not (a == b))"),
    ])
    def test_boolean_precedence(self, text, expected):
        assert shape(parse_expression(text)) == expected


class TestEnglishComparisons:
    @pytest.mark.parametrize("english,symbols", [
        ("x is equal to 5", "x == 5"),
        ("x is not equal to 5", "x != 5"),
        ("x is greater than 5", "x > 5"),
        ("x is less than 5", "x < 5"),
        ("x is at least 5", "x >= 5"),
        ("x is at most 5", "x <= 5"),
    ])
    def test_english_matches_the_symbol_form(self, english, symbols):
        assert shape(parse_expression(english)) == shape(parse_expression(symbols))

    def test_membership(self):
        assert shape(parse_expression('"Alex" is in names')) == '(Alex in names)'

    def test_absence(self):
        assert shape(parse_expression('"Alex" is not in names')) == '(Alex not in names)'

    def test_divisibility(self):
        assert shape(parse_expression("n is divisible by 2")) == "(n divisible 2)"

    def test_the_english_reading_is_kept_for_messages(self):
        node = parse_expression("x is at least 5")
        assert isinstance(node, A.Binary) and node.phrase == "is at least"

    def test_an_unknown_phrase_lists_the_real_ones(self):
        with pytest.raises(ElinSyntaxError) as caught:
            parse_expression("x is bigger than 5")
        assert "is greater than" in (caught.value.hint or "")

    def test_phrase_words_are_still_usable_as_names(self):
        assert shape(parse_expression("least + most + than + by")) == \
            "(((least + most) + than) + by)"

    def test_english_and_symbols_mix(self):
        assert shape(parse_expression("x is at least 1 and y > 2")) == \
            "((x >= 1) and (y > 2))"


class TestPostfix:
    def test_call(self):
        assert shape(parse_expression("add(3, 4)")) == "add(3, 4)"

    def test_call_with_no_arguments(self):
        assert shape(parse_expression("greet()")) == "greet()"

    def test_index(self):
        assert shape(parse_expression("numbers[0]")) == "numbers[0]"

    def test_field(self):
        assert shape(parse_expression("person.name")) == "person.name"

    def test_method_call(self):
        assert shape(parse_expression("numbers.length()")) == "numbers.length()"

    def test_module_call(self):
        assert shape(parse_expression("math.sqrt(25)")) == "math.sqrt(25)"

    def test_chained(self):
        assert shape(parse_expression("people[0].name")) == "people[0].name"


class TestArrays:
    def test_literal(self):
        assert shape(parse_expression("[3, 4, 7]")) == "[3, 4, 7]"

    def test_empty(self):
        assert shape(parse_expression("[]")) == "[]"

    def test_trailing_comma_is_allowed(self):
        assert shape(parse_expression("[1, 2,]")) == "[1, 2]"


class TestErrors:
    def test_missing_closing_bracket(self):
        # The lexer notices this first, and says so more plainly.
        with pytest.raises(ElinSyntaxError, match="never closed"):
            parse_expression("(1 + 2")

    def test_closing_bracket_of_the_wrong_kind(self):
        with pytest.raises(ElinSyntaxError, match=r"Expected '\)'"):
            parse_expression("(1 + 2]")

    def test_missing_operand(self):
        with pytest.raises(ElinSyntaxError, match="line ends"):
            parse_expression("1 +")

    def test_nodes_carry_positions(self):
        node = parse_expression("1 + 2")
        assert (node.line, node.col) == (1, 3)
