#!/usr/bin/env python3
# harvestwright: as-non-discriminating https://github.com/anthropics/skills/blob/6e83444/skills/skill-creator/agents/analyzer.md tier A 2026-12-04
# harvestwright: as-adoption-gates https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/cost-hillclimb.md tier A 2026-12-04
# harvestwright: as-noise-floor https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/eval-audit.md tier A 2026-12-04 (worth --power)
# harvestwright: as-mechanism-wired https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/eval-audit.md tier A 2026-12-04 (worth-knockout)
# harvestwright: as-blind-comparator https://github.com/anthropics/skills/blob/6e83444/skills/skill-creator/agents/comparator.md tier A 2026-12-04 (worth-blind)
# harvestwright: W7225195197 https://zenodo.org/records/23933444 tier - 2026-12-23 (worth-assert, never-passes; method only)
"""evergreen_worth.py - is a skill worth its tokens? The `worth` and `worth-hook` commands of evergreen.py.

Two kinds of evidence, cheapest first (protocol/TESTING.md section 8):

  static   read SKILL.md and its folder: what the skill costs (the description in every session's listing, the body
           on every use), how much of it is specific (commands, paths, versions, names the model cannot guess) rather
           than general advice the model already follows, how much repeats itself, the repo's own docs or another
           skill, what an edit added, and how often the skill is used. It can only warn; it cannot prove a skill helps.
  A/B      read `claude plugin eval` results (aggregate-result.json, a with-plugin and a without-plugin arm per case)
           for the action and outcome cases: pass rate with against without, and what the gain cost in dollars,
           turns and time. This is the proof, and when present it decides the verdict.

  usage    Skill calls and calls of the skill's scripts in Claude Code's own transcripts over 60 days, split into interactive sessions, subagents and
           headless runs (`claude -p`, the SDK: evals and scripts), so test traffic never counts as use.
  evidence what the unit's evals.json already knows: how many value cases the skill owns, which baselines passed,
           failed or were never run, and which cases pass only on the skill's own script (a process grader).

Verdicts: KEEP (a measured gain, or the same result for less), TRIM (a measured gain at a high price, or a lean
test with a suspect body), CUT (no gain beyond noise at a higher cost, a loss, or a model that already passes
without the skill), UNPROVEN (no A/B yet and nothing suspect), SUSPECT (no A/B yet and the static signals say
mostly general advice, bloat or duplication; run the A/B before investing more). FIX and SUPERSEDED are a person's
rulings, recorded with `--set`: a fixable failure, or a better tool that now does the job.

Failure modes (why a skill is useless; TESTING.md section 8): 1 never fires, 2 already known, 3 no gain, 4 worse,
5 superseded. `modes` lists the ones the evidence points to, each with the evidence.

Pure standard library; fails soft like the rest of evergreen.py.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import math
import os
import re
import tempfile
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import evergreen as eg

# Thresholds. The research behind each is in RESEARCH.md (R-20260930-1 to R-20260930-4); change them there first.
LISTING_CAP_CHARS = 1536        # Claude Code: description + when_to_use share this cap in the skill listing
BODY_TOKENS_WARN = 5000         # after compaction only the first 5,000 tokens of an invoked skill are re-attached
BODY_LINES_WARN = 500           # Anthropic's authoring guide and Cursor's rules guide: under 500 lines
SPECIFIC_SHARE_WARN = 0.40      # SkillReducer: over 60 percent of public skill bodies is not actionable
MIN_PROSE_FOR_SHARE = 8         # too few sentences to judge a share
PLATITUDE_WARN = 4              # sentences of general advice with no specific anchor
REPEAT_WARN = 0.12              # share of the body's 8-word shingles that occur twice or more
DOC_OVERLAP_WARN = 0.25         # share of the body's 8-word shingles found in the repo's README, AGENTS.md or CLAUDE.md
HEAVY_RUNS = 5                  # --heavy tops up to this many runs per arm while the gain is inside the margin
HEAVY_MAX_USD = 15.0            # --heavy default spend cap, probe included
PEER_COSINE_WARN = 0.45         # TF-IDF cosine between two skill descriptions that makes selection ambiguous
MUST_WARN = 25                  # hard imperatives (MUST, ALWAYS, NEVER, "do not report done until") that turn optional work mandatory
UPDATE_TOKENS_MIN = 150         # an edit smaller than this is never judged
UPDATE_SPECIFIC_WARN = 0.40     # share of an edit's new sentences that carry a specific anchor
UPDATE_GROWTH_WARN = 0.50       # an edit that grows the body by half or more
AB_COST_CUT = 1.15              # no gain beyond noise and this much more cost: CUT
AB_COST_TRIM = 1.50             # a real gain at this cost ratio or more: TRIM, then re-run
AB_CHEAPER = 0.85               # the same result at this cost ratio or less counts as a gain
AB_CEILING = 0.90               # the model passes the value cases this often without the skill
USAGE_DAYS = 60                 # the window for "never fires": long enough for a skill used once a month to show up
NEVER_FIRES_MIN_AGE_DAYS = 14   # a skill younger than this has not had its chance to be used
MANUAL_VERDICTS = ("KEEP", "TRIM", "FIX", "CUT", "SUPERSEDED")

GENERIC_MARKERS = re.compile(
    r"\b(best practices?|clean code|readab(?:le|ility)|maintainab(?:le|ility)|robust(?:ness)?|high[- ]quality|"
    r"be careful|carefully|thorough(?:ly)?|make sure|ensure|it is (?:important|essential|crucial)|important to|"
    r"always consider|keep in mind|remember to|don't forget|do not forget|pay attention|double[- ]check|"
    r"appropriate(?:ly)?|as needed|when necessary|if needed|where appropriate|properly|correctly|"
    r"effective(?:ly)?|efficient(?:ly)?|comprehensive(?:ly)?|clear and concise|well[- ]structured|"
    r"follow (?:the )?(?:project'?s? )?conventions|handle errors?(?: gracefully)?|edge cases|good practice|"
    r"you are an? (?:expert|senior|world[- ]class)|as an expert|step by step|strive|aim to|try to)\b",
    re.I)
ANCHOR_RES = [
    re.compile(r"`[^`\n]+`"),                                  # inline code
    re.compile(r"https?://\S+"),                               # URLs
    re.compile(r"\d"),                                         # numbers, versions, ports, dates
    re.compile(r"[\w.-]+[/\\][\w.-]+"),                        # paths
    re.compile(r"\b[\w-]+\.(?:md|json|py|sh|ps1|ya?ml|toml|js|ts|cs|txt|csv|html)\b", re.I),  # file names
    re.compile(r"(?<![\w-])--?[a-z][\w-]+"),                   # CLI flags
    re.compile(r"'[^'\n]{3,}'|\"[^\"\n]{3,}\"|‘[^’\n]{3,}’|“[^”\n]{3,}”"),  # quoted phrasings
    re.compile(r"\b[A-Z][A-Z0-9_]{2,}\b"),                     # env vars, acronyms, constants
    re.compile(r"\b[a-z]+[A-Z]\w*\b|\b[A-Z][a-z]+[A-Z]\w*\b"),  # camelCase, CamelCase identifiers
    re.compile(r"(?<=[a-z,;:] )[A-Z][a-z]{2,}"),               # a capitalised word mid-sentence: a product, tool or name
]
MUST_RE = re.compile(r"\b(?:MUST|ALWAYS|NEVER|REQUIRED)\b"  # capitals only: the shouted form
                     r"|(?i:\bdo not (?:report|say|claim) (?:done|finished|complete)\b|\bbefore (?:reporting|saying) done\b)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1\s*$", re.S | re.M)
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z`\"'(])")
VALUE_KINDS = ("action", "outcome")


# ---------- reading a skill ----------

def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Top-level `key: value` pairs from YAML frontmatter (quoted, plain, or folded `>`/`|` blocks), and the body."""
    m = eg.FM_RE.match(text)
    if not m:
        return {}, text
    fm, key, buf = {}, None, []

    def flush():
        if key is not None:
            v = " ".join(s.strip() for s in buf if s.strip())
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1].replace('\\"', '"')
            fm[key] = v

    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if km and not line[:1].isspace():
            flush()
            key, first = km.group(1).lower(), km.group(2)
            buf = [] if first in (">", "|", ">-", "|-", ">+", "|+") else [first]
        elif key is not None:
            buf.append(line)
    flush()
    return fm, text[m.end():]


def est_tokens(text: str) -> int:
    """About four characters per token for English and markdown; an estimate, labelled as one wherever shown."""
    return int(math.ceil(len(text) / 4.0))


def prose_units(body: str) -> tuple[list[str], int]:
    """Sentences, list items and table rows of the body outside code fences, headings excluded; and fenced code lines."""
    code_lines = sum(m.group(0).count("\n") - 1 for m in FENCE_RE.finditer(body))
    text = FENCE_RE.sub("\n", eg.COMMENT_RE.sub("", body))
    units, para = [], []

    def flush():
        if para:
            joined = " ".join(para)
            units.extend(s.strip() for s in SENT_SPLIT_RE.split(joined) if len(s.strip()) > 12)
            para.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or TABLE_SEP_RE.match(line):
            flush()
            continue
        if line.startswith("|"):
            flush()
            units.append(line)
            continue
        if re.match(r"^([-*+]|\d+[.)])\s+", line):
            flush()
            line = re.sub(r"^([-*+]|\d+[.)])\s+", "", line)
        para.append(line)
    flush()
    return units, code_lines


def is_specific(sentence: str) -> bool:
    return any(r.search(sentence) for r in ANCHOR_RES)


def shingles(text: str, n: int = 8) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [" ".join(words[i:i + n]) for i in range(max(0, len(words) - n + 1))]


def repeat_share(text: str) -> float:
    sh = shingles(text)
    if len(sh) < 40:
        return 0.0
    seen, dup = set(), 0
    for s in sh:
        if s in seen:
            dup += 1
        seen.add(s)
    return dup / len(sh)


def doc_overlap(body: str, docs: list[Path]) -> tuple[float, str | None]:
    """Largest share of the body's shingles that one of the given documents also contains."""
    sh = set(shingles(body))
    if len(sh) < 40:
        return 0.0, None
    best, which = 0.0, None
    for p in docs:
        try:
            other = set(shingles(p.read_text(encoding="utf-8", errors="replace")))
        except Exception:
            continue
        share = len(sh & other) / len(sh)
        if share > best:
            best, which = share, p.name
    return best, which


def tfidf_cosine(target: str, peers: dict[str, str]) -> list[tuple[float, str]]:
    """Cosine of the target description against each peer's, TF-IDF over the target plus its peers."""
    docs = {"\0target": target, **peers}
    toks = {k: eg.search_tokens(v) for k, v in docs.items()}
    n = len(docs)
    df: dict[str, int] = {}
    for t in toks.values():
        for w in set(t):
            df[w] = df.get(w, 0) + 1

    def vec(ts):
        tf: dict[str, int] = {}
        for w in ts:
            tf[w] = tf.get(w, 0) + 1
        # smoothed IDF (+1): with only two or three skills, plain IDF gives every shared word zero weight
        return {w: c * (math.log((1 + n) / (1 + df[w])) + 1.0) for w, c in tf.items()}

    tv = vec(toks["\0target"])
    tn = math.sqrt(sum(x * x for x in tv.values())) or 1.0
    out = []
    for k in peers:
        pv = vec(toks[k])
        pn = math.sqrt(sum(x * x for x in pv.values())) or 1.0
        out.append((sum(tv.get(w, 0.0) * x for w, x in pv.items()) / (tn * pn), k))
    return sorted(out, reverse=True)


def claude_dir() -> Path:
    """Claude Code's config folder: CLAUDE_CONFIG_DIR when set, else ~/.claude."""
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(env).expanduser() if env else Path.home() / ".claude"


def _read_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def enabled_plugins() -> dict[str, Path]:
    """{name@marketplace: install path} for plugins that are installed and enabled in the user's settings. Every
    cached version of every plugin, disabled ones included, sits under plugins/cache; only these reach the listing."""
    reg = _read_json(claude_dir() / "plugins" / "installed_plugins.json", {}) or {}
    reg = reg.get("plugins", reg) if isinstance(reg, dict) else {}
    on = (_read_json(claude_dir() / "settings.json", {}) or {}).get("enabledPlugins") or {}
    out = {}
    for key, entries in reg.items():
        if not on.get(key):
            continue
        for e in entries if isinstance(entries, list) else [entries]:
            if isinstance(e, dict) and e.get("installPath"):
                out[key] = Path(e["installPath"])
    return out


def installed_as(name: str) -> str | None:
    """Where the agent here loads a skill of this name from: 'plugin <key>', 'user', 'project', or None."""
    for key, root in enabled_plugins().items():
        if (root / "skills" / name / "SKILL.md").exists():
            return f"plugin {key}"
    if (claude_dir() / "skills" / name / "SKILL.md").exists():
        return "user"
    if (Path.cwd() / ".claude" / "skills" / name / "SKILL.md").exists():
        return "project"
    return None


def peer_skill_files(target: Path, extra: list[Path] | None = None) -> list[Path]:
    """SKILL.md files the model would see beside the target: its siblings, the user's skill folders, enabled plugins."""
    home = Path.home()
    pats = [(target.parent.parent, "*/SKILL.md"), (claude_dir() / "skills", "*/SKILL.md"),
            (Path.cwd() / ".claude" / "skills", "*/SKILL.md"), (Path.cwd() / ".agents" / "skills", "*/SKILL.md")]
    plugins = enabled_plugins()
    if plugins:
        pats += [(root, "skills/*/SKILL.md") for root in plugins.values()]
    elif not (claude_dir() / "plugins" / "installed_plugins.json").exists():
        pats.append((home / ".claude" / "plugins" / "cache", "*/*/*/skills/*/SKILL.md"))  # no registry: best guess
    for e in extra or []:
        pats.append((e, "*/SKILL.md"))
        pats.append((e, "skills/*/SKILL.md"))
    seen, out = set(), []
    for root, pat in pats:
        try:
            for p in root.glob(pat):
                key = str(p.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    out.append(p)
        except Exception:
            continue
    return out


CMD_RE = re.compile(r"<command-name>/?([A-Za-z0-9:_-]+)</command-name>")
_USES: dict[int, dict[str, dict]] = {}


def in_temp(cwd: str | None) -> bool:
    """A session whose working folder is under the temp directory is a test or a script, not a person's work: eval
    harnesses run `claude -p` in fresh temp folders, and a -p child started from an IDE session inherits the IDE's
    entrypoint, so the entrypoint alone cannot tell (seen 2026-09-30: wikiwright suites logged as claude-vscode)."""
    if not cwd:
        return False
    import tempfile
    c = os.path.normcase(os.path.abspath(cwd))
    roots = {tempfile.gettempdir(), os.environ.get("TEMP") or "", os.environ.get("TMP") or "", "/tmp", "/var/folders"}
    return any(r and c.startswith(os.path.normcase(os.path.abspath(r))) for r in roots)


def transcript_uses(days: int = USAGE_DAYS) -> dict[str, dict]:
    """Skill invocations per skill (plugin prefix dropped) from Claude Code's transcripts, split by where they ran:
    `interactive` (a person's session; typed slash commands count), `subagent` (a sidechain), `headless` (`claude -p`
    or the SDK: evals and scripts, which are tests, not use). Also `sessions` (interactive) and `last` (ISO date).
    The JSONL format is internal and unstable; unknown lines are skipped. Read once per process."""
    if days in _USES:
        return _USES[days]
    out: dict[str, dict] = {}
    root = claude_dir() / "projects"
    cut = datetime.now().timestamp() - days * 86400
    for f in root.glob("**/*.jsonl") if root.exists() else []:
        try:
            if f.stat().st_mtime < cut:
                continue
            fh = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        sub_file, entry, cwd, seen = "subagents" in f.parts, None, None, set()
        with fh:
            for line in fh:
                if entry is None and '"entrypoint"' in line:
                    m = re.search(r'"entrypoint"\s*:\s*"([^"]+)"', line)
                    entry = m.group(1) if m else None
                if cwd is None and '"cwd"' in line:
                    m = re.search(r'"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"', line)
                    cwd = json.loads(f'"{m.group(1)}"') if m else None
                if '"Skill"' not in line and "command-name" not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                msg = o.get("message") if isinstance(o.get("message"), dict) else {}
                content, names = msg.get("content"), []
                if o.get("type") == "user" and not o.get("isSidechain"):
                    text = content if isinstance(content, str) else " ".join(
                        c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text") \
                        if isinstance(content, list) else ""
                    names = [m.group(1) for m in CMD_RE.finditer(text or "")]
                elif o.get("type") == "assistant" and isinstance(content, list):
                    names = [str((c.get("input") or {}).get("skill")) for c in content if isinstance(c, dict)
                             and c.get("type") == "tool_use" and c.get("name") == "Skill" and (c.get("input") or {}).get("skill")]
                for nm in names:
                    key = nm.strip().lstrip("/").split()[0].split(":")[-1] if nm.strip() else ""
                    if not key:
                        continue
                    where = ("subagent" if sub_file or o.get("isSidechain") else
                             "headless" if str(o.get("entrypoint") or entry or "").startswith("sdk")
                             or in_temp(o.get("cwd") or cwd) else "interactive")
                    r = out.setdefault(key, {"interactive": 0, "subagent": 0, "headless": 0, "sessions": 0, "last": None})
                    r[where] += 1
                    if where == "interactive" and key not in seen:
                        seen.add(key)
                        r["sessions"] += 1
                    ts = str(o.get("timestamp") or "")[:10]
                    if ts and (r["last"] is None or ts > r["last"]):
                        r["last"] = ts
    _USES[days] = out
    return out


SCRIPT_RE = re.compile(r"\b[\w.-]+\.(?:py|sh|ps1|js|mjs|ts)\b")
_SCRIPT_USES: dict[tuple, dict] = {}


def skill_scripts(skill_md: Path, text: str) -> list[str]:
    """Script file names a skill runs: files in its own scripts/ folder plus scripts its SKILL.md names (a hub's
    shared script counts for every skill that tells the agent to run it). Tests and fixture makers are left out."""
    names = {p.name for p in (skill_md.parent / "scripts").glob("*") if p.is_file() and SCRIPT_RE.fullmatch(p.name)}
    names |= {m.group(0).split("/")[-1] for m in SCRIPT_RE.finditer(text)}
    return sorted(n for n in names if not n.startswith(("test_", "make_")))


def script_uses(names: list[str], days: int = USAGE_DAYS) -> dict:
    """Interactive Bash or PowerShell calls that run one of `names`, from the same transcripts as transcript_uses.
    A skill whose work is a script is often used by calling the script directly with no Skill call at all
    (tokenwright, 2026-11-17: tw.py in 57 sessions in 60 days, 0 Skill calls), so Skill calls alone undercount it.
    Subagent files, headless runs and runs in a temp folder are left out, as for Skill calls."""
    key = (tuple(names), days)
    if key in _SCRIPT_USES:
        return _SCRIPT_USES[key]
    out = {"script_calls": 0, "script_sessions": 0}
    pat = re.compile(r"(?<![\w.-])(?:" + "|".join(re.escape(n) for n in names) + r")\b") if names else None
    root = claude_dir() / "projects"
    cut = datetime.now().timestamp() - days * 86400
    for f in (root.glob("**/*.jsonl") if root.exists() and pat else []):
        if "subagents" in f.parts:
            continue
        try:
            if f.stat().st_mtime < cut:
                continue
            fh = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        entry, cwd, hit = None, None, 0
        with fh:
            for line in fh:
                if entry is None and '"entrypoint"' in line:
                    m = re.search(r'"entrypoint"\s*:\s*"([^"]+)"', line)
                    entry = m.group(1) if m else None
                if cwd is None and '"cwd"' in line:
                    m = re.search(r'"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"', line)
                    cwd = json.loads(f'"{m.group(1)}"') if m else None
                if '"tool_use"' not in line or not pat.search(line):
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("isSidechain") or o.get("type") != "assistant":
                    continue
                content = (o.get("message") or {}).get("content")
                for c in content if isinstance(content, list) else []:
                    if (isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in ("Bash", "PowerShell")
                            and pat.search(str((c.get("input") or {}).get("command") or ""))):
                        hit += 1
        if hit and not (str(entry or "").startswith("sdk") or in_temp(cwd)):
            out["script_calls"] += hit
            out["script_sessions"] += 1
    _SCRIPT_USES[key] = out
    return out


def skill_age_days(skill_md: Path) -> int | None:
    """Days since SKILL.md was first committed (None outside git): a young skill has not had its chance to be used."""
    first = eg.git(["log", "--follow", "--diff-filter=A", "--format=%as", "--", skill_md.name], skill_md.parent)
    if not first:
        return None
    try:
        return (date.today() - date.fromisoformat(first.strip().splitlines()[-1])).days
    except ValueError:
        return None


def repo_docs(skill_dir: Path) -> list[Path]:
    top = eg.git(["rev-parse", "--show-toplevel"], skill_dir)
    if not top:
        return []
    root = Path(top)
    return [root / n for n in ("README.md", "AGENTS.md", "CLAUDE.md") if (root / n).exists()]


def unreferenced_files(skill_dir: Path, text: str) -> list[str]:
    """Bundled files SKILL.md never names: the model finds them only by listing the folder, which it rarely does."""
    out = []
    try:
        frags = set(eg.fragment_paths(*eg.load_state(skill_dir)))  # pending changelog fragments are log entries too
    except Exception:
        frags = set()
    for p in sorted(skill_dir.rglob("*")):
        if not p.is_file() or p.name in ("SKILL.md", "evergreen.json") or any(
                part in eg.PACK_EXCLUDE or part in ("evals",) for part in p.relative_to(skill_dir).parts):
            continue
        rel = p.relative_to(skill_dir).as_posix()
        if p.name in ("RESEARCH.md", "CHANGELOG.md", "LEARNINGS.md", "TESTS.md", "MAINTENANCE.md", "LEARNINGS-ARCHIVE.md") or p in frags:
            continue  # evergreen companions: maintenance records, not content for the task
        parts = rel.split("/")
        # a folder counts when it is named on its own (`templates/npm/`), not as the start of another file's path
        named = rel in text or p.name in text or any(
            re.search(re.escape("/".join(parts[:i])) + r"/?(?![\w./-])", text) for i in range(1, len(parts)))
        if not named:
            out.append(rel)
    return out[:10]


def git_old_text(path: Path, rev: str) -> str | None:
    top = eg.git(["rev-parse", "--show-toplevel"], path.parent)
    if not top:
        return None
    try:
        rel = path.resolve().relative_to(Path(top).resolve()).as_posix()
        r = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=top, capture_output=True, timeout=20)
        return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else None
    except Exception:
        return None


# ---------- static report ----------

def static_report(skill_md: Path, against: str | None = None, peers: bool = True, uses: bool = True,
                  extra_peer_roots: list[Path] | None = None) -> dict:
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    fm, body = parse_frontmatter(text)
    name = fm.get("name") or skill_md.parent.name
    listing = (fm.get("description") or "") + (" " + fm["when_to_use"] if fm.get("when_to_use") else "")
    units, code_lines = prose_units(body)
    specific = [u for u in units if is_specific(u)]
    platitudes = [u for u in units if not is_specific(u) and GENERIC_MARKERS.search(u)]
    anchors = sum(len(r.findall(body)) for r in ANCHOR_RES[:2]) + code_lines
    body_tokens = est_tokens(body)
    r = {
        "skill": name, "path": str(skill_md),
        "listing_chars": len(listing), "listing_tokens": est_tokens(listing),
        "body_lines": len(body.splitlines()), "body_tokens": body_tokens,
        "prose_units": len(units), "specific_share": round(len(specific) / len(units), 2) if units else None,
        "platitudes": len(platitudes), "platitude_examples": [p[:90] for p in platitudes[:3]],
        "code_lines": code_lines, "anchors_per_1k": round(1000 * anchors / body_tokens, 1) if body_tokens else 0,
        "must_count": len(MUST_RE.findall(body)),
        "repeat_share": round(repeat_share(body), 2),
        "warnings": [],
    }
    w = r["warnings"]
    if not fm.get("description"):
        w.append("no description: the model cannot choose this skill from the listing")
    if len(listing) > LISTING_CAP_CHARS:
        w.append(f"description is {len(listing)} characters; Claude Code truncates the listing entry at {LISTING_CAP_CHARS}")
    if body_tokens > BODY_TOKENS_WARN or r["body_lines"] > BODY_LINES_WARN:
        w.append(f"body is about {body_tokens:,} tokens ({r['body_lines']} lines), paid on every use; move detail to "
                 f"references/ that load on demand")
    if len(units) >= MIN_PROSE_FOR_SHARE and r["specific_share"] is not None and r["specific_share"] < SPECIFIC_SHARE_WARN:
        w.append(f"mostly general advice: only {int(100 * r['specific_share'])}% of {len(units)} sentences name a command, "
                 f"path, value or tool the model could not guess")
    if len(platitudes) >= PLATITUDE_WARN:
        w.append(f"{len(platitudes)} sentences of advice the model already follows (e.g. \"{r['platitude_examples'][0]}\")")
    if r["repeat_share"] >= REPEAT_WARN:
        w.append(f"{int(100 * r['repeat_share'])}% of the body repeats itself")
    if r["must_count"] >= MUST_WARN:
        w.append(f"{r['must_count']} hard imperatives (MUST, ALWAYS, NEVER): mandatory procedure is the largest cause of "
                 f"skill-induced cost regressions; keep only the ones a test needs")
    docs = [d for d in repo_docs(skill_md.parent) if d.resolve() != skill_md.resolve()]
    ov, which = doc_overlap(body, docs)
    r["doc_overlap"] = round(ov, 2)
    if ov >= DOC_OVERLAP_WARN:
        w.append(f"{int(100 * ov)}% of the body is already in the repo's {which}, which the agent reads anyway")
    unref = unreferenced_files(skill_md.parent, text)
    r["unreferenced_files"] = unref
    if unref:
        w.append("bundled files SKILL.md never names (unreachable unless linked): " + ", ".join(unref[:4]))
    r["nearest_peer"] = None
    if peers and fm.get("description"):
        pd = {}
        for p in peer_skill_files(skill_md, extra_peer_roots):
            if p.resolve() == skill_md.resolve():
                continue
            try:
                pfm, _ = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            pname = pfm.get("name") or p.parent.name
            if pname != name and pfm.get("description") and pname not in pd:
                pd[pname] = pfm["description"]
        if pd:
            cos, pname = tfidf_cosine(listing, pd)[0]
            # a pair whose descriptions name each other has already drawn the line between them
            told = pname.lower() in listing.lower() or name.lower() in pd[pname].lower()
            r["nearest_peer"] = {"skill": pname, "cosine": round(cos, 2), "peers": len(pd), "names_each_other": told}
            if cos >= PEER_COSINE_WARN and not told:
                w.append(f"description is close to {pname} (TF-IDF cosine {cos:.2f}): merge them or add a 'Not for ...' "
                         f"clause, or the model will pick the wrong one")
    r["change"] = None
    if against:
        old = git_old_text(skill_md, against)
        if old is not None and old != text:
            _, old_body = parse_frontmatter(old)
            old_units = set(prose_units(old_body)[0])
            new_units = [u for u in units if u not in old_units]
            added = est_tokens(body) - est_tokens(old_body)
            spec = sum(1 for u in new_units if is_specific(u))
            growth = added / max(1, est_tokens(old_body))
            r["change"] = {"against": against, "added_tokens": added, "new_sentences": len(new_units),
                           "new_specific": spec, "growth": round(growth, 2)}
            if added >= UPDATE_TOKENS_MIN and new_units and spec / len(new_units) < UPDATE_SPECIFIC_WARN:
                w.append(f"this edit adds about {added:,} tokens but only {spec} of its {len(new_units)} new sentences say "
                         f"something specific")
            elif added >= UPDATE_TOKENS_MIN and growth >= UPDATE_GROWTH_WARN:
                w.append(f"this edit grows the body by {int(100 * growth)}% (about {added:,} tokens); prove the extra "
                         f"text earns its cost with the A/B")
    r["uses_30d"], r["usage"], r["installed"], r["age_days"] = None, None, None, None
    if uses:
        if eg.uses_path().exists():
            r["uses_30d"] = len(eg.read_uses(name, days=30))
        r["usage"] = {"days": USAGE_DAYS, **transcript_uses(USAGE_DAYS).get(
            name, {"interactive": 0, "subagent": 0, "headless": 0, "sessions": 0, "last": None})}
        r["usage"].update(script_uses(skill_scripts(skill_md, text), USAGE_DAYS))
        r["installed"] = installed_as(name)
        r["age_days"] = skill_age_days(skill_md)
    score = len(w)
    heavy = any(s.startswith(("mostly general", "this edit adds")) for s in w)
    r["static"] = "SUSPECT" if score >= 2 or heavy else ("CHECK" if score == 1 else "LEAN")
    return r


# ---------- A/B from `claude plugin eval` ----------

def case_kinds(unit: Path) -> dict[str, dict]:
    """Cases of the unit's evals.json by id, each with `_skill`: the skill it is about (eg.case_skill)."""
    ev = eg.evals_home(unit) / "evals" / "evals.json"
    try:
        data = json.loads(ev.read_text(encoding="utf-8"))
        return {c["id"]: {**c, "_skill": eg.case_skill(c, data)} for c in data.get("evals", [])
                if isinstance(c, dict) and c.get("id")}
    except Exception:
        return {}


BASELINE_COUNT = re.compile(r"\b(\d+)\s*(?:of|/)\s*(\d+)\s+passed\b", re.I)  # the first count is the baseline's
BASELINE_NOT_RUN = re.compile(r"not (?:yet )?run|\(expected|^expected|filled by the first run|^n/?a\b|^-?$", re.I)
BASELINE_PASSED = re.compile(r"\bpass(?:ed|es)?\s+anyway|\bpassed\b(?! only)|\bpasses\b|\bredundant\b|"
                             r"\bbaseline (?:also )?(?:pass|did|wrote|built|found|named)", re.I)
BASELINE_FAILED = re.compile(r"\bfail(?:s|ed)?\b(?! only)|\bFAIL\b|\b0/\d|never (?:ran|run|wrote|created|opened)|"
                             r"did not|didn't|no (?:file|notes|beat files|log line|saved answer)|"
                             r"writes? (?:a|the) [\w ]{0,30}in (?:chat|the reply)", re.I)
SCRIPT_RE = re.compile(r"([\w-]+)\\?\.(py|mjs|cjs|js|sh|ps1)\b")


def baseline_status(case: dict) -> str:
    """'passed', 'failed', 'not-run' or 'described' from a case's `redundant` flag and free-text `baseline` note.
    A note that predicts the baseline ('expected, not yet run', 'filled by the first run') is not a run."""
    if case.get("redundant"):
        return "passed"
    text = str(case.get("baseline") or "").strip()
    if not text or BASELINE_NOT_RUN.search(text[:60]):
        return "not-run"
    if text.lower().startswith(("without the skill", "skill absent: expected")) and not re.search(r"\b20\d\d-\d\d-\d\d\b", text):
        return "not-run"  # a prediction of what a fresh session does, never dated: no run behind it
    counts = [(int(a), int(b)) for a, b in BASELINE_COUNT.findall(text)]
    if counts and "without" in text.lower():
        # "without the skill 4 of 5 passed": a partial pass is a failure the skill can fix, not "already known"
        return "passed" if counts[0][0] == counts[0][1] else "failed"
    passed, failed = bool(BASELINE_PASSED.search(text)), bool(BASELINE_FAILED.search(text))
    if passed and not failed:
        return "passed"
    if failed and not passed:
        return "failed"
    return "described"


def _evidence_leaves(ev) -> list[dict]:
    if not isinstance(ev, dict):
        return []
    out = [ev] if ev.get("type") else []
    for k in ("or", "and"):
        out += _evidence_leaves(ev.get(k))
    for k in ("all", "any"):
        for x in ev.get(k) or []:
            out += _evidence_leaves(x)
    for s in ev.get("steps") or []:
        out.append({"type": "trace", **s})
    return out


def _unit_scripts(unit: Path) -> set[str]:
    names = set()
    for p in unit.rglob("*"):
        if p.suffix in (".py", ".mjs", ".cjs", ".js", ".sh", ".ps1") and not any(
                part in (".git", "node_modules", "fixtures", "results") for part in p.parts):
            names.add(p.stem.lower())
    return names


def process_only(case: dict, scripts: set[str]) -> bool:
    """True when every way the case can pass needs a call to one of the unit's own scripts (or the Skill tool): the
    baseline cannot pass it whatever result it produces, so a with-arm gain proves the route, not a better result.
    The evidence is read as the A/B grader reads it: `and`, `all` and a sequence's steps are all required, so one
    required script leaf is enough; `or` and `any` are alternatives, so every one of them must need the script."""
    return bool(_route_only(case.get("evidence"), scripts))


def _route_only(ev, scripts: set[str]) -> bool | None:
    """True: this evidence passes only through the unit's own route; False: a result can pass it; None: no evidence."""
    if not isinstance(ev, dict):
        return None

    def leaf(x: dict) -> bool:
        if x.get("type") == "sequence":
            return any(leaf({"type": "trace", **st}) for st in x.get("steps") or [])
        if x.get("type") != "trace":
            return False
        if str(x.get("tool") or "") == "Skill":
            return True
        pat = str(x.get("input_match") or "") + " " + str(x.get("must_contain") or "")
        return any(m.group(1).lower() in scripts for m in SCRIPT_RE.finditer(pat))

    required = [leaf(ev)] if ev.get("type") else []
    required += [_route_only(ev.get("and"), scripts)] + [_route_only(x, scripts) for x in ev.get("all") or []]
    alts = [a for a in (_route_only(x, scripts) for x in ev.get("any") or []) if a is not None]
    if alts:
        required.append(all(alts))
    required = [r for r in required if r is not None]
    v = any(required) if required else None
    other = _route_only(ev.get("or"), scripts)
    if other is not None:
        v = bool(v) and other
    return v


def evidence_report(unit: Path, skill: str | None = None) -> dict:
    """What the unit's evals.json says about the value of `skill` (None: every case): value cases it owns, the status
    of each case's recorded baseline, and the cases graded only on the unit's own scripts."""
    kinds = case_kinds(unit)
    scripts = _unit_scripts(unit) if kinds else set()
    rep = {"value_cases": [], "baseline": {"passed": [], "failed": [], "not-run": [], "described": []},
           "process_only": [], "trigger_cases": 0}
    for cid, c in kinds.items():
        if skill and c.get("_skill", "").split(":")[-1] != skill:
            continue
        if c.get("kind") == "trigger" and not c.get("decoy") and not cid.startswith("decoy"):
            rep["trigger_cases"] += 1
        if c.get("kind") not in VALUE_KINDS or c.get("decoy"):
            continue
        rep["value_cases"].append(cid)
        rep["baseline"][baseline_status(c)].append(cid)
        if process_only(c, scripts):
            rep["process_only"].append(cid)
    return rep


EDIT_VERBS = re.compile(r"\b(convert|fix|rewrite|rename|edit|update|change|write|add|create|replace|move|delete)\b", re.I)


def case_lint(evals_home: Path, skill: str | None = None) -> list[str]:
    """Problems in the value cases themselves that make an A/B measure nothing or the wrong thing, found before a run is
    paid for: placeholders the runner cannot fill, checks it cannot run, too few tools, a misused `redundant`, and a
    check behind a path the run may never write. Route-only graders are a gap only when every value case is one
    (evidence_gaps): a case that proves the skill's own route is still right for evergreen-test."""
    import evergreen_ab as eab
    out = []
    try:
        json.loads((evals_home / "evals" / "evals.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"evals/evals.json does not parse ({str(e)[:80]}); every count above reads it as empty"]
    for cid, c in sorted(case_kinds(evals_home).items()):
        if skill and c.get("_skill", "").split(":")[-1] != skill:
            continue
        if c.get("kind") not in VALUE_KINDS or c.get("decoy"):
            continue
        filled = eab.case_prompt(c, {})
        left = sorted(set(eab.UNRESOLVED.findall(filled)))
        if left:
            out.append(f"{cid}: the prompt keeps {', '.join(left)}; give the case `files` or `fixture`, pass --var, "
                       f"or write the literal path")
        ev, rx = c.get("evidence"), eab.answer_regexes(c)
        if not ev and not rx:
            out.append(f"{cid}: no evidence and no 'regex on the answer:' expectation; --ab cannot grade it")
        for leaf in _evidence_leaves(ev):
            t = leaf.get("type")
            if t in ("file", "file_contains") and leaf.get("check") and not eab.CHECK_EXIT.match(str(leaf["check"])):
                out.append(f"{cid}: the file check is not '<command> exits 0', so --ab cannot run it")
            if t == "command" and (leaf.get("check") or leaf.get("must_change")):
                out.append(f"{cid}: a command evidence with `check` is pseudo-code to --ab; write a script that exits 0")
            path = str(leaf.get("path") or "")
            if t in ("file", "file_contains") and leaf.get("check") and path and not re.search(r"[*?<]", path) \
                    and not (evals_home / path).exists():
                out.append(f"{cid}: the check runs only when {path} exists, and a right answer may name it differently; "
                           f"point `path` at a file the fixture already has so the check is the whole judge")
        tools = [str(x) for x in (c.get("allowed_tools") or []) + (c.get("tools") or [])]
        if c.get("kind") == "outcome" and EDIT_VERBS.search(str(c.get("prompt") or "")) and not c.get("allowed_tools") \
                and not any(re.match(r"(Edit|Bash|PowerShell)", x) for x in tools):
            out.append(f"{cid}: an outcome case gets Read, Glob, Grep and Write and {eab.MAX_TURNS['outcome']} turns; "
                       f"the prompt asks for changes, so add Edit and a shell in `tools` (and `max_turns`)")
        if c.get("redundant") and baseline_status({k: v for k, v in c.items() if k != "redundant"}) != "passed":
            out.append(f"{cid}: `redundant` means it passed without the skill; with no dated baseline that says so it "
                       f"only hides the case from --ab and counts as already known")
    return out


def failure_modes(st: dict, ev: dict | None, ab: dict | None, manual: dict | None = None) -> list[dict]:
    """The useless-skill failure modes the evidence points to (TESTING.md section 8), each with its evidence."""
    modes = []
    u, inst, age = st.get("usage"), st.get("installed"), st.get("age_days")
    if u is not None and inst and u["interactive"] + u["subagent"] + u.get("script_calls", 0) == 0 and (age is None or age >= NEVER_FIRES_MIN_AGE_DAYS):
        modes.append({"mode": 1, "name": "never fires",
                      "evidence": f"installed ({inst}) and no Skill call or script call in {u['days']} days of transcripts"
                                  + (f" ({u['headless']} headless test runs only)" if u["headless"] else "")})
    if ev and ev["value_cases"]:
        known = [c for c in ev["value_cases"] if c not in ev["baseline"]["not-run"] + ev["baseline"]["described"]]
        if known and set(known) <= set(ev["baseline"]["passed"]):
            modes.append({"mode": 2, "name": "already known",
                          "evidence": f"every value case with a recorded baseline passed without the skill: {', '.join(known)}"})
    if st.get("probe") and st["probe"].get("coverage") is not None and st["probe"]["coverage"] >= 0.8:
        modes.append({"mode": 2, "name": "already known",
                      "evidence": f"the knowledge probe covered {int(100 * st['probe']['coverage'])}% of the key anchors"})
    if ab and not (ab.get("pass_with") == 0 and ab.get("pass_without") == 0):
        if ab["delta"] <= -ab["margin"]:
            modes.append({"mode": 4, "name": "worse", "evidence": f"pass rate {ab['delta'] * 100:+.0f} points with the skill"})
        elif ab["delta"] < ab["margin"]:
            cr = ab.get("cost_ratio") or 1.0
            if cr >= AB_COST_CUT:
                modes.append({"mode": 4, "name": "worse", "evidence": f"same result at {cr}x the cost"})
            else:
                modes.append({"mode": 3, "name": "no gain", "evidence": f"{ab['delta'] * 100:+.0f} points, inside the "
                                                                       f"{ab['margin'] * 100:.0f}-point noise margin"})
    if manual and manual.get("verdict") == "SUPERSEDED":
        modes.append({"mode": 5, "name": "superseded", "evidence": manual.get("replaced_by") or manual.get("why") or ""})
    return modes


def evidence_gaps(ev: dict | None, ab: dict | None) -> list[str]:
    """Why the worth of a skill is not measured yet: the things to write or run before any verdict is earned."""
    if ev is None:
        return ["no evals/evals.json: write value cases first (evergreen-test Step 2)"]
    gaps = []
    if not ev["value_cases"]:
        gaps.append("no value case (action or outcome): the A/B has nothing to measure")
    elif not ab and not [c for c in ev["value_cases"] if c in ev["baseline"]["passed"] + ev["baseline"]["failed"]]:
        gaps.append("no baseline was ever run for its value cases: `worth --ab` runs both arms")
    if ev["value_cases"] and set(ev["value_cases"]) <= set(ev["process_only"]):
        gaps.append("every value case passes only on the skill's own script: a gain proves the route, not a better "
                    "result; add a case graded on the result")
    return gaps


def result_files(unit: Path, results: list[str] | None) -> list[Path]:
    paths = []
    if results:
        for r in results:
            p = Path(r).expanduser()
            paths += [p] if p.is_file() else sorted(p.rglob("aggregate-result.json"))
    else:
        paths = sorted((unit / "evals" / "results").glob("*/aggregate-result.json"))
    return paths


def case_match(cid: str, case_glob: str) -> bool:
    """One case id against a --case value: globs joined by | (repeated --case flags are joined that way), any match."""
    return any(fnmatch.fnmatch(cid, g.strip()) for g in case_glob.split("|") if g.strip())


class CaseGlobs(__import__("argparse").Action):
    """Repeated --case flags add up instead of the last one winning silently (L-019: two runs lost to it)."""
    def __call__(self, parser, ns, value, option=None):
        prev = getattr(ns, self.dest, None)
        setattr(ns, self.dest, f"{prev}|{value}" if prev else value)


def ab_report(unit: Path, results: list[str] | None = None, skill: str | None = None, case_glob: str | None = None) -> dict | None:
    """Latest with-and-without result per value case (action or outcome), merged across result files."""
    kinds = case_kinds(unit)
    latest: dict[str, tuple[str, dict]] = {}
    for f in result_files(unit, results):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if (d.get("suite") or {}).get("ablation", "with-without") != "with-without":
            continue
        for c in d.get("cases") or []:
            cid = c.get("name") or ""
            meta = kinds.get(cid, {})
            kind = meta.get("kind") or cid.split("-")[0]
            if kind not in VALUE_KINDS or meta.get("decoy"):
                continue
            if case_glob and not case_match(cid, case_glob):
                continue
            if skill and meta.get("_skill", "").split(":")[-1] != skill:
                continue  # in a plugin, a case counts for the one skill it names
            arms = c.get("arms") or {}
            if not arms.get("with") or not arms.get("without"):
                continue
            stamp = d.get("startedAt") or f.parent.name
            if cid not in latest or stamp > latest[cid][0]:
                latest[cid] = (stamp, c)
    if not latest:
        return None
    rows, n_with, n_wo, p_with, p_wo = [], 0, 0, 0, 0
    scores: dict[str, list[float]] = {"with": [], "without": []}  # per-run grader score, partial credit included
    cost = {"with": 0.0, "without": 0.0}
    turns = {"with": 0.0, "without": 0.0}
    secs = {"with": 0.0, "without": 0.0}
    for cid, (_, c) in sorted(latest.items()):
        pw = [bool(r.get("passed")) for r in c["arms"]["with"] if not r.get("error")]
        po = [bool(r.get("passed")) for r in c["arms"]["without"] if not r.get("error")]
        if not pw or not po:
            continue
        n_with += len(pw); n_wo += len(po); p_with += sum(pw); p_wo += sum(po)
        for arm in ("with", "without"):
            runs = [r for r in c["arms"][arm] if not r.get("error")]
            scores[arm] += [float(r["score"]) if r.get("score") is not None else float(bool(r.get("passed"))) for r in runs]
            cost[arm] += sum(float(r.get("costUsd") or 0) for r in runs) / len(runs)
            turns[arm] += sum(float(r.get("turns") or 0) for r in runs) / len(runs)
            secs[arm] += sum(float(r.get("durationSeconds") or 0) for r in runs) / len(runs)
        rows.append({"case": cid, "with": f"{sum(pw)}/{len(pw)}", "without": f"{sum(po)}/{len(po)}",
                     "delta": round(sum(pw) / len(pw) - sum(po) / len(po), 2)})
    if not rows:
        return None
    a, b = p_with / n_with, p_wo / n_wo
    se = math.sqrt(a * (1 - a) / n_with + b * (1 - b) / n_wo)
    margin = max(2 * se, 1.0 / min(n_with, n_wo))  # about a 95% two-sided test, floored at one run's worth
    ratio = lambda k: round(k["with"] / k["without"], 2) if k["without"] else None  # noqa: E731
    # Mean grader score: a case with many graders separates arms that all-pass cannot (one missed grader fails a run).
    sw, so = scores["with"], scores["without"]
    mw, mo = sum(sw) / len(sw), sum(so) / len(so)
    var = lambda xs, m: sum((x - m) ** 2 for x in xs) / (len(xs) - 1) if len(xs) > 1 else 0.25  # noqa: E731
    s_margin = 1.0 if min(len(sw), len(so)) < 2 else max(2 * math.sqrt(var(sw, mw) / len(sw) + var(so, mo) / len(so)), 0.05)
    return {"cases": rows, "runs_with": n_with, "runs_without": n_wo, "pass_with": round(a, 2), "pass_without": round(b, 2),
            "delta": round(a - b, 2), "margin": round(margin, 2), "score_with": round(mw, 2), "score_without": round(mo, 2),
            "score_delta": round(mw - mo, 2), "score_margin": round(s_margin, 2), "cost_ratio": ratio(cost), "turns_ratio": ratio(turns),
            "time_ratio": ratio(secs), "cost_with_usd": round(cost["with"], 4), "cost_without_usd": round(cost["without"], 4)}


def noise_floor(p: float, n_runs: int) -> float:
    """The margin ab_report would print for two arms of n_runs each at pass rate p (same formula, so they agree)."""
    if n_runs <= 0:
        return 1.0
    return max(2 * math.sqrt(2 * p * (1 - p) / n_runs), 1.0 / n_runs)


def power_report(target: Path, runs: int = 3, min_delta: float = 0.10, results: list[str] | None = None,
                 case_glob: str | None = None) -> list[dict]:
    """Before an A/B: can n value cases x `runs` per arm detect `min_delta`, and is there headroom above the baseline?
    The floor is the noise margin at the baseline pass rate (0.5, the worst case, when no baseline was run)."""
    out = []
    files = find_skill_files(target)
    for f in files:
        unit = unit_for(f, target)
        fm, _ = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
        name = fm.get("name") or f.parent.name
        one = unit is not None and unit.resolve() == f.parent.resolve()  # the unit is this skill: every case is its own
        kinds = case_kinds(unit) if unit else {}
        n = sum(1 for cid, c in kinds.items() if (c.get("kind") or cid.split("-")[0]) in VALUE_KINDS and not c.get("decoy")
                and (not case_glob or case_match(cid, case_glob))
                and (one or c.get("_skill", "").split(":")[-1] == name))
        ab = ab_report(unit, results, skill=None if one else name, case_glob=case_glob) if unit else None
        base = ab["pass_without"] if ab else None
        p = base if base is not None else 0.5
        floor = noise_floor(p, n * runs) if n else None
        headroom = round(1.0 - base, 2) if base is not None else None
        goal = min(min_delta, headroom) if headroom is not None else min_delta
        r = {"skill": name, "unit": str(unit) if unit else None, "cases": n, "runs": runs, "baseline": base,
             "floor": round(floor, 3) if floor is not None else None, "headroom": headroom, "min_delta": min_delta}
        if not n:
            r.update(detect=None, lever="write value cases first (evergreen-test)")
        elif floor <= goal:
            r.update(detect=True, lever=None)
        elif goal <= 0:
            r.update(detect=False, lever="no headroom: the baseline passes every run; harder cases, or CUT")
        else:
            need = next((k for k in range(runs + 1, 201) if noise_floor(p, n * k) <= goal), None)
            more = next((m for m in range(n + 1, 501) if noise_floor(p, m * runs) <= goal), None)
            levers = [f"{need} runs per arm" if need else "runs alone cannot get there (over 200)"]
            if more:
                levers.append(f"{more} value cases at {runs} runs")
            levers += ["a graded score (partial credit) instead of all-pass", "drop cases both arms always pass or always fail"]
            r.update(detect=False, runs_needed=need, cases_needed=more, lever="; else ".join(levers))
        out.append(r)
    return out


def render_power(r: dict) -> str:
    pct = lambda x: "?" if x is None else f"{x * 100:.0f}"  # noqa: E731
    base = f"{pct(r['baseline'])}%" if r["baseline"] is not None else "not run (assumed 50%)"
    head = f"{r['skill']}: {r['cases']} value case(s) x {r['runs']} runs per arm, baseline {base}"
    if r["detect"] is None:
        return f"{head}\n  cannot detect: no value cases; {r['lever']}"
    line = f"  noise floor {pct(r['floor'])} pts, headroom {pct(r['headroom'])} pts, min-delta {pct(r['min_delta'])} pts"
    v = "can detect" if r["detect"] else f"cannot detect; cheapest lever: {r['lever']}"
    return f"{head}\n{line}\n  {v}"


def verdict(static: dict, ab: dict | None) -> tuple[str, str]:
    if ab:
        d, m, cr = ab["delta"], ab["margin"], ab["cost_ratio"] or 1.0
        pts = f"{d * 100:+.0f} points (noise margin {m * 100:.0f})"
        if ab["pass_with"] == 0 and ab["pass_without"] == 0:
            return "UNPROVEN", "every value case failed in both arms: the cases are broken or too hard to judge anything"
        if d <= -m:
            return "CUT", f"worse with the skill: {pts}; the baseline wins, retire it rather than tune it"
        sd, sm = ab.get("score_delta", 0), ab.get("score_margin", 1)
        if -m < d < m and sd >= sm:  # all-pass ties but the mean grader score gains beyond its own noise
            spts = f"mean grader score {sd * 100:+.0f} points (noise margin {sm * 100:.0f}); all-pass {pts}"
            if cr >= AB_COST_TRIM or static["static"] == "SUSPECT":
                return "TRIM", f"a real gain on {spts} at {cr}x the cost; cut the general advice and re-run to keep it for less"
            return "KEEP", f"a real gain on {spts} at {cr}x the cost"
        if d < m:
            if ab["pass_without"] >= AB_CEILING:
                return "CUT", f"the model already passes {int(ab['pass_without'] * 100)}% without the skill ({pts}); " \
                              f"write a harder case the skill exists for, or retire it"
            if cr <= AB_CHEAPER:
                return "KEEP", f"same result ({pts}) at {cr}x the cost: the skill saves work"
            if cr >= AB_COST_CUT:
                return "CUT", f"no gain beyond noise ({pts}) at {cr}x the cost"
            return "UNPROVEN", f"no gain beyond noise ({pts}) at about the same cost; add runs or sharper cases before deciding"
        if cr >= AB_COST_TRIM or static["static"] == "SUSPECT":
            return "TRIM", f"a real gain ({pts}) at {cr}x the cost; cut the general advice and re-run to keep the gain for less"
        return "KEEP", f"a real gain: {pts} at {cr}x the cost"
    if static["static"] == "SUSPECT":
        return "SUSPECT", "static signals say the skill is mostly cost; run the A/B (with and without) before investing more"
    return "UNPROVEN", "nothing suspect on reading; only the A/B shows whether it helps"


def verdict_stable(static: dict, ab: dict, more: int | None = None) -> dict | None:
    """Could `more` further runs per arm per case move the verdict? Tries the two extremes (every new run passes with
    and fails without, and the reverse) at the current cost ratio. Hubbard's value of information: stop measuring
    when no outcome can flip the decision."""
    cases = max(1, len(ab["cases"]))
    if more is None:
        more = HEAVY_RUNS - min(ab["runs_with"], ab["runs_without"]) // cases
    if more <= 0:
        return None
    k = more * cases
    now = verdict(static, ab)[0]
    seen = set()
    for add_w, add_o in ((k, 0), (0, k)):
        nw, no = ab["runs_with"] + k, ab["runs_without"] + k
        a = (ab["pass_with"] * ab["runs_with"] + add_w) / nw
        b = (ab["pass_without"] * ab["runs_without"] + add_o) / no
        se = math.sqrt(a * (1 - a) / nw + b * (1 - b) / no)
        alt = {**ab, "runs_with": nw, "runs_without": no, "pass_with": a, "pass_without": b, "delta": a - b,
               "margin": max(2 * se, 1.0 / min(nw, no))}
        seen.add(verdict(static, alt)[0])
    seen.discard(now)
    return {"more": more, "stable": not seen, "could_be": sorted(seen)}


def edited_after_cases(skill_md: Path, evals_json: Path) -> bool:
    """True when SKILL.md was last committed after the evals.json its value cases live in (False outside git)."""
    def stamp(p: Path) -> int | None:
        out = eg.git(["log", "-1", "--format=%ct", "--", p.name], p.parent)
        return int(out.strip()) if out and out.strip().isdigit() else None
    s, e = stamp(skill_md), stamp(evals_json)
    return s is not None and e is not None and s > e


# ---------- targets, output, recording ----------

def find_skill_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if (target / "SKILL.md").exists():
        return [target / "SKILL.md"]
    found = sorted(target.glob("skills/*/SKILL.md")) or sorted(target.glob("*/SKILL.md"))
    return found


def unit_for(skill_md: Path, target: Path) -> Path | None:
    for d in (skill_md.parent, target if target.is_dir() else target.parent, skill_md.parent.parent.parent):
        if (d / "evergreen.json").exists():
            return d
    return None


def recorded(unit: Path | None, skill: str) -> dict | None:
    """The skill's entry in its unit's evergreen.json `worth` block, if any."""
    if unit is None:
        return None
    st = _read_json(unit / "evergreen.json", {}) or {}
    block = st.get("worth") if isinstance(st.get("worth"), dict) else {}
    v = (block.get("skills") or {}).get(skill)
    return v if isinstance(v, dict) else None


def assess(target: Path, against: str | None = None, results: list[str] | None = None, peers: bool = True,
           case_glob: str | None = None, uses: bool = True) -> list[dict]:
    out = []
    files = find_skill_files(target)
    for f in files:
        st = static_report(f, against=against, peers=peers, uses=uses)
        unit = unit_for(f, target)
        ab, ev = None, None
        # a skill that is its own unit owns every case; a skill inside a plugin owns only the cases that name it
        own = unit is not None and unit.resolve() == f.parent.resolve()
        if unit is not None or results:
            ab = ab_report(unit or f.parent, results, skill=None if own else st["skill"], case_glob=case_glob)
        evals_home = next((h for h in map(eg.evals_home, [x for x in (unit, f.parent) if x is not None])
                           if (h / "evals" / "evals.json").exists()), None)
        if evals_home is not None:
            own_home = evals_home.resolve() == f.parent.resolve()
            ev = evidence_report(evals_home, skill=None if own_home else st["skill"])
            st["lint"] = case_lint(evals_home, skill=None if own_home else st["skill"])
        v, why = verdict(st, ab)
        if ab:
            st["stable"] = verdict_stable(st, ab)
        if ev and ev["value_cases"] and edited_after_cases(f, evals_home / "evals" / "evals.json"):
            st["warnings"].append("cases predate edit: verdict in-sample; write one case after the edit (or a holdout) "
                                  "before KEEP")
        if ab and ev and ev["process_only"] and ab["delta"] >= ab["margin"]:
            gain = [c["case"] for c in ab["cases"] if c["delta"] > 0]
            if gain and set(gain) <= set(ev["process_only"]):
                why += "; the gain is only on cases graded by the skill's own script, so check the result is better too"
        manual = recorded(unit, st["skill"])
        if manual and manual.get("manual"):
            v, why = manual["verdict"], f"{manual.get('why') or 'set by hand'} (set by hand {manual.get('checked')})"
        st.update({"ab": ab, "evidence": ev, "verdict": v, "why": why, "unit": str(unit) if unit else None})
        st["modes"] = failure_modes(st, ev, ab, manual)
        # a recorded A/B (worth --record) measured the baseline even when its result files are elsewhere
        st["gaps"] = evidence_gaps(ev, ab or (manual if manual and manual.get("delta") is not None else None))
        u = st.get("usage") or {}
        st["triage"] = round((st["listing_tokens"] + st["body_tokens"]) / (u.get("interactive", 0) + u.get("subagent", 0)
                                                                       + u.get("script_calls", 0) + 1))
        out.append(st)
    return out


def plugin_ab(target: Path, results: list[str] | None, case_glob: str | None) -> dict | None:
    """The whole plugin's A/B (every value case, whatever skill it names), for a plugin root with several skills."""
    if not (target.is_dir() and (target / "evergreen.json").exists() and len(find_skill_files(target)) > 1):
        return None
    ab = ab_report(target, results, case_glob=case_glob)
    if not ab:
        return None
    v, why = verdict({"static": "LEAN"}, ab)
    return {**ab, "verdict": v, "why": why}


def render(r: dict) -> str:
    L = [f"worth  {r['skill']}  ({r['path']})"]
    L.append(f"  cost     listing ~{r['listing_tokens']:,} tokens in every session · body ~{r['body_tokens']:,} tokens "
             f"({r['body_lines']} lines) on every use")
    share = f"{int(100 * r['specific_share'])}% specific" if r["specific_share"] is not None else "too short to judge"
    L.append(f"  content  {r['prose_units']} sentences, {share} · {r['platitudes']} general-advice · "
             f"{r['code_lines']} code lines · {r['must_count']} hard imperatives · repeats {int(100 * r['repeat_share'])}%")
    if r.get("nearest_peer"):
        p = r["nearest_peer"]
        L.append(f"  overlap  nearest of {p['peers']} skills: {p['skill']} (cosine {p['cosine']:.2f}"
                 + (", the descriptions name each other)" if p.get("names_each_other") else ")")
                 + (f" · repo docs {int(100 * r['doc_overlap'])}%" if r.get("doc_overlap") else ""))
    if r.get("change"):
        c = r["change"]
        L.append(f"  change   vs {c['against']}: {c['added_tokens']:+,} tokens, {c['new_specific']} of {c['new_sentences']} "
                 f"new sentences specific")
    u = r.get("usage")
    if u is not None:
        L.append(f"  uses     {u['interactive']} interactive ({u['sessions']} sessions), {u['subagent']} subagent, "
                 f"{u['headless']} headless in {u['days']} days (transcripts)"
                 + (f" · {u['script_calls']} script calls in {u['script_sessions']} sessions" if u.get("script_calls") else "")
                 + (f" · last {u['last']}" if u.get("last") else "")
                 + f" · {'loaded as ' + r['installed'] if r.get('installed') else 'not installed here'}"
                 + (f" · {r['uses_30d']} in 30 days (use log)" if r.get("uses_30d") is not None else ""))
    ev = r.get("evidence")
    if ev is not None:
        b = ev["baseline"]
        L.append(f"  evidence {len(ev['value_cases'])} value case(s): baseline passed {len(b['passed'])}, failed "
                 f"{len(b['failed'])}, never run {len(b['not-run'])}, unclear {len(b['described'])} · "
                 f"{len(ev['process_only'])} graded only on the skill's own script")
    ab = r.get("ab")
    if ab:
        L.append(f"  A/B      {len(ab['cases'])} value case(s), {ab['runs_with']}/{ab['runs_without']} runs: pass "
                 f"{int(ab['pass_with'] * 100)}% with, {int(ab['pass_without'] * 100)}% without · mean score "
                 f"{ab.get('score_with')} vs {ab.get('score_without')} (margin {ab.get('score_margin')}) · cost x{ab['cost_ratio']} · "
                 f"turns x{ab['turns_ratio']} · time x{ab['time_ratio']}")
    else:
        L.append("  A/B      none yet (claude plugin eval, with-without, on the action and outcome cases)")
    if r.get("probe"):
        p = r["probe"]
        L.append(f"  probe    without the skill the answer named {p['covered']} of {p['anchors']} key anchors "
                 f"({int(100 * (p['coverage'] or 0))}%); answer in {p['out']}")
    L.append(f"  verdict  {r['verdict']}  {r['why']}")
    sb = r.get("stable")
    if sb:
        L.append(f"  stable   " + (f"yes: no outcome of {sb['more']} more run(s) per arm per case moves the verdict; stop"
                                    if sb["stable"] else
                                    f"no: {sb['more']} more run(s) per arm per case could make it {', '.join(sb['could_be'])}"))
    for m in r.get("modes") or []:
        L.append(f"  mode {m['mode']}   {m['name']}: {m['evidence']}")
    for g in r.get("gaps") or []:
        L.append(f"  gap      {g}")
    for x in r.get("lint") or []:
        L.append(f"  case     {x}")
    for w in r["warnings"]:
        L.append(f"    - {w}")
    return "\n".join(L)


def render_lite(r: dict) -> str:
    """The quick scan: cost, use, verdict and every issue on one screen, nothing that needs a model."""
    u = r.get("usage") or {}
    ev = r.get("evidence") or {}
    L = [f"lite   {r['skill']}: {r['verdict']}  (listing ~{r['listing_tokens']:,} every session, body ~{r['body_tokens']:,} "
         f"per use; {u.get('interactive', 0)} interactive + {u.get('subagent', 0)} subagent uses + {u.get('script_calls', 0)} script calls in {u.get('days', USAGE_DAYS)} "
         f"days; {len(ev.get('value_cases') or [])} value case(s))"]
    rec = recorded(Path(r["unit"]), r["skill"]) if r.get("unit") else None
    if rec and not r.get("ab"):  # the last measured verdict, so a quick scan does not read as never tested
        L.append(f"  recorded {rec.get('verdict')} on {rec.get('ruled') or rec.get('checked')}"
                 + (f": {rec['delta'] * 100:+.0f} points at {rec.get('cost_ratio')}x the cost" if rec.get("delta") is not None else "")
                 + (f" ({rec.get('why')})" if rec.get("manual") else ""))
    issues = [f"mode {m['mode']} {m['name']}: {m['evidence']}" for m in r.get("modes") or []]
    issues += [f"gap: {g}" for g in r.get("gaps") or []] + [f"case {x}" for x in r.get("lint") or []]
    issues += [f"static: {w}" for w in r["warnings"]]
    L += [f"  - {i}" for i in issues] or ["  no issues found on a quick scan" + (
        "; the recorded verdict above is the last measurement" if rec and rec.get("delta") is not None
        else "; only --heavy (probe and A/B) shows the value")]
    if r.get("lint"):
        L.append("  next: fix the case issues first (they cost nothing), then --heavy for the measured verdict")
    elif issues:
        L.append("  next: --heavy for the measured verdict (probe, A/B, top-ups inside the margin)")
    return "\n".join(L)


def render_triage(results: list[dict]) -> str:
    """One row per skill, costliest per use first: (listing + body tokens) / (interactive + subagent uses + 1)."""
    rows = sorted(results, key=lambda r: -r.get("triage", 0))
    L = [f"{'triage':>7} {'skill':28} {'loaded':8} {'uses i/s/h':>11} {'listing':>7} {'body':>6} {'spec':>5} "
         f"{'value':>5} {'base P/F/N':>10}  {'verdict':10} modes / gaps"]
    for r in rows:
        u = r.get("usage") or {}
        ev = r.get("evidence")
        b = ev["baseline"] if ev else None
        sp = f"{int(100 * r['specific_share'])}%" if r["specific_share"] is not None else "-"
        flags = [f"{m['mode']}:{m['name']}" for m in r.get("modes") or []]
        flags += ["no value case" if "no value case" in g else "never baselined" if "baseline" in g else
                  "process-only" if "route" in g else "no evals" for g in r.get("gaps") or []]
        flags += ["static " + r["static"]] if r["static"] != "LEAN" else []
        bs = "%d/%d/%d" % (len(b["passed"]), len(b["failed"]), len(b["not-run"]) + len(b["described"])) if b else "-"
        L.append(f"{r.get('triage', 0):>7,} {r['skill'][:28]:28} {('yes' if r.get('installed') else 'no'):8} "
                 f"{u.get('interactive', 0):>3}/{u.get('subagent', 0)}/{u.get('headless', 0):<3} "
                 f"{r['listing_tokens']:>7,} {r['body_tokens']:>6,} {sp:>5} "
                 f"{(len(ev['value_cases']) if ev else 0):>5} "
                 f"{bs:>10}  "
                 f"{r['verdict']:10} {'; '.join(flags)}")
    tl = sum(r["listing_tokens"] for r in results if r.get("installed"))
    L.append(f"-- {len(results)} skills; listing ~{tl:,} tokens in every session for the {sum(1 for r in results if r.get('installed'))} "
             f"loaded here; uses are Skill calls in transcripts (i interactive, s subagent, h headless tests); "
             f"base P/F/N = value-case baselines passed / failed / not run or unclear")
    return "\n".join(L)


def record(results: list[dict]) -> list[str]:
    """Write each skill's verdict into its unit's evergreen.json `worth` block; returns the units written."""
    written = []
    by_unit: dict[str, list[dict]] = {}
    for r in results:
        if r.get("unit"):
            by_unit.setdefault(r["unit"], []).append(r)
    for u, rs in by_unit.items():
        d, st = eg.load_state(u)
        block = st.get("worth") if isinstance(st.get("worth"), dict) else {}
        skills = block.get("skills") if isinstance(block.get("skills"), dict) else {}
        for r in rs:
            ab = r.get("ab") or {}
            old = skills.get(r["skill"]) if isinstance(skills.get(r["skill"]), dict) else {}
            entry = {"verdict": r["verdict"], "why": r["why"], "body_tokens": r["body_tokens"],
                     "listing_tokens": r["listing_tokens"], "specific_share": r["specific_share"],
                     "delta": ab.get("delta"), "cost_ratio": ab.get("cost_ratio"),
                     "modes": [m["mode"] for m in r.get("modes") or []], "gaps": len(r.get("gaps") or []),
                     "checked": date.today().isoformat()}
            if r.get("usage"):
                entry["uses"] = {k: r["usage"][k] for k in ("days", "interactive", "subagent", "headless")}
            if r.get("probe"):
                entry["probe_coverage"] = r["probe"].get("coverage")
            if old.get("manual"):  # a person's ruling stands until they change it; the measurements still refresh
                entry.update({k: old[k] for k in ("verdict", "why", "manual", "replaced_by", "ruled") if k in old})
            skills[r["skill"]] = entry
        st["worth"] = {"checked": date.today().isoformat(), "skills": skills}
        eg.save_state(d, st)
        written.append(str(d))
    return written


def set_manual(unit: Path, skill: str, verdict_: str, why: str, replaced_by: str | None = None) -> None:
    """Record a person's ruling (KEEP, TRIM, FIX, CUT, SUPERSEDED) in the unit's worth block; later `--record` runs keep it."""
    d, st = eg.load_state(unit)
    block = st.get("worth") if isinstance(st.get("worth"), dict) else {}
    skills = block.get("skills") if isinstance(block.get("skills"), dict) else {}
    entry = skills.get(skill) if isinstance(skills.get(skill), dict) else {}
    entry.update({"verdict": verdict_, "why": why, "manual": True, "ruled": date.today().isoformat(),
                  "checked": entry.get("checked") or date.today().isoformat()})
    if replaced_by:
        entry["replaced_by"] = replaced_by
    skills[skill] = entry
    st["worth"] = {"checked": block.get("checked") or date.today().isoformat(), "skills": skills}
    eg.save_state(d, st)


def worth_flags(st: dict) -> list[str]:
    """Audit flags from a recorded worth block: only verdicts and failure modes that ask for a decision."""
    skills = ((st.get("worth") or {}).get("skills") or {}) if isinstance(st.get("worth"), dict) else {}
    out = []
    for name, v in sorted(skills.items()):
        if not isinstance(v, dict):
            continue
        tag = f":{name}" if len(skills) > 1 else ""
        if v.get("verdict") in ("CUT", "TRIM", "SUSPECT", "FIX", "SUPERSEDED"):
            out.append(f"worth:{v['verdict']}{tag}")
        elif 1 in (v.get("modes") or []):
            out.append(f"worth:UNUSED{tag}")
    return out


def wrap(skill_dir: Path, out: Path) -> tuple[Path, list[str]]:
    """A throwaway plugin around one standalone skill, so `claude plugin eval` can run it with and without:
    <out>/.claude-plugin/plugin.json, <out>/skills/<name>/ (a copy) and <out>/evals/cases/ from the skill's evals.json."""
    import shutil
    fm, _ = parse_frontmatter((skill_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace"))
    name = fm.get("name") or skill_dir.name
    dest = out / "skills" / name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(skill_dir, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals"))
    (out / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    eg.write_lf(out / ".claude-plugin" / "plugin.json",
                json.dumps({"name": f"{name}-worth", "version": "0.0.0", "description": f"A/B wrapper for {name}"}, indent=2) + "\n")
    notes = []
    if (skill_dir / "evals" / "evals.json").exists():
        written, kept, n = eg.eval_export(skill_dir, out=out / "evals" / "cases", force=True)
        notes += n + [f"cases: {', '.join(written + kept) or 'none'}"]
    else:
        notes.append("no evals/evals.json: write action and outcome cases first (evergreen-test), then wrap again")
    return out, notes


def cmd_worth(a):
    targets = [Path(t).expanduser() for t in a.target]
    missing = [t for t in targets if not t.exists()]
    if missing:
        print(f"[worth] no such path: {', '.join(map(str, missing))}")
        return
    global USAGE_DAYS
    USAGE_DAYS = a.days
    if len(targets) > 1 or a.triage:
        results = []
        for t in targets:
            results += assess(t, against=a.against, results=None, peers=not a.no_peers, case_glob=a.case)
        if not results:
            print("[worth] no SKILL.md under the given paths")
            return
        print(json.dumps(results, indent=2) if a.json else
              "\n".join(render_lite(r) for r in results) if a.lite else render_triage(results))
        if a.record:
            for u in record(results):
                print(f"[worth] recorded in {u}/evergreen.json")
        return
    target = targets[0]
    if a.set:
        files = find_skill_files(target)
        unit = unit_for(files[0], target) if len(files) == 1 else None
        if unit is None:
            print("[worth] --set takes one skill whose unit has an evergreen.json")
            return
        fm, _ = parse_frontmatter(files[0].read_text(encoding="utf-8", errors="replace"))
        name = fm.get("name") or files[0].parent.name
        set_manual(unit, name, a.set, a.why or "", a.replaced_by)
        print(f"[worth] {name}: {a.set} set by hand in {unit / 'evergreen.json'}")
        return
    if a.power:
        if a.runs < 1 or a.min_delta <= 0:
            print("[worth] --power needs --runs of 1 or more and --min-delta above 0", file=sys.stderr)
            sys.exit(2)
        rows = power_report(target, runs=a.runs, min_delta=a.min_delta / 100, results=a.results, case_glob=a.case)
        print(json.dumps(rows, indent=2) if a.json else "\n\n".join(render_power(r) for r in rows) or "[worth] no SKILL.md")
        if a.strict and any(r["detect"] is False for r in rows):
            sys.exit(1)
        return
    probe_rep = None
    if a.heavy:
        a.probe, a.ab = not a.no_probe, True
        a.out = a.out or str(Path(tempfile.mkdtemp(prefix="worth-heavy-")))
    if a.ab or a.probe:
        import evergreen_ab as eab
        files = find_skill_files(target)
        if len(files) != 1:
            print("[worth] --ab and --probe take one skill folder")
            return
        if a.probe:
            probe_rep = eab.probe(files[0].parent, unit_for(files[0], target), prompt=a.prompt, out=a.out,
                                  model=a.model, blind=a.blind)
            print(eab.render_probe(probe_rep) + "\n")
        if a.ab:
            if a.heavy:
                lint = case_lint(*_evals_home_for(files[0], target))
                if lint:
                    print("[worth --heavy] the cases have problems an A/B would pay for; fix them first (or pass --force):")
                    for x in lint:
                        print(f"  - {x}")
                    if not a.force:
                        return
            variables = dict(v.split("=", 1) for v in a.var or [] if "=" in v)
            ab_out = str(Path(a.out) / "ab") if a.heavy else a.out
            out = eab.run_ab(files[0].parent, unit_for(files[0], target), runs=a.runs, case_glob=a.case, out=ab_out,
                             model=a.model, variables=variables, blind=a.blind, concurrency=a.concurrency,
                             append=a.append, arms=tuple(a.arm) if a.arm else ("with", "without"))
            if out is None:
                return
            a.results = [str(out)]
            if a.heavy:
                _heavy_topup(a, files[0], target, out, variables, eab, (probe_rep or {}).get("cost_usd") or 0.0)
    if a.wrap:
        files = find_skill_files(target)
        if len(files) != 1:
            print("[worth] --wrap takes one skill folder")
            return
        out, notes = wrap(files[0].parent, Path(a.wrap).expanduser())
        for n in notes:
            print(f"  {n}")
        print(f"wrapped in {out}; run the value cases with and without, then read the result:\n"
              f"  claude plugin eval \"{out}\" --trust-plugin --no-publish --case \"action-*\"   (again for \"outcome-*\")\n"
              f"  python evergreen.py worth \"{files[0].parent}\" --results \"{out / 'evals' / 'results'}\" --record")
        return
    results = assess(target, against=a.against, results=a.results, peers=not a.no_peers, case_glob=a.case)
    if not results:
        print(f"[worth] no SKILL.md at {target} (nor under skills/*/ or */)")
        return
    if probe_rep and len(results) == 1:
        r0 = results[0]
        r0["probe"] = {k: probe_rep[k] for k in ("task", "anchors", "covered", "coverage", "out", "date")}
        r0["modes"] = failure_modes(r0, r0.get("evidence"), r0.get("ab"),
                                    recorded(Path(r0["unit"]) if r0.get("unit") else None, r0["skill"]))
    if a.json:
        print(json.dumps(results, indent=2))
    elif a.lite:
        print("\n".join(render_lite(r) for r in results))
    elif len(results) > 1 and not a.verbose:
        print(f"{'verdict':9} {'skill':34} {'listing':>8} {'body':>7} {'specific':>8}  A/B")
        for r in results:
            ab = r.get("ab")
            abs_ = f"{ab['delta'] * 100:+.0f} pts, cost x{ab['cost_ratio']}" if ab else "-"
            sp = f"{int(100 * r['specific_share'])}%" if r["specific_share"] is not None else "-"
            print(f"{r['verdict']:9} {r['skill'][:34]:34} {r['listing_tokens']:>8,} {r['body_tokens']:>7,} {sp:>8}  {abs_}")
            for w in r["warnings"]:
                print(f"{'':10}- {w}")
        counts = {}
        for r in results:
            counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        print("-- " + ", ".join(f"{v} {n}" for v, n in sorted(counts.items())) + " (tokens are estimates)")
        pab = plugin_ab(target, a.results, a.case)
        if pab:
            print(f"-- whole plugin A/B, {len(pab['cases'])} value case(s): pass {int(pab['pass_with'] * 100)}% with, "
                  f"{int(pab['pass_without'] * 100)}% without, cost x{pab['cost_ratio']}: {pab['verdict']}, {pab['why']}")
    else:
        print("\n\n".join(render(r) for r in results))
    if a.record:
        for u in record(results):
            print(f"[worth] recorded in {u}/evergreen.json")
    if a.strict and any(r["verdict"] in ("CUT", "SUSPECT") for r in results):
        sys.exit(1)


def _evals_home_for(skill_md: Path, target: Path) -> tuple[Path, str | None]:
    unit = unit_for(skill_md, target)
    home = eg.evals_home(unit) if unit is not None else skill_md.parent
    if not (home / "evals" / "evals.json").exists():
        home = skill_md.parent
    fm, _ = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
    return home, (None if home.resolve() == skill_md.parent.resolve() else (fm.get("name") or skill_md.parent.name))


def _spent(out: Path) -> tuple[float, int]:
    """Dollars and runs in an aggregate-result.json."""
    try:
        d = json.loads((out / "aggregate-result.json").read_text(encoding="utf-8"))
    except Exception:
        return 0.0, 0
    runs = [r for c in d.get("cases") or [] for rs in (c.get("arms") or {}).values() for r in rs]
    return sum(float(r.get("costUsd") or 0) for r in runs), len(runs)


def _heavy_topup(a, skill_md: Path, target: Path, out: Path, variables: dict, eab, probe_cost: float) -> None:
    """Heavy mode: while the gain sits inside the noise margin and runs per arm are under HEAVY_RUNS, add runs to the
    same result folder, as long as the next batch stays under --max-usd."""
    while True:
        unit = unit_for(skill_md, target)
        ab = ab_report(unit or skill_md.parent, [str(out)], case_glob=a.case)
        spent, n = _spent(out)
        spent += probe_cost
        if ab is None or abs(ab["delta"]) >= ab["margin"] or (ab["pass_with"] == 0 and ab["pass_without"] == 0):
            break
        sb = verdict_stable(static_report(skill_md, peers=False, uses=False), ab)
        if sb and sb["stable"]:
            print(f"[worth --heavy] verdict stable: no outcome of {sb['more']} more run(s) per arm can move it; stopping")
            break
        per_arm = min(ab["runs_with"], ab["runs_without"]) // max(1, len(ab["cases"]))
        if per_arm >= HEAVY_RUNS:
            break
        more = HEAVY_RUNS - per_arm
        batch = (spent - probe_cost) / max(1, n) * more * 2 * len(ab["cases"])
        if spent + batch > a.max_usd:
            print(f"[worth --heavy] inside the margin, but {more} more run(s) per arm (~${batch:.2f}) would pass "
                  f"--max-usd {a.max_usd} (spent ${spent:.2f}); stopping")
            break
        print(f"[worth --heavy] {ab['delta'] * 100:+.0f} points is inside the {ab['margin'] * 100:.0f}-point margin: "
              f"adding {more} run(s) per arm (~${batch:.2f}, spent ${spent:.2f} of {a.max_usd})")
        eab.run_ab(skill_md.parent, unit, runs=more, case_glob=a.case, out=str(out), model=a.model,
                   variables=variables, blind=a.blind, concurrency=a.concurrency, append=True)
    spent, n = _spent(out)
    print(f"[worth --heavy] {n} runs, ${spent + probe_cost:.2f}" + (" with the probe" if probe_cost else "") + f"; results in {out}")


def cmd_worth_hook(a):
    """PostToolUse on Write|Edit|MultiEdit: when the edited file is a SKILL.md and the static check turns up a warning
    this session has not seen yet, tell the model in one short block (additionalContext). Silent otherwise."""
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception:
        return
    fp = ((payload.get("tool_input") or {}).get("file_path") or "")
    if not fp.replace("\\", "/").endswith("/SKILL.md") and fp != "SKILL.md":
        return
    p = Path(fp)
    if not p.exists():
        return
    tracked = eg.git(["ls-files", "--error-unmatch", p.name], p.parent) is not None
    r = static_report(p, against="HEAD" if tracked else None, uses=False)
    if r["static"] == "LEAN":
        return
    msg = (f"[evergreen-worth] {r['skill']}: {r['static']} on a static read (listing ~{r['listing_tokens']} tokens every "
           f"session, body ~{r['body_tokens']:,} per use). " + " ".join(f"- {w}." for w in r["warnings"][:4])
           + " Tell the user in one or two lines; before adding more, cut what the model already knows, and prove the "
             "skill with the evergreen-worth A/B.")
    state = eg.evergreen_home() / "worth-hook.json"
    key = str(p.resolve()).lower()
    digest = hashlib.sha1((r["static"] + "|".join(w.split(":")[0] for w in r["warnings"])).encode()).hexdigest()[:12]
    try:
        seen = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    except Exception:
        seen = {}
    sid = str(payload.get("session_id") or "")
    if seen.get(key) == f"{sid}:{digest}":
        return  # the same warning already went to this session
    seen[key] = f"{sid}:{digest}"
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        eg.write_lf(state, json.dumps(seen, indent=1))
    except Exception:
        pass
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))


# ---------- did it help: one technique or rule in one target (harvest rechecks, grindwright, book harvests) ----------

HURT_WORDS = re.compile(r"\b(regress\w*|broke|broken|revert\w*|worse|hurt|harm\w*|rolled back|undid|false positive\w*)\b", re.I)
HELP_WORDS = re.compile(r"\b(saved|fixed|faster|helped|caught|cut|fewer|prevented|works?|worked)\b", re.I)
LEARN_ENTRY = re.compile(r"(?m)^- (L-\d{8}-\d+|L-\d+)\b[^\n]*?\((\d{4}-\d\d-\d\d)")


GATE_MECHANISMS = {"turns": "turns", "time": "durationSeconds"}  # what a change can predict besides the bill


def arm_runs(paths: list[str], arm: str, case_glob: str | None, kinds: dict[str, dict]) -> dict[str, list[dict]]:
    """Latest runs of one arm per value case across result files: {case: [run, ...]}, errored runs left out."""
    latest: dict[str, tuple[str, list[dict]]] = {}
    for f in result_files(Path("."), paths):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        stamp = d.get("startedAt") or f.parent.name
        for c in d.get("cases") or []:
            cid = c.get("name") or ""
            meta = kinds.get(cid, {})
            if (meta.get("kind") or cid.split("-")[0]) not in VALUE_KINDS or meta.get("decoy"):
                continue
            if case_glob and not case_match(cid, case_glob):
                continue
            runs = [r for r in (c.get("arms") or {}).get(arm) or [] if not r.get("error")]
            if runs and (cid not in latest or stamp > latest[cid][0]):
                latest[cid] = (stamp, runs)
    return {k: v for k, (_, v) in latest.items()}


def adoption_gates(before: dict[str, list[dict]], after: dict[str, list[dict]], mechanism: str, band: float = 5.0,
                   cost_margin: float = 10.0, mech_margin: float = 10.0) -> dict:
    """Adopt a candidate (a trim, an effort cut, a model swap) over the incumbent only when three gates set before the
    run all pass on the cases both sides measured: mean grader score within `band` points of the incumbent, cost per
    case set lower by more than `cost_margin` percent, and the predicted `mechanism` (turns, time) lower by more than
    `mech_margin` percent. A cost win without the mechanism is an unexplained confound; the mechanism without a cost
    win is a change that did not bite. Both are rejections."""
    if mechanism not in GATE_MECHANISMS:
        raise ValueError(f"mechanism must be one of {', '.join(GATE_MECHANISMS)}")
    if band < 0 or not 0 < cost_margin < 100 or not 0 < mech_margin < 100:
        raise ValueError("band must be 0 or more and each margin between 0 and 100 percent")
    common = sorted(set(before) & set(after))
    if not common:
        raise ValueError("no value case was measured in both result sets")

    def side(runs_by_case: dict[str, list[dict]]) -> dict:
        scores, cost, mech = [], 0.0, 0.0
        for cid in common:
            rs = runs_by_case[cid]
            scores += [float(r["score"]) if r.get("score") is not None else float(bool(r.get("passed"))) for r in rs]
            cost += sum(float(r.get("costUsd") or 0) for r in rs) / len(rs)
            mech += sum(float(r.get(GATE_MECHANISMS[mechanism]) or 0) for r in rs) / len(rs)
        return {"score": round(sum(scores) / len(scores), 3), "cost_usd": round(cost, 4), mechanism: round(mech, 2),
                "runs": len(scores)}

    b, a = side(before), side(after)
    drop = lambda k: round((1 - a[k] / b[k]) * 100, 1) if b[k] else 0.0  # noqa: E731
    gates = {
        "quality": {"pass": round((b["score"] - a["score"]) * 100, 6) <= band,
                    "delta_points": round((a["score"] - b["score"]) * 100, 1), "band": band},
        "cost": {"pass": drop("cost_usd") > cost_margin, "drop_pct": drop("cost_usd"), "margin": cost_margin},
        "mechanism": {"pass": drop(mechanism) > mech_margin, "metric": mechanism, "drop_pct": drop(mechanism),
                      "margin": mech_margin},
    }
    failed = [k for k, g in gates.items() if not g["pass"]]
    if not failed:
        why = "all three gates pass"
    elif failed == ["mechanism"]:
        why = f"cheaper without fewer {mechanism}: an unexplained confound that will not survive real use"
    elif failed == ["cost"]:
        why = f"fewer {mechanism} but no cost win beyond the margin: the change did not bite"
    else:
        why = "failed gates: " + ", ".join(failed)
    return {"decision": "REJECT" if failed else "ADOPT", "why": why, "cases": common, "before": b, "after": a,
            "gates": gates}


def cmd_worth_gate(a):
    target = Path(a.target).expanduser().resolve()
    files = find_skill_files(target)
    unit = (unit_for(files[0], target) if files else None) or (target if (target / "evergreen.json").exists() else None)
    kinds = case_kinds(unit) if unit else {}
    for flag, paths in (("--before", a.before), ("--after", a.after)):
        if not result_files(Path("."), paths):
            print(f"worth-gate: no aggregate-result.json under {flag} {' '.join(paths)}", file=sys.stderr)
            sys.exit(2)
    try:
        r = adoption_gates(arm_runs(a.before, a.arm, a.case, kinds), arm_runs(a.after, a.arm, a.case, kinds),
                           a.mechanism, a.band, a.cost_margin, a.mech_margin)
    except ValueError as e:
        print(f"worth-gate: {e}", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(json.dumps(r, indent=2))
        sys.exit(0 if r["decision"] == "ADOPT" else 1)
    g, m = r["gates"], a.mechanism
    mark = lambda k: "pass" if g[k]["pass"] else "FAIL"  # noqa: E731
    print(f"{r['decision']}: {r['why']} ({len(r['cases'])} case(s), {a.arm} arm)")
    print(f"  quality    {mark('quality')}  mean score {r['before']['score']} -> {r['after']['score']} "
          f"({g['quality']['delta_points']:+} points, band {g['quality']['band']:g})")
    print(f"  cost       {mark('cost')}  ${r['before']['cost_usd']} -> ${r['after']['cost_usd']} per case set "
          f"({g['cost']['drop_pct']}% lower, margin {g['cost']['margin']:g}%)")
    print(f"  mechanism  {mark('mechanism')}  {m} {r['before'][m]} -> {r['after'][m]} per case set "
          f"({g['mechanism']['drop_pct']}% lower, margin {g['mechanism']['margin']:g}%)")
    sys.exit(0 if r["decision"] == "ADOPT" else 1)


def helped(target: Path, technique: str, since: str | None = None, results: list[str] | None = None) -> dict:
    """helped, neutral or hurt for one technique (a case-id glob, a rule id or a word) in one unit, with evidence.

    The A/B decides when value cases match the technique (`*technique*` in the case id, or the technique named in the
    case text): a gain beyond the noise margin is helped, a loss beyond it hurt, else neutral. Without an A/B, the
    unit's LEARNINGS entries dated on or after `since` that name the technique vote by their words. No evidence is
    neutral, and says so: that is a gap to fill, not a pass."""
    files = find_skill_files(target)
    unit = (unit_for(files[0], target) if files else None) or (target if (target / "evergreen.json").exists() else None)
    evidence: list[str] = []
    if unit is None:
        return {"target": str(target), "technique": technique, "outcome": "neutral",
                "evidence": [f"no evergreen unit at {target}: nothing to measure"], "ab": None}
    low = technique.lower()
    named = [cid for cid, c in case_kinds(unit).items()
             if low in cid.lower() or low in json.dumps(c, ensure_ascii=False).lower()]
    globs = "|".join(named) if named else f"*{technique}*"
    ab = ab_report(unit, results, case_glob=globs)
    if ab:
        evidence.append(f"A/B on {len(ab['cases'])} case(s): with {ab['pass_with']:.0%}, without {ab['pass_without']:.0%}, "
                        f"delta {ab['delta'] * 100:+.0f} points (noise margin {ab['margin'] * 100:.0f})")
        outcome = "helped" if ab["delta"] >= ab["margin"] else "hurt" if ab["delta"] <= -ab["margin"] else "neutral"
        return {"target": str(target), "technique": technique, "outcome": outcome, "evidence": evidence, "ab": ab}
    votes = {"helped": 0, "hurt": 0}
    lp = unit / "LEARNINGS.md"
    text = lp.read_text(encoding="utf-8", errors="replace") if lp.exists() else ""
    for e in re.split(r"(?m)^(?=- L-\d+)", text):
        m = LEARN_ENTRY.match(e)
        if not m or low not in e.lower() or (since and m.group(2) < since):
            continue
        if HURT_WORDS.search(e):
            votes["hurt"] += 1
            evidence.append(f"{m.group(1)} ({m.group(2)}) reports harm: {' '.join(e.split())[:120]}")
        elif HELP_WORDS.search(e):
            votes["helped"] += 1
            evidence.append(f"{m.group(1)} ({m.group(2)}) reports a gain: {' '.join(e.split())[:120]}")
    if votes["hurt"]:
        outcome = "hurt"
    elif votes["helped"]:
        outcome = "helped"
    else:
        outcome = "neutral"
        evidence.append("no A/B case and no LEARNINGS entry names it" + (f" since {since}" if since else "") +
                        ": write a value case for it (evergreen-test) to measure it")
    return {"target": str(target), "technique": technique, "outcome": outcome, "evidence": evidence, "ab": None}


def cmd_helped(a):
    r = helped(Path(a.target).expanduser().resolve(), a.technique, a.since, a.results)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{r['outcome']}: {r['technique']} in {r['target']}")
        for e in r["evidence"]:
            print(f"  - {e}")
    return 0


DUP_MERGE = 0.4  # cosine at or above: update that entry instead of adding one (ACE: small IDed deltas)
DUP_ENTRY = re.compile(r"(?m)^(?:###\s+|-\s+)(L-\d{8}-\d+|L-\d+)\b")  # a dated id whole, not cut at its date


def near_duplicates(learnings: Path, text: str, top: int = 3) -> tuple[str, list[tuple[float, str, str]]]:
    """('MERGE L-NNN' or 'ADD', closest entries) for a proposed lesson against a LEARNINGS.md (### or bullet entries)."""
    body = learnings.read_text(encoding="utf-8", errors="replace") if learnings.exists() else ""
    try:  # lessons waiting as fragments (PROTOCOL.md section 2) are entries too
        body += "\n" + eg.fragments_text(*eg.load_state(learnings.parent), "learnings")
    except Exception:
        pass
    body = eg.strip_comments(body)  # the template's example entry sits in a comment and would take L-001
    entries: dict[str, str] = {}
    for part in re.split(r"(?m)^(?=###\s+L-\d+|-\s+L-\d+)", body):
        m = DUP_ENTRY.match(part)
        if m:
            entries.setdefault(m.group(1), part)
    hits = [(round(s, 3), k, " ".join(entries[k].split())[:100]) for s, k in tfidf_cosine(text, entries)[:top] if s > 0]
    return (f"MERGE {hits[0][1]}" if hits and hits[0][0] >= DUP_MERGE else "ADD"), hits


def cmd_dup(a):
    verdict_, hits = near_duplicates(Path(a.learnings).expanduser(), a.text)
    if a.json:
        print(json.dumps({"verdict": verdict_, "matches": [{"score": s, "id": k, "text": t} for s, k, t in hits]}, indent=2))
        return 0
    print(verdict_ + (": update that entry (extend Trigger, bump a counter), keep its ID" if verdict_ != "ADD" else
                      ": no near duplicate; add a new entry"))
    for s, k, t in hits:
        print(f"  {s:.2f}  {k}: {t}")
    return 0


# harvestwright: as-non-discriminating https://github.com/anthropics/skills/blob/6e83444/skills/skill-creator/agents/analyzer.md tier A 2026-12-04
# Per-grader scan of the with-versus-without runs (idea credited, Apache-2.0; code written fresh). A case-level pass
# rate hides which single check carries the gain: one grader that passes in both arms proves nothing about the skill,
# one that fails in both is broken or out of reach, one that fails only with the skill marks harm.
# never-passes is the same finding on a run with the skill alone (`--ablation none`), where nothing used to be said.
ASSERT_CLASSES = ("discriminating", "non-discriminating", "broken", "harmful", "flaky", "never-passes")
# In a study of 288 runs all 25 failures were read one by one and all 25 were the grader's fault (zenodo 23933444). In the
# owner's result files 45 checks failed every run of a result: of the 34 whose end is known, 27 were cured by rewriting the
# check or the prompt and 7 passed later unchanged (2026-12-23).
SUSPECT_CHECK = ("no run ever passed these, so suspect the check before the skill (27 of 34 such checks were cured by rewriting the "
                 "check or the prompt, TESTING.md section 5): try the check on a right answer by hand, then ask whether the prompt "
                 "says what it wants, whether the run can reach the folder it names, whether the tool is granted and whether the "
                 "judge is shown it")


def _graded(runs: list) -> list[dict]:
    """The grader rows that count: of runs that ended properly, without a judge the cost ceiling skipped (it is written
    down as failed though nobody asked it, with the harness's own words "skipped: cost ceiling") and without graders kept
    out of the comparison."""
    return [g for r in runs or [] if not r.get("error") for g in r.get("graders") or []
            if g.get("scored") is not False and not g.get("withOnly") and not str(g.get("explanation") or "").startswith("skipped: cost ceiling")]


def _counts(runs: list) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for g in _graded(runs):
        k = out.setdefault(g.get("name") or "?", [0, 0])
        k[0] += bool(g.get("passed")); k[1] += 1
    return out


def _grader_of(case: dict, name: str) -> dict:
    return next((g for g in case.get("graders") or [] if g.get("name") == name), {})


def _why_failed(case: dict, name: str) -> str:
    """What the grader said of its first failure; for a judge that is asked for something it is not shown, that."""
    g = _grader_of(case, name)
    conf = g.get("config") or {}
    if g.get("type") == "llm" and conf.get("focus") in (None, "", "last_message"):
        import evergreen_probe as epr
        miss = epr.unseen(conf.get("criteria") or "", case.get("promptMarkdown") or "")
        if miss:
            return (f"the judge is not shown {miss[0]['needs']}: {re.sub(r'^[-*] ', '', miss[0]['asks'])[:160]}"
                    + (f" (and {len(miss) - 1} more)" if len(miss) > 1 else ""))
    said = next((str(x.get("explanation") or "") for x in _graded(case["arms"].get("with")) if x.get("name") == name and not x.get("passed")), "")
    return re.sub(r"\s+", " ", said).strip()[:200]


def assertion_classes(unit: Path, results: list[str] | None = None, case_glob: str | None = None) -> dict:
    """Each (case, grader) on the latest with-without result of its case: pass counts per arm and a class.

    discriminating: passes every with run, fails every without run. non-discriminating: passes every run in both
    arms. broken: fails every run in both arms. Decoy cases are left out. harmful: fails every with run, passes every without run. flaky:
    anything else (it flips inside an arm); `lean` says which arm passes it more often. A check that failed in both arms and
    has passed in a newer run with the skill alone is flaky too, with that run's day in `since`: no arm to compare it with.
    never-passes: fails every run (two or more) of a newer or only result that has no second arm; trigger cases are left out
    there, since a skill that never fires is the description's fault. broken and never-passes carry `why`, what the grader
    said, and `passed_before`, the last result in which the same check on the same prompt passed a run."""
    files = result_files(unit, results)
    kinds = case_kinds(unit)
    latest: dict[str, tuple[str, dict]] = {}
    alone: dict[str, tuple[str, dict]] = {}
    passes: dict[tuple, list[str]] = {}

    def wording(c: dict, name: str) -> tuple:
        return (c["name"], name, json.dumps([_grader_of(c, name).get("config"), c.get("promptMarkdown")], sort_keys=True))

    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        two_arms = (d.get("suite") or {}).get("ablation", "with-without") == "with-without"
        for c in d.get("cases") or []:
            cid = c.get("name") or ""
            arms = c.get("arms") or {}
            if not cid or not arms.get("with"):
                continue
            if case_glob and not case_match(cid, case_glob):
                continue
            if kinds.get(cid, {}).get("decoy") or cid.startswith("decoy"):
                continue  # a decoy should pass in both arms; that is its job, not a weak check
            stamp = d.get("startedAt") or f.parent.name
            for name, (ok, _) in _counts(arms["with"] + (arms.get("without") or [])).items():
                if ok:
                    passes.setdefault(wording(c, name), []).append(stamp)
            if two_arms and arms.get("without"):
                into = latest
            elif not arms.get("without") and kinds.get(cid, {}).get("kind") != "trigger" and not cid.startswith("trigger"):
                into = alone
            else:
                continue
            if cid not in into or stamp > into[cid][0]:
                into[cid] = (stamp, c)

    def reason(cid: str, name: str, stamp: str, c: dict) -> dict:
        return {"why": _why_failed(c, name), "passed_before": max((s for s in passes.get(wording(c, name), []) if s < stamp), default=None)}

    rows, dead = [], {}
    for cid, (stamp, c) in alone.items():
        if cid not in latest or stamp > latest[cid][0]:
            for name, (ok, n) in _counts(c["arms"]["with"]).items():
                if n >= 2 and not ok:
                    dead[(cid, name)] = {"case": cid, "grader": name, "class": "never-passes", "with": f"0/{n}", "without": None,
                                         "lean": "even", **reason(cid, name, stamp, c)}
    for cid, (stamp, c) in sorted(latest.items()):
        with_, without = _counts(c["arms"]["with"]), _counts(c["arms"]["without"])
        for name in dict.fromkeys([*with_, *without]):
            (pw, nw), (po, no) = with_.get(name, (0, 0)), without.get(name, (0, 0))
            if not nw or not no or (cid, name) in dead:
                continue
            if pw == nw and po == no:
                cls = "non-discriminating"
            elif pw == 0 and po == 0:
                cls = "broken"
            elif pw == nw and po == 0:
                cls = "discriminating"
            elif pw == 0 and po == no:
                cls = "harmful"
            else:
                cls = "flaky"
            rw, ro = pw / nw, po / no
            lean = "with" if rw > ro else "without" if ro > rw else "even"
            newer = alone.get(cid)
            more = reason(cid, name, stamp, c) if cls == "broken" else {}
            if more and newer and newer[0] > stamp and _counts(newer[1]["arms"]["with"]).get(name, (0, 0))[0]:
                cls, lean, more = "flaky", "with", {"since": newer[0]}
            rows.append({"case": cid, "grader": name, "class": cls, "with": f"{pw}/{nw}", "without": f"{po}/{no}", "lean": lean, **more})
    rows = sorted([*rows, *dead.values()], key=lambda r: r["case"])
    totals = {k: sum(1 for r in rows if r["class"] == k) for k in ASSERT_CLASSES}
    return {"unit": str(unit), "files": len(files), "cases": len(set(latest) | {r["case"] for r in rows}), "rows": rows, "totals": totals,
            "alone": len(alone)}


def cmd_worth_assert(a):
    """Exit 0 when every grader separates the arms or flips only, 1 on a broken, never-passing or harmful one (or any
    non-discriminating one with --strict), 2 when there is nothing to read."""
    unit = Path(a.target).expanduser().resolve()
    if not unit.exists():
        print(f"worth-assert: no such folder: {unit}", file=sys.stderr)
        sys.exit(2)
    r = assertion_classes(unit, a.results, a.case)
    if not r["rows"]:
        print(f"worth-assert: no with-without runs with per-grader results under {unit} ({r['files']} result files)"
              + (f"; {r['alone']} cases ran with the skill alone, and no check of theirs failed every run" if r["alone"] else ""),
              file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        t = r["totals"]
        print(f"{len(r['rows'])} graders in {r['cases']} cases: " + ", ".join(f"{t[k]} {k}" for k in ASSERT_CLASSES))
        for row in r["rows"]:
            if row["class"] == "discriminating" and not a.verbose:
                continue
            extra = f" (leans {row['lean']})" if row["class"] == "flaky" else ""
            if row.get("since"):
                extra += f"; passed on {row['since'][:10]} with the skill alone, so run both arms again"
            if row.get("passed_before"):
                extra += f"; passed on {row['passed_before'][:10]} with the same wording, so look at what changed since"
            extra += f"; {row['why']}" if row.get("why") else ""
            print(f"  {row['class']:<18} {row['case']} / {row['grader']}: with {row['with']}, "
                  + (f"without {row['without']}" if row["without"] else "no second arm") + extra)
        if t["non-discriminating"]:
            print("non-discriminating: passes without the skill, so it proves nothing about it; tighten it or count it as cost")
        if t["broken"]:
            print("broken: fails in both arms; check the grader by hand on one kept run before trusting the case")
        if any("why" in x and not x["passed_before"] for x in r["rows"]):
            print(SUSPECT_CHECK)
        if t["harmful"]:
            print("harmful: the skill makes this check fail; send the case to evergreen-tune")
    bad = (r["totals"]["broken"] + r["totals"]["harmful"] + r["totals"]["never-passes"]
           + (r["totals"]["non-discriminating"] if a.strict_assert else 0))
    sys.exit(1 if bad else 0)


# harvestwright: as-mechanism-wired https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/eval-audit.md tier A 2026-12-04
# Knock-out check (idea credited, Apache-2.0; code written fresh): before trusting a tuning round, the score must be
# shown to depend on the skill. A case is wired when a run with the skill knocked out (the without arm) scores lower by
# more than the noise floor. With-only rounds on a case never knocked out tune a number that may not move with the skill.
KNOCKOUT_CLASSES = ("wired", "weak", "not-wired", "unproven")


def _arm_scores(runs: list) -> list[float]:
    out = []
    for r in runs or []:
        if r.get("error"):
            continue
        out.append(float(r["score"]) if r.get("score") is not None else float(bool(r.get("passed"))))
    return out


def knockout_report(unit: Path, results: list[str] | None = None, case_glob: str | None = None) -> dict:
    """Per case: the latest run that has both arms decides the class, every with-only run counts as a round.

    wired: with mean minus without mean is above the noise floor at the pooled rate. weak: above zero but inside the
    floor. not-wired: the knocked-out arm scores as well or better. unproven: only with-arm runs exist. Decoys and trigger
    cases are left out (they pass both ways, or cannot fire without the skill). `blind_rounds` counts with-only runs of cases that are not wired."""
    files = result_files(unit, results)
    kinds = case_kinds(unit)
    cases: dict[str, dict] = {}
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        stamp = d.get("startedAt") or f.parent.name
        for c in d.get("cases") or []:
            cid = c.get("name") or ""
            if not cid or (case_glob and not case_match(cid, case_glob)):
                continue
            k = kinds.get(cid, {})
            if k.get("decoy") or cid.startswith("decoy") or k.get("kind") == "trigger" or cid.startswith("trigger"):
                continue  # a trigger case is knocked out by construction: without the skill it cannot be invoked
            arms = c.get("arms") or {}
            w, wo = _arm_scores(arms.get("with")), _arm_scores(arms.get("without"))
            row = cases.setdefault(cid, {"case": cid, "with_only_rounds": 0, "knockouts": 0, "proof": None})
            if w and wo:
                row["knockouts"] += 1
                if row["proof"] is None or stamp > row["proof"][0]:
                    row["proof"] = (stamp, w, wo)
            elif w:
                row["with_only_rounds"] += 1
    rows = []
    for cid, row in sorted(cases.items()):
        out = {"case": cid, "with_only_rounds": row["with_only_rounds"], "knockouts": row["knockouts"]}
        if row["proof"] is None:
            out.update({"class": "unproven"})
        else:
            _, w, wo = row["proof"]
            mw, mo = sum(w) / len(w), sum(wo) / len(wo)
            pooled = (sum(w) + sum(wo)) / (len(w) + len(wo))
            floor = noise_floor(pooled, min(len(w), len(wo)))
            drop = mw - mo
            cls = "wired" if drop > floor else "weak" if drop > 0 else "not-wired"
            out.update({"class": cls, "with": round(mw, 3), "without": round(mo, 3), "drop": round(drop, 3),
                        "floor": round(floor, 3), "runs": [len(w), len(wo)], "at": row["proof"][0]})
        rows.append(out)
    totals = {k: sum(1 for r in rows if r["class"] == k) for k in KNOCKOUT_CLASSES}
    rounds = sum(r["with_only_rounds"] for r in rows)
    blind = sum(r["with_only_rounds"] for r in rows if r["class"] != "wired")
    return {"unit": str(unit), "files": len(files), "cases": len(rows), "rows": rows, "totals": totals,
            "with_only_rounds": rounds, "blind_rounds": blind}


def cmd_worth_knockout(a):
    """Exit 0 when every case is wired, 1 when a case is not wired or with-only rounds ran on an unproven one, 2 when
    there is nothing to read."""
    unit = Path(a.target).expanduser().resolve()
    if not unit.exists():
        print(f"worth-knockout: no such folder: {unit}", file=sys.stderr)
        sys.exit(2)
    r = knockout_report(unit, a.results, a.case)
    if not r["rows"]:
        print(f"worth-knockout: no case runs under {unit} ({r['files']} result files)", file=sys.stderr)
        sys.exit(2)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        t = r["totals"]
        print(f"{r['cases']} cases: " + ", ".join(f"{t[k]} {k}" for k in KNOCKOUT_CLASSES)
              + f"; {r['with_only_rounds']} with-only rounds, {r['blind_rounds']} on cases not shown wired")
        for row in r["rows"]:
            if row["class"] == "wired" and not a.verbose:
                continue
            if row["class"] == "unproven":
                print(f"  unproven   {row['case']}: {row['with_only_rounds']} with-only rounds, never knocked out")
            else:
                print(f"  {row['class']:<10} {row['case']}: with {row['with']:.2f}, without {row['without']:.2f}, "
                      f"drop {row['drop']:+.2f} vs floor {row['floor']:.2f} ({row['runs'][0]}+{row['runs'][1]} runs)")
        if t["unproven"]:
            print("unproven: run the without arm once (`worth --ab --arm without --append`) before tuning on these")
        if t["not-wired"]:
            print("not-wired: the score does not drop without the skill; the case cannot see a tuning edit")
        if t["weak"]:
            print("weak: the drop is inside the noise floor; add runs before trusting a round")
    bad = r["totals"]["not-wired"] + (1 if r["blind_rounds"] and r["totals"]["unproven"] else 0)
    sys.exit(1 if bad else 0)

# harvestwright: as-blind-comparator https://github.com/anthropics/skills/blob/6e83444/skills/skill-creator/agents/comparator.md tier A 2026-12-04
def blind_pairs(ab: Path, every: bool = False) -> dict:
    """(case, run) pairs of one with-versus-without folder whose replies a blind judge should compare: by default
    the ones the evidence graders tie on with both arms passing, which the A/B cannot rank."""
    import evergreen_ab as ab_mod
    agg_path = ab / "aggregate-result.json"
    agg = json.loads(agg_path.read_text(encoding="utf-8")) if agg_path.exists() else {"cases": []}
    wd = re.compile(r"-(with|without)-(\d+)-[^\\/]*$")
    rows, counts = [], {"pairs": 0, "tie_pass": 0, "tie_fail": 0, "decided": 0, "ungraded": 0, "no_reply": 0, "redacted": 0}
    name = str((agg.get("suite") or {}).get("skill") or "").split(":")[-1]
    leak = re.compile(re.escape(name), re.I) if name else None
    for c in agg.get("cases") or []:
        got: dict = {}
        for arm, runs in (c.get("arms") or {}).items():
            for i, r in enumerate(runs):
                m = wd.search(str(r.get("workdir", "")))
                got.setdefault(m.group(2) if m else str(i + 1), {})[arm] = None if r.get("error") else bool(r.get("passed"))
        for n, v in sorted(got.items()):
            replies = {}
            for arm in ("with", "without"):
                f = ab / f"{c.get('name')}-{arm}-{n}.jsonl"
                replies[arm] = ab_mod.parse_stream(f.read_text(encoding="utf-8", errors="replace"))["answer"].strip() if f.exists() else ""
            if not (replies["with"] and replies["without"]):
                counts["no_reply"] += 1
                continue
            counts["pairs"] += 1
            w, wo = v.get("with"), v.get("without")
            kind = "ungraded" if w is None or wo is None else ("decided" if w != wo else ("tie_pass" if w else "tie_fail"))
            counts[kind] += 1
            if kind == "tie_pass" or every:
                if leak and any(leak.search(t) for t in replies.values()):
                    counts["redacted"] += 1  # a reply naming the skill would unblind the judge
                    replies = {arm: leak.sub("[the tool]", t) for arm, t in replies.items()}
                rows.append({"case": c.get("name"), "run": n, "grader": kind, "replies": replies})
    return {"counts": counts, "rows": rows}


def cmd_worth_blind(a):
    """Write one anonymised packet per pair (outputs A and B, arm order drawn from --seed) and a separate key, so a judge
    that writes its rubric first can rank them without knowing which arm had the skill. Exit 2 when nothing to pack."""
    import random
    ab = Path(a.target).expanduser().resolve()
    r = blind_pairs(ab, a.all)
    k = r["counts"]
    print(f"worth-blind: {k['pairs']} pairs with both replies: {k['tie_pass']} tie both pass, {k['tie_fail']} tie both fail, "
          f"{k['decided']} decided by the graders, {k['ungraded']} ungraded; {k['no_reply']} without a reply in one arm")
    if not r["rows"]:
        print("worth-blind: nothing to pack (no both-pass ties; --all packs every pair)", file=sys.stderr)
        sys.exit(2)
    out = Path(a.out).expanduser() if a.out else ab / "blind"
    out.mkdir(parents=True, exist_ok=True)
    rng, key = random.Random(a.seed), {}
    for row in r["rows"]:
        order = ["with", "without"]
        rng.shuffle(order)
        pid = f"{row['case']}-{row['run']}"
        key[pid] = {"A": order[0], "B": order[1], "grader": row["grader"]}
        (out / f"{pid}.md").write_text(
            f"# Blind pair {pid}\n\nWrite the rubric (content and structure criteria, 1 to 5 each) before reading the outputs. "
            f"Name the winner A, B or TIE with the scores; do not guess which output had the skill.\n\n"
            f"## Output A\n\n{row['replies'][order[0]]}\n\n## Output B\n\n{row['replies'][order[1]]}\n", encoding="utf-8")
    (out / "blind-key.json").write_text(json.dumps({"seed": a.seed, "pairs": key}, indent=2), encoding="utf-8")
    print(f"worth-blind: {len(key)} packets in {out}, {k['redacted']} with the skill's name redacted (key: blind-key.json; keep it from the judge)")
    sys.exit(0)


def add_parsers(sp, common):
    s = sp.add_parser("dup", parents=[common], help="is a proposed lesson a near duplicate of a LEARNINGS.md entry? MERGE L-NNN or ADD")
    s.add_argument("learnings", help="the LEARNINGS.md to check against")
    s.add_argument("text", help="the proposed lesson (trigger plus rule)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_dup)
    s = sp.add_parser("helped", parents=[common], help="did one technique or rule help one target? helped, neutral or hurt with evidence")
    s.add_argument("target", help="a skill folder, a plugin root or a unit folder")
    s.add_argument("technique", help="a case-id glob, a rule or ledger id, or a word the cases or LEARNINGS use")
    s.add_argument("--since", help="only LEARNINGS entries dated on or after this day (YYYY-MM-DD), e.g. the adopt date")
    s.add_argument("--results", nargs="*", metavar="PATH", help="aggregate-result.json files or folders (default: <unit>/evals/results)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_helped)
    s = sp.add_parser("worth", parents=[common], help="is a skill worth its tokens? static signals plus the with-versus-without A/B")
    s.add_argument("target", nargs="+", help="a SKILL.md, a skill folder, a plugin root, or a folder of skill folders; "
                                             "several targets print the triage table")
    s.add_argument("--lite", action="store_true", help="quick scan, no model calls (seconds): cost, use, verdict, and every "
                   "issue in one list, including problems in the value cases that would waste an A/B")
    s.add_argument("--heavy", action="store_true", help="thorough test: refuses on case problems, then the probe, the A/B on "
                   "every value case, and top-up runs to 5 per arm while the gain is inside the noise margin, under --max-usd")
    s.add_argument("--max-usd", type=float, default=HEAVY_MAX_USD, help=f"spend cap for --heavy top-ups (default {HEAVY_MAX_USD})")
    s.add_argument("--no-probe", action="store_true", help="--heavy without the knowledge probe")
    s.add_argument("--force", action="store_true", help="--heavy even when the case lint finds problems")
    s.add_argument("--append", action="store_true", help="--ab adds its runs to the aggregate-result.json already in --out")
    s.add_argument("--arm", action="append", choices=("with", "without"), help="--ab runs only this arm (with --append: "
                   "re-measure an edited skill against the baseline already in --out)")
    s.add_argument("--triage", action="store_true", help="one row per skill, costliest per use first, with failure modes and evidence gaps")
    s.add_argument("--days", type=int, default=USAGE_DAYS, help=f"usage window in days (default {USAGE_DAYS})")
    s.add_argument("--probe", action="store_true", help="knowledge probe: ask a fresh headless session without the skill how it would do the job")
    s.add_argument("--prompt", help="the task for --probe (default: the skill's first value case, else its first trigger prompt)")
    s.add_argument("--ab", action="store_true", help="run the value cases headless with and without the skill (claude -p; works on native Windows)")
    s.add_argument("--runs", type=int, default=3, help="runs per arm for --ab (default 3; use 5 inside the noise margin)")
    s.add_argument("--power", action="store_true", help="before an A/B: the noise floor at value cases x --runs against the "
                   "headroom and --min-delta, with the cheapest lever when the run cannot detect the gain (no model calls)")
    s.add_argument("--min-delta", type=float, default=10.0, help="--power: smallest gain worth acting on, in points (default 10)")
    s.add_argument("--out", metavar="DIR", help="where --ab and --probe write transcripts and aggregate-result.json")
    s.add_argument("--model", help="model for --ab and --probe runs")
    s.add_argument("--var", action="append", metavar="NAME=VALUE", help="value for an evidence placeholder such as <vault> (repeatable)")
    s.add_argument("--blind", action="store_true", help="--bare runs: no hooks, no CLAUDE.md of any kind in either arm (needs ANTHROPIC_API_KEY)")
    s.add_argument("--concurrency", type=int, default=3, help="parallel runs for --ab (default 3)")
    s.add_argument("--set", choices=MANUAL_VERDICTS, help="record a person's ruling for one skill (with --why, and --replaced-by for SUPERSEDED)")
    s.add_argument("--why", help="the reason for --set")
    s.add_argument("--replaced-by", help="what does the job now, with a dated source, for --set SUPERSEDED")
    s.add_argument("--against", metavar="REV", help="judge the edit since this git revision (e.g. HEAD, HEAD~1, master)")
    s.add_argument("--results", nargs="*", metavar="PATH", help="aggregate-result.json files or folders (default: <unit>/evals/results)")
    s.add_argument("--case", metavar="GLOB", action=CaseGlobs, help="only these value cases, e.g. 'action-*'; repeat the flag or join with | for several ('action-5|action-6')")
    s.add_argument("--wrap", metavar="DIR", help="build a throwaway plugin around one standalone skill for `claude plugin eval`")
    s.add_argument("--no-peers", action="store_true", help="skip the description overlap check against other installed skills")
    s.add_argument("--record", action="store_true", help="write the verdict into the unit's evergreen.json (worth block)")
    s.add_argument("--json", action="store_true"); s.add_argument("--verbose", "-v", action="store_true", help="full report per skill in a multi-skill run")
    s.set_defaults(fn=cmd_worth)
    s = sp.add_parser("worth-assert", parents=[common], help="which graders separate the with and without arms: "
                      "discriminating, non-discriminating, broken, harmful or flaky; on runs with the skill alone, the checks "
                      "that failed every run")
    s.add_argument("target", help="a unit folder (its evals/results) or a plugin root")
    s.add_argument("--results", nargs="*", metavar="PATH", help="aggregate-result.json files or folders (default: <unit>/evals/results)")
    s.add_argument("--case", metavar="GLOB", action=CaseGlobs, help="only these cases (globs joined by |)")
    s.add_argument("--strict-assert", action="store_true", help="exit 1 on a non-discriminating grader too")
    s.add_argument("--verbose", "-v", action="store_true", help="list the discriminating graders too")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_worth_assert)
    s = sp.add_parser("worth-knockout", parents=[common], help="knock-out check: does each case's score drop when the "
                      "skill is taken away? wired, weak, not-wired or unproven, with the with-only rounds tuned blind")
    s.add_argument("target", help="a unit folder (its evals/results) or a plugin root")
    s.add_argument("--results", nargs="*", metavar="PATH", help="aggregate-result.json files or folders (default: <unit>/evals/results)")
    s.add_argument("--case", metavar="GLOB", action=CaseGlobs, help="only these cases (globs joined by |)")
    s.add_argument("--verbose", "-v", action="store_true", help="list the wired cases too")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_worth_knockout)

    s = sp.add_parser("worth-blind", parents=[common], help="pack the replies of pairs the graders tie on into anonymised A/B files for a blind judge")
    s.add_argument("target", help="a `worth --ab` output folder (aggregate-result.json and the run streams)")
    s.add_argument("--out", metavar="DIR", help="where to write the packets (default <folder>/blind)")
    s.add_argument("--seed", type=int, default=0, help="seed for the A/B order (default 0)")
    s.add_argument("--all", action="store_true", help="pack every pair with both replies, not only both-pass ties")
    s.set_defaults(fn=cmd_worth_blind)
    s = sp.add_parser("worth-gate", parents=[common], help="adopt a candidate over the incumbent only when quality band, cost margin and the predicted mechanism all pass")
    s.add_argument("target", help="the skill folder (value cases come from its unit's evals.json)")
    s.add_argument("--before", nargs="+", required=True, metavar="PATH", help="the incumbent's aggregate-result.json files or folders")
    s.add_argument("--after", nargs="+", required=True, metavar="PATH", help="the candidate's aggregate-result.json files or folders")
    s.add_argument("--mechanism", required=True, choices=sorted(GATE_MECHANISMS), help="what the change predicts will fall besides the bill")
    s.add_argument("--band", type=float, default=5.0, help="mean grader score may fall at most this many points (default 5)")
    s.add_argument("--cost-margin", type=float, default=10.0, help="cost must fall by more than this percent (default 10)")
    s.add_argument("--mech-margin", type=float, default=10.0, help="the mechanism must fall by more than this percent (default 10)")
    s.add_argument("--arm", default="with", choices=("with", "without"), help="the arm to compare (default with)")
    s.add_argument("--case", metavar="GLOB", action=CaseGlobs, help="only these value cases")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_worth_gate)
    s = sp.add_parser("worth-hook", parents=[common], help="PostToolUse hook body: warn once when an edited SKILL.md reads as mostly cost")
    s.set_defaults(fn=cmd_worth_hook)
