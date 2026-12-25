"""Static checker for Thunder Dragon: names, types, inheritance, pills, contracts, realms and control flow."""
from __future__ import annotations

import math
import re

from . import ast as A
from .errors import Diagnostic
from .realms import REALMS, realm_error_text
from .stdlib import FLAW, FLAW_T, RELEASABLE
from .tdtypes import (BOOL, EMPTY_LEDGER, EMPTY_LIST, ERR, INF, INT, NOTHING, PRIMS, RANGE, REAL, RUNE, SCROLL, VOID,
                    ArrayT, ArtInfo, ArtT, ClanInfo, FateT, FieldInfo, Gen, GradeInfo, LedgerT, ListT, Named, OptT,
                    PillInfo, Prim, RefT, ScriptureInfo, SetT, Sym, TupleT, TVar, an, is_gen, is_kind, strip_pill)

NUMERIC = (INT, REAL)
SNAKE = re.compile(r"^[a-z_][a-z0-9_]*$")
UPPER = re.compile(r"^[A-Z][A-Z0-9_]*$")
PASCAL = re.compile(r"^[A-Z][A-Za-z0-9]*$")
T_ = "T"   # placeholder for an element type in method tables

# (receiver kind, name) -> (param types, return type); "T", "K", "V" are element placeholders
METHODS = {
    ("Int", "abs"): ([], INT), ("Int", "to_real"): ([], REAL), ("Int", "to_scroll"): ([], SCROLL),
    ("Real", "abs"): ([], REAL), ("Real", "round"): ([], INT), ("Real", "floor"): ([], INT),
    ("Real", "ceil"): ([], INT), ("Real", "sqrt"): ([], REAL), ("Real", "to_scroll"): ([], SCROLL),
    ("Rune", "to_scroll"): ([], SCROLL), ("Rune", "upper"): ([], RUNE), ("Rune", "lower"): ([], RUNE),
    ("Rune", "is_digit"): ([], BOOL), ("Rune", "is_letter"): ([], BOOL),
    ("Bool", "to_scroll"): ([], SCROLL),
    ("Scroll", "upper"): ([], SCROLL), ("Scroll", "lower"): ([], SCROLL), ("Scroll", "trim"): ([], SCROLL),
    ("Scroll", "contains"): ([SCROLL], BOOL), ("Scroll", "starts_with"): ([SCROLL], BOOL),
    ("Scroll", "ends_with"): ([SCROLL], BOOL), ("Scroll", "repeat"): ([INT], SCROLL),
    ("Scroll", "split"): ([SCROLL], ListT(SCROLL)), ("Scroll", "to_scroll"): ([], SCROLL),
    ("Scroll", "get"): ([INT], OptT(RUNE)),
    ("List", "add"): (["T"], VOID), ("List", "insert"): ([INT, "T"], VOID),
    ("List", "remove_at"): ([INT], "T"), ("List", "contains"): (["T"], BOOL),
    ("List", "index_of"): (["T"], INT), ("List", "sum"): ([], "T"), ("List", "max"): ([], "T"),
    ("List", "min"): ([], "T"), ("List", "sort"): ([], VOID), ("List", "reverse"): ([], VOID),
    ("List", "clear"): ([], VOID), ("List", "join"): ([SCROLL], SCROLL), ("List", "get"): ([INT], "T?"),
    ("List", "first"): ([], "T?"), ("List", "last"): ([], "T?"),
    ("List", "filter"): (["pred"], "List<T>"), ("List", "map"): (["map"], "List<U>"),
    ("List", "any"): (["pred"], BOOL), ("List", "all"): (["pred"], BOOL), ("List", "count"): (["pred"], INT),
    ("Array", "contains"): (["T"], BOOL), ("Array", "index_of"): (["T"], INT), ("Array", "sort"): ([], VOID),
    ("Array", "reverse"): ([], VOID), ("Array", "to_list"): ([], "List<T>"), ("Array", "sum"): ([], "T"),
    ("Array", "get"): ([INT], "T?"),
    ("Set", "add"): (["T"], VOID), ("Set", "remove"): (["T"], BOOL), ("Set", "contains"): (["T"], BOOL),
    ("Set", "to_list"): ([], "List<T>"),
    ("Ledger", "has"): (["K"], BOOL), ("Ledger", "get"): (["K"], "V?"), ("Ledger", "put"): (["K", "V"], VOID),
    ("Ledger", "remove"): (["K"], BOOL),
}
PROPERTIES = {
    ("Scroll", "size"): INT, ("Scroll", "empty"): BOOL,
    ("List", "size"): INT, ("List", "empty"): BOOL, ("Array", "size"): INT, ("Array", "empty"): BOOL,
    ("Set", "size"): INT, ("Set", "empty"): BOOL, ("Ledger", "size"): INT, ("Ledger", "empty"): BOOL,
    ("Ledger", "keys"): "List<K>", ("Ledger", "values"): "List<V>",
    ("Fate", "is_boon"): BOOL, ("Fate", "is_bane"): BOOL,
}


def kind_key(t):
    t = strip_pill(t)
    if isinstance(t, Prim):
        return t.name
    if isinstance(t, Gen):
        return t.name
    return None


def subst(t, m):
    if not m:
        return t
    if isinstance(t, TVar):
        return m.get(t.key(), t)
    if isinstance(t, Gen):
        return Gen(t.name, [subst(a, m) for a in t.args])
    if isinstance(t, ArtT):
        return ArtT([subst(a, m) for a in t.params], subst(t.ret, m))
    if isinstance(t, Named) and t.args:
        return Named(t.info, [subst(a, m) for a in t.args])
    return t


def mapping_for(named):
    info = named.info
    tps = getattr(info, "tparams", [])
    if not tps or not named.args:
        return {}
    return {tv.key(): a for tv, a in zip(tps, named.args)}


class Checker:
    def __init__(self, source: str = "", module=None, loader=None, repl: bool = False, realm: str = "profound_heaven"):
        self.src_lines = source.split("\n")
        self.module = module
        self.loader = loader
        self.repl = repl
        self.realm = realm
        self.level = REALMS.index(realm)
        self.diags: list[Diagnostic] = []
        self.globals: dict[str, Sym] = {}
        self.repl_scope: dict[str, Sym] = {}
        self.scopes: list[dict[str, Sym]] = []
        self.fn = None            # ArtInfo, or a string for awaken / tribulation / heart / pill
        self.clan = None          # ClanInfo whose member is being checked
        self.loops = 0
        self.tvars = {}
        self.flags = set()
        self.in_fallback = False
        self.builtins = {
            "proclaim": Sym("builtin", None), "inquire": Sym("builtin", None),
            "Boon": Sym("builtin", None), "Bane": Sym("builtin", None),
            "Flaw": Sym("clan", None, info=FLAW), "Releasable": Sym("scripture", None, info=RELEASABLE),
            "cosmos": Sym("builtin", None),
            "Array": Sym("typebuiltin", None), "List": Sym("typebuiltin", None),
            "Set": Sym("typebuiltin", None), "Ledger": Sym("typebuiltin", None),
        }

    # =====================================================================
    # reporting
    # =====================================================================
    def err(self, code, msg, node, mentor=None, end_col=None):
        if len([d for d in self.diags if d.severity == "error"]) >= 30:
            return
        ec = end_col if end_col is not None else max(getattr(node, "end_col", 0) or 0, node.col + 1)
        self.diags.append(Diagnostic(code, msg, node.line, node.col, ec, mentor))

    def warn(self, code, msg, node, mentor=None):
        self.diags.append(Diagnostic(code, msg, node.line, node.col, node.col + 1, mentor, "warning"))

    def gate(self, node, feature, realm):
        if self.level < REALMS.index(realm):
            msg, mentor = realm_error_text(feature, realm, self.realm)
            self.err("TD-R002", msg, node, mentor)
            return False
        return True

    def source_line(self, line):
        if 1 <= line <= len(self.src_lines):
            return self.src_lines[line - 1].strip()
        return ""

    def mismatch(self, want, got, node, what):
        if want == ERR or got == ERR:
            return
        mentor = f"{what} needs {an(want)}, but this is {an(got)}."
        sw, sg = strip_pill(want), strip_pill(got)
        if {sw, sg} == {INT, REAL}:
            mentor += " Convert with .to_real() (Int to Real) or .round() (Real to Int)."
        elif want == SCROLL:
            mentor += ' Use interpolation to turn values into text: "{value}".'
        elif sg == SCROLL and sw in NUMERIC:
            mentor += f" Turn text into a number with: refine text into {want} otherwise 0"
        elif is_gen(got, "Fate"):
            mentor += " Take the value out with seize, otherwise, or divine."
        elif is_gen(got, "Opt"):
            mentor += " The value may be wu: use otherwise to give a default, or ?. to reach a member."
        code = "TD-E106" if {sw, sg} == {INT, REAL} else "TD-E103"
        self.err(code, f"expected {want}, found {got}.", node, mentor)

    # =====================================================================
    # scopes
    # =====================================================================
    def lookup(self, name):
        for sc in reversed(self.scopes):
            if name in sc:
                return sc[name]
        if name in self.repl_scope:
            return self.repl_scope[name]
        if name in self.globals:
            return self.globals[name]
        return self.builtins.get(name)

    def declare(self, name, sym, node):
        if self.scopes:
            if name in self.scopes[-1]:
                self.err("TD-E102", f"'{name}' is already declared in this block.", node,
                         f"choose a different name, or assign to the existing variable:  {name} = ...")
                return
            for sc in self.scopes[:-1]:
                if name in sc:
                    self.err("TD-E102", f"'{name}' is already declared in an outer block of this art.", node,
                             "two variables with the same name are easy to confuse. Pick a new name.")
                    return
            self.scopes[-1][name] = sym
        elif self.repl:
            g = self.globals.get(name)
            if g is not None and g.kind not in ("dao",):
                self.err("TD-E102", f"'{name}' is already the name of a declaration.", node)
                return
            self.repl_scope[name] = sym
        else:
            if name in self.globals:
                self.err("TD-E102", f"'{name}' is already declared.", node, "each top-level name must be unique.")
                return
            self.globals[name] = sym

    def declare_global(self, name, sym, node):
        if name in self.globals and not self.repl:
            self.err("TD-E102", f"'{name}' is already declared.", node, "each top-level name must be unique.")
            return False
        if name in self.builtins and name not in ("Array", "List", "Set", "Ledger"):
            self.err("TD-E102", f"'{name}' is a built-in name.", node, "choose another name.")
            return False
        self.globals[name] = sym
        return True

    # =====================================================================
    # types
    # =====================================================================
    def resolve(self, tr, quiet=False):
        if tr is None:
            return VOID
        t = self._resolve(tr, quiet)
        if tr.optional and t != ERR:
            t = OptT(t)
        return t

    def _resolve(self, tr, quiet):
        if tr.kind == "art":
            return ArtT([self.resolve(a) for a in tr.args], self.resolve(tr.ret) if tr.ret else VOID)
        if tr.kind == "tuple":
            return TupleT([self.resolve(a) for a in tr.args])
        name = tr.name
        args = [self.resolve(a) for a in tr.args]
        if "." in name:
            dom, _, rest = name.rpartition(".")
            sym = self.lookup(dom.split(".")[-1])
            if sym is None or sym.kind != "domain":
                self.err("TD-E101", f"unknown domain '{dom}'.", tr)
                return ERR
            target = sym.info.symbols.get(rest)
            if target is None or target.kind not in ("clan", "grade", "scripture", "pill"):
                self.err("TD-E101", f"domain '{dom}' has no type '{rest}'.", tr)
                return ERR
            return self.named_type(target.info, args, tr)
        if name in self.tvars and not args:
            return self.tvars[name]
        if name in PRIMS:
            if args:
                self.err("TD-E103", f"{name} does not take a type argument.", tr)
            return PRIMS[name]
        arity = {"List": 1, "Array": 1, "Set": 1, "Ledger": 2, "Fate": 2}
        if name in arity:
            if len(args) != arity[name]:
                self.err("TD-E103", f"{name} needs {arity[name]} type argument(s).", tr,
                         {"List": "List<Int>", "Array": "Array<Int>", "Set": "Set<Scroll>",
                          "Ledger": "Ledger<Scroll, Int>", "Fate": "Fate<Int, Flaw>"}[name])
                return ERR
            if ERR in args:
                return ERR
            return Gen(name, args)
        sym = self.lookup(name)
        if sym is not None and sym.kind in ("clan", "grade", "scripture", "pill"):
            return self.named_type(sym.info, args, tr)
        if not quiet:
            self.err("TD-E101", f"unknown type '{name}'.", tr,
                     "types are Int, Real, Bool, Rune, Scroll, List<T>, Array<T>, Set<T>, Ledger<K, V>, "
                     "Fate<T, E>, or a declared clan, grade, scripture or pill.")
        return ERR

    def named_type(self, info, args, node):
        tps = getattr(info, "tparams", [])
        if len(args) != len(tps):
            if tps and not args:
                self.err("TD-E103", f"{info.name} needs type argument(s): {info.name}<{', '.join(t.name for t in tps)}>.", node)
            else:
                self.err("TD-E103", f"{info.name} takes {len(tps)} type argument(s).", node)
            return ERR
        return Named(info, args)

    def assignable(self, tg, ac):
        if tg == ERR or ac == ERR:
            return True
        if tg == ac:
            return True
        if isinstance(tg, TVar) or isinstance(ac, TVar):
            return False
        if ac == NOTHING:
            return is_gen(tg, "Opt")
        if is_gen(tg, "Opt"):
            if is_gen(ac, "Opt"):
                return self.assignable(tg.args[0], ac.args[0])
            return self.assignable(tg.args[0], ac)
        if is_kind(ac, "pill"):
            return self.assignable(tg, ac.info.base)
        if is_kind(ac, "clan"):
            return self.is_subtype(ac, tg)
        if ac == EMPTY_LIST and is_gen(tg, "List"):
            return True
        if ac == EMPTY_LEDGER and is_gen(tg, "Ledger"):
            return True
        if is_gen(tg, "Fate", "Tuple") and is_gen(ac, tg.name) and len(tg.args) == len(ac.args):
            return all(self.assignable(a, b) for a, b in zip(tg.args, ac.args))
        return False

    def is_subtype(self, ac, tg):
        for named in self.clan_chain(ac):
            if named == tg:
                return True
            for s in named.info.scriptures:
                if subst(s, mapping_for(named)) == tg:
                    return True
        return False

    def clan_chain(self, named):
        out, seen = [], set()
        cur = named
        while isinstance(cur, Named) and cur.info.kind == "clan" and id(cur.info) not in seen:
            seen.add(id(cur.info))
            out.append(cur)
            p = cur.info.parent
            cur = subst(p, mapping_for(cur)) if p is not None else None
        return out

    def find_field(self, named, name):
        for n in self.clan_chain(named):
            f = n.info.fields.get(name)
            if f is not None:
                return f, mapping_for(n)
        return None, None

    def find_art(self, named, name):
        for n in self.clan_chain(named):
            a = n.info.arts.get(name)
            if a is not None:
                return a, mapping_for(n)
        return None, None

    def origin_params(self, named):
        info = named.info
        m = mapping_for(named)
        if info.origin is not None:
            return [(p, subst(t, m), d, dn) for p, t, d, dn in info.origin.params]
        params = []
        if info.parent is not None:
            params.extend(self.origin_params(subst(info.parent, m)))
        for f in info.fields.values():
            if not f.ancestral and f.default is None:
                params.append((f.name, subst(f.type, m), False, None))
        return params

    def can_access(self, owner, access):
        if access == "outer" or owner is None:
            return True
        if self.clan is None:
            return False
        if access == "secret":
            return self.clan is owner
        cur = Named(self.clan, self.clan.tparams)
        return any(n.info is owner for n in self.clan_chain(cur))

    # =====================================================================
    # constant evaluation and pill proofs
    # =====================================================================
    def const_value(self, e):
        """(True, value) when e is a compile-time constant."""
        if isinstance(e, (A.IntLit, A.RealLit, A.BoolLit)):
            return True, e.value
        if isinstance(e, A.RuneLit):
            return True, e.value
        if isinstance(e, A.ScrollLit):
            out = []
            for p in e.parts:
                if isinstance(p, str):
                    out.append(p)
                else:
                    ok, v = self.const_value(p)
                    if not ok:
                        return False, None
                    from .values import show
                    out.append(show(v))
            return True, "".join(out)
        if isinstance(e, A.Name):
            s = self.lookup(e.name)
            if s is not None and s.kind == "dao" and s.has_const:
                return True, s.const_value
            return False, None
        if isinstance(e, A.Unary):
            ok, v = self.const_value(e.operand)
            if not ok:
                return False, None
            if e.op == "not":
                return isinstance(v, bool), (not v)
            return isinstance(v, (int, float)) and not isinstance(v, bool), -v if isinstance(v, (int, float)) else None
        if isinstance(e, A.Binary):
            ok1, a = self.const_value(e.left)
            ok2, b = self.const_value(e.right)
            if not (ok1 and ok2):
                return False, None
            try:
                from .interpreter import arith_values
                if e.op in ("+", "-", "*", "/", "%", "**"):
                    return True, arith_values(e.op, a, b, e.line)
                return True, {"==": a == b, "!=": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b,
                              "and": a and b, "or": a or b}[e.op]
            except Exception:
                return False, None
        return False, None

    def setup_pill_bounds(self, info: PillInfo):
        lo, hi, ls, hs, exact = -INF, INF, False, False, True
        base = info.base
        if is_kind(base, "pill"):
            b = base.info
            lo, hi, ls, hs, exact = b.lo, b.hi, b.lo_strict, b.hi_strict, b.exact
        root = strip_pill(base)
        conj = []

        def flatten(e):
            if isinstance(e, A.Binary) and e.op == "and":
                flatten(e.left); flatten(e.right)
            else:
                conj.append(e)
        flatten(info.pred)
        for c in conj:
            ok = False
            if isinstance(c, A.Binary) and c.op in ("<", "<=", ">", ">=", "==") and root in NUMERIC:
                op, other = None, None
                if isinstance(c.left, A.Name) and c.left.name == "it":
                    op, other = c.op, c.right
                elif isinstance(c.right, A.Name) and c.right.name == "it":
                    op = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "=="}[c.op]
                    other = c.left
                if op is not None:
                    okc, v = self.const_value(other)
                    if okc and isinstance(v, (int, float)) and not isinstance(v, bool):
                        ok = True
                        strict = op in ("<", ">")
                        if root == INT and strict:
                            v = v + 1 if op == ">" else v - 1
                            strict = False
                        if op in (">", ">=", "=="):
                            if v > lo or (v == lo and strict):
                                lo, ls = v, strict
                        if op in ("<", "<=", "=="):
                            if v < hi or (v == hi and strict):
                                hi, hs = v, strict
            if not ok:
                exact = False
        info.lo, info.hi, info.lo_strict, info.hi_strict, info.exact = lo, hi, ls, hs, exact

    def interval(self, e):
        try:
            iv = self._interval(e)
        except (OverflowError, ValueError, ZeroDivisionError):
            return None
        if iv is None or any(isinstance(x, float) and math.isnan(x) for x in iv):
            return None
        return iv

    def _interval(self, e):
        if isinstance(e, (A.IntLit, A.RealLit)):
            return (e.value, e.value)
        if isinstance(e, A.Name):
            s = self.lookup(e.name)
            if s is not None and s.has_const and isinstance(s.const_value, (int, float)) and not isinstance(s.const_value, bool):
                return (s.const_value, s.const_value)
        if isinstance(e, A.Unary) and e.op == "-":
            iv = self.interval(e.operand)
            return None if iv is None else (-iv[1], -iv[0])
        if isinstance(e, A.Binary) and e.op in ("+", "-", "*", "/", "%"):
            a, b = self.interval(e.left), self.interval(e.right)
            if a is None or b is None:
                return None
            is_int = strip_pill(getattr(e, "ty", INT)) == INT
            if e.op == "+":
                return (a[0] + b[0], a[1] + b[1])
            if e.op == "-":
                return (a[0] - b[1], a[1] - b[0])
            if e.op == "*":
                c = [_mul(x, y) for x in a for y in b]
                return (min(c), max(c))
            if e.op == "/":
                if b[0] <= 0 <= b[1]:
                    return None
                c = [_div(x, y, is_int) for x in a for y in b]
                return (min(c), max(c))
            if e.op == "%":
                if is_int and b[0] == b[1] and b[0] > 0 and a[0] >= 0:
                    return (0, min(a[1], b[0] - 1))
                return None
        if isinstance(e, A.Call) and isinstance(e.callee, A.Member) and e.callee.name == "abs" and not e.args:
            iv = self.interval(e.callee.obj)
            if iv is not None:
                lo, hi = iv
                if lo >= 0:
                    return (lo, hi)
                if hi <= 0:
                    return (-hi, -lo)
                return (0, max(-lo, hi))
        t = getattr(e, "ty", None)
        if is_kind(t, "pill") and strip_pill(t) in NUMERIC:
            i = t.info
            return (i.lo, i.hi)
        return None

    def prove(self, expr, pill: PillInfo):
        """True if proven, False if unknown, 'broken' if a constant definitely breaks the rule."""
        ok, v = self.const_value(expr)
        if ok:
            res = self.eval_predicates(pill, v)
            if res is True:
                return True
            if res is False:
                return "broken"
        if pill.exact and strip_pill(Named(pill)) in NUMERIC:
            iv = self.interval(expr)
            if iv is not None:
                lo_ok = iv[0] > pill.lo if pill.lo_strict else iv[0] >= pill.lo
                hi_ok = iv[1] < pill.hi if pill.hi_strict else iv[1] <= pill.hi
                if lo_ok and hi_ok:
                    return True
        return False

    def eval_predicates(self, pill, value):
        try:
            from .interpreter import Interpreter, Env
            interp = Interpreter()
            env = Env()
            for name, s in self.globals.items():
                if s.has_const:
                    env.define(name, s.const_value)
            for p in pill.chain():
                e2 = Env(env)
                e2.define("it", value)
                if not interp.eval(p.pred, e2):
                    return False
            return True
        except Exception:
            return None

    def coerce(self, want, expr, got, what):
        """Check that expr (of type got) can be stored where want is expected; pills need proof."""
        if self.assignable(want, got):
            return True
        target = want.args[0] if is_gen(want, "Opt") else want
        if is_kind(target, "pill") and self.assignable(strip_pill(target), got):
            res = self.prove(expr, target.info)
            if res is True:
                return True
            if res == "broken":
                self.err("TD-E118", f"this value breaks the rule of {target.info.name}: {target.info.text}.", expr,
                         f"{target.info.name} values must satisfy  {target.info.text}.")
                return False
            self.err("TD-E117", f"cannot prove that this is a valid {target.info.name}.", expr,
                     f"the compiler cannot be sure that  {target.info.text}  holds here. Check it at run time with:  "
                     f"refine <value> into {target.info.name}   (this gives a Fate to handle with seize, divine "
                     f"or otherwise).")
            return False
        if is_gen(want, "List", "Array", "Set") and isinstance(expr, A.ListLit) and is_gen(got, "List", "EmptyList"):
            if want.name != "List":
                expr.convert_to = want.name
            return True   # element errors were reported while typing the literal with this expectation
        self.mismatch(want, got, expr, what)
        return False

    # =====================================================================
    # program / module
    # =====================================================================
    def check_program(self, prog: A.Program, absorbed=None):
        self.bind_absorbs(prog, absorbed or {})
        self.declare_items(prog.decls)
        self.check_items_bodies(prog.decls)
        if prog.awaken is not None:
            self.fn = "awaken"
            self.scopes = [{}]
            self.check_block(prog.awaken, new_scope=False)
            self.scopes = []
            self.fn = None
        return self.diags

    def bind_absorbs(self, prog, absorbed):
        for ab in prog.absorbs:
            mod = absorbed.get(ab.path)
            if mod is None:
                continue
            if ab.names is not None:
                for name, tok in ab.names:
                    s = mod.symbols.get(name)
                    if s is None:
                        self.err("TD-E101", f"domain '{ab.path}' has no outer declaration named '{name}'.", ab)
                    else:
                        self.declare_global(name, s, ab)
            else:
                alias = ab.alias or ab.path.split(".")[-1]
                self.declare_global(alias, Sym("domain", RefT("domain", mod), ab, info=mod), ab)

    def declare_items(self, decls):
        """Register every declaration, then resolve headers (types, signatures), then dao values."""
        for d in decls:
            if isinstance(d, A.ClanDecl):
                info = ClanInfo(d.name, d, self.module)
                info.formless = d.formless
                if not PASCAL.match(d.name):
                    self.warn("TD-W301", f"clan '{d.name}' should be written in PascalCase.", d)
                self.declare_global(d.name, Sym("clan", RefT("clan", info), d, info, self.module), d)
            elif isinstance(d, A.GradeDecl):
                info = GradeInfo(d.name, d, self.module)
                self.declare_global(d.name, Sym("grade", RefT("grade", info), d, info, self.module), d)
            elif isinstance(d, A.ScriptureDecl):
                info = ScriptureInfo(d.name, d, self.module)
                self.declare_global(d.name, Sym("scripture", None, d, info, self.module), d)
            elif isinstance(d, A.PillDecl):
                info = PillInfo(d.name, d, self.module)
                self.declare_global(d.name, Sym("pill", None, d, info, self.module), d)
        # headers in dependency-friendly order
        for d in decls:
            if isinstance(d, A.PillDecl):
                self.header_pill(d)
        for d in decls:
            if isinstance(d, A.GradeDecl):
                self.header_grade(d)
            elif isinstance(d, A.ScriptureDecl):
                self.header_scripture(d)
        for d in decls:
            if isinstance(d, A.ClanDecl):
                self.header_clan(d)
        for d in decls:
            if isinstance(d, A.ArtDecl):
                info = self.header_art(d, None)
                if info is not None:
                    self.declare_global(d.name, Sym("art", info.art_type(), d, info, self.module), d)
            elif isinstance(d, A.VarDecl):
                self.check_dao(d)
        for d in decls:
            if isinstance(d, A.ClanDecl):
                self.validate_clan(self.globals[d.name].info if d.name in self.globals else None)

    def check_items_bodies(self, decls):
        for d in decls:
            if isinstance(d, A.PillDecl):
                self.body_pill(d)
            elif isinstance(d, A.ClanDecl):
                s = self.globals.get(d.name)
                if s is not None and s.info.decl is d:
                    self.body_clan(s.info)
            elif isinstance(d, A.ArtDecl):
                s = self.globals.get(d.name)
                if s is not None and s.kind == "art" and s.info.decl is d:
                    self.body_art(s.info)
            elif isinstance(d, A.Tribulation):
                self.body_tribulation(d)

    # ---------- headers ----------
    def header_pill(self, d):
        info = self.globals[d.name].info if d.name in self.globals and self.globals[d.name].kind == "pill" else None
        if info is None or info.decl is not d:
            return
        if not PASCAL.match(d.name):
            self.warn("TD-W301", f"pill '{d.name}' should be written in PascalCase.", d)
        base = self.resolve(d.base)
        if base != ERR and not (strip_pill(base) in (INT, REAL, SCROLL, RUNE, BOOL)):
            self.err("TD-E103", f"a pill must refine Int, Real, Scroll, Rune, Bool or another pill, not {base}.", d.base)
            base = ERR
        if is_kind(base, "pill") and base.info is info:
            self.err("TD-E128", "a pill cannot refine itself.", d)
            base = ERR
        info.base = base
        info.pred = d.pred
        info.text = d.text
        if is_kind(base, "pill") and base.info.decl is not None and base.info.pred is None:
            # base declared later in the file: resolve it first
            self.header_pill(base.info.decl)
        if base != ERR:
            self.setup_pill_bounds(info)

    def header_grade(self, d):
        info = self.globals[d.name].info if d.name in self.globals else None
        if info is None or info.decl is not d:
            return
        for vname, params, tok in d.variants:
            if vname in info.variants:
                self.err("TD-E102", f"variant '{vname}' appears twice in grade '{d.name}'.", tok)
                continue
            info.variants[vname] = [(p.name, self.resolve(p.type_ref)) for p in params]
            info.order.append(vname)

    def make_tvars(self, tparams, owner):
        out = []
        for tp in tparams:
            bound = None
            out.append(TVar(tp.name, owner, None))
        saved = self.tvars
        self.tvars = dict(saved)
        for tv, tp in zip(out, tparams):
            self.tvars[tp.name] = tv
        for tv, tp in zip(out, tparams):
            if tp.bound is not None:
                b = self.resolve(tp.bound)
                if b != ERR and not is_kind(b, "scripture"):
                    self.err("TD-E103", "a type parameter can only be bounded by a scripture.", tp.bound)
                else:
                    tv.bound = b
        return out, saved

    def header_scripture(self, d):
        info = self.globals[d.name].info if d.name in self.globals else None
        if info is None or info.decl is not d:
            return
        info.tparams, saved = self.make_tvars(d.tparams, id(info))
        for sig in d.sigs:
            a = self.header_art(sig, info)
            if a is not None:
                info.arts[sig.name] = a
        self.tvars = saved

    def header_clan(self, d):
        info = self.globals[d.name].info if d.name in self.globals else None
        if info is None or info.decl is not d:
            return
        info.tparams, saved = self.make_tvars(d.tparams, id(info))
        if d.parent is not None:
            p = self.resolve(d.parent)
            if p != ERR and not is_kind(p, "clan"):
                self.err("TD-E128", f"a clan can only descend from another clan, not {p}.", d.parent)
            elif p != ERR:
                info.parent = p
        for s in d.scriptures:
            st = self.resolve(s)
            if st != ERR and not is_kind(st, "scripture"):
                self.err("TD-E103", f"{st} is not a scripture.", s)
            elif st != ERR:
                info.scriptures.append(st)
        for m in d.members:
            if isinstance(m, A.FieldDecl):
                if m.name in info.fields:
                    self.err("TD-E102", f"field '{m.name}' is declared twice.", m)
                    continue
                if not SNAKE.match(m.name):
                    self.warn("TD-W301", f"field '{m.name}' should be written in snake_case.", m)
                access = next((a for a in ("outer", "inner", "secret") if a in m.mods), "outer")
                bad = m.mods - {"outer", "inner", "secret", "ancestral"}
                if bad:
                    self.err("TD-S001", f"'{sorted(bad)[0]}' does not apply to fields.", m)
                info.fields[m.name] = FieldInfo(m.name, m.kind, self.resolve(m.type_ref), m.default, access,
                                                "ancestral" in m.mods, info, m)
            elif isinstance(m, A.OriginDecl):
                if info.origin is not None:
                    self.err("TD-E102", "a clan has only one origin.", m)
                    continue
                a = ArtInfo("origin", m, self.module)
                a.owner = info
                a.access = next((x for x in ("outer", "inner", "secret") if x in m.mods), "outer")
                a.params = self.header_params(m.params)
                a.contracts = m.contracts
                info.origin = a
            elif isinstance(m, A.ArtDecl):
                if m.name in info.arts:
                    self.err("TD-E102", f"art '{m.name}' is declared twice in clan '{d.name}'.", m)
                    continue
                a = self.header_art(m, info)
                if a is not None:
                    info.arts[m.name] = a
            elif isinstance(m, A.Contract):
                info.hearts.append(m)
        self.tvars = saved

    def header_params(self, params):
        out, seen, had_default = [], set(), False
        for p in params:
            if p.name in seen:
                self.err("TD-E102", f"parameter '{p.name}' appears twice.", p)
            seen.add(p.name)
            if p.default is None and had_default:
                self.err("TD-E107", f"parameter '{p.name}' without a default follows one with a default.", p,
                         "put parameters with default values last.")
            had_default = had_default or p.default is not None
            if not SNAKE.match(p.name):
                self.warn("TD-W301", f"parameter '{p.name}' should be written in snake_case.", p)
            out.append((p.name, self.resolve(p.type_ref), p.default is not None, p.default))
        return out

    def header_art(self, d: A.ArtDecl, owner):
        if not SNAKE.match(d.name):
            self.warn("TD-W301", f"art '{d.name}' should be written in snake_case.", d, "for example: total_units.")
        a = ArtInfo(d.name, d, self.module)
        a.owner = owner
        a.access = next((x for x in ("outer", "inner", "secret") if x in d.mods), "outer")
        a.ancestral = "ancestral" in d.mods
        a.formless = "formless" in d.mods
        a.surpass = "surpass" in d.mods
        a.contracts = d.contracts
        if owner is None and (d.mods - {"outer", "secret"}):
            self.err("TD-S001", f"'{sorted(d.mods - {'outer', 'secret'})[0]}' only applies to arts inside a clan.", d)
        a.tparams, saved = self.make_tvars(d.tparams, id(a))
        a.params = self.header_params(d.params)
        a.ret = self.resolve(d.ret) if d.ret else VOID
        self.tvars = saved
        return a

    def check_dao(self, d: A.VarDecl):
        if d.type_ref is None:
            self.err("TD-E111", f"dao '{d.name}' needs a type.", d,
                     f"write the type explicitly, for example:  dao {d.name}: Int = ...")
        if not UPPER.match(d.name):
            self.warn("TD-W301", f"dao constant '{d.name}' should be written in UPPER_SNAKE_CASE.", d,
                      f"for example: dao {d.name.upper()}: ...")
        ok, val = self.const_value(d.value)
        if not ok:
            self.err("TD-E111", f"dao '{d.name}' must be built from constants only.", d.value,
                     "use literals, other dao constants and operators. For values computed at run time, use seal.")
        want = self.resolve(d.type_ref) if d.type_ref is not None else None
        t = self.value_type(d.value, want)
        if want is not None:
            if is_gen(want):
                self.err("TD-E111", "a dao constant must be a single value, not a collection.", d,
                         "collections can change, so use seal instead.")
            else:
                self.coerce(want, d.value, t, f"dao '{d.name}'")
            t = want
        sym = Sym("dao", t, d, module=self.module)
        if ok:
            sym.const_value, sym.has_const = val, True
        if self.scopes or self.repl:
            self.declare(d.name, sym, d)
        else:
            self.declare_global(d.name, sym, d)

    # ---------- clan validation ----------
    def validate_clan(self, info):
        if info is None:
            return
        d = info.decl
        # cycles
        seen, cur = {id(info)}, info.parent
        while cur is not None:
            if id(cur.info) in seen:
                self.err("TD-E128", f"clan '{info.name}' descends from itself.", d)
                info.parent = None
                return
            seen.add(id(cur.info))
            cur = cur.info.parent
        me = Named(info, info.tparams)
        parent = info.parent
        # fields shadowing inherited fields
        if parent is not None:
            for f in info.fields.values():
                pf, _ = self.find_field(parent, f.name)
                if pf is not None:
                    self.err("TD-E102", f"field '{f.name}' is already inherited from {pf.owner.name}.", f.node)
        # surpass rules
        for a in info.arts.values():
            if a.formless and not info.formless:
                self.err("TD-E120", f"only a formless clan may declare the formless art '{a.name}'.", a.decl,
                         f"write  formless clan {info.name}  or give the art a body.")
            if a.formless and (a.decl.body is not None or a.decl.expr_body is not None):
                self.err("TD-E120", f"formless art '{a.name}' cannot have a body.", a.decl)
            inherited, m = (self.find_art(parent, a.name) if parent is not None else (None, None))
            if inherited is not None and not inherited.ancestral and not a.ancestral:
                if not a.surpass:
                    self.err("TD-E126", f"art '{a.name}' redefines the inherited art from {inherited.owner.name}.", a.decl,
                             f"to replace it on purpose, write:  surpass art {a.name}(...)")
                else:
                    self.check_signature_match(a, inherited, m, a.decl)
            elif a.surpass:
                self.err("TD-E126", f"art '{a.name}' surpasses nothing: no ancestor has an art with this name.", a.decl,
                         "remove 'surpass', or check the spelling of the art name.")
        if info.formless:
            return
        # every formless art inherited must be surpassed
        chain = self.clan_chain(me)
        for n in chain[1:]:
            for a in n.info.arts.values():
                if a.formless:
                    impl, _ = self.find_art(me, a.name)
                    if impl is None or impl.formless:
                        self.err("TD-E121", f"clan '{info.name}' must surpass the formless art '{a.name}' "
                                            f"from {n.info.name}.", d,
                                 f"add:  surpass art {a.name}(...) {{ ... }}  or make the clan formless.")
        # scriptures
        for n in chain:
            for s in n.info.scriptures:
                s = subst(s, mapping_for(n))
                sm = mapping_for(s)
                for name, sa in s.info.arts.items():
                    impl, im = self.find_art(me, name)
                    if impl is None or impl.formless:
                        self.err("TD-E121", f"clan '{info.name}' comprehends {s} but does not master its art '{name}'.", d,
                                 f"add an art with the signature from the scripture:  art {name}(...)")
                    else:
                        self.check_signature_match(impl, sa, sm, d, scripture=True, impl_map=im)

    def check_signature_match(self, a, base, m, node, scripture=False, impl_map=None):
        bp = [subst(t, m) for _, t, _, _ in base.params]
        ap = [subst(t, impl_map or {}) for _, t, _, _ in a.params]
        if len(bp) != len(ap) or any(x != y for x, y in zip(ap, bp)):
            what = "the scripture's" if scripture else "the inherited"
            self.err("TD-E126", f"art '{a.name}' must take the same parameters as {what} version "
                                f"({', '.join(map(str, bp)) or 'none'}).", node)
        elif not self.assignable(subst(base.ret, m), subst(a.ret, impl_map or {})):
            self.err("TD-E126", f"art '{a.name}' must bestow {subst(base.ret, m)} like the version it replaces.", node)

    # ---------- bodies ----------
    def body_pill(self, d):
        s = self.globals.get(d.name)
        if s is None or s.info.decl is not d or s.info.base == ERR:
            return
        saved = self.fn
        self.fn = "pill"
        self.scopes = [{"it": Sym("seal", s.info.base, d)}]
        self.flags = {"pill"}
        t = self.value_type(d.pred)
        if t not in (BOOL, ERR):
            self.err("TD-E105", f"the rule of pill '{d.name}' must be a Bool, not {t}.", d.pred)
        self.scopes, self.flags, self.fn = [], set(), saved

    def body_clan(self, info):
        saved_tv = self.tvars
        self.tvars = dict(saved_tv)
        for tv in info.tparams:
            self.tvars[tv.name] = tv
        self.clan = info
        me = Named(info, info.tparams)
        # field defaults
        for f in info.fields.values():
            if f.default is not None:
                self.fn = "field"
                self.scopes = [{}]
                t = self.value_type(f.default, f.type)
                self.coerce(f.type, f.default, t, f"field '{f.name}'")
                self.scopes = []
        # origin
        if info.origin is not None:
            self.body_origin(info, me)
        elif info.parent is not None:
            pass
        # arts
        for a in info.arts.values():
            if not a.formless:
                self.body_art(a)
        # hearts
        for h in info.hearts:
            self.fn = "heart"
            self.scopes = [{"self": Sym("seal", me, h)}]
            self.flags = {"heart"}
            t = self.value_type(h.expr)
            if t not in (BOOL, ERR):
                self.err("TD-E105", f"a heart must be a Bool condition, not {t}.", h.expr)
            self.scopes, self.flags = [], set()
        self.clan = None
        self.fn = None
        self.tvars = saved_tv

    def body_origin(self, info, me):
        a = info.origin
        d = a.decl
        self.fn = a
        self.flags = {"origin"}
        self.scopes = [{"self": Sym("seal", me, d)}]
        for (pname, ptype, _, default), p in zip(a.params, d.params):
            self.scopes[0][pname] = Sym("param", ptype, p)
            if default is not None:
                self.check_default(ptype, default, pname)
        self.check_contracts(a)
        stmts = d.body.stmts
        if info.parent is not None:
            pparams = self.origin_params(info.parent)
            first = stmts[0] if stmts else None
            calls_anc = (isinstance(first, A.ExprStmt) and isinstance(first.expr, A.Call)
                         and isinstance(first.expr.callee, A.Member) and isinstance(first.expr.callee.obj, A.AncestorRef)
                         and first.expr.callee.name == "origin")
            if pparams and not calls_anc:
                self.err("TD-E119", "the first statement of this origin must be ancestor.origin(...).", d,
                         f"the ancestor {info.parent} needs ({', '.join(p for p, _, _, _ in pparams)}). Start with:  "
                         f"ancestor.origin({', '.join(p for p, _, _, _ in pparams)})")
        self.check_block(d.body, new_scope=False)
        assigned = set()
        _collect_self_assigns(d.body, assigned)
        for f in info.fields.values():
            if f.kind == "seal" and f.default is None and not f.ancestral and f.name not in assigned:
                self.err("TD-E104", f"sealed field '{f.name}' is never set in the origin.", d,
                         f"set it once:  self.{f.name} = ...")
        self.scopes, self.flags, self.fn = [], set(), None

    def check_default(self, ptype, default, pname):
        saved = self.scopes
        self.scopes = []
        dt = self.value_type(default, ptype)
        self.coerce(ptype, default, dt, f"the default of '{pname}'")
        self.scopes = saved

    def check_contracts(self, a: ArtInfo):
        for c in a.contracts:
            self.flags = set(self.flags) | ({"vow"} if c.kind == "vow" else set())
            t = self.value_type(c.expr)
            if t not in (BOOL, ERR):
                self.err("TD-E105", f"an {c.kind} must be a Bool condition, not {t}.", c.expr)
            self.flags.discard("vow")

    def body_art(self, a: ArtInfo):
        d = a.decl
        saved_tv = self.tvars
        self.tvars = dict(saved_tv)
        for tv in a.tparams:
            self.tvars[tv.name] = tv
        self.fn = a
        scope = {}
        if a.owner is not None and isinstance(a.owner, ClanInfo) and not a.ancestral:
            scope["self"] = Sym("seal", Named(a.owner, a.owner.tparams), d)
        self.scopes = [scope]
        for (pname, ptype, _, default), p in zip(a.params, d.params):
            self.scopes[0][pname] = Sym("param", ptype, p)
            if default is not None:
                self.check_default(ptype, default, pname)
        self.check_contracts(a)
        if d.expr_body is not None:
            if d.ret is None:
                self.err("TD-E109", f"art '{d.name}' uses => but has no return type.", d,
                         f"add the type it bestows:  art {d.name}(...) -> Int => ...")
            else:
                t = self.value_type(d.expr_body, a.ret)
                self.coerce(a.ret, d.expr_body, t, f"the result of '{d.name}'")
        elif d.body is not None:
            self.check_block(d.body, new_scope=False)
            if a.ret != VOID and not self.returns(d.body):
                self.err("TD-E108", f"art '{d.name}' does not bestow a value on every path.", d,
                         f"'{d.name}' promises to bestow {an(a.ret)}. Add a bestow at the end, or make sure every "
                         "branch (including otherwise and every divine arm) bestows.")
        self.scopes = []
        self.fn = None
        self.tvars = saved_tv

    def body_tribulation(self, d: A.Tribulation):
        self.fn = "tribulation"
        self.flags = {"tribulation"}
        self.scopes = [{}]
        d.ptypes = []
        for p in d.params:
            t = self.resolve(p.type_ref)
            d.ptypes.append(t)
            self.scopes[0][p.name] = Sym("seal", t, p)
        self.check_block(d.body, new_scope=False)
        self.scopes, self.flags, self.fn = [], set(), None

    def returns(self, s):
        if isinstance(s, (A.Bestow, A.Deviate)):
            return True
        if isinstance(s, A.Block):
            return any(self.returns(x) for x in s.stmts)
        if isinstance(s, A.Sense):
            return self.returns(s.body) and s.otherwise is not None and self.returns(s.otherwise)
        if isinstance(s, A.Divine):
            return getattr(s, "exhaustive", False) and all(self.returns(a.body) for a in s.arms)
        if isinstance(s, A.Seclude):
            return self.returns(s.body)
        return False

    # =====================================================================
    # REPL
    # =====================================================================
    def check_repl_items(self, items):
        decls = [i for i in items if not isinstance(i, (A.VarDecl,)) and isinstance(
            i, (A.ArtDecl, A.ClanDecl, A.GradeDecl, A.ScriptureDecl, A.PillDecl, A.Tribulation))]
        if decls:
            self.declare_items(decls)
            self.check_items_bodies(decls)
        for it in items:
            if it in decls:
                continue
            if isinstance(it, A.VarDecl) and it.kind == "dao":
                self.check_dao(it)
            else:
                self.fn = "awaken"
                self.check_stmt(it)
                self.fn = None
        return self.diags

    # =====================================================================
    # statements
    # =====================================================================
    def check_block(self, b: A.Block, new_scope=True):
        if new_scope:
            self.scopes.append({})
        for s in b.stmts:
            self.check_stmt(s)
        if new_scope:
            self.scopes.pop()

    def check_stmt(self, s):
        if isinstance(s, A.VarDecl):
            if s.kind == "dao":
                return self.check_dao(s)
            if not SNAKE.match(s.name):
                self.warn("TD-W301", f"variable '{s.name}' should be written in snake_case.", s)
            want = self.resolve(s.type_ref) if s.type_ref is not None else None
            t = self.value_type(s.value, want, allow_empty=True)
            if want is not None:
                self.coerce(want, s.value, t, f"'{s.name}'")
                t = want
            elif t in (EMPTY_LIST, EMPTY_LEDGER):
                self.err("TD-E113", f"cannot tell the element type of the empty collection '{s.name}'.", s,
                         f"write the type:  {s.kind} {s.name}: List<Int> = []")
                t = ERR
            elif t == NOTHING:
                self.err("TD-E113", f"cannot tell the type of '{s.name}' from wu alone.", s,
                         f"write the type:  {s.kind} {s.name}: Scroll? = wu")
                t = ERR
            sym = Sym(s.kind, t, s)
            sym.decl_text = self.source_line(s.line)
            self.declare(s.name, sym, s)
        elif isinstance(s, A.Assign):
            self.check_assign(s)
        elif isinstance(s, A.ExprStmt):
            e = s.expr
            t = self.type_of(e)
            ok = isinstance(e, (A.Call, A.Seize)) or self.repl
            if isinstance(e, A.Seize) and not isinstance(e.expr, A.Call):
                ok = self.repl
            if not ok:
                hint = ""
                if isinstance(e, A.Binary) and e.op == "==":
                    hint = " To store a value use = (one equals sign); == compares."
                self.err("TD-E116", "this line computes a value but does nothing with it.", e,
                         "store it (seal x = ...), print it (proclaim(...)), or remove it." + hint)
            elif is_gen(t, "Fate") and not self.repl and not isinstance(e, A.Seize):
                self.warn("TD-W302", "this Fate is ignored: a failure here would go unnoticed.", e,
                          "handle it with seize, divine or otherwise.")
        elif isinstance(s, A.Sense):
            self.check_condition(s.cond, "sense")
            self.check_block(s.body)
            if isinstance(s.otherwise, A.Sense):
                self.check_stmt(s.otherwise)
            elif s.otherwise is not None:
                self.check_block(s.otherwise)
        elif isinstance(s, A.Cultivate):
            self.check_condition(s.cond, "cultivate")
            self.loops += 1
            self.check_block(s.body)
            self.loops -= 1
        elif isinstance(s, A.Circulate):
            st = self.type_of(s.source)
            vt = self.element_type(st, s.source)
            self.scopes.append({})
            self.declare(s.var, Sym("loop", vt, s), s)
            self.loops += 1
            self.check_block(s.body, new_scope=False)
            self.loops -= 1
            self.scopes.pop()
        elif isinstance(s, (A.Breakthrough, A.Persist)):
            if self.loops == 0:
                word = "breakthrough" if isinstance(s, A.Breakthrough) else "persist"
                self.err("TD-E110", f"'{word}' is only allowed inside a loop.", s, "use it inside cultivate or circulate.")
        elif isinstance(s, A.Bestow):
            self.check_bestow(s)
        elif isinstance(s, A.Deviate):
            self.gate(s, "deviate", "qi_gathering")
            t = self.value_type(s.message)
            if t not in (SCROLL, ERR):
                self.mismatch(SCROLL, t, s.message, "deviate")
        elif isinstance(s, A.Withstand):
            if "tribulation" not in self.flags:
                self.err("TD-E127", "withstand can only be used inside a tribulation.", s,
                         "inside ordinary code, use an oath or vow, or deviate when a rule is broken.")
            t = self.value_type(s.cond)
            if t not in (BOOL, ERR):
                self.err("TD-E105", f"withstand needs a Bool condition, not {t}.", s.cond)
        elif isinstance(s, A.Seclude):
            self.gate(s, "seclude", "qi_gathering")
            t = self.value_type(s.value)
            if t != ERR and not self.is_subtype(t, Named(RELEASABLE)) if is_kind(t, "clan") else t != ERR:
                self.err("TD-E103", f"seclude needs a resource that comprehends Releasable, not {t}.", s.value,
                         "files from std.files and clans that comprehend Releasable can be secluded.")
            self.scopes.append({})
            self.declare(s.name, Sym("seal", t, s), s)
            self.check_block(s.body, new_scope=False)
            self.scopes.pop()
        elif isinstance(s, A.Divine):
            self.check_divine(s)
        elif isinstance(s, A.Block):
            self.check_block(s)

    def element_type(self, st, node):
        st0 = strip_pill(st)
        if st0 == RANGE:
            return INT
        if st0 == ERR:
            return ERR
        if is_gen(st0, "List", "Array", "Set"):
            return st0.args[0]
        if is_gen(st0, "Ledger"):
            return TupleT(st0.args)
        if st0 == SCROLL:
            return RUNE
        if st0 in (EMPTY_LIST, EMPTY_LEDGER):
            self.err("TD-E113", "cannot circulate through an empty literal.", node)
            return ERR
        self.err("TD-E103", f"cannot circulate through {an(st)}.", node,
                 "circulate works on a range (1 to 5), a List, Array, Set, Ledger, or a Scroll (one rune at a time).")
        return ERR

    def check_condition(self, cond, kw):
        t = self.value_type(cond)
        if strip_pill(t) not in (BOOL, ERR):
            hint = "compare explicitly, for example  (count != 0)"
            if strip_pill(t) == SCROLL:
                hint = "compare explicitly, for example  (not name.empty)"
            if is_gen(t, "Opt"):
                hint = "compare with wu, for example  (found != wu)"
            self.err("TD-E105", f"the condition of '{kw}' is {an(t)}, not a Bool.", cond,
                     "Thunder Dragon does not treat numbers or text as yang/yin; " + hint + ".")

    def current_ret(self):
        if isinstance(self.fn, ArtInfo):
            return self.fn.ret
        if isinstance(self.fn, dict):
            return self.fn["ret"]
        return None

    def check_bestow(self, s: A.Bestow):
        ret = self.current_ret()
        if ret is None:
            where = {"awaken": "the awaken block", "tribulation": "a tribulation"}.get(self.fn, "this place")
            self.err("TD-E109", f"bestow cannot be used in {where}.", s,
                     "bestow returns from an art. To stop early, restructure with sense ... otherwise.")
            if s.value is not None:
                self.type_of(s.value)
            return
        name = self.fn.name if isinstance(self.fn, ArtInfo) else "this art"
        if ret == VOID:
            if s.value is not None:
                self.type_of(s.value)
                self.err("TD-E109", f"'{name}' has no return type, so it cannot bestow a value.", s,
                         f"declare what it bestows:  art {name}(...) -> Type {{ ... }}")
        elif s.value is None:
            self.err("TD-E109", f"'{name}' must bestow {an(ret)}.", s, f"write:  bestow <{an(ret)} value>")
        else:
            t = self.value_type(s.value, ret, allow_empty=True)
            self.coerce(ret, s.value, t, f"the result of '{name}'")

    def check_assign(self, s: A.Assign):
        tgt = s.target
        want = ERR
        if isinstance(tgt, A.Name):
            sym = self.lookup(tgt.name)
            if sym is None:
                self.err("TD-E101", f"'{tgt.name}' has not been declared.", tgt, f"declare it first:  flow {tgt.name} = ...")
                self.value_type(s.value)
                return
            if sym.kind not in ("seal", "flow", "dao", "param", "loop"):
                self.err("TD-E103", f"'{tgt.name}' is {sym.kind}, not a variable.", tgt)
                return
            if sym.kind != "flow":
                self.sealed_error(tgt, sym)
                self.value_type(s.value)
                return
            want = sym.type
        elif isinstance(tgt, A.Member):
            want = self.member_target(tgt)
            if want is None:
                self.value_type(s.value)
                return
        else:
            obj_t = strip_pill(self.value_type(tgt.obj))
            if is_gen(obj_t, "Ledger"):
                kt = self.value_type(tgt.index, obj_t.args[0])
                self.coerce(obj_t.args[0], tgt.index, kt, "the key")
                want = obj_t.args[1]
            else:
                it = self.value_type(tgt.index)
                if strip_pill(it) not in (INT, ERR):
                    self.err("TD-E103", f"an index must be an Int, not {it}.", tgt.index)
                if obj_t == SCROLL:
                    self.err("TD-E104", "text (Scroll) cannot be changed one rune at a time.", tgt,
                             "build a new Scroll instead, for example with + or interpolation.")
                    return
                if is_gen(obj_t, "List", "Array"):
                    want = obj_t.args[0]
                elif obj_t != ERR:
                    self.err("TD-E103", f"cannot assign into {an(obj_t)} with [ ].", tgt.obj)
                    return
        vt = self.value_type(s.value, want, allow_empty=True)
        if s.op == "=":
            self.coerce(want, s.value, vt, "this target")
        else:
            res = self.binary_type(s.op[0], want, vt, s)
            if res != ERR and not self.assignable(want, res):
                if is_kind(want, "pill"):
                    self.err("TD-E117", f"cannot prove that the result is still a valid {want.info.name}.", s,
                             f"compute the new value and refine it:  refine <new value> into {want.info.name}")
                else:
                    self.mismatch(want, res, s.value, "this target")

    def member_target(self, tgt: A.Member):
        """Type of an assignable field, or None after reporting an error."""
        obj = tgt.obj
        ot = self.value_type_or_ref(obj)
        if ot == ERR:
            return None
        if isinstance(ot, RefT) and ot.kind == "clan":
            f = ot.target.fields.get(tgt.name)
            if f is None or not f.ancestral:
                self.err("TD-E115", f"clan {ot.target.name} has no ancestral field '{tgt.name}'.", tgt)
                return None
            if not self.can_access(f.owner, f.access):
                self.err("TD-E124", f"field '{tgt.name}' is {f.access} to clan {f.owner.name}.", tgt)
            if f.kind != "flow":
                self.err("TD-E104", f"ancestral field '{tgt.name}' is sealed.", tgt)
            return f.type
        if not is_kind(ot, "clan"):
            self.err("TD-E104", f"cannot assign to '{tgt.name}' here.", tgt,
                     "only flow fields of clan objects (and flow variables) can be assigned.")
            return None
        f, m = self.find_field(ot, tgt.name)
        if f is None:
            self.err("TD-E115", f"{ot} has no field named '{tgt.name}'.", tgt)
            return None
        if not self.can_access(f.owner, f.access):
            self.err("TD-E124", f"field '{tgt.name}' is {f.access} to clan {f.owner.name}.", tgt,
                     self.access_mentor(f.access))
            return None
        if f.kind == "seal":
            in_own_origin = ("origin" in self.flags and isinstance(obj, A.SelfRef) and self.clan is f.owner)
            if not in_own_origin:
                self.err("TD-E104", f"field '{tgt.name}' is sealed and cannot change.", tgt,
                         f"sealed fields are set once in the origin of {f.owner.name}. Declare it with flow if it "
                         "must change.")
                return None
        return subst(f.type, m)

    def access_mentor(self, access):
        return {"secret": "secret members can only be used inside their own clan.",
                "inner": "inner members can only be used inside the clan and its descendants."}.get(access)

    def sealed_error(self, node, sym):
        name = node.name
        if sym.kind == "seal":
            decl = getattr(sym, "decl_text", "") or self.source_line(sym.node.line)
            fix = re.sub(r"^\s*seal\b", "flow", decl, count=1) if decl.startswith("seal") else f"flow {name} = ..."
            self.err("TD-E104", f"'{name}' is sealed and cannot change.", node,
                     f"'seal' creates a value that stays fixed. If '{name}' must change, declare it with: {fix}")
            if self.diags and self.diags[-1].code == "TD-E104" and not self.repl and decl.startswith("seal"):
                self.diags[-1].extra = {"sealLine": sym.node.line}
        elif sym.kind == "dao":
            self.err("TD-E104", f"'{name}' is a dao constant and cannot change.", node,
                     "dao constants are fixed before the program runs. Use flow for a value that changes.")
        elif sym.kind == "param":
            self.err("TD-E104", f"parameter '{name}' is sealed inside the art.", node,
                     f"copy it into a flow variable first:  flow current_{name} = {name}")
        elif sym.kind == "loop":
            self.err("TD-E104", f"loop variable '{name}' is sealed.", node,
                     "circulate sets it for each cycle. Use a separate flow variable for your own count.")

    # ---------- divine ----------
    def check_divine(self, d: A.Divine):
        self.gate(d, "divine", "qi_gathering")
        st = self.value_type(d.subject)
        cov = {"total": False, "bools": set(), "ints": [], "variants": {}, "wu": False}
        for arm in d.arms:
            self.scopes.append({})
            self.check_pattern(arm.pattern, st, cov, top=True)
            self.check_block(arm.body, new_scope=False)
            self.scopes.pop()
        d.exhaustive = self.exhaustive(st, cov)
        if not d.exhaustive and st != ERR:
            self.err("TD-E122", "this divine does not cover every possible value.", d,
                     "add a final arm  _ => ...  for everything else, or add the missing cases.")

    def check_pattern(self, p, t, cov, top=False):
        base = strip_pill(t)
        if isinstance(p, A.PWild):
            if top:
                cov["total"] = True
            return True
        if isinstance(p, A.PBind):
            bt = t.args[0] if is_gen(t, "Opt") else t
            self.declare(p.name, Sym("seal", bt, p), p)
            if top:
                if is_gen(t, "Opt"):
                    cov["nonwu"] = True
                else:
                    cov["total"] = True
            return True
        if isinstance(p, A.PLit):
            v = p.value
            if v == "wu":
                if not is_gen(t, "Opt"):
                    self.err("TD-E103", f"wu can only match an optional value, not {t}.", p)
                cov["wu"] = True
                return False
            lit_t = BOOL if isinstance(v, bool) else INT if isinstance(v, int) else REAL if isinstance(v, float) \
                else (RUNE if len(v) == 1 and isinstance(p, A.PLit) and getattr(p, "is_rune", False) else SCROLL)
            if isinstance(v, str) and base == RUNE and len(v) == 1:
                lit_t = RUNE
            if base != ERR and lit_t != base:
                self.err("TD-E103", f"this pattern is {an(lit_t)}, but the value is {an(t)}.", p)
            if isinstance(v, bool):
                cov["bools"].add(v)
            elif isinstance(v, int):
                cov["ints"].append((v, v))
            return False
        if isinstance(p, A.PRange):
            if base not in (INT, RUNE, ERR):
                self.err("TD-E103", f"a range pattern needs an Int or Rune value, not {t}.", p)
            if isinstance(p.lo, int) and isinstance(p.hi, int):
                hi = p.hi if p.inclusive else p.hi - 1
                cov["ints"].append((p.lo, hi))
            return False
        if isinstance(p, A.PVariant):
            if is_gen(base, "Fate"):
                if p.name not in ("Boon", "Bane") or p.qual is not None:
                    self.err("TD-E103", f"a Fate is matched with Boon(...) or Bane(...), not '{p.name}'.", p)
                    return False
                inner = base.args[0] if p.name == "Boon" else base.args[1]
                subs = p.subs or []
                if len(subs) != 1:
                    self.err("TD-E107", f"{p.name} holds one value: write {p.name}(name).", p)
                    return False
                total = self.check_pattern(subs[0], inner, {"total": False, "bools": set(), "ints": [],
                                                            "variants": {}, "wu": False})
                if total:
                    cov["variants"][p.name] = True
                return False
            if is_kind(base, "grade"):
                g = base.info
                if p.qual is not None and p.qual != g.name:
                    self.err("TD-E103", f"'{p.qual}.{p.name}' is not a variant of {g.name}.", p)
                    return False
                if p.name not in g.variants:
                    self.err("TD-E115", f"grade {g.name} has no variant '{p.name}'.", p,
                             f"its variants are: {', '.join(g.order)}.")
                    return False
                params = g.variants[p.name]
                subs = p.subs or []
                if p.subs is not None and len(subs) != len(params):
                    self.err("TD-E107", f"{g.name}.{p.name} holds {len(params)} value(s).", p)
                    return False
                total = True
                for sp, (_, pt) in zip(subs, params):
                    total = self.check_pattern(sp, pt, {"total": False, "bools": set(), "ints": [],
                                                        "variants": {}, "wu": False}) and total
                if total:
                    cov["variants"][p.name] = True
                return False
            if base != ERR:
                self.err("TD-E103", f"'{p.name}' is a variant pattern, but the value is {an(t)}.", p,
                         "variant patterns work on grades and Fates.")
            return False
        return False

    def exhaustive(self, t, cov):
        if cov["total"]:
            return True
        base = strip_pill(t)
        if base == ERR:
            return True
        if base == BOOL:
            return cov["bools"] == {True, False}
        if is_gen(t, "Opt"):
            return cov["wu"] and cov.get("nonwu", False)
        if is_gen(base, "Fate"):
            return cov["variants"].get("Boon") and cov["variants"].get("Bane")
        if is_kind(base, "grade"):
            return all(cov["variants"].get(v) for v in base.info.order)
        if is_kind(t, "pill") and base == INT and t.info.exact and math.isfinite(t.info.lo) and math.isfinite(t.info.hi):
            need_lo, need_hi = int(t.info.lo), int(t.info.hi)
            cur = need_lo
            for lo, hi in sorted(cov["ints"]):
                if lo > cur:
                    return False
                cur = max(cur, hi + 1)
                if cur > need_hi:
                    return True
            return cur > need_hi
        return False

    # =====================================================================
    # expressions
    # =====================================================================
    def value_type(self, e, expect=None, allow_empty=False):
        t = self.type_of(e, expect)
        if t == VOID:
            self.err("TD-E103", "this has no value.", e, "an art without a return type, like proclaim, gives no value.")
            return ERR
        if t == RANGE:
            self.err("TD-E103", "a range can only be used after 'through' in circulate.", e,
                     "write:  circulate i through 1 to 5 { ... }")
            return ERR
        if isinstance(t, RefT):
            self.err("TD-E103", f"'{t.target.name}' is a {t.kind}, not a value.", e,
                     "use forge to create a clan member, or Grade.Variant for a grade value.")
            return ERR
        if t in (EMPTY_LIST, EMPTY_LEDGER) and not allow_empty:
            if expect is not None and self.assignable(expect, t):
                return expect
            self.err("TD-E113", "cannot tell the element type of this empty collection.", e,
                     "store it in a variable with a type first:  flow items: List<Int> = []")
            return ERR
        return t

    def type_of(self, e, expect=None):
        m = getattr(self, "t_" + type(e).__name__)
        t = m(e, expect)
        e.ty = t
        return t

    def t_IntLit(self, e, x=None): return INT
    def t_RealLit(self, e, x=None): return REAL
    def t_BoolLit(self, e, x=None): return BOOL
    def t_RuneLit(self, e, x=None): return RUNE

    def t_WuLit(self, e, expect=None):
        if expect is not None and is_gen(expect, "Opt"):
            return expect
        return NOTHING

    def t_ScrollLit(self, e, x=None):
        for p in e.parts:
            if not isinstance(p, str):
                self.value_type(p)
        return SCROLL

    def t_ListLit(self, e, expect=None):
        if not e.items:
            return EMPTY_LIST
        want = None
        if is_gen(expect, "List", "Array", "Set"):
            want = expect.args[0]
        elif is_gen(expect, "Opt") and is_gen(expect.args[0], "List"):
            want = expect.args[0].args[0]
        if want is not None:
            for it in e.items:
                t = self.value_type(it, want)
                self.coerce(want, it, t, "this list item")
            return ListT(want)
        first = self.value_type(e.items[0])
        if first == NOTHING:
            self.err("TD-E113", "cannot tell the type of a list that starts with wu.", e.items[0])
            return ERR
        elem = first
        for it in e.items[1:]:
            t = self.value_type(it)
            if self.assignable(elem, t):
                continue
            if self.assignable(t, elem):
                elem = t
                continue
            common = self.common_ancestor(elem, t)
            if common is not None:
                elem = common
                continue
            self.err("TD-E103", f"all items of a list must have the same type ({elem}), but this one is {an(t)}.", it,
                     "give the list a type to mix related clans:  seal items: List<Base> = [...]")
        return ERR if elem == ERR else ListT(strip_pill(elem) if is_kind(elem, "pill") else elem)

    def common_ancestor(self, a, b):
        if not (is_kind(a, "clan") and is_kind(b, "clan")):
            return None
        for n in self.clan_chain(a):
            if self.is_subtype(b, n):
                return n
        return None

    def t_LedgerLit(self, e, expect=None):
        self.gate(e, "Ledger literals", "qi_gathering")
        if not e.pairs:
            if is_gen(expect, "Ledger"):
                return expect
            return EMPTY_LEDGER
        if is_gen(expect, "Ledger"):
            kt, vt = expect.args
            for k, v in e.pairs:
                self.coerce(kt, k, self.value_type(k, kt), "this key")
                self.coerce(vt, v, self.value_type(v, vt), "this value")
            return expect
        kt = self.value_type(e.pairs[0][0])
        vt = self.value_type(e.pairs[0][1])
        for k, v in e.pairs[1:]:
            self.coerce(kt, k, self.value_type(k, kt), "this key")
            self.coerce(vt, v, self.value_type(v, vt), "this value")
        if ERR in (kt, vt):
            return ERR
        return LedgerT(strip_pill(kt), strip_pill(vt))

    def t_TupleLit(self, e, expect=None):
        exp = expect.args if is_gen(expect, "Tuple") and len(expect.args) == len(e.items) else [None] * len(e.items)
        ts = []
        for it, x in zip(e.items, exp):
            t = self.value_type(it, x)
            if x is not None:
                self.coerce(x, it, t, "this tuple item")
                t = x
            ts.append(t)
        return TupleT(ts)

    def t_Name(self, e, expect=None):
        n = e.name
        if n == "it" and "pill" not in self.flags:
            self.err("TD-E127", "'it' can only be used inside a pill's where rule.", e)
            return ERR
        sym = self.lookup(n)
        if sym is None:
            near = self.suggest(n)
            if self.clan is not None:
                f, _ = self.find_field(Named(self.clan, self.clan.tparams), n)
                if f is not None:
                    self.err("TD-E101", f"'{n}' is a field: write self.{n}.", e,
                             "inside a clan, fields are always reached through self, so they never look like local "
                             "variables.")
                    return ERR
            self.err("TD-E101", f"'{n}' has not been declared.", e,
                     (f"did you mean '{near}'? " if near else "") + f"declare variables before use, for example:  seal {n} = 0")
            return ERR
        k = sym.kind
        if k == "art":
            if not self.gate(e, "art values", "profound_heaven"):
                return ERR
            if sym.info.tparams:
                self.err("TD-E103", f"generic art '{n}' cannot be used as a value.", e)
                return ERR
            return sym.info.art_type()
        if k == "builtin":
            if n == "cosmos":
                return RefT("cosmos", sym)
            self.err("TD-E103", f"'{n}' is an art; call it with parentheses.", e, f"write {n}(...) to call it.")
            return ERR
        if k in ("clan", "grade"):
            return RefT(k, sym.info)
        if k == "domain":
            return RefT("domain", sym.info)
        if k == "typebuiltin":
            return RefT("typebuiltin", sym)
        if k in ("scripture", "pill"):
            self.err("TD-E103", f"'{n}' is a {k}, not a value.", e)
            return ERR
        return sym.type

    def t_SelfRef(self, e, x=None):
        sym = self.lookup("self")
        if sym is None:
            self.err("TD-E127", "'self' can only be used inside the arts, origin or hearts of a clan.", e)
            return ERR
        return sym.type

    def t_AncestorRef(self, e, x=None):
        self.err("TD-E127", "'ancestor' must be followed by an art call, like ancestor.describe().", e)
        return ERR

    def t_Outcome(self, e, x=None):
        if "vow" not in self.flags or not isinstance(self.fn, ArtInfo):
            self.err("TD-E127", "'outcome' can only be used inside a vow.", e)
            return ERR
        if self.fn.ret == VOID:
            self.err("TD-E127", f"'{self.fn.name}' bestows no value, so its vow cannot use outcome.", e)
            return ERR
        return self.fn.ret

    def t_Former(self, e, x=None):
        if "vow" not in self.flags:
            self.err("TD-E127", "'former(...)' can only be used inside a vow.", e)
            return ERR
        return self.value_type(e.expr)

    def suggest(self, name):
        names = set(self.globals) | set(self.repl_scope)
        for sc in self.scopes:
            names |= set(sc)
        low = name.lower()
        for n in names:
            if n.lower() == low or (abs(len(n) - len(name)) <= 1 and _close(n, name)):
                return n
        return None

    def t_Unary(self, e, x=None):
        t = self.value_type(e.operand)
        b = strip_pill(t)
        if e.op == "not":
            if b not in (BOOL, ERR):
                self.err("TD-E103", f"'not' needs a Bool, found {t}.", e)
            return BOOL
        if b not in (INT, REAL, ERR):
            self.err("TD-E103", f"cannot negate {an(t)}.", e)
            return ERR
        return b

    def t_Binary(self, e, x=None):
        if e.op in ("and", "or"):
            for side in (e.left, e.right):
                t = self.value_type(side)
                if strip_pill(t) not in (BOOL, ERR):
                    self.err("TD-E103", f"'{e.op}' needs Bool values on both sides, found {t}.", side)
            return BOOL
        lt = self.value_type(e.left)
        rt = self.value_type(e.right, lt if e.op in ("==", "!=") and is_gen(lt, "Opt") else None)
        if e.op in ("==", "!=") and lt == NOTHING:
            lt = self.value_type(e.left, rt)
        return self.binary_type(e.op, lt, rt, e)

    def binary_type(self, op, lt, rt, node):
        if lt == ERR or rt == ERR:
            return BOOL if op in ("==", "!=", "<", ">", "<=", ">=") else ERR
        a, b = strip_pill(lt), strip_pill(rt)
        if op in ("==", "!="):
            ok = a == b or self.assignable(lt, rt) or self.assignable(rt, lt)
            if (a == NOTHING and is_gen(b, "Opt")) or (b == NOTHING and is_gen(a, "Opt")):
                ok = True
            if not ok:
                code = "TD-E106" if {a, b} == {INT, REAL} else "TD-E103"
                self.err(code, f"cannot compare {an(lt)} with {an(rt)}.", node,
                         "both sides of a comparison must have the same type." +
                         (" Convert with .to_real() or .round()." if code == "TD-E106" else ""))
            return BOOL
        if op in ("<", ">", "<=", ">="):
            if a != b or a not in (INT, REAL, RUNE, SCROLL):
                code = "TD-E106" if {a, b} == {INT, REAL} else "TD-E103"
                self.err(code, f"cannot order {an(lt)} and {an(rt)} with '{op}'.", node,
                         "ordering works on two Ints, two Reals, two Runes or two Scrolls." +
                         (" Convert with .to_real() or .round()." if code == "TD-E106" else ""))
            return BOOL
        if op == "+" and (a == SCROLL or b == SCROLL):
            if a == b:
                return SCROLL
            other = rt if a == SCROLL else lt
            self.err("TD-E103", f"cannot add a Scroll and {an(other)}.", node,
                     'only two Scrolls can be joined with +. To put a value in text use interpolation: "Total: {total}"')
            return ERR
        if a in NUMERIC and b in NUMERIC:
            if a != b:
                self.err("TD-E106", f"cannot mix Int and Real in '{op}'.", node,
                         "convert one side explicitly: n.to_real() makes a Real; r.round() makes an Int.")
                return ERR
            return a
        self.err("TD-E103", f"'{op}' does not work on {lt} and {rt}.", node,
                 "arithmetic works on two Ints or two Reals; + also joins two Scrolls.")
        return ERR

    def t_Range(self, e, x=None):
        for part in (e.start, e.stop, e.step):
            if part is not None:
                t = self.value_type(part)
                if strip_pill(t) not in (INT, ERR):
                    self.err("TD-E103", f"range bounds must be Int, found {t}.", part)
        return RANGE

    # ---------- refine / fallback / seize ----------
    def t_Refine(self, e, expect=None):
        target = self.resolve(e.target)
        src = self.value_type(e.expr)
        if self.level == 0 and not self.in_fallback:
            msg, mentor = realm_error_text("refine without otherwise", "qi_gathering", self.realm)
            self.err("TD-R002", msg, e, "in the foundation realm add a default:  refine text into Int otherwise 0")
        if target == ERR or src == ERR:
            return FateT(target, FLAW_T) if target != ERR else ERR
        root = strip_pill(target)
        if is_gen(target, "Opt"):
            self.err("TD-E103", "refine cannot produce an optional type.", e.target)
            return ERR
        if strip_pill(src) == SCROLL and root in (INT, REAL):
            e.parse = root.name
        elif self.assignable(root, src) or (strip_pill(src) == root):
            e.parse = None
        else:
            self.err("TD-E103", f"cannot refine {an(src)} into {target}.", e,
                     "refine parses text (Scroll) into Int or Real, or checks a value against a pill's rule. "
                     "To convert between numbers use .to_real() or .round().")
            return ERR
        if self.level == 0 and root not in (INT, REAL):
            self.err("TD-E103", f"in the foundation realm, refine can produce Int or Real, not {target}.", e.target,
                     "write:  refine text into Int otherwise 0")
        e.target_type = target
        return FateT(target, FLAW_T)

    def t_Fallback(self, e, expect=None):
        saved = self.in_fallback
        self.in_fallback = isinstance(e.left, A.Refine)
        lt = self.value_type(e.left)
        self.in_fallback = saved
        if self.level == 0 and not isinstance(e.left, A.Refine):
            msg, mentor = realm_error_text("otherwise as a fallback value", "qi_gathering", self.realm)
            self.err("TD-R002", msg, e, mentor)
            return ERR
        if lt == ERR:
            self.type_of(e.default)
            return ERR
        if is_gen(lt, "Fate"):
            inner = lt.args[0]
        elif is_gen(lt, "Opt"):
            inner = lt.args[0]
        else:
            self.err("TD-E103", f"otherwise gives a default for a Fate or an optional value, not {an(lt)}.", e,
                     "use otherwise after refine, after a call that returns Fate<...>, or after a T? value.")
            self.type_of(e.default)
            return ERR
        dt = self.value_type(e.default, inner)
        self.coerce(inner, e.default, dt, "the otherwise value")
        return inner

    def t_Seize(self, e, x=None):
        t = self.value_type(e.expr)
        if t == ERR:
            return ERR
        if not is_gen(t, "Fate"):
            self.err("TD-E123", f"seize needs a Fate, but this is {an(t)}.", e.expr,
                     "seize takes the value out of a Boon, or passes a Bane up to the caller.")
            return ERR
        ret = self.current_ret()
        if ret is None or not is_gen(ret, "Fate"):
            self.err("TD-E123", "seize can only be used inside an art that bestows a Fate.", e,
                     "declare the art with a Fate result, for example  -> Fate<Int, Flaw>,  or handle the Fate here "
                     "with divine or otherwise.")
        elif not self.assignable(ret.args[1], t.args[1]):
            self.err("TD-E123", f"this art's failures are {ret.args[1]}, but seize could pass up {t.args[1]}.", e)
        return t.args[0]

    # ---------- art literals ----------
    def t_ArtLit(self, e, expect=None):
        params = self.header_params(e.params)
        ret = self.resolve(e.ret) if e.ret is not None else None
        saved_fn, saved_loops = self.fn, self.loops
        self.loops = 0
        scope = {p: Sym("param", t, n) for (p, t, _, _), n in zip(params, e.params)}
        self.scopes.append(scope)
        if isinstance(e.body, A.Block):
            r = ret if ret is not None else VOID
            self.fn = {"ret": r}
            self.check_block(e.body, new_scope=False)
            if r != VOID and not self.returns(e.body):
                self.err("TD-E108", "this anonymous art does not bestow a value on every path.", e)
        else:
            self.fn = {"ret": ret if ret is not None else ERR}
            t = self.value_type(e.body, ret)
            if ret is None:
                ret = t
            else:
                self.coerce(ret, e.body, t, "the result of this art")
        self.scopes.pop()
        self.fn, self.loops = saved_fn, saved_loops
        e.param_names = [p for p, _, _, _ in params]
        return ArtT([t for _, t, _, _ in params], ret if ret is not None else VOID)

    # ---------- collections ----------
    def t_TypeCall(self, e, x=None):
        t = self.resolve(e.type_ref)
        if t == ERR:
            return ERR
        if is_gen(t, "Array"):
            if len(e.args) != 2:
                self.err("TD-E107", "Array<T>(length, fill) takes two arguments.", e,
                         "for example:  Array<Int>(9, 0)  makes nine zeros.")
                return t
            lt = self.value_type(e.args[0])
            if strip_pill(lt) not in (INT, ERR):
                self.mismatch(INT, lt, e.args[0], "the length")
            self.coerce(t.args[0], e.args[1], self.value_type(e.args[1], t.args[0]), "the fill value")
            return t
        if is_gen(t, "List", "Set", "Ledger"):
            if e.args:
                self.err("TD-E107", f"{t.name}<...>() takes no arguments; it makes an empty {t.name}.", e)
            return t
        self.err("TD-E103", f"{t} cannot be created this way.", e)
        return ERR

    def t_Index(self, e, x=None):
        ot = strip_pill(self.value_type(e.obj))
        if is_gen(ot, "Ledger"):
            kt = self.value_type(e.index, ot.args[0])
            self.coerce(ot.args[0], e.index, kt, "the key")
            e.kind = "ledger"
            return OptT(ot.args[1])
        it = self.value_type(e.index)
        if strip_pill(it) not in (INT, ERR):
            self.err("TD-E103", f"an index must be an Int, found {it}.", e.index)
        if is_gen(ot, "List", "Array"):
            return ot.args[0]
        if ot == SCROLL:
            return RUNE
        if ot != ERR:
            self.err("TD-E103", f"cannot index {an(ot)}.", e.obj, "only Lists, Arrays, Scrolls and Ledgers use [ ].")
        return ERR

    # ---------- members ----------
    def t_Member(self, e, x=None):
        if isinstance(e.obj, A.AncestorRef):
            self.err("TD-E103", "call the ancestor's art with parentheses, like ancestor.describe().", e)
            return ERR
        ot = self.value_type_or_ref(e.obj)
        if ot == ERR:
            return ERR
        optional = False
        if is_gen(ot, "Opt"):
            if not e.optional:
                self.err("TD-E103", f"this value may be wu, so use ?. to reach '{e.name}'.", e,
                         f"write  value?.{e.name}  (the result is wu when the value is wu), or give a default with otherwise.")
                return ERR
            ot = ot.args[0]
            optional = True
        elif e.optional:
            self.warn("TD-W303", "?. is only needed for optional values.", e)
        t = self.member_type(e, ot)
        if optional and t != ERR and not is_gen(t, "Opt"):
            t = OptT(t)
        return t

    def value_type_or_ref(self, e):
        t = self.type_of(e)
        if t == VOID:
            self.err("TD-E103", "this has no value.", e)
            return ERR
        return t

    def member_type(self, e, ot):
        name = e.name
        if isinstance(ot, RefT):
            return self.static_member(e, ot)
        if is_gen(ot, "Tuple"):
            if name.isdigit() and int(name) < len(ot.args):
                return ot.args[int(name)]
            self.err("TD-E115", f"this tuple has fields .0 to .{len(ot.args) - 1}.", e)
            return ERR
        if is_kind(ot, "clan"):
            f, m = self.find_field(ot, name)
            if f is not None:
                if not self.can_access(f.owner, f.access):
                    self.err("TD-E124", f"field '{name}' is {f.access} to clan {f.owner.name}.", e,
                             self.access_mentor(f.access))
                if f.ancestral:
                    self.err("TD-E103", f"'{name}' is ancestral: write {f.owner.name}.{name}.", e)
                return subst(f.type, m)
            a, m = self.find_art(ot, name)
            if a is not None:
                self.err("TD-E115", f"'{name}' is an art; call it with parentheses: .{name}()", e)
                return ERR
            self.err("TD-E115", f"{ot} has no field or art named '{name}'.", e, self.clan_help(ot))
            return ERR
        k = kind_key(ot)
        if k == "Fate" and name in ("is_boon", "is_bane"):
            return BOOL
        if (k, name) in PROPERTIES:
            return self.expand(PROPERTIES[(k, name)], strip_pill(ot))
        if (k, name) in METHODS or is_kind(ot, "scripture") or isinstance(ot, TVar):
            self.err("TD-E115", f"'{name}' is an art; call it with parentheses: .{name}()", e)
            return ERR
        self.err("TD-E115", f"{an(ot)} has no property or art named '{name}'.", e, self.member_help(ot))
        return ERR

    def static_member(self, e, ot):
        name = e.name
        if ot.kind == "clan":
            info = ot.target
            f = info.fields.get(name)
            if f is not None and f.ancestral:
                if not self.can_access(f.owner, f.access):
                    self.err("TD-E124", f"field '{name}' is {f.access} to clan {info.name}.", e)
                return f.type
            self.err("TD-E115", f"clan {info.name} has no ancestral field '{name}'.", e,
                     "only ancestral (static) members are reached through the clan name; use an object for the others.")
            return ERR
        if ot.kind == "grade":
            g = ot.target
            if name in g.variants:
                if g.variants[name]:
                    self.err("TD-E107", f"{g.name}.{name} holds values: write {g.name}.{name}(...).", e)
                    return ERR
                return Named(g)
            self.err("TD-E115", f"grade {g.name} has no variant '{name}'.", e, f"its variants are: {', '.join(g.order)}.")
            return ERR
        if ot.kind == "domain":
            mod = ot.target
            s = mod.symbols.get(name)
            if s is None:
                self.err("TD-E115", f"domain {mod.name} has no outer declaration named '{name}'.", e)
                return ERR
            if s.kind == "dao":
                e.const = s
                return s.type
            if s.kind in ("clan", "grade"):
                return RefT(s.kind, s.info)
            if s.kind == "art":
                self.err("TD-E115", f"'{name}' is an art; call it with parentheses: {mod.name.split('.')[-1]}.{name}()", e)
                return ERR
            self.err("TD-E103", f"'{name}' is a {s.kind}, not a value.", e)
            return ERR
        if ot.kind == "cosmos":
            if name == "args":
                return ListT(SCROLL)
            self.err("TD-E115", "cosmos offers: args.", e)
            return ERR
        self.err("TD-E115", f"'{name}' is not available here.", e)
        return ERR

    def expand(self, spec, ot, extra=None):
        if not isinstance(spec, str):
            return spec
        args = ot.args if isinstance(ot, Gen) else ()
        elem = args[0] if args else ERR
        table = {"T": elem, "T?": OptT(elem), "List<T>": ListT(elem)}
        if is_gen(ot, "Ledger"):
            table.update({"K": args[0], "V": args[1], "V?": OptT(args[1]), "List<K>": ListT(args[0]),
                          "List<V>": ListT(args[1])})
        if extra:
            table.update(extra)
        return table.get(spec, ERR)

    def member_help(self, ot):
        k = kind_key(ot)
        props = [m for (kk, m) in PROPERTIES if kk == k]
        meths = [m + "()" for (kk, m) in METHODS if kk == k]
        return f"{ot} offers: " + ", ".join(props + meths) if props or meths else "this type has no members."

    def clan_help(self, ot):
        names = []
        for n in self.clan_chain(ot):
            names += [f for f, fi in n.info.fields.items() if not fi.ancestral and not f.startswith("_")]
            names += [a + "()" for a in n.info.arts]
        return f"{ot} offers: " + ", ".join(dict.fromkeys(names)) if names else None

    # ---------- calls ----------
    def t_Call(self, e, expect=None):
        c = e.callee
        if isinstance(c, A.Member):
            return self.method_call(e, c, expect)
        if isinstance(c, A.Name):
            n = c.name
            sym = self.lookup(n)
            if n in ("Boon", "Bane") and sym is not None and sym.kind == "builtin":
                return self.fate_ctor(e, n, expect)
            if sym is None:
                near = self.suggest(n)
                self.err("TD-E101", f"there is no art named '{n}'.", c,
                         (f"did you mean '{near}'? " if near else "") + "declare arts at the top level with: art name(...) { ... }")
                for a in e.args:
                    self.type_of(a)
                return ERR
            if sym.kind == "builtin" and n in ("proclaim", "inquire"):
                return self.builtin_call(e, n)
            if sym.kind == "art":
                e.art = sym.info
                return self.call_art(e, sym.info, {}, expect, label=n)
            if sym.kind == "clan":
                if sym.info is FLAW:
                    return self.forge_info(e, Named(FLAW), e.args, e.named, label="Flaw")
                self.err("TD-E103", f"'{n}' is a clan: create a member with  forge {n}(...).", c)
                return ERR
            ft = sym.type
            if isinstance(ft, ArtT):
                return self.call_value(e, ft)
            self.err("TD-E103", f"'{n}' is {an(ft)}, not an art.", c)
            return ERR
        ft = self.value_type(c)
        if isinstance(ft, ArtT):
            return self.call_value(e, ft)
        if ft != ERR:
            self.err("TD-E103", "only arts can be called.", c)
        return ERR

    def fate_ctor(self, e, n, expect):
        if len(e.args) != 1 or e.named:
            self.err("TD-E107", f"{n} holds exactly one value: {n}(value).", e)
            for a in e.args:
                self.type_of(a)
            return ERR
        a = e.args[0]
        if is_gen(expect, "Fate"):
            want = expect.args[0] if n == "Boon" else expect.args[1]
            t = self.value_type(a, want)
            self.coerce(want, a, t, f"the value inside {n}")
            return expect
        t = self.value_type(a)
        return FateT(t, ERR) if n == "Boon" else FateT(ERR, t)

    def builtin_call(self, e, name):
        if e.named:
            self.err("TD-E107", f"{name} does not take named arguments.", e.named[0][2])
        if name == "proclaim":
            if len(e.args) != 1:
                self.err("TD-E107", "proclaim takes exactly one value.", e,
                         'combine values with interpolation:  proclaim("{a} and {b}")')
            for a in e.args:
                self.value_type(a)
            return VOID
        if len(e.args) > 1:
            self.err("TD-E107", "inquire takes one prompt.", e, 'write:  inquire("Your name: ")')
        for a in e.args:
            t = self.value_type(a)
            if strip_pill(t) not in (SCROLL, ERR):
                self.mismatch(SCROLL, t, a, "the prompt")
        return SCROLL

    def call_value(self, e, ft: ArtT):
        if e.named:
            self.err("TD-E107", "an art value takes positional arguments only.", e.named[0][2])
        if len(e.args) != len(ft.params):
            self.err("TD-E107", f"this art takes {len(ft.params)} argument(s), but {len(e.args)} were given.", e)
        for a, pt in zip(e.args, ft.params):
            self.coerce(pt, a, self.value_type(a, pt), "this argument")
        e.bound = list(e.args)
        return ft.ret

    def bind_args(self, e, params, label):
        """Match positional and named arguments to parameters; returns list of exprs (None = use default)."""
        bound = [None] * len(params)
        if len(e.args) > len(params):
            self.err("TD-E107", f"'{label}' takes {len(params)} argument(s), but {len(e.args)} were given.", e,
                     self.signature(label, params))
        for i, a in enumerate(e.args[:len(params)]):
            bound[i] = a
        for (nm, expr, tok) in e.named:
            idx = next((i for i, p in enumerate(params) if p[0] == nm), None)
            if idx is None:
                self.err("TD-E107", f"'{label}' has no parameter named '{nm}'.", tok, self.signature(label, params))
                self.type_of(expr)
                continue
            if bound[idx] is not None:
                self.err("TD-E107", f"parameter '{nm}' is given twice.", tok)
            bound[idx] = expr
        for i, p in enumerate(params):
            if bound[i] is None and not p[2]:
                self.err("TD-E107", f"missing argument '{p[0]}' for '{label}'.", e, self.signature(label, params))
        for a in e.args[len(params):]:
            self.type_of(a)
        return bound

    def signature(self, name, params, ret=None):
        ps = ", ".join(f"{p}: {t}" + (" = ..." if d else "") for p, t, d, _ in params)
        r = "" if ret in (None, VOID) else f" -> {ret}"
        return f"its signature is  {name}({ps}){r}"

    def call_art(self, e, info: ArtInfo, m, expect, label):
        params = [(p, subst(t, m), d, dn) for p, t, d, dn in info.params]
        bound = self.bind_args(e, params, label)
        ret = subst(info.ret, m)
        if info.tparams:
            binding = {}
            for (pname, ptype, _, _), a in zip(params, bound):
                if a is None:
                    continue
                at = self.value_type(a, None, allow_empty=True)
                if not self.unify(ptype, at, binding):
                    self.mismatch(subst(ptype, binding), at, a, f"parameter '{pname}'")
            for tv in info.tparams:
                if tv.key() not in binding:
                    if expect is not None and self.unify(ret, expect, binding):
                        continue
                    self.err("TD-E103", f"cannot tell what {tv.name} is in this call to '{label}'.", e)
                    binding[tv.key()] = ERR
                elif tv.bound is not None and not self.assignable(tv.bound, binding[tv.key()]):
                    self.err("TD-E103", f"{binding[tv.key()]} does not comprehend {tv.bound}, which '{label}' requires "
                                        f"for {tv.name}.", e)
            e.bound = bound
            return subst(ret, binding)
        for (pname, ptype, _, _), a in zip(params, bound):
            if a is None:
                continue
            at = self.value_type(a, ptype, allow_empty=True)
            self.coerce(ptype, a, at, f"parameter '{pname}'")
        e.bound = bound
        return ret

    def unify(self, pt, at, b):
        if at == ERR or pt == ERR:
            return True
        if isinstance(pt, TVar):
            k = pt.key()
            if k in b:
                if self.assignable(b[k], at):
                    return True
                if self.assignable(at, b[k]):
                    b[k] = at
                    return True
                return False
            b[k] = strip_pill(at) if is_kind(at, "pill") else at
            return True
        if isinstance(pt, Gen) and isinstance(at, Gen) and pt.name == at.name and len(pt.args) == len(at.args):
            return all(self.unify(x, y, b) for x, y in zip(pt.args, at.args))
        if isinstance(pt, Gen) and at in (EMPTY_LIST, EMPTY_LEDGER):
            return pt.name in ("List", "Ledger")
        if isinstance(pt, Named) and isinstance(at, Named) and pt.info is at.info:
            return all(self.unify(x, y, b) for x, y in zip(pt.args, at.args))
        if isinstance(pt, ArtT) and isinstance(at, ArtT) and len(pt.params) == len(at.params):
            return all(self.unify(x, y, b) for x, y in zip(pt.params, at.params)) and self.unify(pt.ret, at.ret, b)
        if isinstance(pt, Named) and is_kind(at, "clan"):
            for n in self.clan_chain(at):
                if n.info is pt.info:
                    return all(self.unify(x, y, b) for x, y in zip(pt.args, n.args))
        return self.assignable(subst(pt, b), at)

    def t_Forge(self, e, expect=None):
        self.gate(e, "forge", "bone_tempering")
        tr = e.type_ref
        sym = None
        if "." not in tr.name:
            sym = self.lookup(tr.name)
            if sym is None or sym.kind != "clan":
                self.err("TD-E101", f"'{tr.name}' is not a clan.", tr, "forge creates members of a declared clan.")
                for a in e.args:
                    self.type_of(a)
                return ERR
            info = sym.info
        else:
            t0 = self._resolve(A.TypeRef(tr.name).at(tr), True) if False else None
            dom, _, rest = tr.name.rpartition(".")
            ds = self.lookup(dom.split(".")[-1])
            s2 = ds.info.symbols.get(rest) if ds is not None and ds.kind == "domain" else None
            if s2 is None or s2.kind != "clan":
                self.err("TD-E101", f"'{tr.name}' is not a clan.", tr)
                return ERR
            info = s2.info
        args = [self.resolve(a) for a in tr.args]
        if info.formless:
            self.err("TD-E125", f"clan '{info.name}' is formless and cannot be forged.", e,
                     "forge one of its descendants instead.")
            return ERR
        if info.tparams and not args:
            if is_kind(expect, "clan") and expect.info is info:
                named = expect
            else:
                tv_named = Named(info, info.tparams)
                params = self.origin_params(tv_named)
                bound = self.bind_args(e, params, info.name)
                binding = {}
                for (pname, ptype, _, _), a in zip(params, bound):
                    if a is not None:
                        at = self.value_type(a, None, allow_empty=True)
                        if not self.unify(ptype, at, binding):
                            self.mismatch(subst(ptype, binding), at, a, f"parameter '{pname}'")
                missing = [tv.name for tv in info.tparams if tv.key() not in binding]
                if missing:
                    self.err("TD-E103", f"cannot tell {', '.join(missing)} for {info.name}; write forge "
                                        f"{info.name}<...>(...).", e)
                    return ERR
                e.bound = bound
                e.clan = info
                return Named(info, [binding[tv.key()] for tv in info.tparams])
        else:
            named = self.named_type(info, args, tr)
            if named == ERR:
                return ERR
        return self.forge_info(e, named, e.args, e.named, label=info.name)

    def forge_info(self, e, named, args, named_args, label):
        info = named.info
        if info.origin is not None and not self.can_access(info, info.origin.access):
            self.err("TD-E124", f"the origin of {info.name} is {info.origin.access}.", e)
        params = self.origin_params(named)
        bound = self.bind_args(e, params, label)
        for (pname, ptype, _, _), a in zip(params, bound):
            if a is not None:
                self.coerce(ptype, a, self.value_type(a, ptype, allow_empty=True), f"parameter '{pname}'")
        e.bound = bound
        e.clan = info
        return named

    def method_call(self, e, m: A.Member, expect):
        if isinstance(m.obj, A.AncestorRef):
            return self.ancestor_call(e, m)
        # static: Array.of / Set.of / List.of
        if isinstance(m.obj, A.Name):
            s = self.lookup(m.obj.name)
            if s is not None and s.kind == "typebuiltin":
                return self.static_ctor(e, m.obj.name, m.name, expect)
        ot = self.value_type_or_ref(m.obj)
        if ot == ERR:
            for a in e.args:
                self.type_of(a)
            return ERR
        optional = False
        if is_gen(ot, "Opt"):
            if not m.optional:
                self.err("TD-E103", f"this value may be wu, so use ?. to call '{m.name}'.", m,
                         f"write  value?.{m.name}(...)  or give a default with otherwise first.")
                return ERR
            ot = ot.args[0]
            optional = True
        t = self.method_on(e, m, ot, expect)
        if optional and t not in (ERR, VOID) and not is_gen(t, "Opt"):
            t = OptT(t)
        return t

    def static_ctor(self, e, tname, name, expect):
        if name != "of" or tname not in ("Array", "Set", "List"):
            self.err("TD-E115", f"{tname} offers {tname}.of(...) and {tname}<T>(...).", e)
            return ERR
        want = expect.args[0] if is_gen(expect, tname) else None
        if not e.args:
            if want is None:
                self.err("TD-E113", f"cannot tell the element type of an empty {tname}.of().", e,
                         f"write {tname}<Int>() for an empty one.")
                return ERR
            return Gen(tname, [want])
        elem = want
        for a in e.args:
            t = self.value_type(a, elem)
            if elem is None:
                elem = strip_pill(t) if is_kind(t, "pill") else t
            else:
                self.coerce(elem, a, t, "this item")
        e.static_ctor = tname
        return Gen(tname, [elem])

    def ancestor_call(self, e, m):
        if self.clan is None or self.clan.parent is None:
            self.err("TD-E127", "'ancestor' can only be used in a clan that descends from another clan.", m)
            return ERR
        parent = self.clan.parent
        if m.name == "origin":
            if "origin" not in self.flags:
                self.err("TD-E127", "ancestor.origin(...) can only be called inside an origin.", m)
            params = self.origin_params(parent)
            bound = self.bind_args(e, params, f"{parent.info.name}.origin")
            for (pname, ptype, _, _), a in zip(params, bound):
                if a is not None:
                    self.coerce(ptype, a, self.value_type(a, ptype, allow_empty=True), f"parameter '{pname}'")
            e.bound = bound
            e.ancestor_origin = parent.info
            return VOID
        a, mp = self.find_art(parent, m.name)
        if a is None or a.ancestral:
            self.err("TD-E115", f"the ancestor {parent} has no art named '{m.name}'.", m)
            return ERR
        if a.formless:
            self.err("TD-E120", f"'{m.name}' is formless in {a.owner.name}; it has no body to call.", m)
            return ERR
        e.art = a
        e.static_dispatch = True
        return self.call_art(e, a, mp, None, label=f"ancestor.{m.name}")

    def method_on(self, e, m, ot, expect):
        name = m.name
        if isinstance(ot, RefT):
            if ot.kind == "clan":
                a = ot.target.arts.get(name)
                if a is None or not a.ancestral:
                    self.err("TD-E115", f"clan {ot.target.name} has no ancestral art '{name}'.", m,
                             "only ancestral (static) arts are called through the clan name; use an object for the others.")
                    return ERR
                if not self.can_access(a.owner, a.access):
                    self.err("TD-E124", f"art '{name}' is {a.access} to clan {a.owner.name}.", m)
                e.art = a
                return self.call_art(e, a, {}, expect, label=f"{ot.target.name}.{name}")
            if ot.kind == "grade":
                g = ot.target
                if name not in g.variants:
                    self.err("TD-E115", f"grade {g.name} has no variant '{name}'.", m, f"its variants are: {', '.join(g.order)}.")
                    return ERR
                params = [(p, t, False, None) for p, t in g.variants[name]]
                if not params:
                    self.err("TD-E107", f"{g.name}.{name} holds no values: write {g.name}.{name} without ( ).", m)
                    return ERR
                bound = self.bind_args(e, params, f"{g.name}.{name}")
                for (pname, ptype, _, _), a in zip(params, bound):
                    if a is not None:
                        self.coerce(ptype, a, self.value_type(a, ptype), f"'{pname}'")
                e.bound = bound
                e.variant = (g, name)
                return Named(g)
            if ot.kind == "domain":
                mod = ot.target
                s = mod.symbols.get(name)
                if s is None or s.kind != "art":
                    self.err("TD-E115", f"domain {mod.name} has no art named '{name}'.", m)
                    return ERR
                e.art = s.info
                return self.call_art(e, s.info, {}, expect, label=f"{mod.name}.{name}")
            self.err("TD-E115", f"'{name}' cannot be called here.", m)
            return ERR
        if is_kind(ot, "clan"):
            a, mp = self.find_art(ot, name)
            if a is None:
                f, fm = self.find_field(ot, name)
                if f is not None and isinstance(subst(f.type, fm), ArtT):
                    return self.call_value(e, subst(f.type, fm))
                self.err("TD-E115", f"{ot} has no art named '{name}'.", m, self.clan_help(ot))
                return ERR
            if a.ancestral:
                self.err("TD-E103", f"'{name}' is ancestral: call it as {a.owner.name}.{name}(...).", m)
                return ERR
            if not self.can_access(a.owner, a.access):
                self.err("TD-E124", f"art '{name}' is {a.access} to clan {a.owner.name}.", m, self.access_mentor(a.access))
            e.art = a
            return self.call_art(e, a, mp, expect, label=name)
        if is_kind(ot, "scripture"):
            a = ot.info.arts.get(name)
            if a is None:
                self.err("TD-E115", f"scripture {ot.info.name} has no art named '{name}'.", m)
                return ERR
            e.art = a
            return self.call_art(e, a, mapping_for(ot), expect, label=name)
        if isinstance(ot, TVar):
            if ot.bound is None:
                self.err("TD-E115", f"nothing is known about {ot.name}, so it has no arts.", m,
                         f"bound it with a scripture:  <{ot.name} comprehends SomeScripture>")
                return ERR
            a = ot.bound.info.arts.get(name)
            if a is None:
                self.err("TD-E115", f"{ot.bound} has no art named '{name}'.", m)
                return ERR
            e.art = a
            return self.call_art(e, a, mapping_for(ot.bound), expect, label=name)
        k = kind_key(ot)
        base = strip_pill(ot)
        if (k, name) in PROPERTIES:
            self.err("TD-E115", f"'{name}' is a property; write it without parentheses: .{name}", m)
            return self.expand(PROPERTIES[(k, name)], base)
        if (k, name) not in METHODS:
            self.err("TD-E115", f"{an(ot)} has no art named '{name}'.", m, self.member_help(ot))
            return ERR
        if e.named:
            self.err("TD-E107", f".{name}() does not take named arguments.", e.named[0][2])
        ptypes, ret = METHODS[(k, name)]
        elem = base.args[0] if isinstance(base, Gen) and base.args else ERR
        if isinstance(base, Gen) and base in (EMPTY_LIST, EMPTY_LEDGER):
            self.err("TD-E113", "cannot call arts on an empty literal.", m.obj)
            return ERR
        if len(e.args) != len(ptypes):
            self.err("TD-E107", f".{name}() takes {len(ptypes)} argument(s), but {len(e.args)} were given.", e)
            for a in e.args:
                self.type_of(a)
            return ERR if isinstance(ret, str) and "U" in ret else self.expand(ret, base)
        extra = {}
        for a, pt in zip(e.args, ptypes):
            if pt == "pred":
                want = ArtT([elem], BOOL)
                at = self.value_type(a, want)
                if at != ERR and not (isinstance(at, ArtT) and len(at.params) == 1 and strip_pill(at.ret) == BOOL
                                      and self.assignable(at.params[0], elem)):
                    self.mismatch(want, at, a, f"the argument of .{name}()")
                continue
            if pt == "map":
                at = self.value_type(a)
                if isinstance(at, ArtT) and len(at.params) == 1:
                    if not self.assignable(at.params[0], elem):
                        self.mismatch(ArtT([elem], at.ret), at, a, f"the argument of .{name}()")
                    extra["List<U>"] = ListT(at.ret)
                elif at != ERR:
                    self.err("TD-E103", ".map() needs an art that takes one item and bestows a new value.", a)
                continue
            want = self.expand(pt, base)
            at = self.value_type(a, want)
            self.coerce(want, a, at, f"the argument of .{name}()")
        if k in ("List", "Array"):
            if name == "sum" and strip_pill(elem) not in NUMERIC:
                self.err("TD-E103", f".sum() needs numbers, not {ot}.", m)
            if name in ("max", "min", "sort") and strip_pill(elem) not in (INT, REAL, RUNE, SCROLL):
                self.err("TD-E103", f".{name}() needs items that can be ordered.", m)
            if name == "join" and strip_pill(elem) != SCROLL:
                self.err("TD-E103", ".join() needs a List<Scroll>.", m)
        r = self.expand(ret, base, extra)
        if name in ("sum", "max", "min") and is_kind(r, "pill") and name == "sum":
            r = strip_pill(r)
        return r


def _collect_self_assigns(node, out):
    if isinstance(node, A.Assign):
        t = node.target
        if isinstance(t, A.Member) and isinstance(t.obj, A.SelfRef):
            out.add(t.name)
    for attr in ("stmts", "body", "otherwise"):
        v = getattr(node, attr, None)
        if isinstance(v, list):
            for s in v:
                _collect_self_assigns(s, out)
        elif isinstance(v, A.Node):
            _collect_self_assigns(v, out)
    if isinstance(node, A.Divine):
        for a in node.arms:
            _collect_self_assigns(a.body, out)


def _mul(x, y):
    if x == 0 or y == 0:
        return 0
    return x * y


def _div(x, y, is_int):
    if math.isinf(x) and math.isinf(y):
        return math.nan
    if math.isinf(y):
        return 0
    q = x / y
    if is_int and math.isfinite(q):
        return math.trunc(q)
    return q


def _close(a, b):
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    for i in range(len(b)):
        if b[:i] + b[i + 1:] == a:
            return True
    return False
