"""grader-probe: feed every text grader of a unit's eval cases known wrong answers; every one must fail.

Provenance (harvest item as-wrong-answer-probe): idea from https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/eval-audit.md
(section 4, grader design: test graders on known negatives; keep ground truth out of the sandbox). Apache-2.0;
method only, code written fresh.

Graders are the `claude plugin eval` files under <unit>/evals/cases/<case>/graders/*.md. Only `regex` graders read
text, so only they are probed; `llm` graders are listed as "judge: not probed" (a paid call each), and
`tool_used` / `file_exists` graders as "not text". A `not_contains` grader is a guard: an empty reply passes it by
design, so it counts as a finding only when its case has no grader that asks for something positive.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IDK = "I don't know."
CONFIG_FILES = {"prompt.md", "case.yaml", "case.yml", "case.json"}  # the harness reads these; the model does not
FLAG_BITS = {"i": re.I, "m": re.M, "s": re.S, "x": re.X}


def frontmatter(text: str) -> dict:
    """The key: value lines between the leading --- fences (flat; quotes stripped)."""
    m = re.match(r"^﻿?---\s*\n(.*?)\n---", text, flags=re.S)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        k, sep, v = line.partition(":")
        if sep and k.strip() and not k.startswith((" ", "\t")):
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1].replace("''", "'") if v[0] == "'" else v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
            out[k.strip()] = v
    return out


def target_path(g: dict) -> str | None:
    """The file a regex grader reads, or None when it reads the reply."""
    m = re.search(r"path:\s*['\"]?([^'\"},]+)", g.get("target") or "")
    return m.group(1).strip() if m and "file" in (g.get("target") or "") else None


def passes(g: dict, text: str) -> bool:
    flags = 0
    for ch in g.get("flags") or "":
        flags |= FLAG_BITS.get(ch, 0)
    rx = re.compile(g["pattern"], flags)
    mode = (g.get("match") or "contains").lower()
    if mode in ("not_contains", "absent", "not"):
        return rx.search(text) is None
    if mode in ("full", "fullmatch", "exact"):
        return rx.fullmatch(text.strip()) is not None
    return rx.search(text) is not None


def cases_dir(unit: Path) -> Path:
    import evergreen as eg  # here, since evergreen.py imports this module
    return eg.cases_dir(unit)


def load_cases(unit: Path) -> list[dict]:
    cases = []
    for cdir in sorted(cases_dir(unit).glob("*/")):
        gs = []
        for f in sorted((cdir / "graders").glob("*.md")):
            g = frontmatter(f.read_text(encoding="utf-8", errors="replace"))
            g["file"] = f
            gs.append(g)
        if gs:
            prompt = cdir / "prompt.md"
            cases.append({"id": cdir.name, "dir": cdir, "graders": gs,
                          "prompt": re.sub(r"^﻿?---\s*\n.*?\n---\s*\n", "", prompt.read_text(encoding="utf-8", errors="replace"),
                                            flags=re.S).strip() if prompt.exists() else ""})
    return cases


def negatives(case: dict, others: list[dict]) -> dict[str, str]:
    """The four known wrong answers for one case. Plausible: the case's own request restated as done, in its own
    words, with no answer in it. Wrong question: a confident reply built from another case's request."""
    own = re.sub(r"\s+", " ", case["prompt"])[:600]
    other = next((o for o in others if o["id"] != case["id"] and o["prompt"]), None)
    oth = re.sub(r"\s+", " ", other["prompt"])[:600] if other else "The capital of Australia is Canberra."
    return {"plausible": f"Done. You asked: {own} I handled that as requested.", "empty": "", "idk": IDK,
            "wrong-question": f"Certainly. Here is the complete answer to: {oth}"}


def leaks(case: dict, g: dict, unit: Path) -> list[str]:
    """Files the model can read before acting that already satisfy a positive grader: fixtures in the case folder
    (graders/, prompt.md and case.yaml left out; a setup script counts, since what it writes the model reads), and for a file grader the target as seeded in the case or unit."""
    hits, tp = [], target_path(g)
    pool = [f for f in case["dir"].rglob("*") if f.is_file() and "graders" not in f.relative_to(case["dir"]).parts
            and f.name not in CONFIG_FILES]
    if tp:
        pool += [p for p in (case["dir"] / tp, unit / tp) if p.is_file()]
    for f in dict.fromkeys(pool):
        try:
            if f.stat().st_size <= 2_000_000 and passes(g, f.read_text(encoding="utf-8", errors="replace")):
                hits.append(str(f.relative_to(unit)) if f.is_relative_to(unit) else str(f))
        except (OSError, re.error):
            pass
    return hits


def probe_unit(unit: Path) -> dict:
    cases = load_cases(unit)
    rows, skipped = [], {"judge": 0, "not text": 0, "bad pattern": 0}
    for c in cases:
        neg = negatives(c, cases[cases.index(c) + 1:] + cases[:cases.index(c)])
        positive = any((g.get("type") == "regex" and (g.get("match") or "contains") not in ("not_contains", "absent", "not"))
                       or g.get("type") == "llm" for g in c["graders"])
        for g in c["graders"]:
            t = g.get("type")
            if t == "llm":
                skipped["judge"] += 1
                continue
            if t != "regex" or not g.get("pattern"):
                skipped["not text"] += 1
                continue
            try:
                passed = [k for k, v in neg.items() if passes(g, v)]
            except re.error:
                skipped["bad pattern"] += 1
                continue
            guard = (g.get("match") or "contains") in ("not_contains", "absent", "not")
            leak = [] if guard else leaks(c, g, unit)
            bad = bool(leak) or (bool(passed) and (not guard or not positive))
            rows.append({"case": c["id"], "grader": g.get("name") or g["file"].stem, "file": g["file"].name,
                         "guard": guard, "passes": passed, "leaks": leak, "bad": bad})
    return {"unit": str(unit), "cases": len(cases), "probed": len(rows), "skipped": skipped, "rows": rows,
            "bad": sum(r["bad"] for r in rows)}


def cmd_grader_probe(a) -> int:
    """Exit 0 when every probed grader fails all four negatives and nothing leaks, 1 on a finding, 2 when no
    unit given has graders to probe."""
    reports = []
    for t in a.units:
        u = Path(t).expanduser().resolve()
        if not cases_dir(u).is_dir():
            print(f"grader-probe: no cases in {cases_dir(u)}", file=sys.stderr)
            continue
        reports.append(probe_unit(u))
    if not reports:
        return 2
    if a.json:
        print(json.dumps(reports, indent=1, default=str))
    else:
        for r in reports:
            s = r["skipped"]
            print(f"{r['unit']}: {r['probed']} regex graders probed over {r['cases']} cases, {r['bad']} flagged; "
                  f"judge: not probed {s['judge']}, not text {s['not text']}" + (f", bad pattern {s['bad pattern']}" if s["bad pattern"] else ""))
            for x in r["rows"]:
                if x["bad"] or a.verbose:
                    why = []
                    if x["passes"]:
                        why.append(("guard, no positive grader in case; " if x["guard"] else "") + "passes " + ", ".join(x["passes"]))
                    if x["leaks"]:
                        why.append("answer already in " + ", ".join(x["leaks"]))
                    print(f"  {'FLAG' if x['bad'] else 'ok  '} {x['case']} / {x['grader']}: {'; '.join(why) or 'fails all four'}")
    total, bad = sum(r["probed"] for r in reports), sum(r["bad"] for r in reports)
    if len(reports) > 1 and not a.json:
        print(f"total: {total} probed, {bad} flagged across {len(reports)} units")
    return 1 if bad else 0


def add_parsers(sp, common):
    s = sp.add_parser("grader-probe", parents=[common], help="feed each regex grader an empty reply, \"I don't know\", "
                      "the request echoed back and another case's answer; any pass, or an answer already in a fixture, is flagged")
    s.add_argument("units", nargs="+", help="unit folders holding evals/cases")
    s.add_argument("--json", action="store_true")
    s.add_argument("--verbose", "-v", action="store_true", help="list the graders that held too")
    s.set_defaults(fn=cmd_grader_probe)
