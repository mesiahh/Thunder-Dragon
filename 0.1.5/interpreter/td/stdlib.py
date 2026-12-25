"""Built-in declarations: the prelude (Flaw, Releasable) and the std domains."""
from __future__ import annotations

import math
import os
import random as _random
import time

from .errors import TDDeviation
from .tdtypes import (BOOL, INT, REAL, SCROLL, VOID, ArtInfo, ClanInfo, FateT, FieldInfo, Module, Named, OptT,
                    ScriptureInfo, Sym)
from .values import WU, ClanInstance, FateValue

# ---------- prelude ----------
FLAW = ClanInfo("Flaw")
for _f in ("rule", "value", "message"):
    FLAW.fields[_f] = FieldInfo(_f, "seal", SCROLL, None, "outer", False, FLAW, None)

RELEASABLE = ScriptureInfo("Releasable")
_rel = ArtInfo("release")
_rel.owner = RELEASABLE
RELEASABLE.arts["release"] = _rel

FLAW_T = Named(FLAW)


def make_flaw(rule, value, message):
    inst = ClanInstance(FLAW)
    inst.fields.update(rule=rule, value=value, message=message)
    return inst


def _art(name, params, ret, fn, owner=None):
    a = ArtInfo(name)
    a.params = [(p, t, False, None) for p, t in params]
    a.ret = ret
    a.native = fn
    a.owner = owner
    return a


# ---------- std.math ----------
def _math_module():
    m = Module("std.math", native=True)

    def dom(name, params, ret, fn):
        m.symbols[name] = Sym("art", None, info=_art(name, params, ret, fn), module=m)

    def sqrt(a, line):
        if a[0] < 0:
            raise TDDeviation("TD-D206", "the square root of a negative number is not a Real.", line)
        return math.sqrt(a[0])

    def log(a, line):
        if a[0] <= 0:
            raise TDDeviation("TD-D206", "log needs a positive number.", line)
        return math.log(a[0])

    dom("sqrt", [("x", REAL)], REAL, sqrt)
    dom("pow", [("base", REAL), ("exponent", REAL)], REAL, lambda a, l: math.pow(a[0], a[1]))
    dom("sin", [("x", REAL)], REAL, lambda a, l: math.sin(a[0]))
    dom("cos", [("x", REAL)], REAL, lambda a, l: math.cos(a[0]))
    dom("log", [("x", REAL)], REAL, log)
    dom("max", [("a", INT), ("b", INT)], INT, lambda a, l: max(a))
    dom("min", [("a", INT), ("b", INT)], INT, lambda a, l: min(a))
    for name, val in (("PI", math.pi), ("E", math.e)):
        s = Sym("dao", REAL, module=m)
        s.const_value, s.has_const = val, True
        m.symbols[name] = s
    return m


# ---------- std.random ----------
RNG = _random.Random()


def _random_module():
    m = Module("std.random", native=True)

    def roll(a, line):
        lo, hi = a
        if lo > hi:
            raise TDDeviation("TD-D206", f"roll({lo}, {hi}): the low end is above the high end.", line)
        return RNG.randint(lo, hi)

    def seed(a, line):
        RNG.seed(a[0])

    for name, params, ret, fn in (("roll", [("low", INT), ("high", INT)], INT, roll),
                                  ("chance", [], REAL, lambda a, l: RNG.random()),
                                  ("seed", [("value", INT)], VOID, seed)):
        m.symbols[name] = Sym("art", None, info=_art(name, params, ret, fn), module=m)
    return m


# ---------- std.time ----------
def _time_module():
    m = Module("std.time", native=True)
    m.symbols["now_ms"] = Sym("art", None, info=_art("now_ms", [], INT, lambda a, l: int(time.time() * 1000)), module=m)
    return m


# ---------- std.files ----------
FILE = ClanInfo("File")
FILE.native = True
FILE.scriptures = [Named(RELEASABLE)]


def _file_art(name, params, ret, fn):
    FILE.arts[name] = _art(name, params, ret, fn, FILE)


def _fh(obj, line):
    fh = obj.fields.get("_handle")
    if fh is None:
        raise TDDeviation("TD-D210", "this file has already been released.", line)
    return fh


def _read_line(obj, a, line):
    fh = _fh(obj, line)
    text = fh.readline()
    if text == "":
        return WU
    return text.rstrip("\n").rstrip("\r")


def _write_line(obj, a, line):
    _fh(obj, line).write(a[0] + "\n")


def _release(obj, a, line):
    fh = obj.fields.get("_handle")
    if fh is not None:
        fh.close()
        obj.fields["_handle"] = None


_file_art("read_line", [], OptT(SCROLL), _read_line)
_file_art("write_line", [("text", SCROLL)], VOID, _write_line)
_file_art("release", [], VOID, _release)


def _open(path, mode, line):
    try:
        fh = open(path, mode, encoding="utf-8")
    except OSError as e:
        raise TDDeviation("TD-D210", f"cannot open '{path}': {e.strerror}.", line,
                          "check the file name and folder. Use files.exists(path) first.")
    inst = ClanInstance(FILE)
    inst.fields["path"] = path
    inst.fields["_handle"] = fh
    return inst


def _files_module():
    m = Module("std.files", native=True)

    def read_all(a, line):
        try:
            with open(a[0], encoding="utf-8") as f:
                return FateValue(True, f.read())
        except OSError as e:
            return FateValue(False, make_flaw("file", a[0], f"cannot read '{a[0]}': {e.strerror}"))

    for name, params, ret, fn in (
            ("open", [("path", SCROLL)], Named(FILE), lambda a, l: _open(a[0], "r", l)),
            ("create", [("path", SCROLL)], Named(FILE), lambda a, l: _open(a[0], "w", l)),
            ("append", [("path", SCROLL)], Named(FILE), lambda a, l: _open(a[0], "a", l)),
            ("exists", [("path", SCROLL)], BOOL, lambda a, l: os.path.exists(a[0])),
            ("read_all", [("path", SCROLL)], FateT(SCROLL, FLAW_T), read_all)):
        m.symbols[name] = Sym("art", None, info=_art(name, params, ret, fn), module=m)
    m.symbols["File"] = Sym("clan", None, info=FILE, module=m)
    return m


STD_MODULES = {
    "std.math": _math_module,
    "std.random": _random_module,
    "std.time": _time_module,
    "std.files": _files_module,
}
_cache = {}


def std_module(path):
    if path not in STD_MODULES:
        return None
    if path not in _cache:
        _cache[path] = STD_MODULES[path]()
    return _cache[path]
