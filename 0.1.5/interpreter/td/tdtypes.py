"""Static types and declaration records used by the checker and the interpreter."""
from __future__ import annotations

import math

INF = math.inf


class Ty:
    def key(self):
        raise NotImplementedError

    def __eq__(self, other):
        return isinstance(other, Ty) and self.key() == other.key()

    def __hash__(self):
        return hash(self.key())

    def __repr__(self):
        return str(self)


class Prim(Ty):
    def __init__(self, name): self.name = name
    def key(self): return ("P", self.name)
    def __str__(self): return {"?": "unknown", "Nothing": "wu"}.get(self.name, self.name)


INT, REAL, BOOL, RUNE, SCROLL = Prim("Int"), Prim("Real"), Prim("Bool"), Prim("Rune"), Prim("Scroll")
VOID, RANGE, ERR, NOTHING = Prim("Void"), Prim("Range"), Prim("?"), Prim("Nothing")
PRIMS = {"Int": INT, "Real": REAL, "Bool": BOOL, "Rune": RUNE, "Scroll": SCROLL}


class Gen(Ty):
    """Built-in generic types: List, Array, Ledger, Set, Fate, Opt, Tuple, EmptyList, EmptyLedger."""
    def __init__(self, name, args): self.name, self.args = name, tuple(args)
    def key(self): return ("G", self.name, self.args)

    def __str__(self):
        if self.name == "Opt":
            return f"{self.args[0]}?"
        if self.name == "Tuple":
            return "(" + ", ".join(map(str, self.args)) + ")"
        if self.name == "EmptyList":
            return "List<?>"
        if self.name == "EmptyLedger":
            return "Ledger<?, ?>"
        return f"{self.name}<{', '.join(map(str, self.args))}>"


def ListT(t): return Gen("List", (t,))
def ArrayT(t): return Gen("Array", (t,))
def SetT(t): return Gen("Set", (t,))
def LedgerT(k, v): return Gen("Ledger", (k, v))
def FateT(t, e): return Gen("Fate", (t, e))
def TupleT(ts): return Gen("Tuple", tuple(ts))


def OptT(t):
    if isinstance(t, Gen) and t.name == "Opt":
        return t
    return Gen("Opt", (t,))


EMPTY_LIST = Gen("EmptyList", ())
EMPTY_LEDGER = Gen("EmptyLedger", ())


def is_gen(t, *names):
    return isinstance(t, Gen) and (not names or t.name in names)


class ArtT(Ty):
    def __init__(self, params, ret): self.params, self.ret = tuple(params), ret
    def key(self): return ("A", self.params, self.ret)

    def __str__(self):
        r = "" if self.ret == VOID else f" -> {self.ret}"
        return f"art ({', '.join(map(str, self.params))}){r}"


class Named(Ty):
    """A user-declared type: clan, grade, scripture or pill (info.kind)."""
    def __init__(self, info, args=()): self.info, self.args = info, tuple(args)
    def key(self): return ("N", id(self.info), self.args)

    def __str__(self):
        return self.info.name + (f"<{', '.join(map(str, self.args))}>" if self.args else "")


class TVar(Ty):
    def __init__(self, name, owner, bound=None): self.name, self.owner, self.bound = name, owner, bound
    def key(self): return ("V", self.name, self.owner)
    def __str__(self): return self.name


class RefT(Ty):
    """The type of a name that refers to a declaration rather than a value: a clan, grade or domain."""
    def __init__(self, kind, target): self.kind, self.target = kind, target
    def key(self): return ("R", self.kind, id(self.target))
    def __str__(self): return f"{self.kind} {getattr(self.target, 'name', '')}"


def is_kind(t, kind):
    return isinstance(t, Named) and t.info.kind == kind


def strip_pill(t):
    while is_kind(t, "pill"):
        t = t.info.base
    return t


def an(t):
    n = str(t)
    return ("an " if n[:1] in "AEIOU" else "a ") + n


# ---------- declaration records ----------
class Module:
    def __init__(self, name, path=None, native=False):
        self.name, self.path, self.native = name, path, native
        self.symbols = {}      # exported name -> Sym
        self.program = None


class Sym:
    def __init__(self, kind, type_, node=None, info=None, module=None):
        self.kind, self.type, self.node, self.info, self.module = kind, type_, node, info, module
        self.decl_text = ""
        self.const_value = None
        self.has_const = False


class ArtInfo:
    kind = "art"

    def __init__(self, name, decl=None, module=None):
        self.name, self.decl, self.module = name, decl, module
        self.params = []        # (name, Ty, has_default, default_node)
        self.ret = VOID
        self.tparams = []       # TVar list
        self.owner = None       # ClanInfo / ScriptureInfo or None
        self.access = "outer"
        self.ancestral = False
        self.formless = False
        self.surpass = False
        self.native = None      # python callable for std arts
        self.contracts = []

    def art_type(self):
        return ArtT([p[1] for p in self.params], self.ret)


class FieldInfo:
    def __init__(self, name, kind, ty, default, access, ancestral, owner, node):
        self.name, self.kind, self.type, self.default = name, kind, ty, default
        self.access, self.ancestral, self.owner, self.node = access, ancestral, owner, node


class ClanInfo:
    kind = "clan"

    def __init__(self, name, decl=None, module=None):
        self.name, self.decl, self.module = name, decl, module
        self.tparams = []
        self.parent = None          # Named or None
        self.scriptures = []        # Named list
        self.fields = {}            # name -> FieldInfo (own only)
        self.arts = {}              # name -> ArtInfo (own only)
        self.origin = None          # ArtInfo for an explicit origin
        self.formless = False
        self.hearts = []            # Contract nodes
        self.native = False
        self.static_values = {}     # runtime values of ancestral fields


class ScriptureInfo:
    kind = "scripture"

    def __init__(self, name, decl=None, module=None):
        self.name, self.decl, self.module = name, decl, module
        self.tparams = []
        self.arts = {}


class GradeInfo:
    kind = "grade"

    def __init__(self, name, decl=None, module=None):
        self.name, self.decl, self.module = name, decl, module
        self.variants = {}          # name -> list of (pname, Ty)
        self.order = []


class PillInfo:
    kind = "pill"

    def __init__(self, name, decl=None, module=None):
        self.name, self.decl, self.module = name, decl, module
        self.base = ERR
        self.pred = None
        self.text = ""
        self.lo, self.hi = -INF, INF
        self.lo_strict = self.hi_strict = False
        self.exact = False          # bounds capture the whole rule (own rule and all base pills)

    def root(self):
        return strip_pill(self.base)

    def chain(self):
        """Pills from the innermost base outward, ending with this one."""
        out = []
        t = Named(self)
        while is_kind(t, "pill"):
            out.append(t.info)
            t = t.info.base
        return list(reversed(out))
