import textwrap

from elin.cli import main


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(textwrap.dedent(text).strip("\n") + "\n")
    return str(path)


class TestRun:
    def test_runs_a_program(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin.isatty", lambda: True)
        program = write(tmp_path, "p.elin", """
            x = 6
            out("x times 7 is", x * 7)
        """)
        assert main(["run", program]) == 0
        assert capsys.readouterr().out.strip() == "x times 7 is 42"

    def test_reads_input_from_a_file(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin.isatty", lambda: True)
        program = write(tmp_path, "p.elin", """
            n = integer(in())
            out(n * 2)
        """)
        data = write(tmp_path, "p.in", "21")
        assert main(["run", program, "-i", data]) == 0
        assert "42" in capsys.readouterr().out

    def test_reports_an_error_and_exits_nonzero(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin.isatty", lambda: True)
        program = write(tmp_path, "p.elin", """
            numbers = [1, 2, 3]
            out(numbers[9])
        """)
        assert main(["run", program]) == 1
        captured = capsys.readouterr()
        assert "IndexError" in captured.err
        assert "line 2" in captured.err

    def test_output_before_an_error_is_still_shown(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin.isatty", lambda: True)
        program = write(tmp_path, "p.elin", """
            out("before")
            out(1 / 0)
        """)
        assert main(["run", program]) == 1
        captured = capsys.readouterr()
        assert "before" in captured.out
        assert "ZeroDivisionError" in captured.err

    def test_missing_file(self, tmp_path):
        try:
            main(["run", str(tmp_path / "nope.elin")])
        except SystemExit as exit_:
            assert exit_.code == 2
        else:  # pragma: no cover
            raise AssertionError("expected SystemExit")


class TestCheck:
    def test_a_program_that_reads_correctly(self, tmp_path, capsys):
        program = write(tmp_path, "p.elin", "x = 1")
        assert main(["check", program]) == 0
        assert "OK" in capsys.readouterr().out

    def test_a_program_with_a_mistake(self, tmp_path, capsys):
        program = write(tmp_path, "p.elin", """
            if x > 1
                out(1)
        """)
        assert main(["check", program]) == 1
        assert "colon" in capsys.readouterr().err

    def test_check_does_not_run_the_program(self, tmp_path, capsys):
        program = write(tmp_path, "p.elin", 'out("should not appear")')
        assert main(["check", program]) == 0
        assert "should not appear" not in capsys.readouterr().out


class TestTokens:
    def test_prints_the_token_stream(self, tmp_path, capsys):
        program = write(tmp_path, "p.elin", "x = 1")
        assert main(["tokens", program]) == 0
        out = capsys.readouterr().out
        assert "NAME" in out and "ASSIGN" in out and "INTEGER_LIT" in out

    def test_shows_indent_and_dedent(self, tmp_path, capsys):
        program = write(tmp_path, "p.elin", "if true:\n    out(1)")
        assert main(["tokens", program]) == 0
        out = capsys.readouterr().out
        assert "INDENT" in out and "DEDENT" in out
