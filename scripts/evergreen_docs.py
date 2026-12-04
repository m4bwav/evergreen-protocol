"""Docs-as-tests for an evergreen unit (stdlib only).

`evergreen.py docs <unit>` reads the unit's markdown and reports:
  missing-path    a backticked file path or file name that exists nowhere in the repo
  untested-claim  a guarantee claim with no test reference on its line
Prints one issue per line (file:line code: message; hint), or with --json a list
that is [] when clean. Exit 1 when there are issues. A line holding
`docs-check: skip` is ignored; fenced code blocks are ignored.
Idea from legend-of-alan/spookery's doc tests (written fresh, not copied).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

TICK = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
EXT = re.compile(r"\.(md|py|json|jsonl|js|ts|mjs|cjs|sh|ps1|toml|ya?ml|txt|html|css|rs|cs|go|cfg|ini)$", re.I)
SKIP_CHARS = set(" <>*$|{}[]()=,;'\"?!#@:") | {chr(92)}
CLAIM = re.compile(r"\bguarantee(s|d)?\b", re.I)
TEST_REF = re.compile(r"(test|evals?/|cases?/|spec)", re.I)
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


def repo_root(start: Path) -> Path:
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip()).resolve()
    except (OSError, subprocess.SubprocessError):
        pass
    return start


def looks_like_path(tok: str) -> bool:
    if not tok or any(c in SKIP_CHARS for c in tok) or tok.startswith(("-", "~", ".", "/")):
        return False
    if tok.endswith("/"):
        return len(tok) > 1
    return bool(EXT.search(tok))


def index_repo(root: Path):
    names, rels = set(), set()
    for p in root.rglob("*"):
        parts = p.relative_to(root).parts
        if any(part in SKIP_DIRS for part in parts):
            continue
        rels.add("/".join(parts))
        names.add(p.name)
    return names, rels


def anchored(tok: str, unit: Path, md: Path, root: Path, names_all: bool) -> bool:
    """Check a token only when it claims a place in this repo: its first folder
    exists here (skills/x.md, scripts/y.py). Bare names and runtime paths
    (EVERGREEN_HOME/..., report.html) are checked only with --names."""
    t = tok.rstrip("/")
    if "/" not in t:
        return names_all and not tok.endswith("/")
    head = t.split("/", 1)[0]
    return any((b / head).is_dir() for b in (md.parent, unit, root))


def exists(tok: str, unit: Path, md: Path, root: Path, names, rels) -> bool:
    t = tok.rstrip("/")
    if "/" not in t:
        return t in names
    if any((base / t).exists() for base in (md.parent, unit, root)):
        return True
    return any(r == t or r.endswith("/" + t) for r in rels)


def check(unit: Path, names_all: bool = False) -> list[dict]:
    unit = unit.resolve()
    base = unit if unit.is_dir() else unit.parent
    root = repo_root(base)
    files = [unit] if unit.is_file() else sorted(
        p for p in unit.rglob("*.md") if not any(x in SKIP_DIRS for x in p.relative_to(unit).parts))
    names, rels = index_repo(root)
    issues = []
    for md in files:
        try:
            rel = md.relative_to(root).as_posix()
        except ValueError:
            rel = str(md)
        in_fence = False
        for n, line in enumerate(md.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence or "docs-check: skip" in line:
                continue
            toks = [t.strip() for t in TICK.findall(line)]
            for tok in toks:
                if looks_like_path(tok) and anchored(tok, base, md, root, names_all) and not exists(tok, base, md, root, names, rels):
                    issues.append({"file": rel, "line": n, "code": "missing-path",
                                   "message": f"`{tok}` is not in the repo",
                                   "hint": "fix the name, create the file, or add docs-check: skip to the line"})
            if CLAIM.search(line) and not any(TEST_REF.search(t) for t in toks):
                issues.append({"file": rel, "line": n, "code": "untested-claim",
                               "message": "guarantee claim names no test",
                               "hint": "cite the test that proves it in backticks (a tests file or an evals case)"})
    return issues


def cmd_docs(a) -> int:
    issues = check(Path(a.unit), a.names)
    if a.json:
        print(json.dumps(issues, indent=1))
    else:
        for i in issues:
            print(f"{i['file']}:{i['line']} {i['code']}: {i['message']}; {i['hint']}")
        print(f"[evergreen] docs: {len(issues)} issue(s)" if issues else "[evergreen] docs: clean")
    return 1 if issues else 0


def add_parsers(sp, common) -> None:
    s = sp.add_parser("docs", parents=[common],
                      help="docs-as-tests: backticked paths must exist, guarantee claims must cite a test")
    s.add_argument("unit", help="a unit folder or one markdown file")
    s.add_argument("--json", action="store_true", help="print a JSON list, [] when clean")
    s.add_argument("--names", action="store_true", help="also check bare file names (strict; flags runtime files)")
    s.set_defaults(fn=lambda a: sys.exit(cmd_docs(a)))
