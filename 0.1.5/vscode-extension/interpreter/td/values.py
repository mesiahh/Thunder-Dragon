"""Run-time value representations."""
from __future__ import annotations

import math


class Rune(str):
    """A single character (kept distinct from Scroll text for printing)."""


class _Wu:
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self):
        return "wu"


WU = _Wu()


class FateValue:
    __slots__ = ("ok", "value")

    def __init__(self, ok, value):
        self.ok, self.value = ok, value

    def __eq__(self, o):
        return isinstance(o, FateValue) and o.ok == self.ok and o.value == self.value

    def __hash__(self):
        return hash((self.ok, self.value))


class GradeValue:
    __slots__ = ("info", "variant", "payload")

    def __init__(self, info, variant, payload=()):
        self.info, self.variant, self.payload = info, variant, tuple(payload)

    def __eq__(self, o):
        return isinstance(o, GradeValue) and o.info is self.info and o.variant == self.variant and o.payload == self.payload

    def __hash__(self):
        return hash((id(self.info), self.variant, self.payload))


class ClanInstance:
    __slots__ = ("info", "fields")

    def __init__(self, info):
        self.info, self.fields = info, {}

    # identity equality and hashing (default object behaviour)


class ClanRef:
    def __init__(self, info): self.info = info


class GradeRef:
    def __init__(self, info): self.info = info


class TypeRefValue:
    """Array, Set, List, Ledger used as values: Array.of(...), Set.of(...)."""
    def __init__(self, name): self.name = name


class DomainValue:
    def __init__(self, name, env): self.name, self.env = name, env


class ArtValue:
    """A declared art; for clan arts, bound to an object (self_obj) when accessed through it."""
    __slots__ = ("info", "self_obj", "via_clan")

    def __init__(self, info, self_obj=None, via_clan=None):
        self.info, self.self_obj, self.via_clan = info, self_obj, via_clan


class Closure:
    __slots__ = ("node", "env")

    def __init__(self, node, env): self.node, self.env = node, env


class NativeArt:
    __slots__ = ("name", "fn", "self_obj")

    def __init__(self, name, fn, self_obj=None): self.name, self.fn, self.self_obj = name, fn, self_obj


class TDArray:
    __slots__ = ("items",)

    def __init__(self, items): self.items = items


class TDSet:
    __slots__ = ("items",)

    def __init__(self, items=()):
        self.items = dict.fromkeys(items)


UNSET = object()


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
    if isinstance(v, TDArray):
        return "Array[" + ", ".join(show(x, True) for x in v.items) + "]"
    if isinstance(v, TDSet):
        return "Set{" + ", ".join(show(x, True) for x in v.items) + "}"
    if isinstance(v, dict):
        if not v:
            return "[:]"
        return "[" + ", ".join(f"{show(k, True)}: {show(x, True)}" for k, x in v.items()) + "]"
    if isinstance(v, tuple):
        return "(" + ", ".join(show(x, True) for x in v) + ")"
    if v is WU:
        return "wu"
    if isinstance(v, FateValue):
        return ("Boon(" if v.ok else "Bane(") + show(v.value, True) + ")"
    if isinstance(v, GradeValue):
        if v.payload:
            return v.variant + "(" + ", ".join(show(x, True) for x in v.payload) + ")"
        return v.variant
    if isinstance(v, ClanInstance):
        if v.info.name == "Flaw":
            return v.fields.get("message", "Flaw")
        inner = ", ".join(f"{k}: {show(x, True)}" for k, x in v.fields.items() if x is not UNSET)
        return f"{v.info.name}{{{inner}}}"
    if isinstance(v, (ArtValue, Closure, NativeArt)):
        return "<art>"
    if isinstance(v, ClanRef):
        return f"<clan {v.info.name}>"
    return str(v)
