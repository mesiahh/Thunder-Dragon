"""Command-line interface: td run | check | meditate | explain | keywords | new."""
from __future__ import annotations

import argparse
import json
import os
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


def cmd_run(path):
    src = read_file(path)
    prog, diags = compile_source(src)
    for d in diags:
        print(format_diag(d, src), file=sys.stderr if d.severity == "error" else sys.stdout)
        print(file=sys.stderr if d.severity == "error" else sys.stdout)
    if prog is None:
        n = sum(1 for d in diags if d.severity == "error")
        print(f"The program was not run: {n} error(s) to fix.", file=sys.stderr)
        return 2
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    try:
        Interpreter().run_program(prog)
    except TDDeviation as e:
        sys.stdout.flush()
        print("\n" + format_diag(e.diag, src), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n(stopped)", file=sys.stderr)
        return 130
    return 0


def cmd_check(path, as_json, use_stdin):
    src = sys.stdin.read().replace("\r\n", "\n") if use_stdin else read_file(path)
    _, diags = compile_source(src)
    if as_json:
        print(json.dumps([d.to_json() for d in diags]))
        return 0
    for d in diags:
        print(format_diag(d, src) + "\n")
    errs = sum(1 for d in diags if d.severity == "error")
    warns = len(diags) - errs
    print(f"{errs} error(s), {warns} warning(s)." if diags else "No problems found. The foundation holds.")
    return 2 if errs else 0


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
    p = argparse.ArgumentParser(prog="td", description="Thunder Dragon (foundation realm prototype)")
    p.add_argument("--version", action="version", version=f"Thunder Dragon {__version__} (foundation realm)")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="check and run a .tdr program")
    r.add_argument("file")
    r.add_argument("--pause", action="store_true", help="wait for Enter after the program ends (used by VS Code)")
    c = sub.add_parser("check", help="check a program for errors without running it")
    c.add_argument("file", nargs="?")
    c.add_argument("--json", action="store_true", help="machine-readable output (used by the VS Code extension)")
    c.add_argument("--stdin", action="store_true", help="read the source from standard input")
    sub.add_parser("meditate", help="open the meditation chamber (interactive prompt)")
    e = sub.add_parser("explain", help="explain an error code, e.g. td explain TD-E104")
    e.add_argument("code")
    k = sub.add_parser("keywords", help="list keywords with their realms and conventional equivalents")
    k.add_argument("--realm", default=None)
    n = sub.add_parser("new", help="create a starter program")
    n.add_argument("name")
    args = p.parse_args(argv)

    if args.cmd == "run":
        code = cmd_run(args.file)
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
        return cmd_check(args.file, args.json, args.stdin)
    if args.cmd == "meditate":
        from .repl import run_repl
        return run_repl()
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
