"""review / review-read: put a unit's failing eval cases on an askwright page, one case per screen, and read the
human's verdicts back into evals/review-feedback.json for the next tuning round.

Provenance (harvest item as-review-viewer): idea from https://github.com/anthropics/skills/blob/6e83444/skills/skill-creator/eval-viewer/generate_review.py
(a review page that shows one eval case per screen with its prompt, output, grades, the previous round collapsed
and the earlier feedback, plus a benchmark view; the human's notes are saved to a file the next round reads).
Apache-2.0; method only, code written fresh. The page itself is askwright's: this module only writes the question
set and reads its answers.json, so askwright is needed to answer but not to build or read.

Input: <unit>/evals/results/*/aggregate-result.json from `claude plugin eval`. For each case the newest file that
holds it is the current round and the one before is the previous round. A case is reviewed when its `with` arm
passed fewer than all runs (`--all` takes every case). The reply text is shown only when the run's trace file still
exists; `claude plugin eval` writes traces to a temp folder, so usually only grader explanations are left.

Output: <set>/questions.json (askwright format 1) and <set>/review-manifest.json (question id to case and round).
`review-read` appends each answered verdict to <unit>/evals/review-feedback.json:
{"cases": {"<case>": [{"round", "verdict", "label", "note", "set", "read"}]}}; evergreen-tune reads the newest entry.
Exit codes: review 0 set written or nothing failing, 2 no results; review-read 0 something read, 1 nothing answered,
2 no set or manifest.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evergreen as eg  # noqa: E402

VERDICTS = [
    ("tune-skill", "Tune the skill", "evergreen-tune works on the skill for this case."),
    ("fix-case", "Fix the case or grader", "Class harness: the case changes, the skill does not."),
    ("rerun", "Flaky: run it again first", "No edit until a re-run shows the failure holds."),
    ("accept", "Acceptable: drop it from failing", "The case leaves tests.failing as is."),
]
FEEDBACK = Path("evals") / "review-feedback.json"
MAX_PROMPT = 1500
MAX_REPLY = 3000


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def qid_of(case: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "-", case)[:64] or "case"


def result_files(unit: Path, extra: list[str] | None) -> list[Path]:
    roots = [Path(p) for p in extra] if extra else [unit / "evals" / "results"]
    out = []
    for r in roots:
        out += [r] if r.is_file() else sorted(r.glob("**/aggregate-result.json"))
    return out


def rounds(files: list[Path]) -> dict[str, list[dict]]:
    """case name -> rounds newest first: {started, file, case, ablation, cost}."""
    by: dict[str, list[dict]] = {}
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for c in d.get("cases") or []:
            if isinstance(c, dict) and c.get("name"):
                by.setdefault(c["name"], []).append({"started": d.get("startedAt") or "", "file": str(f), "case": c,
                                                     "ablation": (d.get("suite") or {}).get("ablation")})
    for v in by.values():
        v.sort(key=lambda r: r["started"], reverse=True)
    return by


def arm_rate(case: dict, arm: str) -> tuple[int, int]:
    rs = (case.get("arms") or {}).get(arm) or []
    return sum(bool(r.get("passed")) for r in rs), len(rs)


def reply_text(trace: str | None) -> str | None:
    """The last assistant text in a trace.jsonl, when the file still exists."""
    if not trace or not Path(trace).is_file():
        return None
    last = None
    try:
        for line in Path(trace).read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            msg = ev.get("message") if isinstance(ev, dict) else None
            if isinstance(msg, dict) and msg.get("role") == "assistant":
                texts = [b.get("text", "") for b in msg.get("content") or [] if isinstance(b, dict) and b.get("type") == "text"]
                if any(t.strip() for t in texts):
                    last = "\n".join(texts)
    except OSError:
        return None
    return last


def grader_rows(case: dict) -> list[list[str]]:
    rows = []
    for arm, rs in (case.get("arms") or {}).items():
        for i, r in enumerate(rs, 1):
            if r.get("error"):
                rows.append([f"{arm} {i}", "run error", "fail", str(r["error"])[:300]])
            for g in r.get("graders") or []:
                rows.append([f"{arm} {i}", str(g.get("name")), "pass" if g.get("passed") else "FAIL",
                             (g.get("explanation") or "")[:300]])
    return rows


def clip(s: str, n: int) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[:n] + " [...]"


def guess_for(case: dict) -> dict:
    ok, n = arm_rate(case, "with")
    if n and 0 < ok < n:
        return {"option": "rerun", "why": f"Passed {ok} of {n}: may be noise.", "confidence": "low"}
    return {"option": "tune-skill", "why": f"Failed every one of {n} runs.", "confidence": "low"}


def build_question(name: str, rs: list[dict], prev_fb: list[dict]) -> dict:
    cur = rs[0]["case"]
    ok, n = arm_rate(cur, "with")
    wo_ok, wo_n = arm_rate(cur, "without")
    facts = [{"label": "Round", "value": rs[0]["started"]},
             {"label": "With skill", "value": f"{ok}/{n} passed"},
             {"label": "Score", "value": str((cur.get("aggregates") or {}).get("score"))},
             {"label": "Result file", "value": rs[0]["file"]}]
    if wo_n:
        facts.insert(2, {"label": "Without skill", "value": f"{wo_ok}/{wo_n} passed"})
    blocks = [{"type": "facts", "items": facts},
              {"type": "table", "columns": ["Run", "Grader", "Result", "Explanation"], "rows": grader_rows(cur),
               "caption": "Grader results, this round"}]
    replies = [t for t in (reply_text(r.get("tracePath")) for r in (cur.get("arms") or {}).get("with") or []) if t]
    if replies:
        blocks.append({"type": "text", "text": "**Reply (with skill, run 1):**\n\n" + clip(replies[0], MAX_REPLY)})
    tabs = []
    if prev_fb:
        last = prev_fb[-1]
        tabs.append({"label": "Earlier feedback", "blocks": [{"type": "text", "text":
                     f"Round {last.get('round')}: **{last.get('label') or last.get('verdict')}**\n\n{last.get('note') or '(no note)'}"}]})
    if len(rs) > 1:
        p = rs[1]["case"]
        pok, pn = arm_rate(p, "with")
        tabs.append({"label": "Previous round", "blocks": [
            {"type": "facts", "items": [{"label": "Round", "value": rs[1]["started"]},
                                        {"label": "With skill", "value": f"{pok}/{pn} passed"}]},
            {"type": "table", "columns": ["Run", "Grader", "Result", "Explanation"], "rows": grader_rows(p)}]})
    q = {"id": qid_of(name), "kind": "choice", "title": clip(name, 80),
         "question": f"What should the next tuning round do about {name}?",
         "why": "The pick and the note go to evals/review-feedback.json, which evergreen-tune reads before it edits.",
         "background": "The eval prompt:\n\n" + clip(cur.get("promptMarkdown") or "(no prompt recorded)", MAX_PROMPT),
         "one_pager": blocks,
         "options": [{"id": i, "label": lab, "consequence": c} for i, lab, c in VERDICTS],
         "guess": guess_for(cur)}
    if tabs:
        q["tabs"] = tabs
    return q


def benchmark_tab(by: dict[str, list[dict]]) -> dict:
    rows = []
    for name in sorted(by):
        c = by[name][0]["case"]
        ok, n = arm_rate(c, "with")
        wo_ok, wo_n = arm_rate(c, "without")
        cost = sum(float(r.get("costUsd") or 0) for rs in (c.get("arms") or {}).values() for r in rs)
        rows.append([name, f"{ok}/{n}", f"{wo_ok}/{wo_n}" if wo_n else "-", f"{cost:.2f}", by[name][0]["started"][:10]])
    return {"label": "Benchmark", "blocks": [{"type": "table", "columns": ["Case", "With", "Without", "Cost USD", "Round"],
                                              "rows": rows, "caption": "Newest round of every case"}]}


def load_feedback(unit: Path) -> dict:
    """The verdicts so far. Nothing rebuilds them, so ValueError or OSError when the file is damaged or in use."""
    return eg.read_store(unit / FEEDBACK, {"cases": {}}, lambda d: isinstance(d, dict) and isinstance(d.get("cases"), dict))


def build(unit: Path, out: Path | None = None, results: list[str] | None = None, take_all: bool = False,
          project: str | None = None) -> dict:
    by = rounds(result_files(unit, results))
    if not by:
        return {"ok": False, "reason": "no aggregate-result.json", "count": 0}
    try:
        fb = load_feedback(unit)["cases"]
    except (OSError, ValueError) as e:
        print(f"[evergreen] {unit / FEEDBACK} cannot be read, so no earlier feedback is shown: {e}", file=sys.stderr)
        fb = {}
    picked = [n for n in sorted(by) if take_all or (lambda r: r[1] and r[0] < r[1])(arm_rate(by[n][0]["case"], "with"))]
    summary = {"ok": True, "cases": len(by), "count": len(picked),
               "with_reply": sum(1 for n in picked if any(reply_text(r.get("tracePath"))
                                 for r in (by[n][0]["case"].get("arms") or {}).get("with") or [])),
               "with_previous_round": sum(1 for n in picked if len(by[n]) > 1),
               "with_earlier_feedback": sum(1 for n in picked if fb.get(n))}
    if not picked:
        return summary
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = out or unit / "evals" / "review" / stamp
    out.mkdir(parents=True, exist_ok=True)
    qs = [build_question(n, by[n], fb.get(n) or []) for n in picked]
    data = {"askwright": 1, "id": f"eval-review-{unit.name}-{stamp}"[:64], "title": f"Review failing evals: {unit.name}",
            "context": f"{len(qs)} of {len(by)} eval cases of {unit.name} need a verdict before the next tuning round.",
            "asked_by": f"evergreen review, {now()[:10]}", "project": project or unit.name, "created": now(),
            "continue_prompt": f"Run `evergreen.py review-read {unit} --set {out}` and then evergreen-tune on {unit.name}.",
            "tabs": [benchmark_tab(by)], "questions": qs}
    (out / "questions.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    man = {"unit": str(unit), "built": now(),
           "questions": {q["id"]: {"case": n, "round": by[n][0]["started"], "file": by[n][0]["file"]} for q, n in zip(qs, picked)}}
    (out / "review-manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    summary["set"] = str(out)
    return summary


def read_back(unit: Path, set_dir: Path) -> dict:
    try:
        man = json.loads((set_dir / "review-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "reason": "no review-manifest.json in the set", "count": 0}
    try:
        ans = json.loads((set_dir / "answers.json").read_text(encoding="utf-8")).get("answers") or {}
    except (OSError, ValueError, AttributeError):
        ans = {}
    try:
        fb = load_feedback(unit)
    except (OSError, ValueError) as e:
        return {"ok": False, "reason": f"{unit / FEEDBACK} cannot be read ({e}); nothing was written, repair it or move it away", "count": 0}
    labels = {i: lab for i, lab, _ in VERDICTS}
    got = []
    for qid, meta in man.get("questions", {}).items():
        a = ans.get(qid) or {}
        if a.get("held") or a.get("source") == "remote":  # remote answers wait for the owner in askwright
            continue
        choice, note = a.get("choice"), (a.get("note") or "").strip()
        if not choice and not note:
            continue
        entry = {"round": meta.get("round"), "verdict": choice, "label": labels.get(choice, choice), "note": note,
                 "set": str(set_dir), "read": now()}
        hist = fb["cases"].setdefault(meta["case"], [])
        if hist and hist[-1].get("round") == entry["round"] and hist[-1].get("set") == entry["set"]:
            hist[-1] = entry  # re-reading the same set replaces, never duplicates
        else:
            hist.append(entry)
        got.append({"case": meta["case"], **entry})
    if got:
        p = unit / FEEDBACK
        p.parent.mkdir(parents=True, exist_ok=True)
        eg.replace_file(p, json.dumps(fb, indent=1, ensure_ascii=False) + "\n")
    return {"ok": True, "count": len(got), "of": len(man.get("questions", {})), "feedback": str(unit / FEEDBACK), "read": got}


def cmd_review(a) -> int:
    r = build(Path(a.unit), Path(a.out) if a.out else None, a.results, a.all, a.project)
    if a.json:
        print(json.dumps(r, indent=1))
    elif not r["ok"]:
        print(f"review: {r['reason']} under {a.unit}")
    else:
        print(f"review: {r['count']} of {r['cases']} cases to review; reply text for {r.get('with_reply', 0)}, "
              f"previous round for {r.get('with_previous_round', 0)}, earlier feedback for {r.get('with_earlier_feedback', 0)}")
        if r.get("set"):
            print(f"set: {r['set']}\nnext: ask.py lint {r['set']} && ask.py serve {r['set']}")
    return 0 if r["ok"] else 2


def cmd_review_read(a) -> int:
    r = read_back(Path(a.unit), Path(a.set))
    if a.json:
        print(json.dumps(r, indent=1))
    elif not r["ok"]:
        print(f"review-read: {r['reason']}")
    else:
        print(f"review-read: {r['count']} of {r['of']} answered -> {r['feedback']}")
        for g in r["read"]:
            print(f"  {g['case']}: {g['label']}" + (f" ({g['note'][:80]})" if g["note"] else ""))
    if not r["ok"]:
        return 2
    return 0 if r["count"] else 1


def add_parsers(sp, common) -> None:
    p = sp.add_parser("review", parents=[common], help="put failing eval cases on an askwright page, one per screen")
    p.add_argument("unit")
    p.add_argument("--out", help="set folder (default <unit>/evals/review/<stamp>)")
    p.add_argument("--results", nargs="+", help="result folders or aggregate-result.json files")
    p.add_argument("--all", action="store_true", help="every case, not only those that failed a run")
    p.add_argument("--project", help="askwright project name (default the unit folder name)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_review)
    r = sp.add_parser("review-read", parents=[common], help="read a review set's answers into evals/review-feedback.json")
    r.add_argument("unit")
    r.add_argument("--set", required=True)
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_review_read)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    add_parsers(ap.add_subparsers(dest="cmd"), argparse.ArgumentParser(add_help=False))
    ns = ap.parse_args()
    sys.exit(ns.fn(ns) if getattr(ns, "fn", None) else 2)
