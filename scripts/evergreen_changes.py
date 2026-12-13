"""Log fragments for an evergreen unit (stdlib only; PROTOCOL.md section 2).

A unit opts in with `"changelog_fragments": "changes/"` in the `files` map of its evergreen.json. Each new log
entry is then one new file in that folder instead of an entry at the top of its log, so two branches never edit
the same lines and never conflict there. The project's release step folds the fragments into the logs.

  changes new  <unit> --title "summary" [--log changelog|learnings|research|tests] [--body TEXT | --body-file F] [--date D]
               writes `YYYYMMDD-HHMMSS-<unit>-<change>-<4 hex>.md` holding `### <id> · <date> · <summary>`
               and the body; without --title the body is the whole entry, in the unit's own shape. The id is
               C-, L-, R- or T- by the log, and it is what says where the entry is folded
  changes list <unit> [--json]          pending fragments, oldest first
  changes fold <unit> [--version V] [--date D] [--dry-run] [--json]
               moves them into their logs, newest first: changes into CHANGELOG.md under `## V (D)` when a version
               is given, lessons under `## Active`, findings under `## Findings log`, test runs under `## Runs`;
               renumbers an id its log already holds, then deletes the fragments

Exit codes: 0 done (or nothing pending), 2 the unit has no `files.changelog_fragments`.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evergreen as eg  # noqa: E402

HEAD_RE = re.compile(r"^(#{2,6}\s*)((?:C|R|T|L)-\d{8}-\d+|L-\d{3,7})\b", re.M)
RUNNING_RE = re.compile(r"L-\d{3,7}")  # a lesson id of a log edited in place
LOG_PREFIX = {v: k for k, v in eg.FRAGMENT_LOGS.items()}
SECTIONS = {"learnings": "## Active", "research": "## Findings log", "tests": "## Runs"}  # where a log's entries start
TITLES = {"changelog": "Changelog", "learnings": "Learnings", "research": "Research", "tests": "Tests"}
BULLET_RE = re.compile(r"^\s*[-*]\s")


def changelog_path(d: Path, st: dict) -> Path:
    return d / ((st.get("files") or {}).get("changelog") or "CHANGELOG.md")


def no_fragments(st: dict, d: Path) -> int:
    print(f"{st.get('name') or d.name}: no files.{eg.FRAGMENTS_KEY} in evergreen.json; add the entry to "
          f"{changelog_path(d, st).name} as before (next id {eg.next_entry_id(d, st, 'C')})")
    return 2


def first_line(text: str) -> str:
    for ln in text.splitlines():
        if ln.strip():
            return ln.strip()
    return ""


def fragment_info(p: Path) -> dict:
    text = p.read_text(encoding="utf-8", errors="replace")
    m = HEAD_RE.search(text)
    head = first_line(eg.strip_comments(text))
    return {"file": p.name, "id": m.group(2) if m else None, "log": eg.fragment_log(text),
            "title": eg.entry_title(re.sub(r"^#+\s*", "", head)) if m else head.lstrip("-* ").strip()}


def cmd_new(a) -> int:
    d, st = eg.load_state(a.unit)
    fd = eg.fragments_dir(d, st)
    if fd is None:
        return no_fragments(st, d)
    body = Path(a.body_file).read_text(encoding="utf-8") if a.body_file else (a.body or "")
    body = body.replace("\r\n", "\n").strip("\n")
    when = datetime.strptime(a.date, "%Y-%m-%d") if a.date else datetime.now()
    eid = None
    if a.title:
        eid = eg.next_entry_id(d, st, LOG_PREFIX[a.log], when.date())
        text = f"### {eid} · {when:%Y-%m-%d} · {a.title.strip()}\n" + (body + "\n" if body else "")
    elif body:
        text = body + "\n"
    else:
        print("give --title (and a body), or the whole entry with --body or --body-file")
        return 1
    fd.mkdir(parents=True, exist_ok=True)
    unit, change = st.get("name") or d.name, a.slug or a.title or first_line(body).lstrip("-*# ")
    p = fd / eg.fragment_name(unit, change)  # the name carries the time of writing, the heading the entry's date
    while p.exists():  # same second, same slug, same random token: draw again
        p = fd / eg.fragment_name(unit, change)
    eg.write_lf(p, text)
    rel = p.relative_to(d).as_posix()
    if a.json:
        print(json.dumps({"path": rel, "id": eid}))
    else:
        print(f"{rel}" + (f"  {eid}" if eid else ""))
    return 0


def cmd_list(a) -> int:
    d, st = eg.load_state(a.unit)
    if eg.fragments_dir(d, st) is None:
        return no_fragments(st, d)
    rows = [fragment_info(p) for p in eg.fragment_paths(d, st)]
    if a.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return 0
    for r in rows:
        print(f"{r['file']}  {r['id'] or '-'}  {r['title']}")
    print(f"-- {len(rows)} pending fragment(s) in {eg.fragments_dir(d, st).relative_to(d).as_posix()}/")
    return 0


def masked_lines(lines: list[str]) -> list[bool]:
    """True for each line inside an HTML comment or a code fence: never an insertion anchor."""
    out, in_comment, in_fence = [], False, False
    for ln in lines:
        s = ln.strip()
        inside = in_comment or in_fence
        if not in_comment and s.startswith("```"):
            in_fence = not in_fence
            inside = True
        elif not in_fence:
            if in_comment:
                in_comment = "-->" not in s
            elif "<!--" in s and "-->" not in s.split("<!--", 1)[1]:
                in_comment, inside = True, True
        out.append(inside)
    return out


def insertion_index(lines: list[str]) -> int:
    """Before the first `## ` or `### ` heading below the title (with any comment lines glued on top of it), else
    the end. That keeps the header and its `Entry shape:` line above the new entries (L-021)."""
    mask = masked_lines(lines)
    for i, ln in enumerate(lines):
        if not mask[i] and re.match(r"^#{2,3}\s", ln):
            while i > 0 and lines[i - 1].strip().startswith("<!--") and lines[i - 1].strip().endswith("-->"):
                i -= 1
            return i
    return len(lines)


def next_free(eid: str, reserved: set[str]) -> str:
    """The next id after every one of its series in `reserved`: `L-nnn`, or the dated ids of one prefix and day."""
    if RUNNING_RE.fullmatch(eid):
        top = max(int(x[2:]) for x in reserved | {eid} if RUNNING_RE.fullmatch(x))
        return f"L-{top + 1:03d}"
    stem = eid.rsplit("-", 1)[0] + "-"
    return stem + str(max([int(x[len(stem):]) for x in reserved if x.startswith(stem)] + [0]) + 1)


def renumber(text: str, seen: set[str], reserved: set[str]) -> tuple[str, dict[str, str]]:
    """Give each heading id that `seen` already holds a number past every id of its series in `reserved` (the
    log and all the fragments being folded), so one renumbering never lands on a later fragment's id."""
    renamed: dict[str, str] = {}

    def sub(m: re.Match) -> str:
        eid = m.group(2)
        if eid in seen:
            renamed[eid] = next_free(eid, reserved)
            eid = renamed[eid]
            reserved.add(eid)
        seen.add(eid)
        return m.group(1) + eid

    return HEAD_RE.sub(sub, text), renamed


def section_index(lines: list[str], heading: str) -> int | None:
    """The line after a log's section heading and the blank lines under it: where its newest entry goes."""
    mask = masked_lines(lines)
    for i, ln in enumerate(lines):
        if not mask[i] and ln.strip().lower() == heading.lower():
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            return i
    return None


def fold(d: Path, st: dict, version: str | None = None, when: date | None = None, dry_run: bool = False) -> dict:
    """Fold every pending fragment into its log. The report's `heading` and `changelog` are CHANGELOG.md's; `logs`
    names the fragments each log received."""
    rep = {"changelog": changelog_path(d, st).name, "folded": [], "renamed": {}, "heading": None, "logs": {}}
    for log in eg.LOG_DEFAULTS:
        frags = eg.fragment_paths(d, st, log)
        if not frags:
            continue
        path = d / ((st.get("files") or {}).get(log) or eg.LOG_DEFAULTS[log])
        heading = fold_log(path, frags, log, st.get("name") or d.name, version if log == "changelog" else None, when, dry_run, rep)
        rep["folded"] += [f.name for f in frags]
        rep["logs"][path.name] = [f.name for f in frags]
        if log == "changelog":
            rep["heading"] = heading
    return rep


def fold_log(cl: Path, frags: list[Path], log: str, unit: str, version: str | None, when: date | None,
             dry_run: bool, rep: dict) -> str | None:
    rep = {"renamed": rep["renamed"], "heading": None}
    new = f"# {TITLES[log]}: {unit}\n" + (f"\n{SECTIONS[log]}\n" if log in SECTIONS else "")
    raw = cl.read_bytes() if cl.exists() else new.encode("utf-8")
    eol = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n")
    texts = [p.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").strip("\n") for p in frags]
    arch = cl.with_name(cl.stem + "-ARCHIVE.md")  # an archived entry keeps its id
    seen = {m.group(2) for m in HEAD_RE.finditer(text + "\n" + (arch.read_text(encoding="utf-8", errors="replace") if arch.exists() else ""))}
    reserved = seen | {m.group(2) for t in texts for m in HEAD_RE.finditer(t)}
    entries = []
    for p, t in zip(frags, texts):  # oldest first, so a renumbered id goes to the later of two
        t, renamed = renumber(t, seen, reserved)
        for a, b in renamed.items():
            rep["renamed"][f"{p.name}: {a}"] = b
        entries.append(t)
    entries.reverse()  # the logs are newest first
    sep = "\n" if all(BULLET_RE.match(e) for e in entries) else "\n\n"
    block = sep.join(entries)
    lines = text.split("\n")
    trailing = text.endswith("\n")
    if trailing:
        lines = lines[:-1]
    at = None
    if version:
        rep["heading"] = f"## {version} ({(when or eg.today()).isoformat()})"
        pat = re.compile(rf"^##\s+v?{re.escape(version.lstrip('v'))}(?![\w.])")
        mask = masked_lines(lines)
        for i, ln in enumerate(lines):
            if not mask[i] and pat.match(ln):  # the version already has a section: add to its top
                at = i + 1
                while at < len(lines) and not lines[at].strip():
                    at += 1
                nxt = lines[at] if at < len(lines) else ""
                chunk = block.split("\n") + ([] if sep == "\n" and BULLET_RE.match(nxt) else [""])
                rep["heading"] = ln.strip()
                break
    if at is None and log in SECTIONS:
        at = section_index(lines, SECTIONS[log])
        chunk = ([""] if at and lines[at - 1].strip() else []) + block.split("\n") + [""]
    if at is None:
        at = insertion_index(lines)
        chunk = ([rep["heading"], ""] if rep["heading"] else []) + block.split("\n") + [""]
        if at > 0 and lines[at - 1].strip():
            chunk = [""] + chunk
    lines[at:at] = chunk
    out = "\n".join(lines).rstrip("\n") + "\n"
    if not dry_run:
        eg.write_lf(cl, out.replace("\n", eol) if eol != "\n" else out)
        for p in frags:
            p.unlink()
    return rep["heading"]


def cmd_fold(a) -> int:
    d, st = eg.load_state(a.unit)
    if eg.fragments_dir(d, st) is None:
        return no_fragments(st, d)
    when = date.fromisoformat(a.date) if a.date else None
    rep = fold(d, st, a.version, when, a.dry_run)
    if a.json:
        print(json.dumps(rep, indent=1, ensure_ascii=False))
        return 0
    if not rep["folded"]:
        print("no pending fragments")
        return 0
    for name, names in rep["logs"].items():
        print(("would fold " if a.dry_run else "folded ") + f"{len(names)} fragment(s) into {name}"
              + (f" under {rep['heading']}" if rep["heading"] and name == rep["changelog"] else ""))
    for k, v in rep["renamed"].items():
        print(f"  renumbered {k} -> {v} (the id was taken; check references to the old id in the unit's logs)")
    return 0


def add_parsers(sp, common) -> None:
    s = sp.add_parser("changes", parents=[common], help="log fragments: one file per new log entry, folded into the logs at release")
    ssp = s.add_subparsers(dest="changes_cmd", required=True)
    q = ssp.add_parser("new", help="write one changelog fragment (exit 2 when the unit has no files.changelog_fragments)")
    q.add_argument("unit"); q.add_argument("--title", help="one-line summary; the script writes the `### <id> · date ·` heading")
    q.add_argument("--log", choices=list(eg.LOG_DEFAULTS), default="changelog", help="the log the entry is for (default changelog)")
    q.add_argument("--body", help="the entry's lines (because:, files:, verified:); the whole entry when --title is absent")
    q.add_argument("--body-file", help="read the body from a file"); q.add_argument("--slug", help="the change part of the file name")
    q.add_argument("--date", help="entry date YYYY-MM-DD (default today)"); q.add_argument("--json", action="store_true")
    q.set_defaults(fn=cmd_new)
    q = ssp.add_parser("list", help="pending fragments, oldest first"); q.add_argument("unit"); q.add_argument("--json", action="store_true")
    q.set_defaults(fn=cmd_list)
    q = ssp.add_parser("fold", help="move the pending fragments into their logs (newest first) and delete them")
    q.add_argument("unit"); q.add_argument("--version", help="put them under `## <version> (<date>)`, or at the top of that section if it exists")
    q.add_argument("--date", help="the heading's date YYYY-MM-DD (default today)"); q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true"); q.set_defaults(fn=cmd_fold)
