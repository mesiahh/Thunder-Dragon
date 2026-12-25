"""The tribulation runner: property tests with boundary-first generated inputs (td tribulate)."""
from __future__ import annotations

import math
import random

from . import ast as A
from .errors import TDDeviation
from .interpreter import INT_MAX, INT_MIN, BreakSignal, ContinueSignal, Env, Interpreter, ReturnSignal, \
    WithstandFailed, origin_param_count
from .tdtypes import (BOOL, INT, REAL, RUNE, SCROLL, Gen, Named, is_gen, is_kind, strip_pill)
from .values import WU, FateValue, GradeValue, Rune, TDArray, TDSet, show

RANDOM_STRIKES = 100
NAME_WIDTH = 37


class CannotGenerate(Exception):
    pass


class Generator:
    def __init__(self, interp: Interpreter, rng: random.Random):
        self.interp, self.rng = interp, rng

    # ---------- boundaries ----------
    def boundaries(self, t):
        if is_kind(t, "pill"):
            info = t.info
            root = info.root()
            if root == INT and info.exact:
                lo = int(info.lo) if math.isfinite(info.lo) else None
                hi = int(info.hi) if math.isfinite(info.hi) else None
                if lo is not None and hi is not None:
                    pts = [lo, lo + 1, hi - 1, hi]
                elif lo is not None:
                    pts = [lo, lo + 1, lo + 1000, INT_MAX]
                elif hi is not None:
                    pts = [INT_MIN, hi - 1000, hi - 1, hi]
                else:
                    pts = [0, 1, -1, INT_MAX]
                return [p for p in dict.fromkeys(pts) if self.valid(t, p)]
            if root == REAL and info.exact:
                lo = info.lo if math.isfinite(info.lo) else -1e9
                hi = info.hi if math.isfinite(info.hi) else 1e9
                pts = [lo, math.nextafter(lo, math.inf), math.nextafter(hi, -math.inf), hi]
                return [p for p in dict.fromkeys(pts) if self.valid(t, p)]
            return [v for v in self.boundaries(root) if self.valid(t, v)]
        if t == INT:
            return [0, 1, -1, INT_MAX, INT_MIN]
        if t == REAL:
            return [0.0, 1.0, -1.0, 1e300]
        if t == BOOL:
            return [True, False]
        if t == SCROLL:
            return ["", " ", "a"]
        if t == RUNE:
            return [Rune("a"), Rune("0")]
        if is_gen(t, "List"):
            return [[]]
        if is_gen(t, "Opt"):
            return [WU]
        if is_kind(t, "grade"):
            return [GradeValue(t.info, v) for v in t.info.order if not t.info.variants[v]]
        return []

    def valid(self, t, v):
        for p in t.info.chain():
            try:
                if not self.interp.pill_holds(p, v):
                    return False
            except TDDeviation:
                return False
        return True

    # ---------- random ----------
    def random(self, t, depth=0):
        r = self.rng
        if is_kind(t, "pill"):
            info = t.info
            root = info.root()
            for _ in range(200):
                if root in (INT, REAL) and info.exact:
                    lo = info.lo if math.isfinite(info.lo) else (info.hi - 2000 if math.isfinite(info.hi) else -1000)
                    hi = info.hi if math.isfinite(info.hi) else lo + 2000
                    if root == INT:
                        v = r.randint(int(math.ceil(lo)), int(math.floor(hi)))
                    else:
                        v = r.uniform(lo, hi)
                else:
                    v = self.random(root, depth)
                if self.valid(t, v):
                    return v
            raise CannotGenerate(f"could not find values that satisfy {info.name} ({info.text})")
        if t == INT:
            return r.choice([r.randint(-10, 10), r.randint(-1000, 1000), r.randint(-10 ** 9, 10 ** 9)])
        if t == REAL:
            return r.uniform(-1000.0, 1000.0)
        if t == BOOL:
            return r.random() < 0.5
        if t == RUNE:
            return Rune(r.choice("abcxyzABC019 _-"))
        if t == SCROLL:
            return "".join(r.choice("abcdefghij XYZ019") for _ in range(r.randint(0, 8)))
        if is_gen(t, "Opt"):
            return WU if r.random() < 0.2 else self.random(t.args[0], depth)
        if is_gen(t, "List", "Array", "Set"):
            n = r.randint(0, 5 if depth < 2 else 1)
            items = [self.random(t.args[0], depth + 1) for _ in range(n)]
            return items if t.name == "List" else TDArray(items) if t.name == "Array" else TDSet(items)
        if is_gen(t, "Ledger"):
            return {self.random(t.args[0], depth + 1): self.random(t.args[1], depth + 1) for _ in range(r.randint(0, 4))}
        if is_gen(t, "Tuple"):
            return tuple(self.random(a, depth + 1) for a in t.args)
        if is_gen(t, "Fate"):
            if r.random() < 0.5:
                return FateValue(True, self.random(t.args[0], depth + 1))
            return FateValue(False, self.random(t.args[1], depth + 1))
        if is_kind(t, "grade"):
            g = t.info
            v = r.choice(g.order)
            return GradeValue(g, v, [self.random(pt, depth + 1) for _, pt in g.variants[v]])
        if is_kind(t, "clan"):
            return self.random_clan(t, depth)
        raise CannotGenerate(f"cannot generate values of type {t}")

    def random_clan(self, t, depth):
        info = t.info
        if info.formless:
            raise CannotGenerate(f"{info.name} is formless; give the tribulation a concrete clan")
        params = self.origin_types(t)
        for _ in range(50):
            args = [self.random(pt, depth + 1) for pt in params]
            try:
                return self.interp.forge(info, args, 0)
            except TDDeviation:
                continue
        raise CannotGenerate(f"could not forge a valid {info.name}")

    def origin_types(self, t):
        from .checker import subst, mapping_for
        info = t.info
        m = mapping_for(t)
        if info.origin is not None:
            return [subst(pt, m) for _, pt, _, _ in info.origin.params]
        out = self.origin_types(subst(info.parent, m)) if info.parent is not None else []
        out += [subst(f.type, m) for f in info.fields.values() if not f.ancestral and f.default is None]
        return out


def run_tribulations(prog, interp: Interpreter, out, seed=0, names=None):
    tribs = [d for d in prog.decls if isinstance(d, A.Tribulation)]
    if names:
        tribs = [t for t in tribs if t.name in names]
    if not tribs:
        out.write("No tribulations found. Write one with:  tribulation \"name\" for x: Int { withstand ... }\n")
        return 0
    rng = random.Random(seed)
    gen = Generator(interp, rng)
    passed = failed = 0
    total = len(tribs)
    for i, trib in enumerate(tribs, 1):
        head = f"[{i}/{total}] {trib.name} " + "." * max(3, NAME_WIDTH - len(trib.name))
        result = run_one(trib, interp, gen)
        if result["ok"]:
            passed += 1
            n = result["strikes"]
            out.write(f"{head} withstood {n} strike{'' if n == 1 else 's'}\n")
        else:
            failed += 1
            pad = " " * 6
            if result.get("error"):
                out.write(f"{head} could not begin\n{pad}reason   {result['error']}\n")
            else:
                out.write(f"{head} FELL at strike {result['strike']}\n")
                out.write(f"{pad}input    {result['input']}\n")
                out.write(f"{pad}failed   {result['failed']}\n")
                if result.get("flaw"):
                    out.write(f"{pad}flaw     {result['flaw']}\n")
        out.flush()
    out.write(f"Result: {passed} withstood, {failed} fell\n")
    return 0 if failed == 0 else 1


def run_one(trib, interp, gen):
    ptypes = trib.ptypes
    try:
        cases = []
        bounds = [gen.boundaries(t) for t in ptypes]
        if ptypes:
            n_bound = max(len(b) for b in bounds)
            for k in range(n_bound):
                cases.append([b[k % len(b)] if b else gen.random(t) for b, t in zip(bounds, ptypes)])
        else:
            n_bound = 0
        for _ in range(RANDOM_STRIKES if ptypes else 1):
            cases.append([gen.random(t) for t in ptypes])
    except CannotGenerate as e:
        return {"ok": False, "error": str(e)}
    for n, args in enumerate(cases, 1):
        env = Env(interp.globals)
        for p, v in zip(trib.params, args):
            env.define(p.name, v)
        interp.last_bane = None
        interp.depth = 0
        failure = None
        try:
            interp.exec_block(trib.body, env, new_scope=False)
        except WithstandFailed as w:
            failure = "withstand " + w.text
        except TDDeviation as d:
            failure = f"qi deviation [{d.diag.code}] {d.diag.message}"
        except (ReturnSignal, BreakSignal, ContinueSignal):
            pass
        if failure is not None:
            shown = ", ".join(f"{p.name} = {show(v, True)}" for p, v in zip(trib.params, args)) or "(none)"
            flaw = None
            if interp.last_bane is not None:
                fv = interp.last_bane.value
                flaw = show(fv)
            return {"ok": False, "strike": n, "input": shown, "failed": failure, "flaw": flaw}
    return {"ok": True, "strikes": len(cases)}
