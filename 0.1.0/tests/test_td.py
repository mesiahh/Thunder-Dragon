"""Tests for the Thunder Dragon foundation-realm prototype. Run with:  python -m pytest tests"""
import io
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "interpreter"))

import pytest  # noqa: E402

from td.compiler import compile_source  # noqa: E402
from td.errors import TDDeviation  # noqa: E402
from td.interpreter import Interpreter  # noqa: E402
from td.repl import Session  # noqa: E402

EX = os.path.join(HERE, "..", "examples")


def run(src, stdin=""):
    prog, diags = compile_source(src)
    errs = [d for d in diags if d.severity == "error"]
    assert not errs, [(d.code, d.message) for d in errs]
    out = io.StringIO()
    Interpreter(out=out, inp=io.StringIO(stdin)).run_program(prog)
    return out.getvalue()


def codes(src):
    _, diags = compile_source(src)
    return [d.code for d in diags if d.severity == "error"]


def prog(body, top=""):
    return f"realm foundation\n{top}\nawaken {{\n{body}\n}}\n"


def run_file(name, stdin=""):
    with open(os.path.join(EX, name), encoding="utf-8") as f:
        return run(f.read(), stdin)


# ---------- example programs ----------
def test_hello():
    assert run_file("hello.tdr") == "Hello, World!\n"


def test_loops_example():
    assert run_file("loops.tdr").split("\n")[-5:-1] == ["1", "3", "5", "7"]


def test_arts_example():
    assert run_file("arts.tdr") == "300\n350\n10\nEarth grade\nFrom layer 4: 5 layers to go\n"


def test_greeting_example():
    out = run_file("greeting.tdr", "Mei\n17\n")
    assert out.endswith("Welcome, Mei. In ten years you will be 27.\n")


def test_greeting_bad_age_defaults_to_zero():
    assert run_file("greeting.tdr", "Han\nseventeen\n").endswith("you will be 10.\n")


def test_cultivation_log():
    out = run_file("cultivation_log.tdr", "30\nabc\n25\n60\n18\n40\n22\n")
    assert "Total qi: 135" in out and "Average per day: 27.0" in out and "35/100" in out
    assert out.count("Please try again") == 2


# ---------- language rules ----------
def test_int_division_truncates_like_c():
    assert run(prog('proclaim(-7 / 2)\nproclaim(-7 % 2)\nproclaim(7 / 2)')) == "-3\n-1\n3\n"


def test_reals_and_conversion():
    assert run(prog("seal n = 7\nproclaim(n.to_real() / 2.0)\nproclaim(2.5.round())\nproclaim(10.0)")) == "3.5\n3\n10.0\n"


def test_booleans_print_as_yin_yang():
    assert run(prog("proclaim(3 > 2)\nproclaim(not yang)")) == "yang\nyin\n"


def test_interpolation_and_escapes():
    src = prog('seal xs = [1, 2]\nproclaim("a {{b}} {xs} {"in" + "ner"} \\"q\\"")')
    assert run(src) == 'a {b} [1, 2] inner "q"\n'


def test_line_continuation_and_comments():
    src = prog('seal total = 1 +\n    2 +\n    3   ~~ comment\n~* block ~* nested *~ still *~\nproclaim(total)')
    assert run(src) == "6\n"


def test_otherwise_on_next_line():
    src = prog("seal x = 1\nsense (x > 5) {\n proclaim(1)\n}\notherwise {\n proclaim(2)\n}")
    assert run(src) == "2\n"


def test_ranges_with_steps():
    assert run(prog("circulate i through 10 to 0 by -5 {\n proclaim(i)\n}")) == "10\n5\n0\n"
    assert run(prog("circulate i through 0 until 3 {\n proclaim(i)\n}")) == "0\n1\n2\n"


def test_lists_and_scrolls():
    src = prog('flow xs: List<Int> = []\nxs.add(3)\nxs.add(1)\nxs.sort()\nxs[0] = 5\nproclaim(xs)\n'
               'proclaim(xs.size)\ncirculate r through "ab" {\n proclaim(r.upper())\n}\nproclaim("a,b".split(","))')
    assert run(src) == '[5, 3]\n2\nA\nB\n["a", "b"]\n'


def test_named_and_default_arguments():
    top = "art greet(name: Scroll, title: Scroll = \"Disciple\") -> Scroll => \"{title} {name}\""
    assert run(prog('proclaim(greet("Mei"))\nproclaim(greet("Han", title = "Elder"))', top)) == "Disciple Mei\nElder Han\n"


def test_dao_constants():
    assert run(prog("proclaim(LIMIT * 2)", "dao LIMIT: Int = 21")) == "42\n"


# ---------- compile-time errors ----------
@pytest.mark.parametrize("body,code", [
    ("seal c = 3\nc = 4", "TD-E104"),
    ("proclaim(missing)", "TD-E101"),
    ("seal x = 1\nseal x = 2", "TD-E102"),
    ("seal x = 1\nsense (yang) {\n seal x = 2\n}", "TD-E102"),
    ('seal x = "a" + 1', "TD-E103"),
    ("sense (1) {\n proclaim(1)\n}", "TD-E105"),
    ("seal r = 1 + 2.0", "TD-E106"),
    ("breakthrough", "TD-E110"),
    ("seal xs = []", "TD-E113"),
    ("seal b = 1 < 2 < 3", "TD-E114"),
    ('seal s = "abc".length', "TD-E115"),
    ("1 + 2", "TD-E116"),
    ("seal n = refine \"5\" into Int", "TD-R002"),
    ("bestow", "TD-E109"),
])
def test_static_errors(body, code):
    assert code in codes(prog(body))


def test_missing_bestow():
    assert "TD-E108" in codes(prog("", "art f(x: Int) -> Int {\n sense (x > 0) { bestow 1 }\n}"))


def test_wrong_arguments():
    assert "TD-E107" in codes(prog("proclaim(f(1, 2))", "art f(x: Int) -> Int => x"))


@pytest.mark.parametrize("src,code", [
    ("awaken {\n proclaim(1)\n}\n", "TD-R001"),
    ("realm profound_heaven\nawaken {\n}\n", "TD-R001"),
    ("realm nine_heavens\nawaken {\n}\n", "TD-R001"),
    ("realm foundation\nclan Herb {\n}\n", "TD-R002"),
    ("realm foundation\nawaken {\n seal f = forge X()\n}\n", "TD-R002"),
    ("realm foundation\nawaken {\n flow x = 5;\n}\n", "TD-S004"),
    ("realm foundation\nawaken {\n sense x > 1 {\n }\n}\n", "TD-S002"),
    ("realm foundation\nawaken {\n sense (yang) proclaim(1)\n}\n", "TD-S002"),
    ("realm foundation\nawaken {\n seal ok = yang && yin\n}\n", "TD-S005"),
    ("realm foundation\nproclaim(1)\n", "TD-S006"),
    ("realm foundation\nart f() {\n}\n", "TD-E112"),
])
def test_front_end_errors(src, code):
    assert code in codes(src)


# ---------- run-time deviations ----------
@pytest.mark.parametrize("body,code", [
    ("seal z = 0\nproclaim(1 / z)", "TD-D201"),
    ("seal xs = [1]\nproclaim(xs[3])", "TD-D202"),
    ("seal big = 9223372036854775807\nproclaim(big + 1)", "TD-D203"),
])
def test_deviations(body, code):
    with pytest.raises(TDDeviation) as e:
        run(prog(body))
    assert e.value.diag.code == code


def test_recursion_limit():
    sys.setrecursionlimit(20000)
    with pytest.raises(TDDeviation) as e:
        run(prog("proclaim(f(1))", "art f(n: Int) -> Int => f(n + 1)"))
    assert e.value.diag.code == "TD-D205"


# ---------- meditation chamber ----------
def test_repl_session():
    out = io.StringIO()
    s = Session(out=out)
    assert s.feed("seal name = \"Mei\"") is None
    assert s.feed("art double(n: Int) -> Int => n * 2") is None
    assert s.feed("double(21)") == "42"
    s.feed('proclaim("Hello, {name}!")')
    assert out.getvalue() == "Hello, Mei!\n"
    assert "TD-E104" in s.feed("name = \"Han\"")
    assert s.feed("name") == '"Mei"'
