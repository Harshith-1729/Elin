from elin_testing import fails, run, run_one

#: A type reused by several tests. Written with no leading indentation so it
#: can be joined to test code without confusing the dedent in `source`.
PERSON = """
type Person:
    name: string
    age: integer

    function greet():
        out("Hello, " + name)

    function introduction() gives string:
        give "I am " + name
"""


class TestFieldsAndInstances:
    def test_making_one_and_setting_fields(self):
        assert run("""
            type Person:
                name: string
                age: integer

            person = Person()
            person.name = "Alex"
            person.age = 16
            out(person.name)
            out(person.age)
        """) == ["Alex", "16"]

    def test_fields_start_at_the_types_empty_value(self):
        assert run_one("""
            type Person:
                name: string
                age: integer
                member: boolean
                scores: array

            person = Person()
            out(person.name, person.age, person.member, person.scores)
        """) == " 0 false []"

    def test_a_field_may_have_a_default(self):
        assert run_one("""
            type Person:
                name: string = "unknown"

            out(Person().name)
        """) == "unknown"

    def test_field_types_are_checked(self):
        error = fails("""
            type Person:
                age: integer

            person = Person()
            person.age = "sixteen"
        """)
        assert "Field 'age'" in error.message

    def test_an_unknown_field(self):
        error = fails("""
            type Person:
                name: string

            person = Person()
            person.height = 1.8
        """)
        assert "no field called 'height'" in error.message

    def test_the_hint_lists_what_the_type_has(self):
        error = fails("""
            type Person:
                name: string

                function greet():
                    out(name)

            out(Person().height)
        """)
        assert "name" in (error.hint or "") and "greet()" in (error.hint or "")

    def test_two_instances_are_separate(self):
        assert run("""
            type Person:
                name: string

            a = Person()
            b = Person()
            a.name = "Alex"
            b.name = "Sam"
            out(a.name)
            out(b.name)
        """) == ["Alex", "Sam"]

    def test_an_explicit_variable_type(self):
        assert run_one("""
            type Person:
                name: string

            person: Person = Person()
            person.name = "Alex"
            out(person.name)
        """) == "Alex"

    def test_the_wrong_type_of_object(self):
        error = fails("""
            type Person:
                name: string

            type Dog:
                name: string

            person: Person = Dog()
        """)
        assert "holds a Person" in error.message

    def test_an_instance_shows_its_fields(self):
        assert run_one("""
            type Person:
                name: string
                age: integer

            person = Person()
            person.name = "Alex"
            person.age = 16
            out(person)
        """) == 'Person(name: "Alex", age: 16)'

    def test_a_type_is_made_with_no_values(self):
        error = fails("""
            type Person:
                name: string

            person = Person("Alex")
        """)
        assert "made with no values" in error.message


class TestMethods:
    def test_a_method_sees_the_fields(self):
        assert run_one(PERSON + """
person = Person()
person.name = "Alex"
person.greet()
""") == "Hello, Alex"

    def test_a_method_that_gives_a_value(self):
        assert run_one(PERSON + """
person = Person()
person.name = "Alex"
out(person.introduction())
""") == "I am Alex"

    def test_a_method_with_a_parameter(self):
        assert run_one("""
            type Person:
                name: string

                function greet(other):
                    out("Hello, " + other)

            person = Person()
            person.greet("Sam")
        """) == "Hello, Sam"

    def test_a_method_may_change_a_field(self):
        assert run_one("""
            type Counter:
                count: integer

                function bump():
                    count = count + 1

            counter = Counter()
            counter.bump()
            counter.bump()
            out(counter.count)
        """) == "2"

    def test_a_parameter_shadows_a_field_of_the_same_name(self):
        assert run("""
            type Person:
                name: string

                function rename(name):
                    out(name)

            person = Person()
            person.name = "Alex"
            person.rename("Sam")
            out(person.name)
        """) == ["Sam", "Alex"]

    def test_each_instance_keeps_its_own_fields(self):
        assert run(PERSON + """
a = Person()
b = Person()
a.name = "Alex"
b.name = "Sam"
a.greet()
b.greet()
""") == ["Hello, Alex", "Hello, Sam"]

    def test_a_method_may_call_a_global_function(self):
        assert run_one("""
            function shout(text) gives string:
                give text + "!"

            type Person:
                name: string

                function greet():
                    out(shout("Hello, " + name))

            person = Person()
            person.name = "Alex"
            person.greet()
        """) == "Hello, Alex!"

    def test_an_unknown_method(self):
        error = fails("""
            type Person:
                name: string

            Person().dance()
        """)
        assert "no field or function called 'dance'" in error.message

    def test_a_field_and_a_method_cannot_share_a_name(self):
        error = fails("""
            type Person:
                greet: string

                function greet():
                    out("hi")
        """)
        assert "both a field and a function" in error.message

    def test_a_method_used_without_brackets(self):
        error = fails(PERSON + """
person = Person()
out(person.greet)
""")
        assert "person.greet()" in (error.hint or "")


class TestTypesOfField:
    def test_a_field_may_hold_another_type(self):
        assert run_one("""
            type Address:
                city: string

            type Person:
                name: string
                home: Address

            person = Person()
            person.home = Address()
            person.home.city = "Singapore"
            out(person.home.city)
        """) == "Singapore"

    def test_a_field_of_a_user_type_starts_empty(self):
        error = fails("""
            type Address:
                city: string

            type Person:
                home: Address

            out(Person().home)
        """)
        assert "has not been given a value yet" in error.message

    def test_an_unknown_field_type(self):
        error = fails("""
            type Person:
                home: Address
        """)
        assert "not a type Elin knows" in error.message
