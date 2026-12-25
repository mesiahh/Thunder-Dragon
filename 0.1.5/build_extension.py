"""Copy the interpreter into the VS Code extension and package it as a .vsix (requires Node.js / npx)."""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.join(ROOT, "vscode-extension")

sys.path.insert(0, os.path.join(ROOT, "interpreter"))
from td.realms import KEYWORDS  # noqa: E402

dest = os.path.join(EXT, "interpreter", "td")
shutil.rmtree(os.path.join(EXT, "interpreter"), ignore_errors=True)
shutil.copytree(os.path.join(ROOT, "interpreter", "td"), dest,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
with open(os.path.join(EXT, "keywords.json"), "w", encoding="utf-8") as f:
    json.dump({k: list(v) for k, v in KEYWORDS.items()}, f, ensure_ascii=False, indent=1)

version = json.load(open(os.path.join(EXT, "package.json"), encoding="utf-8"))["version"]
out = os.path.join(ROOT, f"thunder-dragon-{version}.vsix")
cmd = ["npx", "--yes", "@vscode/vsce", "package", "--allow-missing-repository", "-o", out]
print("Running:", " ".join(cmd))
subprocess.run(cmd, cwd=EXT, check=True, shell=(os.name == "nt"))
print("Built", out)
