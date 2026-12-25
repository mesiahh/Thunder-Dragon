"""Abstract syntax tree node classes for all Thunder Dragon realms."""
from __future__ import annotations


class Node:
    line = 0
    col = 0
    end_col = 0

    def at(self, tok_or_node, end_col=None):
        self.line = tok_or_node.line
        self.col = tok_or_node.col
        self.end_col = end_col if end_col is not None else getattr(tok_or_node, "end_col", self.col + 1)
        return self


# ---------- types ----------
class TypeRef(Node):
    """name may be dotted (domain.Type). kind: 'named' | 'tuple' | 'art'. optional: T?"""
    def __init__(self, name, args=None, kind="named", optional=False, ret=None):
        self.name, self.args, self.kind, self.optional, self.ret = name, args or [], kind, optional, ret


# ---------- expressions ----------
class IntLit(Node):
    def __init__(self, value): self.value = value


class RealLit(Node):
    def __init__(self, value): self.value = value


class BoolLit(Node):
    def __init__(self, value): self.value = value


class RuneLit(Node):
    def __init__(self, value): self.value = value


class WuLit(Node):
    pass


class ScrollLit(Node):
    def __init__(self, parts): self.parts = parts


class ListLit(Node):
    def __init__(self, items): self.items = items


class LedgerLit(Node):
    def __init__(self, pairs): self.pairs = pairs   # list of (key, value)


class TupleLit(Node):
    def __init__(self, items): self.items = items


class Name(Node):
    def __init__(self, name): self.name = name


class SelfRef(Node):
    pass


class AncestorRef(Node):
    pass


class Outcome(Node):
    pass


class Former(Node):
    def __init__(self, expr): self.expr = expr


class Unary(Node):
    def __init__(self, op, operand): self.op, self.operand = op, operand


class Binary(Node):
    def __init__(self, op, left, right): self.op, self.left, self.right = op, left, right


class Range(Node):
    def __init__(self, start, stop, inclusive, step):
        self.start, self.stop, self.inclusive, self.step = start, stop, inclusive, step


class Call(Node):
    def __init__(self, callee, args, named, type_args=None):
        self.callee, self.args, self.named = callee, args, named
        self.type_args = type_args or []


class Member(Node):
    def __init__(self, obj, name, optional=False): self.obj, self.name, self.optional = obj, name, optional


class Index(Node):
    def __init__(self, obj, index): self.obj, self.index = obj, index


class Refine(Node):
    def __init__(self, expr, target): self.expr, self.target = expr, target


class Fallback(Node):
    def __init__(self, left, default): self.left, self.default = left, default


class Forge(Node):
    def __init__(self, type_ref, args, named): self.type_ref, self.args, self.named = type_ref, args, named


class Seize(Node):
    def __init__(self, expr): self.expr = expr


class ArtLit(Node):
    def __init__(self, params, ret, body): self.params, self.ret, self.body = params, ret, body


class TypeCall(Node):
    """Array<Int>(9, 0) and similar: constructor call on a generic built-in type."""
    def __init__(self, type_ref, args): self.type_ref, self.args = type_ref, args


# ---------- statements ----------
class VarDecl(Node):
    def __init__(self, kind, name, type_ref, value):
        self.kind, self.name, self.type_ref, self.value = kind, name, type_ref, value


class Assign(Node):
    def __init__(self, target, op, value): self.target, self.op, self.value = target, op, value


class ExprStmt(Node):
    def __init__(self, expr): self.expr = expr


class Sense(Node):
    def __init__(self, cond, body, otherwise): self.cond, self.body, self.otherwise = cond, body, otherwise


class Cultivate(Node):
    def __init__(self, cond, body): self.cond, self.body = cond, body


class Circulate(Node):
    def __init__(self, var, source, body): self.var, self.source, self.body = var, source, body


class Breakthrough(Node):
    pass


class Persist(Node):
    pass


class Bestow(Node):
    def __init__(self, value): self.value = value


class Deviate(Node):
    def __init__(self, message): self.message = message


class Withstand(Node):
    def __init__(self, cond, text): self.cond, self.text = cond, text


class Seclude(Node):
    def __init__(self, name, value, body): self.name, self.value, self.body = name, value, body


class Divine(Node):
    def __init__(self, subject, arms): self.subject, self.arms = subject, arms   # arms: list of Arm


class Arm(Node):
    def __init__(self, pattern, body): self.pattern, self.body = pattern, body


class Block(Node):
    def __init__(self, stmts): self.stmts = stmts


# ---------- patterns ----------
class PWild(Node):
    pass


class PLit(Node):
    def __init__(self, value): self.value = value          # python value (int, float, str, bool) or 'wu'


class PRange(Node):
    def __init__(self, lo, hi, inclusive): self.lo, self.hi, self.inclusive = lo, hi, inclusive


class PVariant(Node):
    def __init__(self, qual, name, subs): self.qual, self.name, self.subs = qual, name, subs   # qual: grade name or None


class PBind(Node):
    def __init__(self, name): self.name = name


# ---------- declarations ----------
class Param(Node):
    def __init__(self, name, type_ref, default): self.name, self.type_ref, self.default = name, type_ref, default


class Contract(Node):
    def __init__(self, kind, expr, text): self.kind, self.expr, self.text = kind, expr, text   # oath | vow | heart


class TypeParam(Node):
    def __init__(self, name, bound): self.name, self.bound = name, bound


class ArtDecl(Node):
    def __init__(self, name, params, ret, body, expr_body, tparams=None, contracts=None, mods=None):
        self.name, self.params, self.ret, self.body, self.expr_body = name, params, ret, body, expr_body
        self.tparams = tparams or []
        self.contracts = contracts or []
        self.mods = mods or set()          # outer inner secret ancestral surpass formless


class OriginDecl(Node):
    def __init__(self, params, contracts, body, mods=None):
        self.params, self.contracts, self.body, self.mods = params, contracts, body, mods or set()


class FieldDecl(Node):
    def __init__(self, kind, name, type_ref, default, mods):
        self.kind, self.name, self.type_ref, self.default, self.mods = kind, name, type_ref, default, mods


class ClanDecl(Node):
    def __init__(self, name, tparams, parent, scriptures, members, formless):
        self.name, self.tparams, self.parent, self.scriptures = name, tparams, parent, scriptures
        self.members, self.formless = members, formless


class ScriptureDecl(Node):
    def __init__(self, name, tparams, sigs): self.name, self.tparams, self.sigs = name, tparams, sigs


class GradeDecl(Node):
    def __init__(self, name, variants): self.name, self.variants = name, variants   # list of (name, params, tok)


class PillDecl(Node):
    def __init__(self, name, base, pred, text): self.name, self.base, self.pred, self.text = name, base, pred, text


class Tribulation(Node):
    def __init__(self, name, params, body): self.name, self.params, self.body = name, params, body


class Absorb(Node):
    def __init__(self, path, alias, names): self.path, self.alias, self.names = path, alias, names


class Program(Node):
    def __init__(self, realm, domain, absorbs, decls, awaken, awaken_count, items=None):
        self.realm, self.domain, self.absorbs = realm, domain, absorbs
        self.decls, self.awaken, self.awaken_count = decls, awaken, awaken_count
        self.items = items or []
