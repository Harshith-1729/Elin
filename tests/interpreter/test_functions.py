from elin_testing import fails, run, run_one


class TestCalling:
    def test_a_function_that_gives_a_value(self):
        assert run_one("""
            function add(a, b) gives integer:
                give a + b

            out(add(3, 4))
        """) == "7"

    def test_a_function_that_gives_nothing(self):
        assert run_one("""
            function greet(name):
                out("Hello, " + name)

            greet("Alex")
        """) == "Hello, Alex"

    def test_no_parameters(self):
        assert run_one("""
            function hello():
                out("hi")

            hello()
        """) == "hi"

    def test_the_result_can_be_used_in_a_larger_sum(self):
        assert run_one("""
            function double(n) gives integer:
                give n * 2

            out(double(3) + double(4))
        """) == "14"

    def test_one_function_may_call_another(self):
        assert run_one("""
            function square(n) gives integer:
                give n * n

            function sum_of_squares(a, b) gives integer:
                give square(a) + square(b)

            out(sum_of_squares(3, 4))
        """) == "25"

    def test_a_function_may_be_called_before_it_is_defined(self):
        assert run_one("""
            greet()

            function greet():
                out("hi")
        """) == "hi"

    def test_give_stops_the_function(self):
        assert run_one("""
            function f() gives integer:
                give 1
                out("never")

            out(f())
        """) == "1"

    def test_recursion(self):
        assert run_one("""
            function factorial(n) gives integer:
                if n is at most 1:
                    give 1
                give n * factorial(n - 1)

            out(factorial(6))
        """) == "720"

    def test_deep_but_finite_recursion(self):
        assert run_one("""
            function count(n) gives integer:
                if n <= 0:
                    give 0
                give 1 + count(n - 1)

            out(count(200))
        """) == "200"


class TestParameterTypes:
    def test_declared_types_are_checked(self):
        error = fails("""
            function add(a: integer, b: integer) gives integer:
                give a + b

            out(add("three", 4))
        """)
        assert "Parameter 'a'" in error.message

    def test_a_whole_number_fits_a_decimal_parameter(self):
        assert run_one("""
            function half(x: decimal) gives decimal:
                give x / 2

            out(half(5))
        """) == "2.5"

    def test_wrong_number_of_values(self):
        error = fails("""
            function add(a, b) gives integer:
                give a + b

            out(add(1))
        """)
        assert "takes 2 value(s), but 1 were given" in error.message

    def test_the_hint_shows_the_definition(self):
        error = fails("""
            function add(a: integer, b: integer) gives integer:
                give a + b

            out(add(1))
        """)
        assert "function add(a: integer, b: integer) gives integer" in (error.hint or "")

    def test_an_unknown_type_name(self):
        error = fails("""
            function f(x: number) gives integer:
                give 1
        """)
        assert "not a type Elin knows" in error.message


class TestGives:
    def test_the_given_value_is_checked(self):
        error = fails("""
            function f() gives integer:
                give "text"

            out(f())
        """)
        assert "promises to give an integer" in error.message

    def test_reaching_the_end_without_giving(self):
        error = fails("""
            function f() gives integer:
                out("hi")

            out(f())
        """)
        assert "reached the end without a 'give'" in error.message

    def test_a_function_with_no_gives_cannot_be_used_as_a_value(self):
        error = fails("""
            function greet():
                out("hi")

            x = greet()
        """)
        assert "does not give a value back" in error.message

    def test_a_give_with_a_value_needs_a_gives(self):
        error = fails("""
            function f():
                give 1

            f()
        """)
        assert "does not say what kind" in error.message

    def test_give_outside_a_function(self):
        error = fails("give 1")
        assert "only be used inside a function" in error.message

    def test_runaway_recursion_is_reported_not_crashed(self):
        error = fails("""
            function f(n) gives integer:
                give f(n + 1)

            out(f(1))
        """)
        assert "called itself more than" in error.message


class TestScope:
    def test_a_function_can_read_a_global(self):
        assert run_one("""
            greeting = "Hello"

            function greet():
                out(greeting)

            greet()
        """) == "Hello"

    def test_a_functions_own_variables_do_not_leak(self):
        error = fails("""
            function f():
                secret = 1

            f()
            out(secret)
        """)
        assert "'secret' is not defined" in error.message

    def test_assigning_makes_the_name_the_functions_own(self):
        error = fails("""
            total = 100

            function add(x) gives integer:
                total = total + x
                give total

            out(add(1))
        """)
        assert "before it has been given a value" in error.message
        assert "pass it in as a parameter" in (error.hint or "")

    def test_the_global_is_left_alone(self):
        assert run("""
            total = 100

            function set_total():
                total = 5

            set_total()
            out(total)
        """) == ["100"]

    def test_each_call_starts_fresh(self):
        assert run("""
            function count() gives integer:
                n = 0
                n = n + 1
                give n

            out(count())
            out(count())
        """) == ["1", "1"]

    def test_a_parameter_shadows_a_global(self):
        assert run_one("""
            name = "global"

            function show(name):
                out(name)

            show("local")
        """) == "local"

    def test_a_callers_variables_are_not_visible(self):
        error = fails("""
            function inner():
                out(hidden)

            function outer():
                hidden = 1
                inner()

            outer()
        """)
        assert "'hidden' is not defined" in error.message


class TestBuiltinsAreProtected:
    def test_out_cannot_be_redefined(self):
        error = fails("""
            function out(x):
                give 1
        """)
        assert "cannot be replaced" in error.message
