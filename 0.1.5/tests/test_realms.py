"""Tests for the higher realms (qi_gathering, bone_tempering, profound_heaven). Run with:  python -m pytest tests"""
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
from td.tribulation import run_tribulations  # noqa: E402

REALMS = os.path.join(HERE, "..", "examples", "realms")


def build(src, path=None):
    prog, diags = compile_source(src, path)
    errs = [d for d in diags if d.severity == "error"]
    assert not errs, [(d.code, d.line, d.message) for d in errs]
    return prog


def run(src, stdin="", path=None):
    prog = build(src, path)
    out = io.StringIO()
    Interpreter(out=out, inp=io.StringIO(stdin)).run_program(prog)
    return out.getvalue()


def read(name):
    with open(os.path.join(REALMS, name), encoding="utf-8") as f:
        return f.read()


def codes(src):
    _, diags = compile_source(src)
    return [d.code for d in diags if d.severity == "error"]


def deviation(src):
    prog = build(src)
    with pytest.raises(TDDeviation) as e:
        Interpreter(out=io.StringIO()).run_program(prog)
    return e.value.diag.code


def tribulate(src):
    prog, diags = compile_source(src, require_awaken=False)
    assert prog is not None, [(d.code, d.message) for d in diags]
    out = io.StringIO()
    interp = Interpreter(out=io.StringIO())
    interp.load_module(prog, prog.checker, modules=prog.absorbed)
    code = run_tribulations(prog, interp, out)
    return code, out.getvalue()


# ---------------------------------------------------------------- the three sample programs of the spec
STOREHOUSE_OUT = """== Storehouse at dawn ==
Spirit Grass: 12
Jade Lotus: 4 (low stock)
Fire Root: 30
Withdraw Spirit Grass (attempt 1): abc
  Rejected input: Batch expects a whole number, got "abc"
Withdraw Spirit Grass (attempt 2): 8
  Granted 8. Remaining: 4
Withdraw Spirit Grass (attempt 3): 9
  Refused: Quantity requires it >= 0, got -5
== Storehouse at dusk ==
Spirit Grass: 4 (low stock)
Jade Lotus: 14
Fire Root: 30
Total units: 48
"""

VAULT_OUT = """Vaults opened: 2
  Bai Lan holds 120 stones (Outer)
  Elder Qiu holds 950 stones (Inner) at 10% interest
Transfer of 200 refused: Stones requires it >= 0, got -80
Transfer of 70 done. Bai Lan keeps 50
  Bai Lan holds 50 stones (Outer)
  Elder Qiu holds 1122 stones (Core) at 10% interest
"""

FURNACE_OUT = """300 degrees: purity 50, Mortal grade, brew 25 min
450 degrees: purity 88, Earth grade, brew 44 min
500 degrees: purity 100, Heaven grade, brew 50 min
"""

FURNACE_TRIB = """[1/3] purity always stays in range ......... withstood 104 strikes
[2/3] every purity has a grade ............. withstood 104 strikes
[3/3] every purity has a brewing time ...... FELL at strike 1
      input    p = 0
      failed   withstand brew_minutes(p).is_boon
      flaw     Minutes requires 1 <= it and it <= 60, got 0
Result: 2 withstood, 1 fell
"""

FIX_OLD = "    ~~ purer pills brew longer\n    bestow refine p / 2 into Minutes"
FIX_NEW = "    bestow Boon(p / 2 + 1)        ~~ proven: 1 to 51, always a valid Minutes"


def test_storehouse_matches_spec():
    assert run(read("storehouse.tdr"), "abc\n8\n9\n") == STOREHOUSE_OUT


def test_vault_matches_spec():
    assert run(read("vault.tdr")) == VAULT_OUT


def test_furnace_run_matches_spec():
    assert run(read("furnace.tdr")) == FURNACE_OUT


def test_furnace_tribulations_match_spec():
    code, out = tribulate(read("furnace.tdr"))
    assert out == FURNACE_TRIB
    assert code == 1


def test_furnace_fix_is_proven_and_withstands():
    src = read("furnace.tdr")
    assert FIX_OLD in src
    fixed = src.replace(FIX_OLD, FIX_NEW)
    code, out = tribulate(fixed)
    assert out.endswith("[3/3] every purity has a brewing time ...... withstood 104 strikes\n"
                        "Result: 3 withstood, 0 fell\n")
    assert code == 0
    assert run(fixed).split("\n")[:3] == [
        "300 degrees: purity 50, Mortal grade, brew 26 min",
        "450 degrees: purity 88, Earth grade, brew 45 min",
        "500 degrees: purity 100, Heaven grade, brew 51 min"]


def test_showcase_with_user_domain():
    path = os.path.join(REALMS, "showcase.tdr")
    out = run(read("showcase.tdr"), path=path).split("\n")
    assert out[:3] == ["60", "10", "20.0"]
    assert "Circle(1.0) area 3.0" in out
    assert "released ledger" in out
    assert out[-2] == "0.0"


# ---------------------------------------------------------------- syntax-section examples of the spec
def test_clan_example():
    src = """clan Disciple {
    seal name: Scroll
    flow merit: Int = 0
    secret flow warnings: Int = 0
    ancestral flow enrolled: Int = 0

    origin(name: Scroll) {
        self.name = name
        Disciple.enrolled += 1
    }

    art reward(points: Int) {
        self.merit += points
    }

    art summary() -> Scroll => "{self.name}: {self.merit} merit"
}

awaken {
    seal a = forge Disciple("Mei")
    seal b = forge Disciple("Han")
    a.reward(30)
    proclaim(a.summary())
    proclaim(b.summary())
    proclaim("Enrolled: {Disciple.enrolled}")
}
"""
    assert run(src) == "Mei: 30 merit\nHan: 0 merit\nEnrolled: 2\n"


def test_inheritance_example():
    src = """scripture Describable {
    art describe() -> Scroll
}

formless clan Beast comprehends Describable {
    seal name: Scroll
    formless art cry() -> Scroll
    art describe() -> Scroll => "{self.name} cries {self.cry()}"
}

clan Tiger descends Beast {
    surpass art cry() -> Scroll => "ROAR"
}

clan Crane descends Beast {
    surpass art cry() -> Scroll => "kree"
    surpass art describe() -> Scroll => ancestor.describe() + " and takes flight"
}

awaken {
    seal beasts: List<Beast> = [forge Tiger("Azure Tiger"), forge Crane("White Crane")]
    circulate b through beasts {
        proclaim(b.describe())
    }
}
"""
    assert run(src) == "Azure Tiger cries ROAR\nWhite Crane cries kree and takes flight\n"


def test_fate_example():
    src = """art parse_layer(text: Scroll) -> Fate<Int, Flaw> {
    seal n = seize refine text into Int
    sense (n < 1 or n > 9) {
        bestow Bane(Flaw("layer", text, "a realm has only nine layers"))
    }
    bestow Boon(n)
}

awaken {
    circulate t through ["4", "12", "four"] {
        divine (parse_layer(t)) {
            Boon(n) => proclaim("Layer {n} accepted")
            Bane(f) => proclaim("Rejected: {f.message}")
        }
    }
}
"""
    assert run(src) == ("Layer 4 accepted\nRejected: a realm has only nine layers\n"
                        "Rejected: Int expects a whole number, got \"four\"\n")


def test_refine_into_pill():
    src = """pill Batch: Int where 1 <= it and it <= 500
awaken {
    proclaim(refine "abc" into Batch)
    proclaim(refine "0" into Batch)
    proclaim(refine "25" into Batch)
}
"""
    assert run(src) == ('Bane(Batch expects a whole number, got "abc")\n'
                        "Bane(Batch requires 1 <= it and it <= 500, got 0)\nBoon(25)\n")


def test_grade_divine_and_flow_arrow():
    src = """grade Rank { Outer, Inner, Core }
art stipend(r: Rank) -> Int {
    divine (r) {
        Rank.Outer => bestow 10
        Rank.Inner => bestow 25
        Rank.Core  => bestow 60
    }
}
art double(n: Int) -> Int => n * 2
awaken {
    proclaim(stipend(Rank.Inner) ~> double())
}
"""
    assert run(src) == "50\n"


def test_collections():
    src = """awaken {
    seal ages: Ledger<Scroll, Int> = ["Mei": 17]
    ages["Han"] = 20
    proclaim(ages["Han"] otherwise 0)
    proclaim(ages["Zed"] otherwise -1)
    seal s: Set<Int> = [1, 2, 2]
    proclaim(s.size)
    seal a = Array<Int>(3, 7)
    proclaim(a)
    seal nums = [1, 2, 3, 4]
    proclaim(nums.filter(art (n: Int) => n > 2))
    proclaim(nums.map(art (n: Int) => n * 10))
    seal t = (1, "x")
    proclaim(t.1)
}
"""
    assert run(src) == "20\n-1\n2\nArray[7, 7, 7]\n[3, 4]\n[10, 20, 30, 40]\nx\n"


def test_generics_and_bounds():
    src = """scripture Weighed { art weight() -> Int }
clan Stone comprehends Weighed {
    seal w: Int
    art weight() -> Int => self.w
}
clan Box<T> {
    flow item: T
    art get() -> T => self.item
}
art heavier<T comprehends Weighed>(a: T, b: T) -> T {
    sense (a.weight() >= b.weight()) { bestow a }
    bestow b
}
awaken {
    seal b = forge Box<Scroll>("jade")
    proclaim(b.get().upper())
    proclaim(heavier(forge Stone(3), forge Stone(8)).weight())
}
"""
    assert run(src) == "JADE\n8\n"


def test_seclude_releases_even_after_deviation():
    src = """clan Scrollcase comprehends Releasable {
    seal label: Scroll
    art release() { proclaim("released") }
}
awaken {
    seclude (seal c = forge Scrollcase("x")) {
        deviate("crack")
    }
}
"""
    prog = build(src)
    out = io.StringIO()
    with pytest.raises(TDDeviation):
        Interpreter(out=out).run_program(prog)
    assert out.getvalue() == "released\n"


# ---------------------------------------------------------------- static errors
@pytest.mark.parametrize("src,code", [
    ("pill Pos: Int where it > 0\nart f(n: Int) -> Pos => n\nawaken {\n}\n", "TD-E117"),
    ("pill Pos: Int where it > 0\nawaken {\n seal p: Pos = 0\n}\n", "TD-E118"),
    ("grade G { A, B }\nawaken {\n divine (G.A) {\n  G.A => proclaim(1)\n }\n}\n", "TD-E122"),
    ("clan H {\n seal n: Scroll\n art f() { self.n = \"x\" }\n}\nawaken {\n}\n", "TD-E104"),
    ("clan H {\n secret flow n: Int = 0\n}\nawaken {\n proclaim(forge H().n)\n}\n", "TD-E124"),
    ("formless clan B {\n formless art f() -> Int\n}\nawaken {\n seal b = forge B()\n}\n", "TD-E125"),
    ("formless clan B {\n formless art f() -> Int\n}\nclan C descends B {\n}\nawaken {\n}\n", "TD-E121"),
    ("clan B {\n art f() -> Int => 1\n}\nclan C descends B {\n art f() -> Int => 2\n}\nawaken {\n}\n", "TD-E126"),
    ("art f() -> Int {\n seal x = seize refine \"1\" into Int\n bestow x\n}\nawaken {\n}\n", "TD-E123"),
    ("clan B {\n seal x: Int\n}\nclan C descends B {\n seal y: Int\n origin(y: Int) {\n  self.y = y\n }\n}\n"
     "awaken {\n}\n", "TD-E119"),
    ("awaken {\n seal s: Scroll? = wu\n proclaim(s.size)\n}\n", "TD-E103"),
    ("art f() -> Int {\n bestow outcome\n}\nawaken {\n}\n", "TD-E127"),
    ("awaken {\n withstand 1 == 1\n}\n", "TD-E127"),
    ("realm foundation\nawaken {\n seal n = refine \"3\" into Int\n}\n", "TD-R002"),
    ("realm qi_gathering\nclan X {\n seal a: Int\n}\nawaken {\n}\n", "TD-R002"),
    ("realm bone_tempering\npill P: Int where it > 0\nawaken {\n}\n", "TD-R002"),
    ("scripture S {\n art go() -> Int\n}\nart r<T comprehends S>(x: T) -> Int => x.go()\nawaken {\n proclaim(r(5))\n}\n",
     "TD-E103"),
    ("clan A {\n seal a: Int\n}\nawaken {\n seal x = forge A()\n}\n", "TD-E107"),
    ("absorb sect.nowhere\nawaken {\n}\n", "TD-E101"),
])
def test_static_errors(src, code):
    assert code in codes(src)


def test_proofs_accept_valid_code():
    src = """pill Heat: Int where 100 <= it and it <= 900
pill Purity: Int where 0 <= it and it <= 100
pill Quantity: Int where it >= 0
pill Batch: Int where 1 <= it and it <= 500
dao TOP: Int = 100
art purity_at(h: Heat) -> Purity => TOP - (h - 500).abs() / 4
art add(q: Quantity, b: Batch) -> Quantity => q + b
awaken {
    seal q: Quantity = 0
    proclaim(purity_at(300))
    proclaim(add(q, 5))
}
"""
    assert run(src) == "50\n5\n"


# ---------------------------------------------------------------- run-time deviations
def test_oath_vow_heart_deviate():
    assert deviation("art f(n: Int) -> Int\n    oath n > 0\n{\n    bestow n\n}\nawaken {\n proclaim(f(-1))\n}\n") \
        == "TD-D207"
    assert deviation("art f(n: Int) -> Int\n    vow outcome > n\n{\n    bestow n\n}\nawaken {\n proclaim(f(1))\n}\n") \
        == "TD-D208"
    assert deviation("clan A {\n flow n: Int\n heart self.n >= 0\n art dec() { self.n -= 1 }\n}\n"
                     "awaken {\n seal a = forge A(0)\n a.dec()\n}\n") == "TD-D209"
    assert deviation("awaken {\n deviate(\"stop\")\n}\n") == "TD-D204"


def test_vow_with_former():
    src = """clan Pouch {
    flow stones: Int
    art spend(n: Int)
        vow self.stones == former(self.stones) - n
    {
        self.stones -= n
    }
}
awaken {
    seal p = forge Pouch(10)
    p.spend(3)
    proclaim(p.stones)
}
"""
    assert run(src) == "7\n"


def test_input_end_stops_endless_loop():
    src = """awaken {
    flow n = 0
    cultivate (n == 0) {
        n = refine inquire("Number: ") into Int otherwise 0
    }
}
"""
    prog = build(src)
    with pytest.raises(TDDeviation) as e:
        Interpreter(out=io.StringIO(), inp=io.StringIO("")).run_program(prog)
    assert e.value.diag.code == "TD-D211"


def test_tribulation_finds_overflow():
    src = """tribulation "adding one keeps order" for a: Int {
    withstand a + 1 > a
}
"""
    code, out = tribulate(src)
    assert code == 1
    assert "input    a = 9223372036854775807" in out
    assert "TD-D203" in out


def test_plain_tribulation_and_generated_clans():
    src = """pill Small: Int where -1000 <= it and it <= 1000
clan Pouch {
    flow stones: Int
}
tribulation "addition is commutative" for a: Small, b: Small {
    withstand a + 1 + b == b + a + 1
}
tribulation "pouches hold their stones" for p: Pouch {
    withstand p.stones == p.stones
}
tribulation "plain" {
    withstand 2 + 2 == 4
}
"""
    code, out = tribulate(src)
    assert code == 0, out
    assert out.endswith("Result: 3 withstood, 0 fell\n")


def test_library_file_checks_with_warning_only():
    _, diags = compile_source("pill Score: Int where 0 <= it and it <= 100\n", require_awaken=False)
    assert [d.code for d in diags] == ["TD-W304"]


def test_repl_higher_realms():
    out = io.StringIO()
    s = Session(out=out)
    assert s.feed("clan Herb {\n seal name: Scroll\n flow qty: Int\n}") is None
    assert s.feed("seal h = forge Herb(\"Jade\", 3)") is None
    assert s.feed("h.qty + 1") == "4"
    assert s.feed("grade Rank { Outer, Core }") is None
    assert s.feed("Rank.Core") == "Core"
    assert "TD-E104" in s.feed("h.name = \"x\"")
