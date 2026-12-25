"""Tree-walking interpreter for every open realm of Thunder Dragon."""
from __future__ import annotations

import math
import sys

from . import ast as A
from .errors import TDDeviation
from .stdlib import FLAW, make_flaw
from .tdtypes import INT, REAL, ArtInfo, ClanInfo, is_gen, is_kind, strip_pill
from .values import (UNSET, WU, ArtValue, ClanInstance, ClanRef, Closure, DomainValue, FateValue, GradeRef,
                     GradeValue, NativeArt, Rune, TDArray, TDSet, TypeRefValue, fmt_real, show)

INT_MIN, INT_MAX = -(2 ** 63), 2 ** 63 - 1
MAX_DEPTH = 700


class RangeValue:
    def __init__(self, start, stop, inclusive, step, line):
        if step == 0:
            raise TDDeviation("TD-D206", "a range step cannot be 0.", line, "use a positive or negative step.")
        self.start, self.stop, self.inclusive, self.step = start, stop, inclusive, step

    def __iter__(self):
        v = self.start
        if self.step > 0:
            while v < self.stop or (self.inclusive and v == self.stop):
                yield v
                v += self.step
        else:
            while v > self.stop or (self.inclusive and v == self.stop):
                yield v
                v += self.step


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class WithstandFailed(Exception):
    def __init__(self, text, line):
        super().__init__(text)
        self.text, self.line = text, line


class Cosmos:
    def __init__(self, args):
        self.args = list(args)


class Env:
    __slots__ = ("vars", "parent")

    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def get(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return e.vars[name]
            e = e.parent
        raise KeyError(name)

    def set(self, name, value):
        e = self
        while e is not None:
            if name in e.vars:
                e.vars[name] = value
                return
            e = e.parent
        raise KeyError(name)

    def define(self, name, value):
        self.vars[name] = value


# ---------------------------------------------------------------- arithmetic
def check_int(v, line):
    if not (INT_MIN <= v <= INT_MAX):
        raise TDDeviation("TD-D203", "the result is too large for an Int (overflow).", line,
                          "Int holds values up to 9223372036854775807. Use Real for very large numbers.")
    return v


def int_div(a, b, line):
    if b == 0:
        raise TDDeviation("TD-D201", "division by zero.", line, "check the divisor first:  sense (d != 0) { ... }")
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q   # truncate toward zero, like C


def int_mod(a, b, line):
    return a - b * int_div(a, b, line)


def round_half_away(x):
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def arith_values(op, a, b, line):
    if op == "+":
        r = a + b
    elif op == "-":
        r = a - b
    elif op == "*":
        r = a * b
    elif op == "/":
        if isinstance(a, int):
            return int_div(a, b, line)
        if b == 0:
            raise TDDeviation("TD-D201", "division by zero.", line, "check the divisor first:  sense (d != 0.0) { ... }")
        return a / b
    elif op == "%":
        if isinstance(a, int):
            return int_mod(a, b, line)
        if b == 0:
            raise TDDeviation("TD-D201", "division by zero in %.", line)
        return math.fmod(a, b)
    elif op == "**":
        if isinstance(a, int):
            if b < 0:
                raise TDDeviation("TD-D206", "an Int cannot be raised to a negative power.", line,
                                  "use Reals:  base.to_real() ** -1.0")
            if abs(a) > 1 and b > 64:
                raise TDDeviation("TD-D203", "the result is too large for an Int (overflow).", line)
            r = a ** b
        else:
            try:
                r = a ** b
            except (OverflowError, ZeroDivisionError):
                raise TDDeviation("TD-D206", "this power cannot be computed.", line)
            if isinstance(r, complex):
                raise TDDeviation("TD-D206", "a negative number cannot be raised to a fractional power.", line)
    else:
        raise RuntimeError(op)
    if isinstance(r, str) or isinstance(r, bool) or not isinstance(r, int):
        return r
    return check_int(r, line)


def refine_number(text, target):
    t = text.strip().replace("_", "")
    if target == "Int":
        s = t[1:] if t[:1] in "+-" else t
        if s.isdigit():
            v = int(t)
            if INT_MIN <= v <= INT_MAX:
                return True, v
        return False, None
    try:
        if t.lower() in ("nan", "inf", "-inf", "+inf", "infinity", "-infinity") or not t:
            return False, None
        return True, float(t)
    except ValueError:
        return False, None


def clan_chain(info):
    out = []
    while info is not None:
        out.append(info)
        info = info.parent.info if info.parent is not None else None
    return out


def find_art(info, name):
    for c in clan_chain(info):
        a = c.arts.get(name)
        if a is not None and not a.formless:
            return a
    return None


def origin_param_count(info):
    if info.origin is not None:
        return len(info.origin.params)
    n = origin_param_count(info.parent.info) if info.parent is not None else 0
    return n + sum(1 for f in info.fields.values() if not f.ancestral and f.default is None)


# ---------------------------------------------------------------- interpreter
class Interpreter:
    def __init__(self, out=None, inp=None, args=()):
        self.out = out or sys.stdout
        self.inp = inp or sys.stdin
        self.root = Env()
        self.root.vars.update({
            "Flaw": ClanRef(FLAW), "cosmos": Cosmos(args),
            "Array": TypeRefValue("Array"), "List": TypeRefValue("List"),
            "Set": TypeRefValue("Set"), "Ledger": TypeRefValue("Ledger"),
        })
        self.globals = Env(self.root)
        self.depth = 0
        self.last_bane = None
        self.domains = {}

    # ---------- loading ----------
    def load_module(self, prog: A.Program, checker, env: Env | None = None, modules=None):
        """Bind a checked program's declarations into env (the module's global scope)."""
        env = env if env is not None else self.globals
        if env is self.globals:
            self._loaded = True
        modules = modules or {}
        for ab in prog.absorbs:
            mod = modules.get(ab.path)
            if mod is None:
                continue
            denv = self.domain_env(mod)
            if ab.names is not None:
                for name, _ in ab.names:
                    env.define(name, denv.get(name))
            else:
                env.define(ab.alias or ab.path.split(".")[-1], DomainValue(mod.name, denv))
        self.bind_decls(prog.decls, checker, env)

    def bind_decls(self, decls, checker, env):
        for d in decls:
            sym = checker.globals.get(getattr(d, "name", None) or "")
            if sym is None or getattr(sym, "node", None) is not d:
                continue
            info = sym.info
            if isinstance(d, A.ArtDecl):
                info.env = env
                env.define(d.name, ArtValue(info))
            elif isinstance(d, A.ClanDecl):
                info.env = env
                for a in info.arts.values():
                    a.env = env
                if info.origin is not None:
                    info.origin.env = env
                env.define(d.name, ClanRef(info))
            elif isinstance(d, A.GradeDecl):
                env.define(d.name, GradeRef(info))
            elif isinstance(d, A.PillDecl):
                info.env = env
        for d in decls:
            if isinstance(d, A.VarDecl):
                sym = checker.globals.get(d.name)
                env.define(d.name, sym.const_value if sym is not None and sym.has_const else self.eval(d.value, env))
        for d in decls:
            if isinstance(d, A.ClanDecl):
                sym = checker.globals.get(d.name)
                if sym is None or sym.node is not d:
                    continue
                info = sym.info
                for f in info.fields.values():
                    if f.ancestral and f.name not in info.static_values:
                        info.static_values[f.name] = self.eval(f.default, env) if f.default is not None else UNSET

    def domain_env(self, mod):
        key = id(mod)
        if key in self.domains:
            return self.domains[key]
        env = Env(self.root)
        if mod.native:
            for name, s in mod.symbols.items():
                if s.kind == "art":
                    env.define(name, ArtValue(s.info))
                elif s.kind == "dao":
                    env.define(name, s.const_value)
                elif s.kind == "clan":
                    env.define(name, ClanRef(s.info))
        else:
            self.domains[key] = env
            self.load_module(mod.program, mod.checker, env, mod.absorbed)
        self.domains[key] = env
        return env

    def run_program(self, prog: A.Program):
        if not getattr(self, "_loaded", False) and getattr(prog, "checker", None) is not None:
            self.load_module(prog, prog.checker, modules=getattr(prog, "absorbed", {}))
        env = Env(self.globals)
        self.exec_block(prog.awaken, env, new_scope=False)

    # ---------- statements ----------
    def exec_block(self, b: A.Block, env: Env, new_scope=True):
        scope = Env(env) if new_scope else env
        for s in b.stmts:
            self.exec(s, scope)

    def exec(self, s, env: Env):
        t = type(s)
        if t is A.VarDecl:
            env.define(s.name, self.eval(s.value, env))
        elif t is A.Assign:
            self.exec_assign(s, env)
        elif t is A.ExprStmt:
            return self.eval(s.expr, env)
        elif t is A.Sense:
            if self.eval(s.cond, env):
                self.exec_block(s.body, env)
            elif s.otherwise is not None:
                if isinstance(s.otherwise, A.Sense):
                    self.exec(s.otherwise, env)
                else:
                    self.exec_block(s.otherwise, env)
        elif t is A.Cultivate:
            while self.eval(s.cond, env):
                try:
                    self.exec_block(s.body, env)
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
        elif t is A.Circulate:
            for item in self.iterate(self.eval(s.source, env)):
                scope = Env(env)
                scope.define(s.var, item)
                try:
                    self.exec_block(s.body, scope, new_scope=False)
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
        elif t is A.Breakthrough:
            raise BreakSignal()
        elif t is A.Persist:
            raise ContinueSignal()
        elif t is A.Bestow:
            raise ReturnSignal(None if s.value is None else self.eval(s.value, env))
        elif t is A.Divine:
            self.exec_divine(s, env)
        elif t is A.Deviate:
            raise TDDeviation("TD-D204", self.eval(s.message, env), s.line)
        elif t is A.Withstand:
            if not self.eval(s.cond, env):
                raise WithstandFailed(s.text, s.line)
        elif t is A.Seclude:
            res = self.eval(s.value, env)
            scope = Env(env)
            scope.define(s.name, res)
            try:
                self.exec_block(s.body, scope, new_scope=False)
            finally:
                self.call_method_value(res, "release", [], s.line)
        elif t is A.Block:
            self.exec_block(s, env)
        return None

    def iterate(self, src):
        if isinstance(src, str):
            return [Rune(c) for c in src]
        if isinstance(src, dict):
            return list(src.items())
        if isinstance(src, TDArray):
            return list(src.items)
        if isinstance(src, TDSet):
            return list(src.items)
        if isinstance(src, list):
            return list(src)
        return src

    def exec_divine(self, s: A.Divine, env):
        v = self.eval(s.subject, env)
        for arm in s.arms:
            scope = Env(env)
            if self.match(arm.pattern, v, scope):
                self.exec_block(arm.body, scope, new_scope=False)
                return
        raise TDDeviation("TD-D206", f"no arm of this divine matches {show(v, True)}.", s.line)

    def match(self, p, v, env):
        if isinstance(p, A.PWild):
            return True
        if isinstance(p, A.PBind):
            if v is WU:
                return False
            env.define(p.name, v)
            return True
        if isinstance(p, A.PLit):
            if p.value == "wu" and not isinstance(p.value, bool):
                return v is WU
            if isinstance(p.value, bool) or isinstance(v, bool):
                return isinstance(v, bool) and isinstance(p.value, bool) and v == p.value
            return v == p.value
        if isinstance(p, A.PRange):
            if v is WU or isinstance(v, bool):
                return False
            return p.lo <= v <= p.hi if p.inclusive else p.lo <= v < p.hi
        if isinstance(p, A.PVariant):
            if isinstance(v, FateValue):
                if (p.name == "Boon") != v.ok:
                    return False
                return all(self.match(sp, x, env) for sp, x in zip(p.subs or [], [v.value]))
            if isinstance(v, GradeValue):
                if v.variant != p.name:
                    return False
                return all(self.match(sp, x, env) for sp, x in zip(p.subs or [], v.payload))
        return False

    def exec_assign(self, s: A.Assign, env: Env):
        value = self.eval(s.value, env)
        tgt = s.target
        if isinstance(tgt, A.Name):
            if s.op != "=":
                value = arith_values(s.op[0], env.get(tgt.name), value, s.line)
            env.set(tgt.name, value)
        elif isinstance(tgt, A.Member):
            obj = self.eval(tgt.obj, env)
            if isinstance(obj, ClanRef):
                store, key = obj.info.static_values, tgt.name
                for c in clan_chain(obj.info):
                    if tgt.name in c.fields:
                        store = c.static_values
                        break
            else:
                store, key = obj.fields, tgt.name
            if s.op != "=":
                value = arith_values(s.op[0], store[key], value, s.line)
            store[key] = value
        else:
            obj = self.eval(tgt.obj, env)
            idx = self.eval(tgt.index, env)
            if isinstance(obj, dict):
                if s.op != "=":
                    if idx not in obj:
                        raise TDDeviation("TD-D202", f"the ledger has no key {show(idx, True)}.", s.line)
                    value = arith_values(s.op[0], obj[idx], value, s.line)
                obj[idx] = value
                return
            seq = obj.items if isinstance(obj, TDArray) else obj
            self.check_index(seq, idx, s.line)
            if s.op != "=":
                value = arith_values(s.op[0], seq[idx], value, s.line)
            seq[idx] = value

    # ---------- expressions ----------
    def eval(self, e, env: Env):
        t = type(e)
        if t is A.IntLit or t is A.RealLit or t is A.BoolLit:
            return e.value
        if t is A.Name:
            return env.get(e.name)
        if t is A.Call:
            return self.call(e, env)
        if t is A.Binary:
            return self.eval_binary(e, env)
        if t is A.Member:
            return self.eval_member(e, env)
        if t is A.ScrollLit:
            return "".join(p if isinstance(p, str) else show(self.eval(p, env)) for p in e.parts)
        if t is A.RuneLit:
            return Rune(e.value)
        if t is A.SelfRef:
            return env.get("self")
        if t is A.WuLit:
            return WU
        if t is A.ListLit:
            items = [self.eval(x, env) for x in e.items]
            conv = getattr(e, "convert_to", None)
            if conv == "Array":
                return TDArray(items)
            if conv == "Set":
                return TDSet(items)
            return items
        if t is A.LedgerLit:
            return {self.eval(k, env): self.eval(v, env) for k, v in e.pairs}
        if t is A.TupleLit:
            return tuple(self.eval(x, env) for x in e.items)
        if t is A.Unary:
            v = self.eval(e.operand, env)
            if e.op == "not":
                return not v
            return check_int(-v, e.line) if isinstance(v, int) else -v
        if t is A.Range:
            step = 1 if e.step is None else self.eval(e.step, env)
            return RangeValue(self.eval(e.start, env), self.eval(e.stop, env), e.inclusive, step, e.line)
        if t is A.Index:
            obj = self.eval(e.obj, env)
            idx = self.eval(e.index, env)
            if isinstance(obj, dict):
                return obj.get(idx, WU)
            seq = obj.items if isinstance(obj, TDArray) else obj
            self.check_index(seq, idx, e.line)
            v = seq[idx]
            return Rune(v) if isinstance(obj, str) else v
        if t is A.Refine:
            return self.eval_refine(e, env)
        if t is A.Fallback:
            v = self.eval(e.left, env)
            if isinstance(v, FateValue):
                return v.value if v.ok else self.eval(e.default, env)
            return self.eval(e.default, env) if v is WU else v
        if t is A.Seize:
            v = self.eval(e.expr, env)
            if v.ok:
                return v.value
            raise ReturnSignal(v)
        if t is A.Forge:
            return self.forge(e.clan, self.bound_values(e, env, self.origin_defaults(e.clan)), e.line)
        if t is A.ArtLit:
            return Closure(e, env)
        if t is A.TypeCall:
            return self.type_call(e, env)
        if t is A.Outcome:
            return env.get("$outcome")
        if t is A.Former:
            return env.get("$former")[id(e)]
        raise RuntimeError(f"cannot evaluate {t.__name__}")

    def eval_binary(self, e, env):
        op = e.op
        if op == "and":
            return bool(self.eval(e.left, env)) and bool(self.eval(e.right, env))
        if op == "or":
            return bool(self.eval(e.left, env)) or bool(self.eval(e.right, env))
        lv = self.eval(e.left, env)
        rv = self.eval(e.right, env)
        if op == "==":
            return values_equal(lv, rv)
        if op == "!=":
            return not values_equal(lv, rv)
        if op == "<":
            return lv < rv
        if op == ">":
            return lv > rv
        if op == "<=":
            return lv <= rv
        if op == ">=":
            return lv >= rv
        return arith_values(op, lv, rv, e.line)

    def check_index(self, seq, idx, line):
        if not (0 <= idx < len(seq)):
            raise TDDeviation("TD-D202", f"index {idx} is out of range (size {len(seq)}).", line,
                              f"valid indexes are 0 to {len(seq) - 1}." if len(seq) else "the collection is empty.")

    # ---------- refine ----------
    def bane(self, flaw):
        f = FateValue(False, flaw)
        self.last_bane = f
        return f

    def eval_refine(self, e, env):
        v = self.eval(e.expr, env)
        target = e.target_type
        return self.refine_value(v, target, getattr(e, "parse", None))

    def refine_value(self, v, target, parse):
        tname = str(target)
        if parse is not None:
            ok, num = refine_number(v, parse)
            if not ok:
                what = "a whole number" if parse == "Int" else "a number"
                return self.bane(make_flaw(tname, v, f'{tname} expects {what}, got "{v}"'))
            v = num
        if is_kind(target, "pill"):
            for p in target.info.chain():
                if not self.pill_holds(p, v):
                    return self.bane(make_flaw(p.name, show(v), f"{p.name} requires {p.text}, got {show(v, True)}"))
        return FateValue(True, v)

    def pill_holds(self, pill, v):
        env = Env(getattr(pill, "env", None) or self.globals)
        env.define("it", v)
        return bool(self.eval(pill.pred, env))

    # ---------- members ----------
    def eval_member(self, e, env):
        if getattr(e, "const", None) is not None:
            return e.const.const_value
        obj = self.eval(e.obj, env)
        if e.optional and obj is WU:
            return WU
        return self.member_value(obj, e.name, e.line)

    def member_value(self, obj, name, line):
        if isinstance(obj, ClanInstance):
            if name in obj.fields:
                v = obj.fields[name]
                if v is UNSET:
                    raise TDDeviation("TD-D206", f"field '{name}' is read before it is set.", line,
                                      "set every field in the origin before using it.")
                return v
            a = find_art(obj.info, name)
            if a is not None:
                return ArtValue(a, obj)
            raise RuntimeError(f"no field {name}")
        if isinstance(obj, ClanRef):
            for c in clan_chain(obj.info):
                if name in c.static_values:
                    return c.static_values[name]
            raise RuntimeError(f"no ancestral field {name}")
        if isinstance(obj, GradeRef):
            return GradeValue(obj.info, name)
        if isinstance(obj, DomainValue):
            return obj.env.get(name)
        if isinstance(obj, Cosmos):
            return obj.args
        if isinstance(obj, tuple):
            return obj[int(name)]
        if isinstance(obj, FateValue):
            return obj.ok if name == "is_boon" else not obj.ok
        if name == "size":
            return len(obj.items) if isinstance(obj, (TDArray, TDSet)) else len(obj)
        if name == "empty":
            return (len(obj.items) if isinstance(obj, (TDArray, TDSet)) else len(obj)) == 0
        if name == "keys":
            return list(obj.keys())
        if name == "values":
            return list(obj.values())
        raise RuntimeError(f"unknown property {name}")

    # ---------- calls ----------
    def bound_values(self, e, env, defaults):
        bound = getattr(e, "bound", None)
        if bound is None:
            bound = list(e.args)
        vals = []
        for i, a in enumerate(bound):
            if a is not None:
                vals.append(self.eval(a, env))
            else:
                node, denv = defaults[i]
                vals.append(self.eval(node, denv))
        return vals

    def art_defaults(self, info):
        env = getattr(info, "env", None) or self.globals
        return [(p[3], env) for p in info.params]

    def origin_defaults(self, info):
        if info.origin is not None:
            return self.art_defaults(info.origin)
        return [(None, None)] * origin_param_count(info)

    def call(self, e: A.Call, env: Env):
        c = e.callee
        if isinstance(c, A.Member):
            return self.call_member(e, c, env)
        if isinstance(c, A.Name):
            n = c.name
            info = getattr(e, "art", None)
            if info is not None:
                return self.invoke(info, self.bound_values(e, env, self.art_defaults(info)), None, e.line)
            if getattr(e, "clan", None) is not None:
                return self.forge(e.clan, self.bound_values(e, env, self.origin_defaults(e.clan)), e.line)
            if n == "proclaim":
                v = self.eval(e.args[0], env)
                self.out.write(show(v) + "\n")
                self.out.flush()
                return None
            if n == "inquire":
                return self.inquire(self.eval(e.args[0], env) if e.args else "", e.line)
            if n == "Boon":
                return FateValue(True, self.eval(e.args[0], env))
            if n == "Bane":
                return self.bane(self.eval(e.args[0], env))
        fn = self.eval(c, env)
        return self.call_value(fn, [self.eval(a, env) for a in e.args], e.line)

    def inquire(self, prompt, line=0):
        self.out.write(prompt)
        self.out.flush()
        line = self.inp.readline()
        if line == "":
            self.eof_count = getattr(self, "eof_count", 0) + 1
            if self.eof_count > 1:
                raise TDDeviation("TD-D211", "the input has ended, but the program keeps asking for more.", line,
                                  "a loop that repeats inquire until the input is valid never stops when no more "
                                  "input can arrive.")
            self.out.write("\n")
            return ""
        line = line.rstrip("\n").rstrip("\r")
        if not getattr(self.inp, "isatty", lambda: False)():
            self.out.write(line + "\n")   # echo piped input so transcripts read naturally
        return line

    def call_member(self, e, m, env):
        if isinstance(m.obj, A.AncestorRef):
            me = env.get("self")
            if getattr(e, "ancestor_origin", None) is not None:
                parent = e.ancestor_origin
                self.run_origin(parent, me, self.bound_values(e, env, self.origin_defaults(parent)), e.line)
                return None
            info = e.art
            return self.invoke(info, self.bound_values(e, env, self.art_defaults(info)), me, e.line)
        ctor = getattr(e, "static_ctor", None)
        if ctor is not None:
            items = [self.eval(a, env) for a in e.args]
            return TDArray(items) if ctor == "Array" else TDSet(items) if ctor == "Set" else items
        obj = self.eval(m.obj, env)
        if m.optional and obj is WU:
            return WU
        if isinstance(obj, (ClanRef, DomainValue)) and getattr(e, "art", None) is not None:
            info = e.art
            return self.invoke(info, self.bound_values(e, env, self.art_defaults(info)), None, e.line)
        if isinstance(obj, GradeRef):
            return GradeValue(obj.info, m.name, self.bound_values(e, env, []))
        if isinstance(obj, TypeRefValue):
            items = [self.eval(a, env) for a in e.args]
            return TDArray(items) if obj.name == "Array" else TDSet(items) if obj.name == "Set" else items
        if isinstance(obj, ClanInstance):
            a = find_art(obj.info, m.name)
            if a is not None:
                defaults = self.art_defaults(getattr(e, "art", None) or a)
                return self.invoke(a, self.bound_values(e, env, defaults), obj, e.line)
            fv = obj.fields.get(m.name)
            return self.call_value(fv, [self.eval(a, env) for a in e.args], e.line)
        args = [self.eval(a, env) for a in e.args]
        if m.name == "sum" and isinstance(obj, (list, TDArray)) and not (obj.items if isinstance(obj, TDArray) else obj):
            st = strip_pill(getattr(m.obj, "ty", None))
            if is_gen(st, "Opt"):
                st = st.args[0]
            if is_gen(st) and st.args and strip_pill(st.args[0]) == REAL:
                return 0.0
            return 0
        return self.builtin_method(obj, m.name, args, e.line)

    def call_method_value(self, obj, name, args, line):
        if isinstance(obj, ClanInstance):
            a = find_art(obj.info, name)
            if a is not None:
                return self.invoke(a, args, obj, line)
        return None

    def call_value(self, fn, args, line):
        if isinstance(fn, ArtValue):
            return self.invoke(fn.info, args, fn.self_obj, line)
        if isinstance(fn, Closure):
            node = fn.node
            env = Env(fn.env)
            for name, v in zip(node.param_names, args):
                env.define(name, v)
            self.enter(line, "an anonymous art")
            try:
                if isinstance(node.body, A.Block):
                    self.exec_block(node.body, env, new_scope=False)
                    return None
                return self.eval(node.body, env)
            except ReturnSignal as r:
                return r.value
            finally:
                self.depth -= 1
        if isinstance(fn, NativeArt):
            return fn.fn(args, line)
        raise RuntimeError("not callable")

    def enter(self, line, name):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.depth = 0
            raise TDDeviation("TD-D205", f"{name} called itself too many times.", line,
                              "make sure the recursion has a stopping case that is always reached.")

    def invoke(self, info: ArtInfo, values, self_obj, line):
        if info.native is not None:
            if isinstance(info.owner, ClanInfo):
                return info.native(self_obj, values, line)
            return info.native(values, line)
        decl = info.decl
        self.enter(line, f"art '{info.name}'")
        env = Env(getattr(info, "env", None) or self.globals)
        if self_obj is not None:
            env.define("self", self_obj)
        for (pname, _, _, _), v in zip(info.params, values):
            env.define(pname, v)
        try:
            vows = []
            for c in info.contracts:
                if c.kind == "oath":
                    if not self.eval(c.expr, env):
                        raise TDDeviation("TD-D207", f"oath broken when calling '{info.name}': {c.text}", line,
                                          "the caller must make sure this condition holds before calling.")
                elif c.kind == "vow":
                    vows.append(c)
            if vows:
                formers = {}
                for c in vows:
                    for f in _formers(c.expr):
                        formers[id(f)] = _snapshot(self.eval(f.expr, env))
                env.define("$former", formers)
            try:
                if isinstance(decl, A.ArtDecl) and decl.expr_body is not None:
                    result = self.eval(decl.expr_body, env)
                else:
                    self.exec_block(decl.body, env, new_scope=False)
                    result = None
            except ReturnSignal as r:
                result = r.value
            if vows:
                venv = Env(env)
                venv.define("$outcome", result)
                for c in vows:
                    if not self.eval(c.expr, venv):
                        raise TDDeviation("TD-D208", f"vow broken by '{info.name}': {c.text}", decl.line,
                                          "the art promised this condition when it finishes; fix the art's body.")
            if self_obj is not None and info.access == "outer" and info.name != "origin":
                self.check_hearts(self_obj, line)
            return result
        finally:
            self.depth -= 1

    def check_hearts(self, obj, line):
        for c in clan_chain(obj.info):
            for h in c.hearts:
                env = Env(getattr(c, "env", None) or self.globals)
                env.define("self", obj)
                if not self.eval(h.expr, env):
                    raise TDDeviation("TD-D209", f"heart of {c.name} broken: {h.text}", line,
                                      "every member of the clan must keep this condition after each outer art.")

    # ---------- forge ----------
    def forge(self, info: ClanInfo, args, line):
        obj = ClanInstance(info)
        for c in reversed(clan_chain(info)):
            for f in c.fields.values():
                if not f.ancestral:
                    obj.fields[f.name] = UNSET
        for c in reversed(clan_chain(info)):
            for f in c.fields.values():
                if not f.ancestral and f.default is not None:
                    env = Env(getattr(c, "env", None) or self.globals)
                    env.define("self", obj)
                    obj.fields[f.name] = self.eval(f.default, env)
        self.run_origin(info, obj, args, line)
        self.check_hearts(obj, line)
        return obj

    def run_origin(self, info, obj, args, line):
        if info.origin is not None:
            self.invoke(info.origin, args, obj, line)
            return
        n = 0
        if info.parent is not None:
            n = origin_param_count(info.parent.info)
            self.run_origin(info.parent.info, obj, args[:n], line)
        rest = iter(args[n:])
        for f in info.fields.values():
            if not f.ancestral and f.default is None:
                obj.fields[f.name] = next(rest)

    def type_call(self, e, env):
        name = e.type_ref.name
        args = [self.eval(a, env) for a in e.args]
        if name == "Array":
            n, fill = args
            if n < 0:
                raise TDDeviation("TD-D206", f"an Array cannot have a negative length ({n}).", e.line)
            return TDArray([fill] * n)
        if name == "Set":
            return TDSet()
        if name == "Ledger":
            return {}
        return []

    # ---------- built-in methods ----------
    def builtin_method(self, obj, name, args, line):
        if isinstance(obj, bool):
            return show(obj)
        if isinstance(obj, int):
            if name == "abs":
                return check_int(abs(obj), line)
            if name == "to_real":
                return float(obj)
            if name == "to_scroll":
                return str(obj)
        elif isinstance(obj, float):
            if name == "abs":
                return abs(obj)
            if name in ("round", "floor", "ceil"):
                if math.isnan(obj) or math.isinf(obj):
                    raise TDDeviation("TD-D206", f"cannot {name} {fmt_real(obj)} to an Int.", line)
                r = round_half_away(obj) if name == "round" else (math.floor(obj) if name == "floor" else math.ceil(obj))
                return check_int(int(r), line)
            if name == "sqrt":
                if obj < 0:
                    raise TDDeviation("TD-D206", "the square root of a negative number is not a Real.", line)
                return math.sqrt(obj)
            if name == "to_scroll":
                return fmt_real(obj)
        elif isinstance(obj, Rune):
            if name == "to_scroll":
                return str(obj)
            if name == "upper":
                return Rune(obj.upper())
            if name == "lower":
                return Rune(obj.lower())
            if name == "is_digit":
                return obj.isdigit()
            if name == "is_letter":
                return obj.isalpha()
        elif isinstance(obj, str):
            if name == "upper":
                return obj.upper()
            if name == "lower":
                return obj.lower()
            if name == "trim":
                return obj.strip()
            if name == "contains":
                return args[0] in obj
            if name == "starts_with":
                return obj.startswith(args[0])
            if name == "ends_with":
                return obj.endswith(args[0])
            if name == "repeat":
                if args[0] < 0:
                    raise TDDeviation("TD-D206", "cannot repeat text a negative number of times.", line)
                return obj * args[0]
            if name == "split":
                if args[0] == "":
                    return [c for c in obj]
                return obj.split(args[0])
            if name == "to_scroll":
                return obj
            if name == "get":
                return Rune(obj[args[0]]) if 0 <= args[0] < len(obj) else WU
        elif isinstance(obj, list):
            return self.list_method(obj, name, args, line)
        elif isinstance(obj, TDArray):
            if name == "to_list":
                return list(obj.items)
            return self.list_method(obj.items, name, args, line)
        elif isinstance(obj, TDSet):
            if name == "add":
                obj.items[args[0]] = None
                return None
            if name == "remove":
                if args[0] in obj.items:
                    del obj.items[args[0]]
                    return True
                return False
            if name == "contains":
                return args[0] in obj.items
            if name == "to_list":
                return list(obj.items)
        elif isinstance(obj, dict):
            if name == "has":
                return args[0] in obj
            if name == "get":
                return obj.get(args[0], WU)
            if name == "put":
                obj[args[0]] = args[1]
                return None
            if name == "remove":
                return obj.pop(args[0], UNSET) is not UNSET
        raise RuntimeError(f"no method {name}")

    def list_method(self, obj, name, args, line):
        if name == "add":
            obj.append(args[0])
            return None
        if name == "insert":
            if not (0 <= args[0] <= len(obj)):
                raise TDDeviation("TD-D202", f"insert position {args[0]} is out of range (size {len(obj)}).", line)
            obj.insert(args[0], args[1])
            return None
        if name == "remove_at":
            if not (0 <= args[0] < len(obj)):
                raise TDDeviation("TD-D202", f"index {args[0]} is out of range (size {len(obj)}).", line)
            return obj.pop(args[0])
        if name == "contains":
            return any(values_equal(x, args[0]) for x in obj)
        if name == "index_of":
            for i, x in enumerate(obj):
                if values_equal(x, args[0]):
                    return i
            return -1
        if name == "sum":
            if obj and isinstance(obj[0], float):
                return math.fsum(obj)
            return check_int(sum(obj), line) if obj else 0
        if name in ("max", "min"):
            if not obj:
                raise TDDeviation("TD-D206", f".{name}() of an empty list has no answer.", line,
                                  "check  sense (not items.empty) { ... }  first.")
            return max(obj) if name == "max" else min(obj)
        if name == "sort":
            obj.sort()
            return None
        if name == "reverse":
            obj.reverse()
            return None
        if name == "clear":
            obj.clear()
            return None
        if name == "join":
            return args[0].join(obj)
        if name == "get":
            return obj[args[0]] if 0 <= args[0] < len(obj) else WU
        if name == "first":
            return obj[0] if obj else WU
        if name == "last":
            return obj[-1] if obj else WU
        if name == "filter":
            return [x for x in obj if self.call_value(args[0], [x], line)]
        if name == "map":
            return [self.call_value(args[0], [x], line) for x in obj]
        if name == "any":
            return any(self.call_value(args[0], [x], line) for x in obj)
        if name == "all":
            return all(self.call_value(args[0], [x], line) for x in obj)
        if name == "count":
            return sum(1 for x in obj if self.call_value(args[0], [x], line))
        raise RuntimeError(f"no method {name}")


def values_equal(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, ClanInstance) or isinstance(b, ClanInstance):
        return a is b
    return a == b


def _formers(e):
    out = []

    def walk(n):
        if isinstance(n, A.Former):
            out.append(n)
            return
        if isinstance(n, A.Node):
            for v in vars(n).values():
                if isinstance(v, A.Node):
                    walk(v)
                elif isinstance(v, list):
                    for x in v:
                        if isinstance(x, A.Node):
                            walk(x)
                        elif isinstance(x, tuple):
                            for y in x:
                                if isinstance(y, A.Node):
                                    walk(y)
    walk(e)
    return out


def _snapshot(v):
    if isinstance(v, list):
        return list(v)
    if isinstance(v, dict):
        return dict(v)
    if isinstance(v, TDArray):
        return TDArray(list(v.items))
    if isinstance(v, TDSet):
        return TDSet(list(v.items))
    return v
