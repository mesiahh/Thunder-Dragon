"""Command-line interface: td run | check | tribulate | meditate | explain | keywords | new."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

from . import __version__
from .compiler import compile_source
from .errors import TDDeviation, explain, format_diag
from .interpreter import Interpreter

TEMPLATE = """~~ {name}.tdr: a Thunder Dragon program
realm foundation

awaken {{
    seal name = inquire("What is your name? ")
    proclaim("Welcome to the sect, {{name}}!")
}}
"""


def _utf8():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def read_file(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read().replace("\r\n", "\n")
    except FileNotFoundError:
        print(f"td: cannot find '{path}'.", file=sys.stderr)
        sys.exit(2)


def mentor_on(src):
    """Mentor lines are shown in the foundation realm only (the beginner realm)."""
    for line in src.split("\n"):
        s = line.strip()
        if not s or s.startswith("~~"):
            continue
        m = re.match(r"realm\s+(\w+)", s)
        return bool(m) and m.group(1) == "foundation"
    return False


def build(path, require_awaken=True):
    src = read_file(path)
    prog, diags = compile_source(src, path, require_awaken)
    mentor = mentor_on(src)
    for d in diags:
        stream = sys.stderr if d.severity == "error" else sys.stdout
        print(format_diag(d, src, mentor) + "\n", file=stream)
    if prog is None:
        n = sum(1 for d in diags if d.severity == "error")
        print(f"The program was not run: {n} error(s) to fix.", file=sys.stderr)
    return src, prog


def make_interpreter(prog, args=()):
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    interp = Interpreter(args=args)
    interp.load_module(prog, prog.checker, modules=prog.absorbed)
    return interp


def cmd_run(path, prog_args=()):
    src, prog = build(path)
    if prog is None:
        return 2
    try:
        make_interpreter(prog, prog_args).run_program(prog)
    except TDDeviation as e:
        sys.stdout.flush()
        print("\n" + format_diag(e.diag, src, mentor_on(src)), file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0
    except RecursionError:
        print("\nqi deviation[TD-D205]: the program went too deep (recursion without an end).", file=sys.stderr)
        return 1
    except Exception as e:   # an interpreter bug: report it plainly instead of a Python traceback
        print(f"\ninternal error in the Thunder Dragon interpreter: {type(e).__name__}: {e}", file=sys.stderr)
        print("Please report this together with the program that caused it.", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("\n(stopped)", file=sys.stderr)
        return 130
    return 0


def cmd_tribulate(path, seed, names):
    src, prog = build(path, require_awaken=False)
    if prog is None:
        return 2
    from .tribulation import run_tribulations
    try:
        interp = make_interpreter(prog)
        return run_tribulations(prog, interp, sys.stdout, seed=seed, names=names)
    except TDDeviation as e:
        sys.stdout.flush()
        print("\n" + format_diag(e.diag, src, mentor_on(src)), file=sys.stderr)
        return 1


def cmd_check(path, as_json, use_stdin):
    if use_stdin:
        stdin = getattr(sys.stdin, "buffer", None)
        src = (stdin.read().decode("utf-8-sig") if stdin is not None else sys.stdin.read()).replace("\r\n", "\n")
    else:
        src = read_file(path)
    _, diags = compile_source(src, path, require_awaken=False)
    mentor = mentor_on(src)
    if as_json:
        out = []
        for d in diags:
            j = d.to_json()
            if not mentor:
                j["mentor"] = ""
            out.append(j)
        print(json.dumps(out))
        return 0
    for d in diags:
        print(format_diag(d, src, mentor) + "\n")
    errs = sum(1 for d in diags if d.severity == "error")
    warns = len(diags) - errs
    print(f"{errs} error(s), {warns} warning(s)." if diags else "No problems found. The foundation holds.")
    return 2 if errs else 0


def _only_tribulations(src):
    return "awaken" not in src and "tribulation" in src


def cmd_new(name):
    base = name[:-4] if name.endswith(".tdr") else name
    path = base + ".tdr"
    if os.path.exists(path):
        print(f"td: {path} already exists.", file=sys.stderr)
        return 2
    with open(path, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(name=os.path.basename(base)))
    print(f"Created {path}. Run it with:  td run {path}")
    return 0


def main(argv=None):
    _utf8()
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    p = argparse.ArgumentParser(prog="td", description="Thunder Dragon")
    p.add_argument("--version", action="version", version=f"Thunder Dragon {__version__} (realms: foundation to profound_heaven)")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="check and run a .tdr program")
    r.add_argument("file")
    r.add_argument("--pause", action="store_true", help="wait for Enter after the program ends (used by VS Code)")
    r.add_argument("args", nargs=argparse.REMAINDER, help="arguments for the program (cosmos.args)")
    t = sub.add_parser("tribulate", help="run the tribulations (property tests) in a program")
    t.add_argument("file")
    t.add_argument("--seed", type=int, default=0, help="seed for the random strikes (default 0)")
    t.add_argument("--only", action="append", help="run only the tribulation with this name")
    t.add_argument("--pause", action="store_true", help="wait for Enter afterwards (used by VS Code)")
    c = sub.add_parser("check", help="check a program for errors without running it")
    c.add_argument("file", nargs="?")
    c.add_argument("--json", action="store_true", help="machine-readable output (used by the VS Code extension)")
    c.add_argument("--stdin", action="store_true", help="read the source from standard input")
    c.add_argument("--path", default=None, help="with --stdin: the file's path, used to find absorbed domains")
    md = sub.add_parser("meditate", help="open the meditation chamber (interactive prompt)")
    md.add_argument("--realm", default="profound_heaven", help="realm for the chamber (default profound_heaven)")
    e = sub.add_parser("explain", help="explain an error code, e.g. td explain TD-E104")
    e.add_argument("code")
    k = sub.add_parser("keywords", help="list keywords with their realms and conventional equivalents")
    k.add_argument("--realm", default=None)
    n = sub.add_parser("new", help="create a starter program")
    n.add_argument("name")
    args = p.parse_args(argv)

    if args.cmd in ("run", "tribulate"):
        if args.cmd == "run":
            code = cmd_run(args.file, [a for a in args.args if a != "--pause"])
            args.pause = args.pause or "--pause" in args.args
        else:
            code = cmd_tribulate(args.file, args.seed, args.only)
        if args.pause:
            sys.stdout.flush()
            sys.stderr.flush()
            print(f"\n-- Program finished (exit code {code}). Press Enter to close. --")
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
        return code
    if args.cmd == "check":
        if not args.file and not args.stdin:
            p.error("check needs a file or --stdin")
        return cmd_check(args.file or args.path, args.json, args.stdin)
    if args.cmd == "meditate":
        from .repl import run_repl
        return run_repl(args.realm)
    if args.cmd == "explain":
        print(explain(args.code))
        return 0
    if args.cmd == "keywords":
        from .repl import keyword_table
        print(keyword_table(args.realm))
        return 0
    if args.cmd == "new":
        return cmd_new(args.name)
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
