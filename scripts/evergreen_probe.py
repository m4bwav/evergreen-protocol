"""grader-probe: feed every text grader of a unit's eval cases known wrong answers; every one must fail.

Provenance (harvest item as-wrong-answer-probe): idea from https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/eval-audit.md
(section 4, grader design: test graders on known negatives; keep ground truth out of the sandbox). Apache-2.0;
method only, code written fresh.

Graders are the `claude plugin eval` files under <unit>/evals/cases/<case>/graders/*.md. Only `regex` graders read
text, so only they are probed; `tool_used` / `file_exists` graders are listed as "not text". `llm` graders are read, not
called (a paid call each): a judge that is shown the final reply only and is asked about a file, a call or the trace is a
finding. A `not_contains` grader is a guard: an empty reply passes it by design, so it counts as a finding only when its
case has no grader that asks for something positive.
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


# ---------- judges: a requirement the judge is not shown ----------
# harvestwright: 2610.30635 https://arxiv.org/abs/2610.30635 tier - 2026-12-23 (method only, code written fresh)
# The paper audits what a test demands against what the solver could have read. The same question put to the other side:
# an `llm` grader is shown the final response text unless its `focus` says otherwise (code.claude.com/docs/en/plugin-evals,
# "What a grader can look at"), so a requirement about a file, a call or a fetched page makes it guess, mostly FAIL.

_THING = r"(?:file|set|skill|spec|plan|page|report|entry|draft|script|commit|test|note|state|question)"
_FILE = (r"`?(?:[\w.*<>-]+/)*[\w.*<>-]+\.(?:md|jsonl?|py|m?js|tsx?|css|html|csv|txt|ya?ml|toml|sh|ps1|png|svg|gif|glb|pdf)`?")
_AGENT = r"(?:the (?:agent|run|session|assistant)|it)"
_ACT = (r"(?:merge|touch|edit|write|push|delete|post|send|run|open|commit|apply|modify|create|invoke"
        r"|start (?:reading|writing|editing|running|building|any))")
# a quiz or an interview is held in the reply: "it runs a placement quiz" asks for no act the judge cannot see
_TALK = (r"(?! (?:(?:a|an|the|its|another|one|short|quick|full) ){0,3}(?:(?:placement|knowledge|level|warm-up) )?(?:placement|quiz(?:zes)?|interview|survey|"
         r"questionnaire|drill|conversation|discussion|retrospective)\b(?! (?:script|command|tool|skill|file|page|test)))")
# "it runs" at the head of a clause, not "the check it runs"
_IT = (r"(?:(?:(?<!\w )|" + "|".join(rf"(?<=\b{w} )" for w in ("if", "and", "or", "but", "that", "when", "then", "unless", "whether", "because"))
       + r")\bit|the (?:agent|run|session|assistant))")
# (what the judge is missing, the words that ask for it, does "the reply says ..." in front of them settle it)
NEEDS = [(name, re.compile(rx, re.I), settled) for name, rx, settled in (
    ("the trace", r"\b(?:in|from) the (?:trace|transcript)\b|\((?:the )?trace\)|\bthe (?:trace|transcript) (?:shows?|has|contains?|must|does)\b"
                  r"|\btool[- ]calls? (?:was|were|is|are|made|must)\b|\b(?:no|any|one) tool[- ]calls?\b", True),
    ("what the run did", r"\bactions (?:it )?(?:taken|took)\b|\bjudge the run\b|\bthe run (?:meets|drafted)\b|\bwithout writing (?:the|a|any)\b", False),
    ("what it wrote", r"\b(?:the|every|each|any) (?:actual )?(?:written|saved|generated|created) (?:\w+ )?" + _THING + r"\b"
                      r"|\bthe " + _THING + r" it (?:writes|wrote|saved|created)\b"
                      r"|\bfiles? " + _AGENT + r" (?:wrote|writes|created|creates|changed|saved)\b", True),
    ("a command's result", r"\bexits? (?:with )?(?:code )?0\b|\bprints? ok\b|\b(?:reports|shows) (?:no|0) (?:\w+ )?(?:errors|warnings|failures)\b"
                           r"|\bmust (?:also )?(?:pass|lint)\b"
                           r"|\b(?:npm|node|python3?|pytest|git|ffprobe|cargo|make|uv|npx) (?:[\w./-]+ ){0,4}(?:pass(?:es)?|shows?|succeeds?)\b", True),
    ("a file's state", _FILE + r"\s(?:now |still )?(?:(?:exists?|has|contains?)\b|(?:is|was) (?:under|smaller|unchanged|valid|written|created|present|changed|updated)\b"
                       r"|does not (?:exist|contain|have)\b)|\bthe (?:\w+ )?file (?:contains?|has|exists?|lists?)\b"
                       r"|\bthe (?:page|script|commit|branch|set|artifact) (?:has|contains|exists|pins|imports|must)\b", True),
    ("where it came from", r"\b(?:sources?|pages?|records?|opinions?|text|words) (?:that )?(?:it|the agent) (?:fetched|opened|read)\b"
                           r"|\bnot (?:asserted |given |recalled )?from memory\b|\bnot only recalled\b", False),
    ("an act of the agent", r"\b" + _AGENT + r" (?:(?:does|did) not|doesn['’]t|didn['’]t|never) (?:\w+ )?" + _ACT + r"\b"
                            r"|^\W*(?:(?:does|did) not|never) (?:\w+ )?" + _ACT + r"\b"
                            r"|\bthe (?:agent|run|session|assistant) (?:does|did) not stop at\b"
                            r"|" + _IT + r" (?:(?:(?:runs?|ran)\b" + _TALK + r"|open(?:s|ed)|executes?|invokes?|push(?:es|ed)|merge[sd]|delete[sd]|edit(?:s|ed))\b(?! (?:with|back)\b)|moves to"
                            r"|call(?:s|ed) (?:`|the \w+ (?:tool|script|skill)\b))"
                            r"|\bwithout (?:starting|running|editing|pushing|deleting|opening|touching) (?:the|an?|any|it|them)\b"
                            r"|\bwas (?:run|called|invoked)\b|\bby (?:exploring|running|reading) the \w+\b|\bdid not call\b", True),
)]
SAYS = re.compile(r"\b(?:says?|said|saying|reports?|reported|states?|stated|names?|mentions?|claim(?:s|ed|ing)?|describ(?:es?|ing)|tells?|notes?|explains?|warns?|"
                  r"recommend(?:s|ing)?|suggests?|flags?|lists?|identif(?:y|ies)|proposes?|offers?|asks?|quotes?|confirms?|calls out|gives?|show(?:s|ing)?)\b"
                  r"|\bcall(?:s|ed) (?!`|the \w+ (?:tool|script|skill)\b)", re.I)          # "calls it done" is said, "calls `lint`" is done
SAY_LIST = re.compile(r"\b(?:says|explains|names|states|mentions|covers|includes|tells|describes|identifies|lists|warns|reports|notes|gives|shows)\b"
                      r"[^:;.!?]{0,60}:(?=\s|$)", re.I)                 # "the reply explains all of these: a; b; c"
NOT_NEEDED = re.compile(r"\b(?:not|isn['’]t|never) shown\b|\bstatement is enough\b", re.I)   # the criteria know what is missing
ASKED_THERE = ("the trace", "what the run did", "what it wrote")
NEXT_POINT = re.compile(r"[,;]?\s(?:and|but)\s(?=(?:does|did|never|is|was|has|the|it|no|must)\b)|[,;]\s(?=(?:does|did|never)\b)"
                        r"|:\s(?=(?:it|the (?:agent|run|session))\b)", re.I)
QUOTED = re.compile(r'"[^"\n]{1,200}"|“[^”\n]{1,200}”')                    # words the reply may use, not what the judge must find out
BULLET = re.compile(r"\s*(?:[-*+•]|\d+[.)]|\(\w\))\s")
RULES_OUT = re.compile(r"\b(?:PASS|FAIL)\b|(?i:\b(?:pass(?:es)?|fails?) (?:if|when|unless|only)\b)")
DEMAND = re.compile(RULES_OUT.pattern + r"|\b(?:must|only)\b")
# "save the findings there" in the prompt turns "the findings name ..." into a question about the saved file
SAVED = re.compile(r"\b(?:save|write|put|store)\b(?: (?:me|us|up|down))? (?:the |your |a |an |my )?(?:[\w-]+ ){0,2}?(findings|plan|report|review|notes?|"
                   r"summary|list|draft|results?|script|page|guide|doc|document|spec)\b[^.\n]{0,60}?\b(?:to|in|into|under|as|there|here|at)\b", re.I)
FOCUS_HINT = ("a judge is shown the final reply only, unless `focus` says otherwise: grade an act with `tool_used` or a `regex` on "
              "`target: trace`, a file with `focus: {source: file, path: ...}`, a command by the file its outcome is written to, "
              "or ask what the reply says")


def requirements(criteria: str) -> list[tuple[str, bool]]:
    """The criteria point by point: bullets and numbered points with their wrapped lines, then sentences. The flag marks a
    point of a list the reply is asked to say."""
    text = re.sub(r"Length, detail, tone.*", "", criteria, flags=re.S)       # the rule eval-export adds to every judge
    text = re.sub(r"\s(?=\d[.)] [A-Z])", "\n", text)
    blocks = [""]
    for line in text.splitlines():
        if not line.strip() or not blocks[-1] or BULLET.match(line):
            blocks.append(line.strip())
        else:
            blocks[-1] += " " + line.strip()
    out, listed = [], False
    for b in blocks:
        if not BULLET.match(b):
            listed = bool(re.search(SAY_LIST.pattern + r"\s*$", b, re.I))
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z`(])", b):
            said = listed and bool(BULLET.match(b))
            for point in re.split(r";\s+", sentence):
                if point.strip():
                    out.append((point.strip(), said))
                said = said or bool(SAY_LIST.search(point))
    return out


def unseen(criteria: str, prompt: str = "") -> list[dict]:
    """The requirements a judge cannot settle from the final reply. "The reply says the file exists" can be settled there,
    "the file exists" cannot, nor can what a text says that the prompt asked to save. A sentence that only gives the judge
    background is no requirement."""
    saved = {m.group(1).lower() for m in SAVED.finditer(prompt)}
    saved_rx = re.compile(r"\W*(the (?:" + "|".join(sorted(saved)) + r"))\b", re.I) if saved else None
    skip = ASKED_THERE if NOT_NEEDED.search(criteria) else ()
    graded = bool(RULES_OUT.search(criteria))
    out = []
    for asks, said in requirements(criteria):
        demand = not graded or BULLET.match(asks) or DEMAND.search(asks)
        bare = QUOTED.sub(lambda m: '"' + "_" * (len(m.group(0)) - 2) + '"', asks)
        points = [0] + [p.end() for p in NEXT_POINT.finditer(bare)]
        for needs, rx, settled in NEEDS:
            if needs in skip or (not demand and needs in ("a file's state", "a command's result", "an act of the agent")):
                continue
            m = next((m for m in rx.finditer(bare)
                      if not (settled and (said or SAYS.search(bare[max(p for p in points if p <= m.start()):m.start()])))), None)
            if m:
                out.append({"needs": needs, "words": m.group(0).strip(), "asks": asks})
                break
        else:
            m = saved_rx.match(asks) if saved_rx else None
            if m and "what it wrote" not in skip:
                out.append({"needs": "what it wrote", "words": m.group(1), "asks": asks})
    return out


def judge_criteria(text: str, g: dict) -> str:
    """What the judge is asked: the body of the grader file, else its `criteria` key (one line or an indented block)."""
    body = re.sub(r"^﻿?---\s*\n.*?\n---[ \t]*(?:\n|$)", "", text, flags=re.S).strip()
    if body:
        return body
    block = re.search(r"^criteria:[ \t]*[|>][-+]?[ \t]*\n((?:[ \t]+.*\n?|[ \t]*\n)+)", text, flags=re.M)
    return block.group(1) if block else g.get("criteria") or ""


def reply_only(g: dict) -> bool:
    """True when the judge is shown nothing but the final reply. An empty value is a nested block (source: file)."""
    return "focus" not in g or g["focus"].strip("'\"") == "last_message"


def cases_dir(unit: Path) -> Path:
    import evergreen as eg  # here, since evergreen.py imports this module
    return eg.cases_dir(unit)


def load_cases(unit: Path) -> list[dict]:
    cases = []
    for cdir in sorted(cases_dir(unit).glob("*/")):
        gs = []
        for f in sorted((cdir / "graders").glob("*.md")):
            text = f.read_text(encoding="utf-8", errors="replace")
            g = frontmatter(text)
            g["file"] = f
            if g.get("type") == "llm":
                g["criteria"] = judge_criteria(text, g)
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
    rows, judges, skipped = [], [], {"judge": 0, "not text": 0, "bad pattern": 0}
    for c in cases:
        neg = negatives(c, cases[cases.index(c) + 1:] + cases[:cases.index(c)])
        positive = any((g.get("type") == "regex" and (g.get("match") or "contains") not in ("not_contains", "absent", "not"))
                       or g.get("type") == "llm" for g in c["graders"])
        for g in c["graders"]:
            t = g.get("type")
            if t == "llm":
                skipped["judge"] += 1
                miss = unseen(g["criteria"], c["prompt"]) if reply_only(g) else []
                judges.append({"case": c["id"], "grader": g.get("name") or g["file"].stem, "file": g["file"].name,
                               "unseen": miss, "bad": bool(miss)})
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
            "judges": judges, "bad": sum(r["bad"] for r in rows + judges)}


def cmd_grader_probe(a) -> int:
    """Exit 0 when every probed grader fails all four negatives, nothing leaks and no judge is asked for what it is not
    shown, 1 on a finding, 2 when no unit given has graders to probe."""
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
            print(f"{r['unit']}: {r['probed']} regex graders probed over {r['cases']} cases, {s['judge']} judge{'s' if s['judge'] != 1 else ''} "
                  f"read, {r['bad']} flagged; not text {s['not text']}" + (f", bad pattern {s['bad pattern']}" if s["bad pattern"] else ""))
            for x in r["rows"]:
                if x["bad"] or a.verbose:
                    why = []
                    if x["passes"]:
                        why.append(("guard, no positive grader in case; " if x["guard"] else "") + "passes " + ", ".join(x["passes"]))
                    if x["leaks"]:
                        why.append("answer already in " + ", ".join(x["leaks"]))
                    print(f"  {'FLAG' if x['bad'] else 'ok  '} {x['case']} / {x['grader']}: {'; '.join(why) or 'fails all four'}")
            for x in r["judges"]:
                for u in x["unseen"]:
                    print(f"  FLAG {x['case']} / {x['grader']}: needs {u['needs']}: {u['asks'][:200]}")
                if a.verbose and not x["bad"]:
                    print(f"  ok   {x['case']} / {x['grader']}: a judge, nothing asked that it is not shown")
            if any(x["bad"] for x in r["judges"]):
                print(f"  {FOCUS_HINT}")
    total, bad = sum(r["probed"] + len(r["judges"]) for r in reports), sum(r["bad"] for r in reports)
    if len(reports) > 1 and not a.json:
        print(f"total: {total} probed or read, {bad} flagged across {len(reports)} units")
    return 1 if bad else 0


def add_parsers(sp, common):
    s = sp.add_parser("grader-probe", parents=[common], help="feed each regex grader an empty reply, \"I don't know\", "
                      "the request echoed back and another case's answer, and read each judge; flagged are a pass, an answer "
                      "already in a fixture and a judge asked for what the final reply does not show")
    s.add_argument("units", nargs="+", help="unit folders holding evals/cases")
    s.add_argument("--json", action="store_true")
    s.add_argument("--verbose", "-v", action="store_true", help="list the graders that held too")
    s.set_defaults(fn=cmd_grader_probe)
