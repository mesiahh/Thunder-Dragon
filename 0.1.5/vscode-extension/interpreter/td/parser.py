"""Recursive-descent parser for Thunder Dragon (all implemented realms).

The realm line sets which features a file may use. A feature from a higher realm is reported
with TD-R002 (naming the realm it belongs to) instead of a generic syntax error.
"""
from __future__ import annotations

from . import ast as A
from .errors import TDError
from .lexer import Token, tokenize
from .realms import HIGHER_TYPES, IMPLEMENTED, REALMS, REALM_TITLES, realm_error_text, realm_of

ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=", "%=")
CMP_OPS = ("==", "!=", "<", ">", "<=", ">=")
MODIFIERS = ("outer", "inner", "secret", "ancestral", "surpass", "formless")
GENERIC_BUILTINS = ("Array", "List", "Ledger", "Set")
DEFAULT_REALM = "profound_heaven"


class Parser:
    def __init__(self, tokens: list[Token], src: str = "", repl: bool = False, realm: str | None = None):
        self.toks = tokens
        self.i = 0
        self.repl = repl
        self.src_lines = src.split("\n")
        self.realm = realm or ("foundation" if repl else DEFAULT_REALM)
        self.level = REALMS.index(self.realm)

    # ---------- helpers ----------
    def peek(self, k=0) -> Token:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> Token:
        t = self.toks[self.i]
        if t.kind != "EOF":
            self.i += 1
        return t

    def prev(self) -> Token:
        return self.toks[max(0, self.i - 1)]

    def skip_newlines(self):
        while self.peek().kind == "NEWLINE":
            self.i += 1

    def error(self, code, msg, tok, mentor=None):
        raise TDError(code, msg, tok.line, tok.col, tok.end_col, mentor)

    def gate(self, tok, feature, realm):
        if self.level < REALMS.index(realm):
            msg, mentor = realm_error_text(feature, realm, self.realm)
            raise TDError("TD-R002", msg, tok.line, tok.col, tok.end_col, mentor)

    def check_realm_kw(self, tok):
        if tok.kind == "KW":
            r = realm_of(tok.value)
            if r and REALMS.index(r) > self.level:
                self.gate(tok, tok.value, r)
        if tok.kind == "IDENT" and tok.value in HIGHER_TYPES:
            self.gate(tok, tok.value, HIGHER_TYPES[tok.value])

    def text_from(self, start: Token) -> str:
        end = self.prev()
        if start.line == end.line and 1 <= start.line <= len(self.src_lines):
            return self.src_lines[start.line - 1][start.col - 1:end.end_col - 1].strip()
        parts = []
        for ln in range(start.line, end.line + 1):
            if 1 <= ln <= len(self.src_lines):
                s = self.src_lines[ln - 1]
                if ln == start.line:
                    s = s[start.col - 1:]
                if ln == end.line:
                    s = s[:end.end_col - 1] if ln != start.line else s[:end.end_col - start.col]
                parts.append(s.strip())
        return " ".join(parts)

    def expect_op(self, op, code="TD-S001", msg=None, mentor=None):
        t = self.peek()
        if not t.is_op(op):
            self.check_realm_kw(t)
            self.error(code, msg or f"expected '{op}' here, found {describe(t)}.", t, mentor)
        return self.next()

    def expect_kw(self, kw, mentor=None):
        t = self.peek()
        if not t.is_kw(kw):
            self.error("TD-S001", f"expected '{kw}' here, found {describe(t)}.", t, mentor)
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
        self.parse_realm_line()
        self.skip_newlines()
        domain = None
        absorbs = []
        if self.peek().is_kw("domain"):
            t = self.next()
            self.gate(t, "domain", "qi_gathering")
            domain = self.parse_qual_name()
            self.end_statement()
            self.skip_newlines()
        while self.peek().is_kw("absorb"):
            absorbs.append(self.parse_absorb())
            self.skip_newlines()
        decls, awaken, count, items = [], None, 0, []
        while True:
            self.skip_newlines()
            t = self.peek()
            if t.kind == "EOF":
                break
            if t.is_kw("awaken"):
                self.next()
                count += 1
                if count > 1:
                    self.error("TD-E112", "a program has only one awaken block.", t,
                               "remove the second awaken block or move its statements into the first.")
                awaken = self.parse_block()
                awaken.at(t)
                self.end_statement()
                continue
            if t.is_kw("realm"):
                self.error("TD-S001", "the realm line must be the first line of the file.", t,
                           "move the realm line to the top of the file.")
            if t.is_kw("domain", "absorb"):
                self.error("TD-S001", f"'{t.value}' lines must come right after the realm line.", t)
            d = self.try_parse_decl()
            if d is not None:
                decls.append(d)
                items.append(d)
            elif self.repl:
                items.append(self.parse_statement())
            else:
                self.check_realm_kw(t)
                self.error("TD-S006", "statements must be inside the awaken block or an art.", t,
                           "at the top level you may only write declarations (dao, art, clan, pill, ...) and "
                           "awaken { ... }. Move this line inside awaken.")
        prog = A.Program(self.realm, domain, absorbs, decls, awaken, count, items)
        return prog

    def parse_realm_line(self):
        t = self.peek()
        if not t.is_kw("realm"):
            return
        self.next()
        name_tok = self.peek()
        if name_tok.kind not in ("IDENT", "KW"):
            self.error("TD-S001", "expected a realm name after 'realm'.", name_tok, "write: realm foundation")
        self.next()
        name = name_tok.value
        if name not in REALMS:
            self.error("TD-R001", f"'{name}' is not a realm.", name_tok,
                       "the realms are foundation, qi_gathering, bone_tempering, profound_heaven and nine_heavens.")
        if name not in IMPLEMENTED:
            self.error("TD-R001", "This realm has not yet opened.", name_tok,
                       "nine_heavens is reserved for future study (Proposal C). The highest open realm is "
                       "profound_heaven.")
        self.realm = name
        self.level = REALMS.index(name)
        self.end_statement()

    def parse_qual_name(self):
        parts = [self.expect_ident("a name").value]
        while self.peek().is_op("."):
            self.next()
            parts.append(self.expect_ident("a name").value)
        return ".".join(parts)

    def parse_absorb(self):
        t = self.next()
        self.gate(t, "absorb", "qi_gathering")
        path = self.parse_qual_name()
        alias, names = None, None
        if self.peek().is_kw("as"):
            self.next()
            alias = self.expect_ident("an alias").value
        elif self.peek().is_op("{"):
            self.next()
            names = []
            while True:
                self.skip_newlines()
                nt = self.peek()
                if nt.kind not in ("IDENT",):
                    self.error("TD-S001", "expected a name to absorb.", nt)
                names.append((self.next().value, nt))
                self.skip_newlines()
                if self.peek().is_op(","):
                    self.next()
                    continue
                break
            self.expect_op("}")
        self.end_statement()
        return A.Absorb(path, alias, names).at(t)

    def parse_mods(self):
        mods, toks = set(), {}
        while self.peek().kind == "KW" and self.peek().value in MODIFIERS:
            t = self.next()
            r = realm_of(t.value)
            self.gate(t, t.value, r)
            if t.value in mods:
                self.error("TD-S001", f"'{t.value}' is written twice.", t)
            mods.add(t.value)
            toks[t.value] = t
        if len(mods & {"outer", "inner", "secret"}) > 1:
            self.error("TD-S001", "choose only one of outer, inner and secret.", self.prev())
        return mods

    def try_parse_decl(self):
        start = self.i
        t = self.peek()
        mods = self.parse_mods() if t.kind == "KW" and t.value in MODIFIERS else set()
        t = self.peek()
        if t.is_kw("art"):
            d = self.parse_art(mods)
            return d
        if t.is_kw("dao"):
            return self.parse_var_decl()
        if t.is_kw("clan"):
            return self.parse_clan(mods)
        if mods:
            self.error("TD-S001", f"expected art or clan after the modifier, found {describe(t)}.", t)
        if t.is_kw("pill"):
            return self.parse_pill()
        if t.is_kw("grade"):
            return self.parse_grade()
        if t.is_kw("scripture"):
            return self.parse_scripture()
        if t.is_kw("tribulation"):
            return self.parse_tribulation()
        self.i = start
        return None

    # ---------- declarations ----------
    def parse_tparams(self):
        tps = []
        if self.peek().is_op("<"):
            self.gate(self.peek(), "generic type parameters", "bone_tempering")
            self.next()
            while True:
                nt = self.expect_ident("a type parameter name")
                bound = None
                if self.peek().is_kw("comprehends"):
                    self.next()
                    bound = self.parse_type()
                tps.append(A.TypeParam(nt.value, bound).at(nt))
                if self.peek().is_op(","):
                    self.next()
                    continue
                break
            self.expect_op(">", mentor="close the type parameters with '>'.")
        return tps

    def parse_params(self, what="an art"):
        self.expect_op("(", mentor=f"{what} lists its parameters in parentheses: art greet(name: Scroll) {{ ... }}")
        params = []
        self.skip_newlines()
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
                    self.skip_newlines()
                    continue
                break
        self.expect_op(")")
        return params

    def parse_contracts(self, allowed=("oath", "vow")):
        contracts = []
        while True:
            save = self.i
            self.skip_newlines()
            t = self.peek()
            if t.kind == "KW" and t.value in allowed:
                self.gate(t, t.value, "profound_heaven")
                self.next()
                start = self.peek()
                expr = self.parse_expr()
                contracts.append(A.Contract(t.value, expr, self.text_from(start)).at(t))
                self.end_statement()
                continue
            if t.is_op("{") or t.is_op("=>"):
                return contracts, True
            self.i = save
            return contracts, False

    def parse_art(self, mods=None, sig_only=False):
        art_tok = self.next()
        name = self.expect_ident("an art name")
        tparams = self.parse_tparams()
        params = self.parse_params()
        ret = None
        if self.peek().is_op("->"):
            self.next()
            ret = self.parse_type()
        if sig_only:
            self.end_statement()
            return A.ArtDecl(name.value, params, ret, None, None, tparams, [], mods or set()).at(name)
        contracts, has_body = self.parse_contracts()
        body = expr_body = None
        t = self.peek()
        if t.is_op("=>"):
            self.next()
            expr_body = self.parse_expr()
            self.end_statement()
        elif t.is_op("{"):
            body = self.parse_block()
            self.end_statement()
        else:
            self.check_realm_kw(t)
            if not (mods and "formless" in mods):
                self.error("TD-S002", f"art '{name.value}' needs a body.", t,
                           "give it a body in braces { ... }, or => expression. Only formless arts have no body.")
            self.end_statement()
        return A.ArtDecl(name.value, params, ret, body, expr_body, tparams, contracts, mods or set()).at(name)

    def parse_clan(self, mods):
        t = self.next()
        self.gate(t, "clan", "bone_tempering")
        name = self.expect_ident("a clan name")
        tparams = self.parse_tparams()
        parent, scriptures = None, []
        if self.peek().is_kw("descends"):
            self.next()
            parent = self.parse_type()
        if self.peek().is_kw("comprehends"):
            self.next()
            scriptures.append(self.parse_type())
            while self.peek().is_op(","):
                self.next()
                scriptures.append(self.parse_type())
        self.skip_newlines()
        self.expect_op("{", "TD-S002", mentor="a clan's members go inside braces { ... }")
        members = []
        while True:
            self.skip_newlines()
            mt = self.peek()
            if mt.is_op("}"):
                self.next()
                break
            if mt.kind == "EOF":
                self.error("TD-S002", f"clan '{name.value}' is never closed.", t, "add a closing brace }.")
            mm = self.parse_mods()
            mt = self.peek()
            if mt.is_kw("seal", "flow"):
                kt = self.next()
                fn = self.expect_ident("a field name")
                self.expect_op(":", msg=f"field '{fn.value}' needs a type.",
                               mentor=f"write for example:  {kt.value} {fn.value}: Int")
                ftype = self.parse_type()
                default = None
                if self.peek().is_op("="):
                    self.next()
                    default = self.parse_expr()
                self.end_statement()
                members.append(A.FieldDecl(kt.value, fn.value, ftype, default, mm).at(fn))
            elif mt.is_kw("origin"):
                ot = self.next()
                params = self.parse_params("an origin")
                contracts, _ = self.parse_contracts(("oath",))
                self.skip_newlines()
                body = self.parse_block()
                self.end_statement()
                members.append(A.OriginDecl(params, contracts, body, mm).at(ot))
            elif mt.is_kw("art"):
                members.append(self.parse_art(mm))
            elif mt.is_kw("heart"):
                self.gate(mt, "heart", "profound_heaven")
                self.next()
                start = self.peek()
                expr = self.parse_expr()
                members.append(A.Contract("heart", expr, self.text_from(start)).at(mt))
                self.end_statement()
            else:
                self.check_realm_kw(mt)
                self.error("TD-S001", f"expected a field, origin, art or heart inside clan '{name.value}', "
                                      f"found {describe(mt)}.", mt)
        self.end_statement()
        return A.ClanDecl(name.value, tparams, parent, scriptures, members, "formless" in mods).at(name)

    def parse_scripture(self):
        t = self.next()
        self.gate(t, "scripture", "bone_tempering")
        name = self.expect_ident("a scripture name")
        tparams = self.parse_tparams()
        self.skip_newlines()
        self.expect_op("{", "TD-S002")
        sigs = []
        while True:
            self.skip_newlines()
            st = self.peek()
            if st.is_op("}"):
                self.next()
                break
            if not st.is_kw("art"):
                self.error("TD-S001", "a scripture contains only art signatures.", st,
                           "write for example:  art describe() -> Scroll")
            sigs.append(self.parse_art(sig_only=True))
        self.end_statement()
        return A.ScriptureDecl(name.value, tparams, sigs).at(name)

    def parse_grade(self):
        t = self.next()
        self.gate(t, "grade", "qi_gathering")
        name = self.expect_ident("a grade name")
        self.skip_newlines()
        self.expect_op("{", "TD-S002")
        variants = []
        while True:
            self.skip_newlines()
            vt = self.peek()
            if vt.is_op("}"):
                self.next()
                break
            vn = self.expect_ident("a grade variant name")
            params = []
            if self.peek().is_op("("):
                params = self.parse_params("a grade variant")
            variants.append((vn.value, params, vn))
            self.skip_newlines()
            if self.peek().is_op(","):
                self.next()
        if not variants:
            self.error("TD-S001", f"grade '{name.value}' needs at least one variant.", name)
        self.end_statement()
        return A.GradeDecl(name.value, variants).at(name)

    def parse_pill(self):
        t = self.next()
        self.gate(t, "pill", "profound_heaven")
        name = self.expect_ident("a pill name")
        self.expect_op(":", msg=f"pill '{name.value}' needs a base type.",
                       mentor=f"write for example:  pill {name.value}: Int where it >= 0")
        base = self.parse_type()
        self.expect_kw("where", mentor=f"a pill states its rule:  pill {name.value}: Int where it >= 0")
        start = self.peek()
        pred = self.parse_expr()
        text = self.text_from(start)
        self.end_statement()
        return A.PillDecl(name.value, base, pred, text).at(name)

    def parse_tribulation(self):
        t = self.next()
        self.gate(t, "tribulation", "profound_heaven")
        st = self.peek()
        if st.kind != "STRING" or any(p.is_expr for p in st.value):
            self.error("TD-S001", "a tribulation needs a plain text name.", st,
                       'write for example:  tribulation "stock never goes negative" { ... }')
        self.next()
        tname = "".join(p.text for p in st.value)
        params = []
        if self.peek().is_kw("for"):
            self.next()
            while True:
                pt = self.expect_ident("an input name")
                self.expect_op(":", msg=f"input '{pt.value}' needs a type.")
                params.append(A.Param(pt.value, self.parse_type(), None).at(pt))
                if self.peek().is_op(","):
                    self.next()
                    continue
                break
        self.skip_newlines()
        body = self.parse_block()
        self.end_statement()
        return A.Tribulation(tname, params, body).at(t)

    def parse_type(self) -> A.TypeRef:
        t = self.peek()
        if t.is_kw("art"):
            self.gate(t, "art types", "profound_heaven")
            self.next()
            self.expect_op("(")
            args = []
            if not self.peek().is_op(")"):
                args.append(self.parse_type())
                while self.peek().is_op(","):
                    self.next()
                    args.append(self.parse_type())
            self.expect_op(")")
            ret = None
            if self.peek().is_op("->"):
                self.next()
                ret = self.parse_type()
            tr = A.TypeRef("art", args, "art", ret=ret).at(t)
        elif t.is_op("("):
            self.gate(t, "tuple types", "qi_gathering")
            self.next()
            items = [self.parse_type()]
            while self.peek().is_op(","):
                self.next()
                items.append(self.parse_type())
            self.expect_op(")")
            if len(items) < 2:
                self.error("TD-S001", "a tuple type needs at least two types.", t)
            tr = A.TypeRef("tuple", items, "tuple").at(t)
        else:
            if t.kind != "IDENT":
                self.check_realm_kw(t)
                self.error("TD-S001", f"expected a type, found {describe(t)}.", t,
                           "types are written like Int, Real, Bool, Rune, Scroll or List<T>.")
            if t.value in HIGHER_TYPES:
                self.gate(t, t.value, HIGHER_TYPES[t.value])
            name = self.parse_qual_name()
            tr = A.TypeRef(name).at(t, self.prev().end_col)
            if self.peek().is_op("<"):
                self.next()
                tr.args.append(self.parse_type())
                while self.peek().is_op(","):
                    self.next()
                    tr.args.append(self.parse_type())
                self.expect_op(">", mentor="close the type with '>', for example List<Int>")
        if self.peek().is_op("?"):
            self.gate(self.peek(), "optional types (T?)", "qi_gathering")
            self.next()
            tr.optional = True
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
                self.error("TD-S002", "this block is never closed.", open_tok, "add a closing brace } for this block.")
            stmts.append(self.parse_statement())
            self.skip_newlines()
        self.next()
        return A.Block(stmts).at(open_tok)

    def parse_statement(self):
        t = self.peek()
        if t.kind == "KW":
            v = t.value
            self.check_realm_kw(t)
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
            if v == "divine":
                d = self.parse_divine(); self.end_statement(); return d
            if v == "deviate":
                self.next()
                msg = self.parse_expr()
                self.end_statement()
                return A.Deviate(msg).at(t)
            if v == "withstand":
                self.next()
                start = self.peek()
                cond = self.parse_expr()
                w = A.Withstand(cond, self.text_from(start)).at(t)
                self.end_statement()
                return w
            if v == "seclude":
                return self.parse_seclude()
            if v in ("art", "clan", "pill", "grade", "scripture", "tribulation"):
                self.error("TD-S001", f"'{v}' declarations belong at the top level, not inside a block.", t,
                           "move this declaration outside awaken (and outside other arts).")
            if v in ("awaken", "realm", "domain", "absorb"):
                self.error("TD-S001", f"'{v}' cannot appear inside a block.", t)
            if v == "otherwise":
                self.error("TD-S001", "'otherwise' must follow the closing brace of a sense block.", t,
                           "write:  sense (x > 0) { ... } otherwise { ... }")
        expr = self.parse_expr()
        nt = self.peek()
        if nt.kind == "OP" and nt.value in ASSIGN_OPS:
            if not isinstance(expr, (A.Name, A.Index, A.Member)):
                self.error("TD-S001", "you can only assign to a variable, a field or a list element.", nt)
            self.next()
            value = self.parse_expr()
            self.end_statement()
            return A.Assign(expr, nt.value, value).at(expr, expr.end_col)
        self.end_statement()
        return A.ExprStmt(expr).at(expr, expr.end_col)

    def parse_condition(self, kw):
        t = self.peek()
        if not t.is_op("("):
            self.error("TD-S002", f"the condition of '{kw}' needs parentheses.", t, f"write:  {kw} (condition) {{ ... }}")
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
            other = self.parse_sense() if self.peek().is_kw("sense") else self.parse_block()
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

    def parse_seclude(self):
        t = self.next()
        self.expect_op("(", "TD-S002", mentor="write:  seclude (seal f = files.open(\"a.txt\")) { ... }")
        self.expect_kw("seal", mentor="seclude binds its resource with seal.")
        name = self.expect_ident("a resource name")
        self.expect_op("=")
        value = self.parse_expr()
        self.expect_op(")", "TD-S002")
        body = self.parse_block()
        self.end_statement()
        return A.Seclude(name.value, value, body).at(t)

    def parse_divine(self):
        t = self.next()
        subject = self.parse_condition("divine")
        self.skip_newlines()
        self.expect_op("{", "TD-S002", mentor="the arms of divine go inside braces.")
        arms = []
        while True:
            self.skip_newlines()
            at = self.peek()
            if at.is_op("}"):
                self.next()
                break
            if at.kind == "EOF":
                self.error("TD-S002", "this divine block is never closed.", t)
            pat = self.parse_pattern()
            self.expect_op("=>", mentor="each arm is written  pattern => statement")
            if self.peek().is_op("{"):
                body = self.parse_block()
                self.end_statement()
            else:
                body = A.Block([self.parse_statement()]).at(self.peek())
            arms.append(A.Arm(pat, body).at(at))
        if not arms:
            self.error("TD-S001", "a divine block needs at least one arm.", t)
        return A.Divine(subject, arms).at(t)

    def parse_pattern(self):
        t = self.peek()
        if t.is_op("_"):
            self.next()
            return A.PWild().at(t)
        neg = False
        if t.is_op("-"):
            self.next()
            neg = True
            t = self.peek()
        if t.kind in ("INT", "REAL", "RUNE", "STRING"):
            self.next()
            if t.kind == "STRING":
                if any(p.is_expr for p in t.value):
                    self.error("TD-S001", "patterns cannot contain interpolation.", t)
                v = "".join(p.text for p in t.value)
            else:
                v = -t.value if neg else t.value
            if self.peek().is_kw("to", "until"):
                kw = self.next()
                hi_neg = False
                if self.peek().is_op("-"):
                    self.next(); hi_neg = True
                ht = self.peek()
                if ht.kind not in ("INT", "RUNE"):
                    self.error("TD-S001", "a range pattern needs a whole number or rune at each end.", ht)
                self.next()
                hv = -ht.value if hi_neg else ht.value
                return A.PRange(v, hv, kw.value == "to").at(t)
            lit = A.PLit(v).at(t)
            lit.is_rune = t.kind == "RUNE"
            return lit
        if t.is_kw("yang", "yin"):
            self.next()
            return A.PLit(t.value == "yang").at(t)
        if t.is_kw("wu"):
            self.next()
            return A.PLit("wu").at(t)
        if t.kind == "IDENT":
            self.next()
            qual, name = None, t.value
            if self.peek().is_op("."):
                self.next()
                qual, name = t.value, self.expect_ident("a variant name").value
            subs = []
            if self.peek().is_op("("):
                self.next()
                if not self.peek().is_op(")"):
                    subs.append(self.parse_pattern())
                    while self.peek().is_op(","):
                        self.next()
                        subs.append(self.parse_pattern())
                self.expect_op(")")
                return A.PVariant(qual, name, subs).at(t)
            if qual is not None or name[:1].isupper():
                return A.PVariant(qual, name, None).at(t)
            return A.PBind(name).at(t)
        self.error("TD-S001", f"expected a pattern, found {describe(t)}.", t,
                   "patterns are literals (3, \"rice\"), ranges (90 to 100), variants (Boon(v), Rank.Core) or _.")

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
        while self.peek().is_op("~>"):
            t = self.next()
            self.gate(t, "~> (flow arrow)", "profound_heaven")
            right = self.parse_postfix()
            if not isinstance(right, A.Call):
                self.error("TD-S001", "the right side of ~> must be a call, like total_units().", t)
            right.args.insert(0, left)
            left = right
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
        if t.is_kw("seize"):
            self.gate(t, "seize", "qi_gathering")
            self.next()
            return A.Seize(self.parse_prefix()).at(t)
        if t.is_kw("forge"):
            self.gate(t, "forge", "bone_tempering")
            self.next()
            tr = self.parse_type()
            if tr.optional or tr.kind != "named":
                self.error("TD-S001", "forge needs a clan name.", t)
            self.expect_op("(", mentor=f"write:  forge {tr.name}(arguments)")
            args, named = self.parse_args()
            close = self.expect_op(")")
            return self.parse_postfix(A.Forge(tr, args, named).at(t, close.end_col))
        return self.parse_postfix()

    def parse_args(self):
        args, named = [], []
        self.skip_newlines()
        if not self.peek().is_op(")"):
            while True:
                self.skip_newlines()
                if self.peek().kind == "IDENT" and self.peek(1).is_op("="):
                    nt = self.next(); self.next()
                    named.append((nt.value, self.parse_expr(), nt))
                else:
                    if named:
                        self.error("TD-E107", "positional arguments must come before named ones.", self.peek())
                    args.append(self.parse_expr())
                if self.peek().is_op(","):
                    self.next()
                    continue
                break
        return args, named

    def parse_postfix(self, node=None):
        if node is None:
            node = self.parse_primary()
        while True:
            t = self.peek()
            if t.is_op("("):
                self.next()
                args, named = self.parse_args()
                close = self.expect_op(")", mentor="close the argument list with ')'.")
                node = A.Call(node, args, named).at(node, close.end_col)
            elif t.is_op("["):
                self.next()
                idx = self.parse_expr()
                close = self.expect_op("]")
                node = A.Index(node, idx).at(node, close.end_col)
            elif t.is_op(".", "?."):
                if t.value == "?.":
                    self.gate(t, "?. (optional chaining)", "qi_gathering")
                self.next()
                nt = self.peek()
                if nt.kind == "INT":
                    self.next()
                    node = A.Member(node, str(nt.value), t.value == "?.").at(nt)
                    continue
                if nt.kind == "REAL":
                    # t.0.1 lexes as a Real; split it into two tuple accesses
                    self.next()
                    a, b = repr(nt.value).split(".")
                    node = A.Member(A.Member(node, a).at(nt), b).at(nt)
                    continue
                if nt.kind not in ("IDENT", "KW"):
                    self.error("TD-S001", "expected a property or art name after '.'.", nt)
                self.next()
                node = A.Member(node, nt.value, t.value == "?.").at(nt)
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
                    sp = Parser(sub, "", realm=self.realm)
                    sp.src_lines = self.src_lines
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
        if t.is_kw("wu"):
            self.gate(t, "wu", "qi_gathering")
            self.next(); return A.WuLit().at(t)
        if t.is_kw("self"):
            self.gate(t, "self", "bone_tempering")
            self.next(); return A.SelfRef().at(t)
        if t.is_kw("ancestor"):
            self.gate(t, "ancestor", "bone_tempering")
            self.next(); return A.AncestorRef().at(t)
        if t.is_kw("outcome"):
            self.gate(t, "outcome", "profound_heaven")
            self.next(); return A.Outcome().at(t)
        if t.is_kw("it"):
            self.gate(t, "it", "profound_heaven")
            self.next(); return A.Name("it").at(t)
        if t.is_kw("former"):
            self.gate(t, "former", "profound_heaven")
            self.next()
            self.expect_op("(", mentor="write:  former(self.balance)")
            e = self.parse_expr()
            self.expect_op(")")
            return A.Former(e).at(t)
        if t.is_kw("art"):
            self.gate(t, "anonymous arts", "profound_heaven")
            self.next()
            params = self.parse_params()
            ret = None
            if self.peek().is_op("->"):
                self.next()
                ret = self.parse_type()
            if self.peek().is_op("=>"):
                self.next()
                body = self.parse_expr()
            else:
                body = self.parse_block()
            return A.ArtLit(params, ret, body).at(t)
        if k == "IDENT":
            if t.value in HIGHER_TYPES:
                self.gate(t, t.value, HIGHER_TYPES[t.value])
            if t.value in GENERIC_BUILTINS and self.peek(1).is_op("<"):
                tr = self.parse_type()
                self.expect_op("(", mentor=f"write for example:  Array<Int>(5, 0)")
                args, named = self.parse_args()
                self.expect_op(")")
                return A.TypeCall(tr, args).at(t)
            self.next(); return A.Name(t.value).at(t)
        if t.is_op("("):
            self.next()
            self.skip_newlines()
            e = self.parse_expr()
            if self.peek().is_op(","):
                self.gate(self.peek(), "tuples", "qi_gathering")
                items = [e]
                while self.peek().is_op(","):
                    self.next()
                    items.append(self.parse_expr())
                self.expect_op(")")
                return A.TupleLit(items).at(t)
            self.expect_op(")", mentor="close the parenthesis.")
            return e
        if t.is_op("["):
            self.next()
            self.skip_newlines()
            if self.peek().is_op(":"):
                self.gate(self.peek(), "Ledger literals", "qi_gathering")
                self.next()
                self.expect_op("]")
                return A.LedgerLit([]).at(t)
            items, pairs = [], []
            if not self.peek().is_op("]"):
                while True:
                    self.skip_newlines()
                    item = self.parse_expr()
                    if self.peek().is_op(":"):
                        self.gate(self.peek(), "Ledger literals", "qi_gathering")
                        if items:
                            self.error("TD-S001", "a literal is either a list or a ledger, not both.", self.peek())
                        self.next()
                        pairs.append((item, self.parse_expr()))
                    else:
                        if pairs:
                            self.error("TD-S001", "every ledger entry needs a key and a value: key: value.", self.peek())
                        items.append(item)
                    self.skip_newlines()
                    if self.peek().is_op(","):
                        self.next()
                        self.skip_newlines()
                        if self.peek().is_op("]"):
                            break
                        continue
                    break
            self.expect_op("]", mentor="close the list with ']'.")
            return (A.LedgerLit(pairs) if pairs else A.ListLit(items)).at(t)
        if t.is_op("_"):
            self.gate(t, "_ (wildcard)", "qi_gathering")
            self.error("TD-S001", "'_' can only be used as a pattern in divine.", t)
        if k == "KW":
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


def parse(src: str, repl: bool = False, realm: str | None = None) -> A.Program:
    return Parser(tokenize(src), src, repl, realm).parse_program()
