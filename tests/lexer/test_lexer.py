import pytest

from elin.errors import ElinSyntaxError
from elin.lexer import tokenize
from elin.tokens import T


def types(text):
    """Token types, without the layout tokens."""
    return [
        token.type for token in tokenize(text)
        if token.type not in (T.NEWLINE, T.INDENT, T.DEDENT, T.EOF)
    ]


def layout(text):
    """Just the layout tokens, which is what indentation turns into."""
    return [
        token.type.name for token in tokenize(text)
        if token.type in (T.NEWLINE, T.INDENT, T.DEDENT)
    ]


def values(text):
    return [token.value for token in tokenize(text) if token.value is not None]


class TestBasics:
    def test_assignment(self):
        assert types('name = "Alex"') == [T.NAME, T.ASSIGN, T.STRING_LIT]

    def test_keywords_are_recognised(self):
        assert types("if while for each repeat until give gives") == [
            T.IF, T.WHILE, T.FOR, T.EACH, T.REPEAT, T.UNTIL, T.GIVE, T.GIVES
        ]

    def test_keywords_are_lowercase_only(self):
        # Elin keywords are lowercase, so IF is just a name.
        assert types("IF") == [T.NAME]

    def test_comments_are_ignored(self):
        assert types("age = 16  # this is a comment") == [T.NAME, T.ASSIGN, T.INTEGER_LIT]

    def test_a_comment_only_line_produces_nothing(self):
        assert types("# just a comment") == []
        assert layout("# just a comment") == []


class TestLiterals:
    @pytest.mark.parametrize("text,expected", [
        ("42", 42),
        ("0", 0),
        ("3.14159", 3.14159),
        ('"Hello"', "Hello"),
        ('""', ""),
        ("true", True),
        ("false", False),
    ])
    def test_values(self, text, expected):
        assert values(text) == [expected]

    def test_negative_numbers_are_a_minus_and_a_number(self):
        assert types("-42") == [T.MINUS, T.INTEGER_LIT]

    def test_single_quoted_text_is_also_text(self):
        assert values("'Hello'") == ["Hello"]

    def test_escapes(self):
        assert values(r'"a\nb\tc\\d\"e"') == ['a\nb\tc\\d"e']

    def test_unknown_escape(self):
        with pytest.raises(ElinSyntaxError, match="not an escape"):
            tokenize(r'"a\qb"')

    def test_unclosed_text(self):
        with pytest.raises(ElinSyntaxError, match="never closed"):
            tokenize('out("oops')

    def test_two_decimal_points(self):
        with pytest.raises(ElinSyntaxError, match="one decimal point"):
            tokenize("1.2.3")


class TestOperators:
    @pytest.mark.parametrize("text,expected", [
        ("+", T.PLUS), ("-", T.MINUS), ("*", T.STAR), ("/", T.SLASH), ("%", T.PERCENT),
        ("==", T.EQ), ("!=", T.NE), ("<", T.LT), (">", T.GT), ("<=", T.LE), (">=", T.GE),
        ("=", T.ASSIGN), (":", T.COLON), (",", T.COMMA), ("."	, T.DOT),
    ])
    def test_each_operator(self, text, expected):
        assert types(text) == [expected]

    def test_two_character_operators_win(self):
        assert types("a == b") == [T.NAME, T.EQ, T.NAME]
        assert types("a >= b") == [T.NAME, T.GE, T.NAME]


class TestIndentation:
    def test_a_block_produces_indent_and_dedent(self):
        program = "if true:\n    out(1)\n"
        assert layout(program) == ["NEWLINE", "INDENT", "NEWLINE", "DEDENT"]

    def test_nested_blocks(self):
        program = "if true:\n    if true:\n        out(1)\n"
        assert layout(program) == [
            "NEWLINE", "INDENT", "NEWLINE", "INDENT", "NEWLINE", "DEDENT", "DEDENT"
        ]

    def test_blank_lines_do_not_change_the_block(self):
        program = "if true:\n    out(1)\n\n\n    out(2)\n"
        assert layout(program).count("INDENT") == 1
        assert layout(program).count("DEDENT") == 1

    def test_a_comment_line_does_not_change_the_block(self):
        program = "if true:\n    out(1)\n# a note\n    out(2)\n"
        assert layout(program).count("DEDENT") == 1

    def test_dedent_by_more_than_one_level(self):
        program = "if true:\n    if true:\n        out(1)\nout(2)\n"
        assert layout(program)[-3:] == ["DEDENT", "DEDENT", "NEWLINE"]

    def test_indentation_that_matches_nothing(self):
        with pytest.raises(ElinSyntaxError, match="does not match any block"):
            tokenize("if true:\n        out(1)\n    out(2)\n")

    def test_tabs_and_spaces_together_are_refused(self):
        with pytest.raises(ElinSyntaxError, match="tabs and spaces"):
            tokenize("if true:\n\tout(1)\nif true:\n    out(2)\n")

    def test_a_tab_indents(self):
        assert layout("if true:\n\tout(1)\n").count("INDENT") == 1


class TestBracketContinuation:
    def test_an_array_may_span_lines(self):
        program = "numbers = [\n    1,\n    2,\n]\n"
        assert types(program) == [
            T.NAME, T.ASSIGN, T.LBRACKET,
            T.INTEGER_LIT, T.COMMA, T.INTEGER_LIT, T.COMMA, T.RBRACKET,
        ]
        assert layout(program) == ["NEWLINE"]

    def test_a_call_may_span_lines(self):
        assert layout('out(\n    "hi"\n)\n') == ["NEWLINE"]

    def test_an_unclosed_bracket_is_reported(self):
        with pytest.raises(ElinSyntaxError, match="never closed"):
            tokenize("out(1\n")

    def test_a_stray_closing_bracket(self):
        with pytest.raises(ElinSyntaxError, match="no matching opening bracket"):
            tokenize("out(1))\n")


class TestUnknownCharacters:
    def test_curly_brackets_explain_themselves(self):
        with pytest.raises(ElinSyntaxError, match="does not know what to do"):
            tokenize("if true {")

    def test_the_hint_names_the_elin_way(self):
        with pytest.raises(ElinSyntaxError) as caught:
            tokenize("a & b")
        assert "and" in (caught.value.hint or "")


class TestPositions:
    def test_line_and_column_are_one_based(self):
        token = tokenize("\n  out(1)")[1]
        assert (token.line, token.col) == (2, 3)

    def test_the_file_ends_with_eof(self):
        assert tokenize("out(1)")[-1].type is T.EOF
