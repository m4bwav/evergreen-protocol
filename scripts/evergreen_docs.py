"""Docs-as-tests for an evergreen unit (stdlib only).

`evergreen.py docs <unit>` reads the unit's markdown and reports:
  moved-path      a backticked path that git moved, with the new place, date and commit
  missing-path    a backticked file path or file name that exists nowhere in the repo:
                  deleted (when), or never there under that name
  untested-claim  a guarantee claim with no test reference on its line
Prints one issue per line (file:line code: message; hint), or with --json a list
that is [] when clean. Exit 1 when there are issues. A line holding
`docs-check: skip` is ignored; fenced code blocks are ignored. Records (changelogs,
research and test logs, dated notes) say what was true then: read only with --all.
Idea from legend-of-alan/spookery's doc tests (written fresh, not copied). The
question to git is an idea of arXiv 2608.03734: most names that match nothing never did.
"""
from __future__ import annotations

import json
import os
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
RECORD = re.compile(r"(^|/)((?i:changelog|release[-_]notes)|HISTORY|RESEARCH|TESTS)[^/]*$|-ARCHIVE[^/]*$"
                    r"|(^|/)(log|logs|archive|changes|releases|fixtures?)/|(^|/)log\.md$|\d{4}-\d\d-\d\d[^/]*$")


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
    if not tok or any(c in SKIP_CHARS for c in tok) or tok.startswith(("-", "~", ".", "/")) or "..." in tok:
        return False
    if tok.endswith("/"):
        return len(tok) > 1
    return bool(EXT.search(tok))


def walk(top: Path):
    """(folder, folder names, file names) below top, without SKIP_DIRS and without other checkouts (a worktree, a clone or a
    submodule inside this one)."""
    for folder, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not os.path.exists(os.path.join(folder, d, ".git"))]
        yield Path(folder), dirs, files


def index_repo(root: Path):
    names, rels = set(), set()
    for folder, dirs, files in walk(root):
        rel = folder.relative_to(root).as_posix()
        for name in dirs + files:
            names.add(name)
            rels.add(name if rel == "." else f"{rel}/{name}")
    return names, rels


def doc_files(unit: Path, records: bool):
    """The unit's markdown files to read, and how many records are left out. A file that the caller names is always read."""
    if unit.is_file():
        return [unit], 0
    every = sorted(folder / n for folder, _, files in walk(unit) for n in files if n.lower().endswith(".md"))
    kept = [p for p in every if records or not RECORD.search(p.relative_to(unit).as_posix())]
    return kept, len(every) - len(kept)


def git(root: Path, *args, data=None):
    """What a git command printed; None when it fails, git is missing, or it takes more than 30 seconds."""
    try:
        out = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", *args], capture_output=True, input=data, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else None


def departures(root: Path):
    """({path: (when, new path or "")}, submodule folders): every file git once had at a path and no longer has there, newest
    first, moves that are not committed yet included. None when the history cannot tell: no git, no commit, a shallow clone."""
    what = ["-M", "--no-rename-empty", "--diff-filter=DR", "--name-status"]
    if (git(root, "rev-parse", "--is-shallow-repository") or "").strip() != "false":
        return None
    log = git(root, "log", *what, "--format=%x01on %ad (%h)", "--date=short", "HEAD")
    if log is None:
        return None
    gone, when = {}, "in a change that is not committed"
    for line in ((git(root, "diff", *what, "HEAD") or "") + log).splitlines():
        if line.startswith("\x01"):
            when = line[1:]
        elif "\t" in line:
            old, _, new = line.split("\t", 1)[1].partition("\t")
            gone.setdefault(old, (when, new))
    return gone, tuple(x.split("\t", 1)[1] + "/" for x in (git(root, "ls-files", "--stage") or "").splitlines() if x.startswith("160000"))


def places_of(tok: str, bases, root: Path) -> list[str]:
    """Where in the repository a cited path may be: as written, and with symbolic links followed, for git files it under its real place."""
    out = {}
    for p in (p for b in bases for p in (b / tok, os.path.realpath(b / tok))):
        try:
            out[os.path.relpath(p, root).replace("\\", "/")] = None
        except ValueError:   # on another drive
            pass
    return list(out)


def fate(gone: dict, root: Path, places, folder: bool):
    """(when, new place or "") of a path that git once had at one of these places, followed through later moves; None when it
    never did. A folder counts as moved when the file that left it last kept its place inside it."""
    for key in places:
        was = key if key in gone else next((k for k in gone if folder and k.startswith(key + "/")), "")
        if not was:
            continue
        (when, new), seen, inside = gone[was], {was}, was[len(key):]
        while new in gone and new not in seen and not (root / new).exists():
            seen.add(new)
            when, new = gone[new]
        if inside:
            new = new[:-len(inside)] + "/" if new.endswith(inside) else ""
        return when, new
    return None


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


def check(unit: Path, names_all: bool = False, records: bool = False) -> list[dict]:
    unit = unit.resolve()
    base = unit if unit.is_dir() else unit.parent
    root = repo_root(base)
    names, rels = index_repo(root)
    past = departures(root)
    gone, modules = past or ({}, ())
    issues, asked = [], []
    for md in doc_files(unit, records)[0]:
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
                if not looks_like_path(tok) or exists(tok, base, md, root, names, rels):
                    continue
                places = places_of(tok.rstrip("/"), (md.parent, base, root), root)
                if any(x.startswith(modules) for x in places):   # a submodule's files are not in this git
                    continue
                was = fate(gone, root, places, tok.endswith("/"))
                if was and was[1]:
                    issues.append({"file": rel, "line": n, "code": "moved-path", "message": f"`{tok}` moved to `{was[1]}` {was[0]}",
                                   "hint": "read that change, then name the place the line means now"})
                elif anchored(tok, base, md, root, names_all) or was and "/" in tok:
                    for b in (md.parent, base, root):
                        other = (places_of("no-such-name", (b,), root) or [""])[0]
                        asked += [(len(issues), x + "/" * tok.endswith("/"), other) for x in places_of(tok.rstrip("/"), (b,), root)]
                    why = f": deleted {was[0]}" if was else ", and git never had it here" if past else ""
                    issues.append({"file": rel, "line": n, "code": "missing-path",
                                   "message": f"`{tok}` is not in the repo{why}",
                                   "hint": "fix the name, create the file, or add docs-check: skip to the line"})
            if CLAIM.search(line) and not any(TEST_REF.search(t) for t in toks):
                issues.append({"file": rel, "line": n, "code": "untested-claim",
                               "message": "guarantee claim names no test",
                               "hint": "cite the test that proves it in backticks (a tests file or an evals case)"})
    # a path that git ignores is made at run time or kept out on purpose, so it is not missing, unless git ignores any other name in the
    # folder it starts from too (a document tracked by force under .claude/): that is no word on the path. git stops at one beyond a symbolic link
    ask = {x for _, *pair in asked for x in pair if x and not x.startswith("../") and not any((root / p).is_symlink() for p in Path(x).parents)}
    out = set((git(root, "check-ignore", "--stdin", "-z", data="\0".join(ask).encode()) or "").split("\0")) if ask else ()
    ignored = {n for n, x, other in asked if x in out and other not in out}
    return sorted((i for n, i in enumerate(issues) if n not in ignored), key=lambda i: i["code"] != "moved-path")   # a known answer first


def cmd_docs(a) -> int:
    if not Path(a.unit).exists():
        print(f"[evergreen] docs: no such file or folder: {a.unit}", file=sys.stderr)
        return 2
    issues = check(Path(a.unit), a.names, a.all)
    if a.json:
        print(json.dumps(issues, indent=1))
    else:
        for i in issues:
            print(f"{i['file']}:{i['line']} {i['code']}: {i['message']}; {i['hint']}")
        left = doc_files(Path(a.unit), a.all)[1]
        print((f"[evergreen] docs: {len(issues)} issue(s)" if issues else "[evergreen] docs: clean")
              + (f"; {left} record(s) not read (changelogs, logs, dated notes): --all" if left else ""))
    return 1 if issues else 0


def add_parsers(sp, common) -> None:
    s = sp.add_parser("docs", parents=[common],
                      help="docs-as-tests: backticked paths must exist, guarantee claims must cite a test")
    s.add_argument("unit", help="a unit folder or one markdown file")
    s.add_argument("--json", action="store_true", help="print a JSON list, [] when clean")
    s.add_argument("--names", action="store_true", help="also check bare file names (strict; flags runtime files)")
    s.add_argument("--all", action="store_true", help="also read records: changelogs, research and test logs, dated notes, archives")
    s.set_defaults(fn=lambda a: sys.exit(cmd_docs(a)))
