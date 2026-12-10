"""Recursive-descent parser for the Thunder Dragon foundation realm.

Features from higher realms are recognised and rejected with a realm error (TD-R002)
so that learners get a clear message instead of a generic syntax error.
"""
from __future__ import annotations

from . import ast as A
from .errors import TDError
from .lexer import Token, tokenize
from .realms import (HIGHER_TYPES, IMPLEMENTED, REALMS, REALM_TITLES, realm_error_text, realm_of)

ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=", "%=")
CMP_OPS = ("==", "!=", "<", ">", "<=", ">=")


class Parser:
    def __init__(self, tokens: list[Token], repl: bool = False):
        self.toks = tokens
        self.i = 0
        self.repl = repl

    # ---------- helpers ----------
    def peek(self, k=0) -> Token:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> Token:
        t = self.toks[self.i]
        if t.kind != "EOF":
            self.i += 1
        return t

    def skip_newlines(self):
        while self.peek().kind == "NEWLINE":
            self.i += 1

    def error(self, code, msg, tok, mentor=None):
        raise TDError(code, msg, tok.line, tok.col, tok.end_col, mentor)

    def realm_error(self, tok, feature=None, realm=None):
        feature = feature or tok.value
        realm = realm or realm_of(feature) or "qi_gathering"
        msg, mentor = realm_error_text(feature, realm)
        raise TDError("TD-R002", msg, tok.line, tok.col, tok.end_col, mentor)

    def check_realm_kw(self, tok):
        if tok.kind == "KW" and realm_of(tok.value) != "foundation":
            self.realm_error(tok)
        if tok.kind == "IDENT" and tok.value in HIGHER_TYPES:
            self.realm_error(tok)

    def expect_op(self, op, code="TD-S001", msg=None, mentor=None):
        t = self.peek()
        if not t.is_op(op):
            self.check_realm_kw(t)
            self.error(code, msg or f"expected '{op}' here, found {describe(t)}.", t, mentor)
        return self.next()

    def expect_ident(self, what="a name"):
        t = self.peek()
        if t.kind == "IDENT":
            return self.next()
        if t.kind == "KW":
            self.error("TD-S001", f"'{t.value}' is a keyword and cannot be used as {what}.", t,
                       "choose another name, for example add a word: total_flow instead of flow.")
        self.error("TD-S001", f"expected {what}, found {describe(t)}.", t)

    def end_statement(self):
        t = self.peek()
        if t.kind == "NEWLINE":
            self.next()
            return
        if t.is_op("}") or t.kind == "EOF":
            return
        self.check_realm_kw(t)
        self.error("TD-S001", f"expected the end of the line, found {describe(t)}.", t,
                   "write one statement per line. If you meant to continue an expression, check for a "
                   "missing operator.")

    # ---------- program ----------
    def parse_program(self) -> A.Program:
        self.skip_newlines()
        realm = self.parse_realm_line()
        decls, awaken, count, items = [], None, 0, []
        while True:
            self.skip_newlines()
            t = self.peek()
            if t.kind == "EOF":
                break
            if t.is_kw("art"):
                d = self.parse_art(); decls.append(d); items.append(d)
            elif t.is_kw("dao"):
                d = self.parse_var_decl(); decls.append(d); items.append(d)
            elif t.is_kw("awaken"):
                self.next()
                count += 1
                if count > 1:
                    self.error("TD-E112", "a program has only one awaken block.", t,
                               "remove the second awaken block or move its statements into the first.")
                awaken = self.parse_block()
                awaken.at(t)
                self.end_statement()
            elif t.is_kw("realm"):
                self.error("TD-S001", "the realm line must be the first line of the file.", t,
                           "move 'realm foundation' to the top of the file.")
            elif self.repl:
                items.append(self.parse_statement())
            else:
                self.check_realm_kw(t)
                self.error("TD-S006", "statements must be inside the awaken block or an art.", t,
                           "at the top level you may only write dao constants, arts and awaken { ... }. "
                           "Move this line inside awaken.")
        prog = A.Program(realm, decls, awaken, count, items)
        if not self.repl and count == 0:
            last = self.toks[-1]
            raise TDError("TD-E112", "this program has no awaken block.", 1, 1, 2,
                          "add an entry point:  awaken { proclaim(\"Hello, World!\") }")
        return prog

    def parse_realm_line(self):
        t = self.peek()
        if not t.is_kw("realm"):
            if self.repl:
                return "foundation"
            self.error("TD-R001", "this file has no realm line.", t,
                       "without a realm line the file would use the full language (profound_heaven), which "
                       "this prototype does not implement yet. Start the file with:  realm foundation")
        self.next()
        name_tok = self.peek()
        if name_tok.kind not in ("IDENT", "KW"):
            self.error("TD-S001", "expected a realm name after 'realm'.", name_tok,
                       "write: realm foundation")
        self.next()
        name = name_tok.value
        if name not in REALMS:
            self.error("TD-R001", f"'{name}' is not a realm.", name_tok,
                       "the realms are foundation, qi_gathering, bone_tempering, profound_heaven and nine_heavens.")
        if name == "nine_heavens":
            self.error("TD-R001", "This realm has not yet opened.", name_tok,
                       "nine_heavens is reserved for future study (Proposal C). Use: realm foundation")
        if name not in IMPLEMENTED:
            self.error("TD-R001", f"the {REALM_TITLES[name]} realm is specified but not implemented yet.", name_tok,
                       "this prototype runs the Foundation realm. Use: realm foundation")
        self.end_statement()
        return name

    # ---------- declarations ----------
    def parse_art(self) -> A.ArtDecl:
        art_tok = self.next()
        name = self.expect_ident("an art name")
        if self.peek().is_op("<"):
            self.realm_error(self.peek(), "generic arts", "bone_tempering")
        self.expect_op("(", mentor="an art lists its parameters in parentheses: art greet(name: Scroll) { ... }")
        params = []
        if not self.peek().is_op(")"):
            while True:
                pt = self.expect_ident("a parameter name")
                self.expect_op(":", msg=f"parameter '{pt.value}' needs a type.",
                               mentor=f"write the type after a colon, for example  {pt.value}: Int")
                ptype = self.parse_type()
                default = None
                if self.peek().is_op("="):
                    self.next()
                    default = self.parse_expr()
                params.append(A.Param(pt.value, ptype, default).at(pt))
                if self.peek().is_op(","):
                    self.next()
                    continue
                break
        self.expect_op(")")
        ret = None
        if self.peek().is_op("->"):
            self.next()
            ret = self.parse_type()
        t = self.peek()
        self.check_realm_kw(t)   # oath / vow
        body = expr_body = None
        if t.is_op("=>"):
            self.next()
            expr_body = self.parse_expr()
            self.end_statement()
        else:
            body = self.parse_block()
            self.end_statement()
        return A.ArtDecl(name.value, params, ret, body, expr_body).at(name)

    def parse_type(self) -> A.TypeRef:
        t = self.peek()
        if t.is_kw("art"):
            self.realm_error(t, "art types", "profound_heaven")
        if t.kind != "IDENT":
            self.check_realm_kw(t)
            self.error("TD-S001", f"expected a type, found {describe(t)}.", t,
                       "foundation types are Int, Real, Bool, Rune, Scroll and List<T>.")
        if t.value in HIGHER_TYPES:
            self.realm_error(t)
        self.next()
        tr = A.TypeRef(t.value).at(t)
        if self.peek().is_op("<"):
            self.next()
            tr.args.append(self.parse_type())
            while self.peek().is_op(","):
                self.next()
                tr.args.append(self.parse_type())
            self.expect_op(">", mentor="close the type with '>', for example List<Int>")
        if self.peek().is_op("?"):
            self.realm_error(self.peek(), "optional types (T?)", "qi_gathering")
        return tr

    def parse_var_decl(self) -> A.VarDecl:
        kt = self.next()
        name = self.expect_ident("a variable name")
        tref = None
        if self.peek().is_op(":"):
            self.next()
            tref = self.parse_type()
        if not self.peek().is_op("="):
            self.error("TD-S001", f"'{name.value}' needs a starting value.", self.peek(),
                       f"every variable starts with a value, for example  {kt.value} {name.value} = 0")
        self.next()
        value = self.parse_expr()
        self.end_statement()
        return A.VarDecl(kt.value, name.value, tref, value).at(name)

    # ---------- statements ----------
    def parse_block(self) -> A.Block:
        open_tok = self.peek()
        if not open_tok.is_op("{"):
            self.check_realm_kw(open_tok)
            self.error("TD-S002", f"expected '{{' to start a block, found {describe(open_tok)}.", open_tok,
                       "every body needs braces, even a single line:  sense (x > 0) { proclaim(x) }")
        self.next()
        stmts = []
        self.skip_newlines()
        while not self.peek().is_op("}"):
            if self.peek().kind == "EOF":
                self.error("TD-S002", "this block is never closed.", open_tok,
                           "add a closing brace } for this block.")
            stmts.append(self.parse_statement())
            self.skip_newlines()
        self.next()
        return A.Block(stmts).at(open_tok)

    def parse_statement(self):
        t = self.peek()
        if t.kind == "KW":
            v = t.value
            if v in ("seal", "flow", "dao"):
                return self.parse_var_decl()
            if v == "sense":
                s = self.parse_sense(); self.end_statement(); return s
            if v == "cultivate":
                self.next()
                cond = self.parse_condition("cultivate")
                body = self.parse_block()
                self.end_statement()
                return A.Cultivate(cond, body).at(t)
            if v == "circulate":
                return self.parse_circulate()
            if v in ("breakthrough", "persist"):
                self.next(); self.end_statement()
                return (A.Breakthrough() if v == "breakthrough" else A.Persist()).at(t)
            if v == "bestow":
                self.next()
                value = None
                if not (self.peek().kind in ("NEWLINE", "EOF") or self.peek().is_op("}")):
                    value = self.parse_expr()
                self.end_statement()
                return A.Bestow(value).at(t)
            if v == "art":
                self.error("TD-S001", "arts are declared at the top level, not inside a block.", t,
                           "move this art outside awaken (and outside other arts).")
            if v in ("awaken", "realm"):
                self.error("TD-S001", f"'{v}' cannot appear inside a block.", t)
            if v == "otherwise":
                self.error("TD-S001", "'otherwise' must follow the closing brace of a sense block.", t,
                           "write:  sense (x > 0) { ... } otherwise { ... }")
            self.check_realm_kw(t)
        expr = self.parse_expr()
        nt = self.peek()
        if nt.kind == "OP" and nt.value in ASSIGN_OPS:
            if not isinstance(expr, (A.Name, A.Index)):
                self.error("TD-S001", "you can only assign to a variable or a list element.", nt)
            self.next()
            value = self.parse_expr()
            self.end_statement()
            return A.Assign(expr, nt.value, value).at(expr, expr.end_col)
        self.end_statement()
        return A.ExprStmt(expr).at(expr, expr.end_col)

    def parse_condition(self, kw):
        t = self.peek()
        if not t.is_op("("):
            self.error("TD-S002", f"the condition of '{kw}' needs parentheses.", t,
                       f"write:  {kw} (condition) {{ ... }}")
        self.next()
        cond = self.parse_expr()
        self.expect_op(")", "TD-S002", mentor=f"close the condition of '{kw}' with ')'.")
        return cond

    def parse_sense(self) -> A.Sense:
        t = self.next()
        cond = self.parse_condition("sense")
        body = self.parse_block()
        save = self.i
        self.skip_newlines()
        other = None
        if self.peek().is_kw("otherwise"):
            self.next()
            if self.peek().is_kw("sense"):
                other = self.parse_sense()
            else:
                other = self.parse_block()
        else:
            self.i = save
        return A.Sense(cond, body, other).at(t)

    def parse_circulate(self) -> A.Circulate:
        t = self.next()
        var = self.expect_ident("a loop variable name")
        nt = self.peek()
        if not nt.is_kw("through"):
            mentor = "write:  circulate i through 1 to 5 { ... }"
            if nt.kind == "IDENT" and nt.value == "in":
                mentor = "Thunder Dragon uses 'through' instead of 'in':  circulate i through 1 to 5 { ... }"
            self.error("TD-S001", f"expected 'through' after '{var.value}'.", nt, mentor)
        self.next()
        source = self.parse_expr()
        body = self.parse_block()
        self.end_statement()
        return A.Circulate(var.value, source, body).at(var)

    # ---------- expressions ----------
    def parse_expr(self):
        return self.parse_fallback()

    def parse_fallback(self):
        left = self.parse_flow()
        if self.peek().is_kw("otherwise"):
            t = self.next()
            right = self.parse_fallback()
            return A.Fallback(left, right).at(t)
        return left

    def parse_flow(self):
        left = self.parse_or()
        if self.peek().is_op("~>"):
            self.realm_error(self.peek(), "~> (flow arrow)", "profound_heaven")
        return left

    def parse_or(self):
        left = self.parse_and()
        while self.peek().is_kw("or"):
            t = self.next()
            left = A.Binary("or", left, self.parse_and()).at(t)
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.peek().is_kw("and"):
            t = self.next()
            left = A.Binary("and", left, self.parse_not()).at(t)
        return left

    def parse_not(self):
        if self.peek().is_kw("not"):
            t = self.next()
            return A.Unary("not", self.parse_not()).at(t)
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_range()
        t = self.peek()
        if t.kind == "OP" and t.value in CMP_OPS:
            self.next()
            right = self.parse_range()
            node = A.Binary(t.value, left, right).at(t)
            t2 = self.peek()
            if t2.kind == "OP" and t2.value in CMP_OPS:
                self.error("TD-E114", "comparisons cannot be chained.", t2,
                           "write two comparisons joined by and, for example:  a < b and b < c")
            return node
        return left

    def parse_range(self):
        left = self.parse_additive()
        t = self.peek()
        if t.is_kw("to", "until"):
            self.next()
            stop = self.parse_additive()
            step = None
            if self.peek().is_kw("by"):
                self.next()
                step = self.parse_additive()
            return A.Range(left, stop, t.value == "to", step).at(t)
        return left

    def parse_additive(self):
        left = self.parse_term()
        while self.peek().is_op("+", "-"):
            t = self.next()
            left = A.Binary(t.value, left, self.parse_term()).at(t)
        return left

    def parse_term(self):
        left = self.parse_power()
        while self.peek().is_op("*", "/", "%"):
            t = self.next()
            left = A.Binary(t.value, left, self.parse_power()).at(t)
        return left

    def parse_power(self):
        base = self.parse_unary()
        if self.peek().is_op("**"):
            t = self.next()
            return A.Binary("**", base, self.parse_power()).at(t)
        return base

    def parse_unary(self):
        if self.peek().is_op("-"):
            t = self.next()
            return A.Unary("-", self.parse_unary()).at(t)
        return self.parse_prefix()

    def parse_prefix(self):
        t = self.peek()
        if t.is_kw("refine"):
            self.next()
            expr = self.parse_expr()
            if not self.peek().is_kw("into"):
                self.error("TD-S001", "refine needs 'into' and a type.", self.peek(),
                           "write:  refine text into Int otherwise 0")
            self.next()
            target = self.parse_type()
            return A.Refine(expr, target).at(t)
        if t.is_kw("forge", "seize"):
            self.realm_error(t)
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_primary()
        while True:
            t = self.peek()
            if t.is_op("("):
                self.next()
                args, named = [], []
                if not self.peek().is_op(")"):
                    while True:
                        if self.peek().kind == "IDENT" and self.peek(1).is_op("="):
                            nt = self.next(); self.next()
                            named.append((nt.value, self.parse_expr(), nt))
                        else:
                            if named:
                                self.error("TD-E107", "positional arguments must come before named ones.",
                                           self.peek())
                            args.append(self.parse_expr())
                        if self.peek().is_op(","):
                            self.next()
                            continue
                        break
                close = self.expect_op(")", mentor="close the argument list with ')'.")
                node = A.Call(node, args, named).at(node, close.end_col)
            elif t.is_op("["):
                self.next()
                idx = self.parse_expr()
                close = self.expect_op("]")
                node = A.Index(node, idx).at(node, close.end_col)
            elif t.is_op("."):
                self.next()
                nt = self.peek()
                if nt.kind not in ("IDENT", "KW"):
                    self.error("TD-S001", "expected a property or art name after '.'.", nt)
                self.next()
                node = A.Member(node, nt.value).at(nt)
            elif t.is_op("?."):
                self.realm_error(t, "?. (optional chaining)", "qi_gathering")
            else:
                return node

    def parse_primary(self):
        t = self.peek()
        k = t.kind
        if k == "INT":
            self.next(); return A.IntLit(t.value).at(t)
        if k == "REAL":
            self.next(); return A.RealLit(t.value).at(t)
        if k == "RUNE":
            self.next(); return A.RuneLit(t.value).at(t)
        if k == "STRING":
            self.next()
            parts = []
            for p in t.value:
                if p.is_expr:
                    sub = tokenize(p.text, p.line - 1, p.col - 1)
                    sp = Parser(sub)
                    e = sp.parse_expr()
                    sp.skip_newlines()
                    if sp.peek().kind != "EOF":
                        bad = sp.peek()
                        self.error("TD-S001", f"unexpected {describe(bad)} inside {{ }}.", bad)
                    parts.append(e)
                else:
                    parts.append(p.text)
            return A.ScrollLit(parts).at(t)
        if t.is_kw("yang", "yin"):
            self.next(); return A.BoolLit(t.value == "yang").at(t)
        if k == "IDENT":
            if t.value in HIGHER_TYPES:
                self.realm_error(t)
            self.next(); return A.Name(t.value).at(t)
        if t.is_op("("):
            self.next()
            e = self.parse_expr()
            if self.peek().is_op(","):
                self.realm_error(self.peek(), "tuples", "qi_gathering")
            self.expect_op(")", mentor="close the parenthesis.")
            return e
        if t.is_op("["):
            self.next()
            items = []
            if self.peek().is_op(":"):
                self.realm_error(self.peek(), "Ledger literals", "qi_gathering")
            if not self.peek().is_op("]"):
                while True:
                    items.append(self.parse_expr())
                    if self.peek().is_op(":"):
                        self.realm_error(self.peek(), "Ledger literals", "qi_gathering")
                    if self.peek().is_op(","):
                        self.next()
                        if self.peek().is_op("]"):
                            break
                        continue
                    break
            self.expect_op("]", mentor="close the list with ']'.")
            return A.ListLit(items).at(t)
        if t.is_op("_"):
            self.realm_error(t, "_ (wildcard)", "qi_gathering")
        if k == "KW":
            if t.is_kw("art"):
                self.realm_error(t, "anonymous arts", "profound_heaven")
            self.check_realm_kw(t)
        self.error("TD-S001", f"expected a value, found {describe(t)}.", t,
                   "a value can be a number, text, yang/yin, a variable, or a call like proclaim(...).")


def describe(t: Token) -> str:
    if t.kind == "NEWLINE":
        return "the end of the line"
    if t.kind == "EOF":
        return "the end of the file"
    if t.kind == "STRING":
        return "text"
    if t.kind in ("INT", "REAL"):
        return f"the number {t.value}"
    if t.kind == "KW":
        return f"keyword '{t.value}'"
    return f"'{t.value}'"


def parse(src: str, repl: bool = False) -> A.Program:
    return Parser(tokenize(src), repl).parse_program()
