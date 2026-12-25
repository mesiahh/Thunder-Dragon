"""Front end: parse and check a program and the domains it absorbs, collecting diagnostics."""
from __future__ import annotations

import os

from . import ast as A
from .checker import Checker
from .errors import Diagnostic, TDError
from .parser import parse
from .stdlib import std_module
from .tdtypes import Module


class Loader:
    """Finds, parses and checks absorbed domains (each file once)."""

    def __init__(self, base_dir):
        self.base_dir = base_dir or os.getcwd()
        self.modules = {}
        self.loading = set()

    def load(self, path, node, diags):
        std = std_module(path)
        if std is not None:
            return std
        if path.startswith("std."):
            diags.append(Diagnostic("TD-E101", f"there is no standard domain '{path}'.", node.line, node.col,
                                    node.col + 1, "the standard domains are std.math, std.random, std.time and "
                                                  "std.files."))
            return None
        if path in self.modules:
            return self.modules[path]
        if path in self.loading:
            diags.append(Diagnostic("TD-E128", f"domain '{path}' absorbs itself (a cycle of absorbs).", node.line,
                                    node.col, node.col + 1))
            return None
        parts = path.split(".")
        candidates = [os.path.join(self.base_dir, *parts) + ".tdr",
                      os.path.join(self.base_dir, parts[-1] + ".tdr")]
        file = next((c for c in candidates if os.path.isfile(c)), None)
        if file is None:
            diags.append(Diagnostic("TD-E101", f"cannot find domain '{path}'.", node.line, node.col, node.col + 1,
                                    f"put it in {os.path.join(*parts)}.tdr next to this program."))
            return None
        with open(file, encoding="utf-8-sig") as f:
            src = f.read().replace("\r\n", "\n")
        self.loading.add(path)
        try:
            mod = Module(path, file)
            try:
                prog = parse(src)
            except TDError as e:
                self.report(e.diag, path, node, diags)
                return None
            absorbed = self.absorb_all(prog, diags_inner := [])
            ck = Checker(src, module=mod, realm=prog.realm)
            inner = diags_inner + ck.check_program(prog, absorbed)
            for d in inner:
                if d.severity == "error":
                    self.report(d, path, node, diags)
            if any(d.severity == "error" for d in inner):
                return None
            for d in prog.decls:
                name = getattr(d, "name", None)
                sym = ck.globals.get(name or "")
                if sym is None or sym.node is not d:
                    continue
                if "secret" in getattr(d, "mods", set()):
                    continue
                mod.symbols[name] = sym
            mod.program, mod.checker, mod.absorbed = prog, ck, absorbed
            self.modules[path] = mod
            return mod
        finally:
            self.loading.discard(path)

    def report(self, d, path, node, diags):
        diags.append(Diagnostic(d.code, f"in domain {path} (line {d.line}): {d.message}", node.line, node.col,
                                node.col + 1, d.mentor))

    def absorb_all(self, prog, diags):
        out = {}
        for ab in prog.absorbs:
            m = self.load(ab.path, ab, diags)
            if m is not None:
                out[ab.path] = m
        return out


def compile_source(src: str, path: str | None = None, require_awaken: bool = True):
    """Return (program or None, diagnostics). Errors stop execution; warnings do not.

    The returned program carries .checker and .absorbed for the interpreter."""
    try:
        prog = parse(src)
    except TDError as e:
        return None, [e.diag]
    diags = []
    loader = Loader(os.path.dirname(os.path.abspath(path)) if path else None)
    absorbed = loader.absorb_all(prog, diags)
    ck = Checker(src, module=Module(prog.domain or "main", path), realm=prog.realm)
    diags += ck.check_program(prog, absorbed)
    if prog.awaken is None and not any(d.severity == "error" for d in diags):
        if require_awaken:
            diags.append(Diagnostic("TD-E112", "this program has no awaken block, so it cannot be run.", 1, 1, 2,
                                    "add  awaken { ... }  where the program starts."))
        elif not any(isinstance(d, A.Tribulation) for d in prog.decls):
            diags.append(Diagnostic("TD-W304", "this file has no awaken block: it can be absorbed as a domain, "
                                               "but not run.", 1, 1, 2,
                                    "add  awaken { ... }  if this file is a program.", "warning"))
    diags.sort(key=lambda d: (d.line, d.col))
    prog.checker, prog.absorbed = ck, absorbed
    if any(d.severity == "error" for d in diags):
        return None, diags
    return prog, diags
