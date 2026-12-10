"""Front end: parse and check a source file, collecting diagnostics."""
from __future__ import annotations

from .checker import Checker
from .errors import TDError
from .parser import parse


def compile_source(src: str):
    """Return (program or None, diagnostics). Errors stop execution; warnings do not."""
    try:
        prog = parse(src)
    except TDError as e:
        return None, [e.diag]
    diags = Checker(src).check_program(prog)
    diags.sort(key=lambda d: (d.line, d.col))
    if any(d.severity == "error" for d in diags):
        return None, diags
    return prog, diags
