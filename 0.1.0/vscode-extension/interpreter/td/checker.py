"""Static checker: names, types, sealing, realm rules and control flow for the foundation realm."""
from __future__ import annotations

import re

from . import ast as A
from .errors import Diagnostic, TDError
from .realms import realm_error_text

INT, REAL, BOOL, RUNE, SCROLL, VOID, RANGE, ERR = "Int", "Real", "Bool", "Rune", "Scroll", "Void", "Range", "?"
EMPTY = ("List", None)
NUMERIC = (INT, REAL)


def List(t):
    return ("List", t)


def is_list(t):
    return isinstance(t, tuple) and t[0] == "List"


def an(t):
    n = tname(t)
    return ("an " if n[0] in "AEIOU" else "a ") + n


def tname(t):
    if t == ERR:
        return "unknown"
    if is_list(t):
        return "List<?>" if t[1] is None else f"List<{tname(t[1])}>"
    return t


def assignable(expected, actual):
    if expected == ERR or actual == ERR:
        return True
    if expected == actual:
        return True
    if is_list(expected) and actual == EMPTY:
        return True
    return False


# (receiver kind, member) -> (param types | None for 'same as element', return type)
# "T" stands for the list element type.
METHODS = {
    (INT, "abs"): ([], INT), (INT, "to_real"): ([], REAL), (INT, "to_scroll"): ([], SCROLL),
    (REAL, "abs"): ([], REAL), (REAL, "round"): ([], INT), (REAL, "floor"): ([], INT),
    (REAL, "ceil"): ([], INT), (REAL, "sqrt"): ([], REAL), (REAL, "to_scroll"): ([], SCROLL),
    (RUNE, "to_scroll"): ([], SCROLL), (RUNE, "upper"): ([], RUNE), (RUNE, "lower"): ([], RUNE),
    (RUNE, "is_digit"): ([], BOOL), (RUNE, "is_letter"): ([], BOOL),
    (SCROLL, "upper"): ([], SCROLL), (SCROLL, "lower"): ([], SCROLL), (SCROLL, "trim"): ([], SCROLL),
    (SCROLL, "contains"): ([SCROLL], BOOL), (SCROLL, "starts_with"): ([SCROLL], BOOL),
    (SCROLL, "ends_with"): ([SCROLL], BOOL), (SCROLL, "repeat"): ([INT], SCROLL),
    (SCROLL, "split"): ([SCROLL], List(SCROLL)), (SCROLL, "to_scroll"): ([], SCROLL),
    ("List", "add"): (["T"], VOID), ("List", "insert"): ([INT, "T"], VOID),
    ("List", "remove_at"): ([INT], "T"), ("List", "contains"): (["T"], BOOL),
    ("List", "index_of"): (["T"], INT), ("List", "sum"): ([], "T"), ("List", "max"): ([], "T"),
    ("List", "min"): ([], "T"), ("List", "sort"): ([], VOID), ("List", "reverse"): ([], VOID),
    ("List", "clear"): ([], VOID), ("List", "join"): ([SCROLL], SCROLL),
}
PROPERTIES = {(SCROLL, "size"): INT, (SCROLL, "empty"): BOOL, ("List", "size"): INT, ("List", "empty"): BOOL}

SNAKE = re.compile(r"^[a-z_][a-z0-9_]*$")
UPPER = re.compile(r"^[A-Z][A-Z0-9_]*$")


def kind_of(t):
    return "List" if is_list(t) else t


class Sym:
    def __init__(self, kind, type_, node, params=None, ret=None):
        self.kind, self.type, self.node, self.params, self.ret = kind, type_, node, params, ret


class Checker:
    def __init__(self, source: str = "", repl: bool = False):
        self.src_lines = source.split("\n")
        self.repl = repl
        self.diags: list[Diagnostic] = []
        self.globals: dict[str, Sym] = {
            "proclaim": Sym("builtin", None, None),
            "inquire": Sym("builtin", None, None),
        }
        self.scopes: list[dict[str, Sym]] = []   # local scopes of the current art / awaken
        self.repl_scope: dict[str, Sym] = {}
        self.fn = None
        self.loops = 0

    # ---------- reporting ----------
    def err(self, code, msg, node, mentor=None, end_col=None):
        if len([d for d in self.diags if d.severity == "error"]) >= 25:
            return
        ec = end_col if end_col is not None else max(getattr(node, "end_col", 0), node.col + 1)
        self.diags.append(Diagnostic(code, msg, node.line, node.col, ec, mentor))

    def warn(self, code, msg, node, mentor=None):
        self.diags.append(Diagnostic(code, msg, node.line, node.col, node.col + 1, mentor, "warning"))

    def realm(self, node, feature, realm):
        msg, mentor = realm_error_text(feature, realm)
        self.err("TD-R002", msg, node, mentor)

    def source_line(self, line):
        if 1 <= line <= len(self.src_lines):
            return self.src_lines[line - 1].strip()
        return ""

    # ---------- scopes ----------
    def lookup(self, name):
        for sc in reversed(self.scopes):
            if name in sc:
                return sc[name]
        if self.repl and name in self.repl_scope:
            return self.repl_scope[name]
        return self.globals.get(name)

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
            if name in self.globals and self.globals[name].kind in ("art", "builtin"):
                self.err("TD-E102", f"'{name}' is already the name of an art.", node)
                return
            self.repl_scope[name] = sym   # REPL allows re-declaring at the prompt
        else:
            if name in self.globals:
                self.err("TD-E102", f"'{name}' is already declared.", node, "each top-level name must be unique.")
                return
            self.globals[name] = sym

    # ---------- types ----------
    def resolve(self, tr: A.TypeRef):
        if tr.name in (INT, REAL, BOOL, RUNE, SCROLL):
            if tr.args:
                self.err("TD-E103", f"{tr.name} does not take a type argument.", tr)
            return tr.name
        if tr.name == "List":
            if len(tr.args) != 1:
                self.err("TD-E103", "List needs one element type.", tr, "write it like List<Int>.")
                return ERR
            inner = self.resolve(tr.args[0])
            return ERR if inner == ERR else List(inner)
        self.err("TD-E101", f"unknown type '{tr.name}'.", tr,
                 "the foundation types are Int, Real, Bool, Rune, Scroll and List<T>. Types start with a capital letter.")
        return ERR

    # ---------- program ----------
    def check_program(self, prog: A.Program):
        self.register_decls(prog.decls)
        for d in prog.decls:
            if isinstance(d, A.VarDecl):
                self.check_dao(d)
        for d in prog.decls:
            if isinstance(d, A.ArtDecl):
                self.check_art(d)
        if prog.awaken is not None:
            self.fn = "awaken"
            self.scopes = [{}]
            self.check_block(prog.awaken, new_scope=False)
            self.scopes = []
            self.fn = None
        return self.diags

    def register_decls(self, decls):
        for d in decls:
            if isinstance(d, A.ArtDecl):
                if not SNAKE.match(d.name):
                    self.warn("TD-W301", f"art '{d.name}' should be written in snake_case.", d,
                              "for example: total_units, show_status.")
                params, seen = [], set()
                had_default = False
                for p in d.params:
                    if p.name in seen:
                        self.err("TD-E102", f"parameter '{p.name}' appears twice.", p)
                    seen.add(p.name)
                    if p.default is None and had_default:
                        self.err("TD-E107", f"parameter '{p.name}' without a default follows one with a default.", p,
                                 "put parameters with default values last.")
                    had_default = had_default or p.default is not None
                    params.append((p.name, self.resolve(p.type_ref), p.default is not None))
                ret = self.resolve(d.ret) if d.ret else VOID
                if d.name in self.globals and not self.repl:
                    self.err("TD-E102", f"'{d.name}' is already declared.", d, "each art needs its own name.")
                    continue
                self.globals[d.name] = Sym("art", None, d, params, ret)

    def check_dao(self, d: A.VarDecl):
        if d.type_ref is None:
            self.err("TD-E111", f"dao '{d.name}' needs a type.", d,
                     f"write the type explicitly, for example:  dao {d.name}: Int = ...")
        if not UPPER.match(d.name):
            self.warn("TD-W301", f"dao constant '{d.name}' should be written in UPPER_SNAKE_CASE.", d,
                      f"for example: dao {d.name.upper()}: ...")
        if not self.is_const(d.value):
            self.err("TD-E111", f"dao '{d.name}' must be built from constants only.", d.value,
                     "use literals, other dao constants and operators. For values computed at run time, use seal.")
        t = self.value_type(d.value)
        if d.type_ref is not None:
            want = self.resolve(d.type_ref)
            if is_list(want):
                self.err("TD-E111", "a dao constant cannot be a List.", d, "lists can change, so use seal instead.")
            elif not assignable(want, t):
                self.mismatch(want, t, d.value, f"dao '{d.name}'")
            t = want
        sym = Sym("dao", t, d)
        if self.scopes or self.repl:
            self.declare(d.name, sym, d)
        else:
            if d.name in self.globals:
                self.err("TD-E102", f"'{d.name}' is already declared.", d)
            else:
                self.globals[d.name] = sym

    def is_const(self, e):
        if isinstance(e, (A.IntLit, A.RealLit, A.BoolLit, A.RuneLit)):
            return True
        if isinstance(e, A.ScrollLit):
            return all(isinstance(p, str) or self.is_const(p) for p in e.parts)
        if isinstance(e, A.Name):
            s = self.lookup(e.name)
            return s is not None and s.kind == "dao"
        if isinstance(e, A.Unary):
            return self.is_const(e.operand)
        if isinstance(e, A.Binary):
            return self.is_const(e.left) and self.is_const(e.right)
        return False

    def check_art(self, d: A.ArtDecl):
        sym = self.globals.get(d.name)
        if sym is None or sym.node is not d:
            return
        self.fn = sym
        self.scopes = [{}]
        for (pname, ptype, has_def), p in zip(sym.params, d.params):
            if not SNAKE.match(pname):
                self.warn("TD-W301", f"parameter '{pname}' should be written in snake_case.", p)
            self.scopes[0][pname] = Sym("param", ptype, p)
            if p.default is not None:
                saved = self.scopes
                self.scopes = []
                dt = self.value_type(p.default)
                self.scopes = saved
                if not assignable(ptype, dt):
                    self.mismatch(ptype, dt, p.default, f"the default of '{pname}'")
        if d.expr_body is not None:
            if d.ret is None:
                self.err("TD-E109", f"art '{d.name}' uses => but has no return type.", d,
                         f"add the type it bestows:  art {d.name}(...) -> Int => ...")
            else:
                t = self.value_type(d.expr_body)
                if not assignable(sym.ret, t):
                    self.mismatch(sym.ret, t, d.expr_body, f"the result of '{d.name}'")
        else:
            self.check_block(d.body, new_scope=False)
            if sym.ret != VOID and not self.returns(d.body):
                self.err("TD-E108", f"art '{d.name}' does not bestow a value on every path.", d,
                         f"'{d.name}' promises to bestow {an(sym.ret)}. Add a bestow at the end, or make sure "
                         "every sense branch (including otherwise) bestows.")
        self.scopes = []
        self.fn = None

    def returns(self, s):
        if isinstance(s, A.Bestow):
            return True
        if isinstance(s, A.Block):
            return any(self.returns(x) for x in s.stmts)
        if isinstance(s, A.Sense):
            return self.returns(s.body) and s.otherwise is not None and self.returns(s.otherwise)
        return False

    # ---------- REPL ----------
    def check_repl_items(self, items):
        self.register_decls([i for i in items if isinstance(i, A.ArtDecl)])
        for it in items:
            if isinstance(it, A.ArtDecl):
                self.check_art(it)
            elif isinstance(it, A.VarDecl) and it.kind == "dao":
                self.check_dao(it)
            else:
                self.fn = "awaken"
                self.check_stmt(it)
                self.fn = None
        return self.diags

    # ---------- statements ----------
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
            t = self.value_type(s.value, allow_empty=True)
            if s.type_ref is not None:
                want = self.resolve(s.type_ref)
                if not assignable(want, t):
                    self.mismatch(want, t, s.value, f"'{s.name}'")
                t = want
            elif t == EMPTY:
                self.err("TD-E113", f"cannot tell the element type of the empty list '{s.name}'.", s,
                         f"write the type:  {s.kind} {s.name}: List<Int> = []")
                t = ERR
            sym = Sym(s.kind, t, s)
            sym.decl_text = self.source_line(s.line)
            self.declare(s.name, sym, s)
        elif isinstance(s, A.Assign):
            self.check_assign(s)
        elif isinstance(s, A.ExprStmt):
            e = s.expr
            if isinstance(e, A.Call):
                self.type_of(e)
            elif self.repl:
                self.type_of(e)
            else:
                self.type_of(e)
                hint = ""
                if isinstance(e, A.Binary) and e.op == "==":
                    hint = " To store a value use = (one equals sign); == compares."
                self.err("TD-E116", "this line computes a value but does nothing with it.", e,
                         "store it (seal x = ...), print it (proclaim(...)), or remove it." + hint)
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
            if st == RANGE:
                vt = INT
            elif is_list(st):
                if st == EMPTY:
                    self.err("TD-E113", "cannot circulate through an empty list literal.", s.source)
                    vt = ERR
                else:
                    vt = st[1]
            elif st == SCROLL:
                vt = RUNE
            elif st == ERR:
                vt = ERR
            else:
                self.err("TD-E103", f"cannot circulate through {an(st)}.", s.source,
                         "circulate works on a range (1 to 5), a List, or a Scroll (one rune at a time).")
                vt = ERR
            self.scopes.append({})
            self.declare(s.var, Sym("loop", vt, s), s)
            self.loops += 1
            self.check_block(s.body, new_scope=False)
            self.loops -= 1
            self.scopes.pop()
        elif isinstance(s, (A.Breakthrough, A.Persist)):
            if self.loops == 0:
                word = "breakthrough" if isinstance(s, A.Breakthrough) else "persist"
                self.err("TD-E110", f"'{word}' is only allowed inside a loop.", s,
                         "use it inside cultivate or circulate.")
        elif isinstance(s, A.Bestow):
            self.check_bestow(s)
        elif isinstance(s, A.Block):
            self.check_block(s)

    def check_condition(self, cond, kw):
        t = self.value_type(cond)
        if t not in (BOOL, ERR):
            hint = "compare explicitly, for example  (count != 0)"
            if t == SCROLL:
                hint = "compare explicitly, for example  (not name.empty)"
            self.err("TD-E105", f"the condition of '{kw}' is {an(t)}, not a Bool.", cond,
                     "Thunder Dragon does not treat numbers or text as yang/yin; " + hint + ".")

    def check_bestow(self, s: A.Bestow):
        if not isinstance(self.fn, Sym):
            self.err("TD-E109", "bestow can only be used inside an art.", s,
                     "the awaken block is not an art. To stop early, restructure with sense ... otherwise.")
            return
        ret = self.fn.ret
        if ret == VOID:
            if s.value is not None:
                self.type_of(s.value)
                self.err("TD-E109", f"art '{self.fn.node.name}' has no return type, so it cannot bestow a value.", s,
                         f"declare what it bestows:  art {self.fn.node.name}(...) -> Type {{ ... }}")
        else:
            if s.value is None:
                self.err("TD-E109", f"art '{self.fn.node.name}' must bestow {an(ret)}.", s,
                         f"write:  bestow <{an(ret)} value>")
            else:
                t = self.value_type(s.value, allow_empty=True)
                if not assignable(ret, t):
                    self.mismatch(ret, t, s.value, f"the result of '{self.fn.node.name}'")

    def check_assign(self, s: A.Assign):
        tgt = s.target
        if isinstance(tgt, A.Name):
            sym = self.lookup(tgt.name)
            if sym is None:
                self.err("TD-E101", f"'{tgt.name}' has not been declared.", tgt,
                         f"declare it first:  flow {tgt.name} = ...")
                self.value_type(s.value)
                return
            if sym.kind in ("art", "builtin"):
                self.err("TD-E103", f"'{tgt.name}' is an art, not a variable.", tgt)
                return
            if sym.kind != "flow":
                self.sealed_error(tgt, sym)
                self.value_type(s.value)
                return
            want = sym.type
        else:
            obj_t = self.type_of(tgt.obj)
            it = self.value_type(tgt.index)
            if it not in (INT, ERR):
                self.err("TD-E103", f"a list index must be an Int, not {tname(it)}.", tgt.index)
            if obj_t == SCROLL:
                self.err("TD-E104", "text (Scroll) cannot be changed one rune at a time.", tgt,
                         "build a new Scroll instead, for example with + or interpolation.")
                return
            if not is_list(obj_t):
                if obj_t != ERR:
                    self.err("TD-E103", f"cannot index {an(obj_t)}.", tgt.obj)
                return
            want = obj_t[1] if obj_t[1] else ERR
        vt = self.value_type(s.value, allow_empty=True)
        if s.op == "=":
            if not assignable(want, vt):
                self.mismatch(want, vt, s.value, "this variable")
        else:
            res = self.binary_type(s.op[0], want, vt, s)
            if res != ERR and not assignable(want, res):
                self.mismatch(want, res, s.value, "this variable")

    def sealed_error(self, node, sym):
        name = node.name
        if sym.kind == "seal":
            decl = getattr(sym, "decl_text", "") or self.source_line(sym.node.line)
            fix = re.sub(r"^\s*seal\b", "flow", decl, count=1) if decl.startswith("seal") else f"flow {name} = ..."
            self.err("TD-E104", f"'{name}' is sealed and cannot change.", node,
                     f"'seal' creates a value that stays fixed. If '{name}' must change, declare it with: {fix}")
            if self.diags and self.diags[-1].code == "TD-E104" and not self.repl:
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

    def mismatch(self, want, got, node, what):
        if want == ERR or got == ERR:
            return
        mentor = f"{what} needs {an(want)}, but this is {an(got)}."
        if {want, got} == {INT, REAL}:
            mentor += " Convert with .to_real() (Int to Real) or .round() (Real to Int)."
        elif want == SCROLL:
            mentor += ' Use interpolation to turn values into text: "{value}".'
        elif got == SCROLL and want in NUMERIC:
            mentor += f" Turn text into a number with: refine text into {want} otherwise 0"
        code = "TD-E106" if {want, got} == {INT, REAL} else "TD-E103"
        self.err(code, f"expected {tname(want)}, found {tname(got)}.", node, mentor)

    # ---------- expressions ----------
    def value_type(self, e, allow_empty=False):
        t = self.type_of(e)
        if t == VOID:
            self.err("TD-E103", "this has no value.", e, "an art without a return type, like proclaim, gives no value.")
            return ERR
        if t == RANGE:
            self.err("TD-E103", "a range can only be used after 'through' in circulate.", e,
                     "write:  circulate i through 1 to 5 { ... }")
            return ERR
        if t == EMPTY and not allow_empty:
            self.err("TD-E113", "cannot tell the element type of this empty list.", e,
                     "store it in a variable with a type first:  flow items: List<Int> = []")
            return ERR
        return t

    def type_of(self, e):
        m = getattr(self, "t_" + type(e).__name__)
        t = m(e)
        e.ty = t
        return t

    def t_IntLit(self, e): return INT
    def t_RealLit(self, e): return REAL
    def t_BoolLit(self, e): return BOOL
    def t_RuneLit(self, e): return RUNE

    def t_ScrollLit(self, e):
        for p in e.parts:
            if not isinstance(p, str):
                self.value_type(p)
        return SCROLL

    def t_ListLit(self, e):
        if not e.items:
            return EMPTY
        first = self.value_type(e.items[0])
        for it in e.items[1:]:
            t = self.value_type(it)
            if not assignable(first, t):
                self.err("TD-E103", f"all items of a list must have the same type ({tname(first)}), "
                                    f"but this one is {an(t)}.", it)
        return ERR if first == ERR else List(first)

    def t_Name(self, e):
        sym = self.lookup(e.name)
        if sym is None:
            near = self.suggest(e.name)
            self.err("TD-E101", f"'{e.name}' has not been declared.", e,
                     (f"did you mean '{near}'? " if near else "") +
                     f"declare variables before use, for example:  seal {e.name} = 0")
            return ERR
        if sym.kind in ("art", "builtin"):
            self.err("TD-E103", f"'{e.name}' is an art; call it with parentheses.", e,
                     f"write {e.name}(...) to call it.")
            return ERR
        return sym.type

    def suggest(self, name):
        names = set(self.globals) | set(self.repl_scope)
        for sc in self.scopes:
            names |= set(sc)
        low = name.lower()
        for n in names:
            if n.lower() == low or (abs(len(n) - len(name)) <= 1 and _close(n, name)):
                return n
        return None

    def t_Unary(self, e):
        t = self.value_type(e.operand)
        if e.op == "not":
            if t not in (BOOL, ERR):
                self.err("TD-E103", f"'not' needs a Bool, found {tname(t)}.", e)
            return BOOL
        if t not in (INT, REAL, ERR):
            self.err("TD-E103", f"cannot negate {an(t)}.", e)
            return ERR
        return t

    def t_Binary(self, e):
        if e.op in ("and", "or"):
            for side in (e.left, e.right):
                t = self.value_type(side)
                if t not in (BOOL, ERR):
                    self.err("TD-E103", f"'{e.op}' needs Bool values on both sides, found {tname(t)}.", side)
            return BOOL
        lt = self.value_type(e.left)
        rt = self.value_type(e.right)
        return self.binary_type(e.op, lt, rt, e)

    def binary_type(self, op, lt, rt, node):
        if lt == ERR or rt == ERR:
            return BOOL if op in ("==", "!=", "<", ">", "<=", ">=") else ERR
        if op in ("==", "!="):
            if lt != rt:
                code = "TD-E106" if {lt, rt} == {INT, REAL} else "TD-E103"
                self.err(code, f"cannot compare {an(lt)} with {an(rt)}.", node,
                         "both sides of a comparison must have the same type." +
                         (" Convert with .to_real() or .round()." if code == "TD-E106" else ""))
            return BOOL
        if op in ("<", ">", "<=", ">="):
            if lt != rt or lt not in (INT, REAL, RUNE, SCROLL):
                code = "TD-E106" if {lt, rt} == {INT, REAL} else "TD-E103"
                self.err(code, f"cannot order {an(lt)} and {an(rt)} with '{op}'.", node,
                         "ordering works on two Ints, two Reals, two Runes or two Scrolls." +
                         (" Convert with .to_real() or .round()." if code == "TD-E106" else ""))
            return BOOL
        if op == "+" and (lt == SCROLL or rt == SCROLL):
            if lt == rt:
                return SCROLL
            other = rt if lt == SCROLL else lt
            self.err("TD-E103", f"cannot add a Scroll and {an(other)}.", node,
                     'only two Scrolls can be joined with +. To put a value in text use interpolation: "Total: {total}"')
            return ERR
        if lt in NUMERIC and rt in NUMERIC:
            if lt != rt:
                self.err("TD-E106", f"cannot mix Int and Real in '{op}'.", node,
                         "convert one side explicitly: n.to_real() makes a Real; r.round() makes an Int.")
                return ERR
            return lt
        self.err("TD-E103", f"'{op}' does not work on {tname(lt)} and {tname(rt)}.", node,
                 "arithmetic works on two Ints or two Reals; + also joins two Scrolls.")
        return ERR

    def t_Range(self, e):
        for part in (e.start, e.stop, e.step):
            if part is not None:
                t = self.value_type(part)
                if t not in (INT, ERR):
                    self.err("TD-E103", f"range bounds must be Int, found {tname(t)}.", part)
        return RANGE

    def t_Refine(self, e):
        self.realm(e, "refine without 'otherwise' (Fate)", "qi_gathering")
        self.type_of(e.expr)
        return ERR

    def t_Fallback(self, e):
        if not isinstance(e.left, A.Refine):
            self.type_of(e.left)
            self.realm(e, "otherwise as a fallback value (optionals)", "qi_gathering")
            return ERR
        r = e.left
        src = self.value_type(r.expr)
        target = self.resolve(r.target)
        if target not in (INT, REAL, ERR):
            self.err("TD-E103", f"in the foundation realm, refine can produce Int or Real, not {tname(target)}.",
                     r.target, "write:  refine text into Int otherwise 0")
            target = ERR
        if src not in (SCROLL, ERR):
            self.err("TD-E103", f"refine reads text (Scroll), but this is {an(src)}.", r.expr,
                     "to convert numbers use .to_real() or .round().")
        dt = self.value_type(e.default)
        if not assignable(target, dt):
            self.mismatch(target, dt, e.default, "the otherwise value")
        r.ty = target
        return target

    def t_Index(self, e):
        ot = self.value_type(e.obj)
        it = self.value_type(e.index)
        if it not in (INT, ERR):
            self.err("TD-E103", f"an index must be an Int, found {tname(it)}.", e.index)
        if is_list(ot):
            return ot[1] or ERR
        if ot == SCROLL:
            return RUNE
        if ot != ERR:
            self.err("TD-E103", f"cannot index {an(ot)}.", e.obj, "only Lists and Scrolls can be indexed with [ ].")
        return ERR

    def t_Member(self, e):
        ot = self.value_type(e.obj)
        if ot == ERR:
            return ERR
        key = (kind_of(ot), e.name)
        if key in PROPERTIES:
            return PROPERTIES[key]
        if key in METHODS:
            self.err("TD-E115", f"'{e.name}' is an art; call it with parentheses: .{e.name}()", e)
            return ERR
        self.err("TD-E115", f"{an(ot)} has no property or art named '{e.name}'.", e, self.member_help(ot))
        return ERR

    def member_help(self, ot):
        k = kind_of(ot)
        props = [m for (kk, m) in PROPERTIES if kk == k]
        meths = [m + "()" for (kk, m) in METHODS if kk == k]
        return f"{tname(ot)} offers: " + ", ".join(props + meths) if props or meths else "this type has no members."

    def t_Call(self, e):
        c = e.callee
        if isinstance(c, A.Member):
            return self.method_call(e, c)
        if not isinstance(c, A.Name):
            self.err("TD-E103", "only arts can be called.", c)
            return ERR
        sym = self.lookup(c.name)
        if sym is None:
            near = self.suggest(c.name)
            self.err("TD-E101", f"there is no art named '{c.name}'.", c,
                     (f"did you mean '{near}'? " if near else "") + "declare arts at the top level with: art name(...) { ... }")
            for a in e.args:
                self.type_of(a)
            return ERR
        if sym.kind == "builtin":
            return self.builtin_call(e, c.name)
        if sym.kind != "art":
            self.err("TD-E103", f"'{c.name}' is {an(sym.type)}, not an art.", c)
            return ERR
        params = sym.params
        bound = [None] * len(params)
        if len(e.args) > len(params):
            self.err("TD-E107", f"'{c.name}' takes {len(params)} argument(s), but {len(e.args)} were given.", e,
                     self.signature(c.name, sym))
        for i, a in enumerate(e.args[:len(params)]):
            bound[i] = a
        for (nm, expr, tok) in e.named:
            idx = next((i for i, p in enumerate(params) if p[0] == nm), None)
            if idx is None:
                self.err("TD-E107", f"'{c.name}' has no parameter named '{nm}'.", tok, self.signature(c.name, sym))
                self.type_of(expr)
                continue
            if bound[idx] is not None:
                self.err("TD-E107", f"parameter '{nm}' is given twice.", tok)
            bound[idx] = expr
        for i, (pname, ptype, has_def) in enumerate(params):
            a = bound[i]
            if a is None:
                if not has_def:
                    self.err("TD-E107", f"missing argument '{pname}' for '{c.name}'.", e, self.signature(c.name, sym))
                continue
            at = self.value_type(a, allow_empty=True)
            if not assignable(ptype, at):
                self.mismatch(ptype, at, a, f"parameter '{pname}'")
        for a in e.args[len(params):]:
            self.type_of(a)
        e.bound = bound
        return sym.ret

    def signature(self, name, sym):
        ps = ", ".join(f"{p}: {tname(t)}" + (" = ..." if d else "") for p, t, d in sym.params)
        r = "" if sym.ret == VOID else f" -> {tname(sym.ret)}"
        return f"its signature is  art {name}({ps}){r}"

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
            if t not in (SCROLL, ERR):
                self.mismatch(SCROLL, t, a, "the prompt")
        return SCROLL

    def method_call(self, e, m: A.Member):
        ot = self.value_type(m.obj)
        if ot == ERR:
            for a in e.args:
                self.type_of(a)
            return ERR
        key = (kind_of(ot), m.name)
        if key in PROPERTIES:
            self.err("TD-E115", f"'{m.name}' is a property; write it without parentheses: .{m.name}", m)
            return PROPERTIES[key]
        if key not in METHODS:
            self.err("TD-E115", f"{an(ot)} has no art named '{m.name}'.", m, self.member_help(ot))
            return ERR
        if e.named:
            self.err("TD-E107", f".{m.name}() does not take named arguments.", e.named[0][2])
        ptypes, ret = METHODS[key]
        elem = ot[1] if is_list(ot) else None
        if is_list(ot) and elem is None:
            self.err("TD-E113", "cannot call arts on an empty list literal.", m.obj)
            return ERR
        ptypes = [elem if p == "T" else p for p in ptypes]
        ret = elem if ret == "T" else ret
        if len(e.args) != len(ptypes):
            self.err("TD-E107", f".{m.name}() takes {len(ptypes)} argument(s), but {len(e.args)} were given.", e)
        for a, pt in zip(e.args, ptypes):
            at = self.value_type(a)
            if not assignable(pt, at):
                self.mismatch(pt, at, a, f"the argument of .{m.name}()")
        if is_list(ot):
            if m.name in ("sum",) and elem not in NUMERIC:
                self.err("TD-E103", f".sum() needs a list of numbers, not {tname(ot)}.", m)
            if m.name in ("max", "min", "sort") and elem not in (INT, REAL, RUNE, SCROLL):
                self.err("TD-E103", f".{m.name}() needs items that can be ordered.", m)
            if m.name == "join" and elem != SCROLL:
                self.err("TD-E103", ".join() needs a List<Scroll>.", m)
        return ret


def _close(a, b):
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    for i in range(len(b)):
        if b[:i] + b[i + 1:] == a:
            return True
    return False
