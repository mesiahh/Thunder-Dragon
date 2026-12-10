"""Abstract syntax tree node classes."""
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
    def __init__(self, name, args=None):
        self.name, self.args = name, args or []

    def __repr__(self):
        return self.name + (f"<{', '.join(map(repr, self.args))}>" if self.args else "")


# ---------- expressions ----------
class IntLit(Node):
    def __init__(self, value): self.value = value


class RealLit(Node):
    def __init__(self, value): self.value = value


class BoolLit(Node):
    def __init__(self, value): self.value = value


class RuneLit(Node):
    def __init__(self, value): self.value = value


class ScrollLit(Node):
    """parts: list of str (literal text) or expression nodes."""
    def __init__(self, parts): self.parts = parts


class ListLit(Node):
    def __init__(self, items): self.items = items


class Name(Node):
    def __init__(self, name): self.name = name


class Unary(Node):
    def __init__(self, op, operand): self.op, self.operand = op, operand


class Binary(Node):
    def __init__(self, op, left, right): self.op, self.left, self.right = op, left, right


class Range(Node):
    def __init__(self, start, stop, inclusive, step):
        self.start, self.stop, self.inclusive, self.step = start, stop, inclusive, step


class Call(Node):
    def __init__(self, callee, args, named):
        self.callee, self.args, self.named = callee, args, named   # named: list of (name, expr, tok)


class Member(Node):
    def __init__(self, obj, name): self.obj, self.name = obj, name


class Index(Node):
    def __init__(self, obj, index): self.obj, self.index = obj, index


class Refine(Node):
    def __init__(self, expr, target): self.expr, self.target = expr, target


class Fallback(Node):
    def __init__(self, left, default): self.left, self.default = left, default


# ---------- statements ----------
class VarDecl(Node):
    def __init__(self, kind, name, type_ref, value):
        self.kind, self.name, self.type_ref, self.value = kind, name, type_ref, value   # kind: seal|flow|dao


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


class Block(Node):
    def __init__(self, stmts): self.stmts = stmts


# ---------- declarations ----------
class Param(Node):
    def __init__(self, name, type_ref, default): self.name, self.type_ref, self.default = name, type_ref, default


class ArtDecl(Node):
    def __init__(self, name, params, ret, body, expr_body):
        self.name, self.params, self.ret, self.body, self.expr_body = name, params, ret, body, expr_body


class Program(Node):
    def __init__(self, realm, decls, awaken, awaken_count, items=None):
        self.realm, self.decls, self.awaken, self.awaken_count = realm, decls, awaken, awaken_count
        self.items = items or []   # REPL: ordered mix of declarations and statements
