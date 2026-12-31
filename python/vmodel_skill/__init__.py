# SPDX-License-Identifier: MPL-2.0
"""Locate or run the very same skill shipped in the standalone archive."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    base = Path(__file__).resolve().parent / "vmodel-skill"
    commands = {"check": "check_design.py", "review": "review.py", "dashboard": "dashboard.py", "progress": "progress.py"}
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["path", *commands])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == "path":
        if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding="utf-8")
        print(base)
        return 0
    return subprocess.call([sys.executable, "-I", str(base / "scripts" / commands[args.command]), *args.args])
