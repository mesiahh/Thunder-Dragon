"""The meditation chamber: an interactive Thunder Dragon prompt."""
from __future__ import annotations

import sys

from . import ast as A
from .checker import Checker
from .errors import TDDeviation, TDError, explain, format_diag
from .interpreter import BreakSignal, ContinueSignal, Env, Interpreter, ReturnSignal
from .tdtypes import VOID
from .values import show
from .parser import Parser
from .lexer import tokenize
from .realms import KEYWORDS, REALMS

BANNER = """Thunder Dragon meditation chamber (realm: {realm})
Type statements and press Enter; results appear at once.
Commands: :help  :vars  :keywords  :realm foundation  :explain TD-E104  :reset  :quit
"""

HELP = """Try these:
  seal name = "Mei"
  proclaim("Hello, {name}!")
  flow qi = 3
  cultivate (qi > 0) { proclaim(qi)
  qi -= 1 }
  art double(n: Int) -> Int => n * 2
  double(21)
A bare expression (like 2 + 3 or double(21)) shows its value.
Lines ending with { or an operator continue on the next line."""


class Session:
    def __init__(self, out=None, realm="profound_heaven"):
        self.out = out or sys.stdout
        self.realm = realm
        self.reset()

    def reset(self):
        self.checker = Checker("", repl=True, realm=self.realm)
        self.interp = Interpreter(out=self.out)
        self.interp._loaded = True
        self.env = Env(self.interp.globals)

    def set_realm(self, realm):
        self.realm = realm
        self.reset()

    def feed(self, src: str) -> str | None:
        """Check and run one input. Returns text to print (diagnostics or a value)."""
        mentor = self.realm == "foundation"
        try:
            prog = Parser(tokenize(src), src, repl=True, realm=self.realm).parse_program()
        except TDError as e:
            return format_diag(e.diag, src, mentor)
        ck = self.checker
        saved = (dict(ck.globals), dict(ck.repl_scope))
        ck.src_lines = src.split("\n")
        ck.diags = []
        diags = ck.check_repl_items(prog.items)
        errors = [d for d in diags if d.severity == "error"]
        if errors:
            ck.globals, ck.repl_scope = saved
            return "\n".join(format_diag(d, src, mentor) for d in errors)
        result = None
        decls = [i for i in prog.items if isinstance(i, (A.ArtDecl, A.ClanDecl, A.GradeDecl, A.ScriptureDecl,
                                                         A.PillDecl, A.Tribulation))]
        try:
            if decls:
                self.interp.bind_decls(decls, ck, self.interp.globals)
            for it in prog.items:
                if it in decls:
                    continue
                if isinstance(it, A.VarDecl):
                    self.env.define(it.name, self.interp.eval(it.value, self.env))
                elif isinstance(it, A.ExprStmt) and getattr(it.expr, "ty", None) != VOID:
                    v = self.interp.eval(it.expr, self.env)
                    result = show(v, nested=isinstance(v, str))
                else:
                    self.interp.exec(it, self.env)
        except TDDeviation as e:
            return format_diag(e.diag, src, mentor)
        except (BreakSignal, ContinueSignal, ReturnSignal):
            return None
        return result

    def variables(self):
        lines = []
        for name, sym in self.checker.repl_scope.items():
            try:
                val = show(self.env.get(name), nested=True)
            except KeyError:
                val = "?"
            lines.append(f"  {sym.kind} {name}: {sym.type} = {val}")
        for name, sym in self.checker.globals.items():
            if sym.kind in ("art", "clan", "grade", "pill", "scripture"):
                lines.append(f"  {sym.kind} {name}")
        return "\n".join(lines) or "  (nothing declared yet)"


def needs_more(text: str) -> bool:
    depth = 0
    in_str = False
    for ch in text:
        if in_str:
            if ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
    stripped = text.rstrip()
    cont = stripped.endswith(("+", "-", "*", "/", "%", "=", ",", "(", "[", "{", " and", " or", " otherwise", " to"))
    return depth > 0 or cont


def keyword_table(realm=None) -> str:
    rows = [f"{'keyword':<14}{'realm':<17}{'like':<26}meaning"]
    for k, (r, eq, meaning) in KEYWORDS.items():
        if realm and r != realm:
            continue
        rows.append(f"{k:<14}{r:<17}{eq:<26}{meaning}")
    return "\n".join(rows)


def run_repl(realm="profound_heaven"):
    s = Session(realm=realm)
    print(BANNER.format(realm=realm))
    while True:
        try:
            line = input("td> ")
        except (EOFError, KeyboardInterrupt):
            print("\nLeaving the meditation chamber.")
            return 0
        cmd = line.strip()
        if not cmd:
            continue
        if cmd.startswith(":"):
            parts = cmd.split()
            c = parts[0]
            if c in (":quit", ":q", ":exit"):
                print("Leaving the meditation chamber.")
                return 0
            if c == ":help":
                print(HELP)
            elif c == ":vars":
                print(s.variables())
            elif c == ":keywords":
                print(keyword_table(s.realm if s.realm == "foundation" else None))
            elif c == ":realm":
                if len(parts) > 1 and parts[1] in REALMS[:4]:
                    s.set_realm(parts[1])
                    print(f"The chamber now follows the {parts[1]} realm (everything was cleared).")
                else:
                    print(f"Current realm: {s.realm}. Choose one of: " + ", ".join(REALMS[:4]))
            elif c == ":explain" and len(parts) > 1:
                print(explain(parts[1]))
            elif c == ":reset":
                s.reset()
                print("The chamber is clear.")
            else:
                print("Unknown command. Try :help")
            continue
        buf = line
        while needs_more(buf):
            try:
                more = input("... ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            buf += "\n" + more
        try:
            out = s.feed(buf)
        except KeyboardInterrupt:
            out = "(interrupted)"
        if out:
            print(out)
