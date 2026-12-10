"""Tree-walking interpreter for the Thunder Dragon foundation realm."""
from __future__ import annotations

import math
import sys

from . import ast as A
from .errors import TDDeviation

INT_MIN, INT_MAX = -(2 ** 63), 2 ** 63 - 1
MAX_DEPTH = 800


class Rune(str):
    """A single character value (distinct from Scroll text at run time for printing)."""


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


def fmt_real(v: float) -> str:
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Infinity" if v > 0 else "-Infinity"
    if v == int(v) and abs(v) < 1e16:
        return f"{int(v)}.0"
    return repr(v)


def show(v, nested=False) -> str:
    if isinstance(v, bool):
        return "yang" if v else "yin"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return fmt_real(v)
    if isinstance(v, Rune):
        return f"'{v}'" if nested else str(v)
    if isinstance(v, str):
        return f'"{v}"' if nested else v
    if isinstance(v, list):
        return "[" + ", ".join(show(x, True) for x in v) + "]"
    return str(v)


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


class Interpreter:
    def __init__(self, out=None, inp=None):
        self.out = out or sys.stdout
        self.inp = inp or sys.stdin
        self.globals = Env()
        self.arts: dict[str, A.ArtDecl] = {}
        self.depth = 0

    # ---------- entry points ----------
    def load_decls(self, decls):
        for d in decls:
            if isinstance(d, A.ArtDecl):
                self.arts[d.name] = d
        for d in decls:
            if isinstance(d, A.VarDecl):
                self.globals.define(d.name, self.eval(d.value, self.globals))

    def run_program(self, prog: A.Program):
        self.load_decls(prog.decls)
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
            env.define(s.name, self.copy_in(self.eval(s.value, env)))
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
            src = self.eval(s.source, env)
            items = list(src) if not isinstance(src, str) else [Rune(c) for c in src]
            for item in items:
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
        elif t is A.Block:
            self.exec_block(s, env)
        return None

    def copy_in(self, v):
        return v

    def exec_assign(self, s: A.Assign, env: Env):
        value = self.eval(s.value, env)
        tgt = s.target
        if isinstance(tgt, A.Name):
            if s.op != "=":
                value = self.arith(s.op[0], env.get(tgt.name), value, s.line)
            env.set(tgt.name, value)
        else:
            lst = self.eval(tgt.obj, env)
            idx = self.eval(tgt.index, env)
            self.check_index(lst, idx, s.line)
            if s.op != "=":
                value = self.arith(s.op[0], lst[idx], value, s.line)
            lst[idx] = value

    # ---------- expressions ----------
    def eval(self, e, env: Env):
        t = type(e)
        if t is A.IntLit or t is A.RealLit or t is A.BoolLit:
            return e.value
        if t is A.RuneLit:
            return Rune(e.value)
        if t is A.ScrollLit:
            return "".join(p if isinstance(p, str) else show(self.eval(p, env)) for p in e.parts)
        if t is A.Name:
            return env.get(e.name)
        if t is A.ListLit:
            return [self.eval(x, env) for x in e.items]
        if t is A.Unary:
            v = self.eval(e.operand, env)
            if e.op == "not":
                return not v
            return check_int(-v, e.line) if isinstance(v, int) else -v
        if t is A.Binary:
            op = e.op
            if op == "and":
                return bool(self.eval(e.left, env)) and bool(self.eval(e.right, env))
            if op == "or":
                return bool(self.eval(e.left, env)) or bool(self.eval(e.right, env))
            lv = self.eval(e.left, env)
            rv = self.eval(e.right, env)
            if op == "==":
                return lv == rv
            if op == "!=":
                return lv != rv
            if op == "<":
                return lv < rv
            if op == ">":
                return lv > rv
            if op == "<=":
                return lv <= rv
            if op == ">=":
                return lv >= rv
            return self.arith(op, lv, rv, e.line)
        if t is A.Range:
            step = 1 if e.step is None else self.eval(e.step, env)
            return RangeValue(self.eval(e.start, env), self.eval(e.stop, env), e.inclusive, step, e.line)
        if t is A.Index:
            obj = self.eval(e.obj, env)
            idx = self.eval(e.index, env)
            self.check_index(obj, idx, e.line)
            v = obj[idx]
            return Rune(v) if isinstance(obj, str) else v
        if t is A.Member:
            obj = self.eval(e.obj, env)
            if e.name == "size":
                return len(obj)
            if e.name == "empty":
                return len(obj) == 0
            raise RuntimeError("unknown property " + e.name)
        if t is A.Call:
            return self.call(e, env)
        if t is A.Fallback:
            r = e.left
            text = self.eval(r.expr, env)
            ok, v = refine_number(text, r.ty)
            return v if ok else self.eval(e.default, env)
        raise RuntimeError(f"cannot evaluate {t.__name__}")

    def check_index(self, obj, idx, line):
        if not (0 <= idx < len(obj)):
            raise TDDeviation("TD-D202", f"index {idx} is out of range (size {len(obj)}).", line,
                              f"valid indexes are 0 to {len(obj) - 1}." if len(obj) else "the list or text is empty.")

    def arith(self, op, a, b, line):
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
        if isinstance(r, bool) or not isinstance(r, int):
            return r
        return check_int(r, line)

    def call(self, e: A.Call, env: Env):
        c = e.callee
        if isinstance(c, A.Member):
            obj = self.eval(c.obj, env)
            args = [self.eval(a, env) for a in e.args]
            if c.name == "sum" and isinstance(obj, list) and not obj:
                return 0.0 if getattr(c.obj, "ty", None) == ("List", "Real") else 0
            return call_method(obj, c.name, args, e.line)
        name = c.name
        if name == "proclaim":
            v = self.eval(e.args[0], env)
            self.out.write(show(v) + "\n")
            self.out.flush()
            return None
        if name == "inquire":
            prompt = self.eval(e.args[0], env) if e.args else ""
            self.out.write(prompt)
            self.out.flush()
            line = self.inp.readline()
            if line == "":
                return ""
            line = line.rstrip("\n").rstrip("\r")
            if not getattr(self.inp, "isatty", lambda: False)():
                self.out.write(line + "\n")   # echo piped input so transcripts read naturally
            return line
        decl = self.arts[name]
        bound = getattr(e, "bound", None) or list(e.args)
        values = []
        for i, p in enumerate(decl.params):
            a = bound[i] if i < len(bound) else None
            values.append(self.eval(a, env) if a is not None else self.eval(p.default, self.globals))
        return self.invoke(decl, values, e.line)

    def invoke(self, decl: A.ArtDecl, values, line):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.depth = 0
            raise TDDeviation("TD-D205", f"art '{decl.name}' called itself too many times.", line,
                              "make sure the recursion has a stopping case that is always reached.")
        env = Env(self.globals)
        for p, v in zip(decl.params, values):
            env.define(p.name, v)
        try:
            if decl.expr_body is not None:
                return self.eval(decl.expr_body, env)
            self.exec_block(decl.body, env, new_scope=False)
            return None
        except ReturnSignal as r:
            return r.value
        finally:
            self.depth -= 1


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


def call_method(obj, name, args, line):
    if isinstance(obj, bool):
        raise RuntimeError("no methods on Bool")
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
    elif isinstance(obj, list):
        if name == "add":
            obj.append(args[0]); return None
        if name == "insert":
            if not (0 <= args[0] <= len(obj)):
                raise TDDeviation("TD-D202", f"insert position {args[0]} is out of range (size {len(obj)}).", line)
            obj.insert(args[0], args[1]); return None
        if name == "remove_at":
            if not (0 <= args[0] < len(obj)):
                raise TDDeviation("TD-D202", f"index {args[0]} is out of range (size {len(obj)}).", line)
            return obj.pop(args[0])
        if name == "contains":
            return args[0] in obj
        if name == "index_of":
            return obj.index(args[0]) if args[0] in obj else -1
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
            obj.sort(); return None
        if name == "reverse":
            obj.reverse(); return None
        if name == "clear":
            obj.clear(); return None
        if name == "join":
            return args[0].join(obj)
    raise RuntimeError(f"no method {name}")
