#!/usr/bin/env python3
# harvestwright: ashishpatel26-self-evolving-harness https://github.com/ashishpatel26/Self-Evolving-AI-Agent-Harness tier - 2026-12-22 (the call that worked after an error)
"""evergreen_wrapup.py - harvest a finished work session for the wrap-up. The `wrapup` command of evergreen.py.

The agent's memory of a long session is the weakest record of it: early turns are summarised away by compaction, and
what the model remembers is what it said, not what failed. The transcript remembers everything. This reads one
session's transcript (Claude Code's JSONL, an internal format: unknown lines are skipped) and prints the signals a
wrap-up turns into durable improvements, each with an ID the agent cites while it gates and routes them
(skills/evergreen-wrapup):

  C  corrections   user turns after the first that read as a correction, a restated rule, or a preference,
                  and every message typed mid-turn (queued while the agent worked)
  D  denials       tool calls the user or a permission rule refused (a preference, or a route to avoid)
  E  errors        failed tool calls grouped by tool and first line, with how often, whether a retry followed, and
                  the later call that did the job (`worked:`), which is the rule to write down
  R  repeats       shell command shapes run three or more times (script or alias candidates), exact repeats twice
  T  token sinks   the largest tool results (a filter, a narrower read or a script would have cost less)
  W  waste         when the tokenwright plugin is installed: its `tw.py score` sinks (whole reads, repeat reads,
                   shell cats, big outputs, retries) ranked by carried cost, each with its fix
  S  slow calls    tool calls that took a minute or more (a background run, a cache, a faster route)
  K  notes        markdown outside any repository that the session edited or read, by vault or folder (a hint for
                   where a fact belongs; nothing searches the disk for knowledge bases)
  plus the skills used, files changed per repository (with the stores found there: ai-docs/, AGENTS.md, evergreen
  units), web research done, subagents, compactions, and the session's token totals.

The output is candidates, not conclusions: most lines are noise, and the skill's gate drops them. Nothing here writes
anywhere. Pure standard library.

  wrapup [--session ID|PATH] [--json] [--top N]
"""
from __future__ import annotations

import json
import os
import subprocess
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

SHELL_TOOLS = ("Bash", "PowerShell")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
CORRECTION_RE = re.compile(
    r"(^\s*(no|nope|wait|stop)\b|\bactually\b|\bi (told|asked|said)\b|\bi meant\b|\bnot what i\b|\bthat'?s (wrong|not)\b|"
    r"\bwrong\b|\binstead\b|\bdon'?t\b|\bdo not\b|\bnever\b|\balways\b|\bremember\b|\bagain\b|\bwhy did you\b|"
    r"\byou (forgot|missed|should|need to|didn'?t)\b|\bplease (don'?t|stop)\b|\bfrom now on\b|\bnext time\b)", re.I)
DENIAL_RE = re.compile(r"(Permission for this action was denied|doesn'?t want to proceed|user rejected|was blocked by|denied by)", re.I)
HARNESS_TAG_RE = re.compile(r"<[a-z][a-z0-9_-]*>")  # a part opening with a tag is harness text, not typed words
# Shipping commands: a session that ran one is worth a wrap-up however short it was (the Stop gate, cmd_gate).
SHIP_RE = re.compile(r"\b(gh pr merge|gh release create|npm publish|dotnet nuget push|twine upload|cargo publish)\b")
# What a subagent's report hands back: an explicit `LESSONS:` line, or a sentence admitting the method was bent.
LESSON_RE = re.compile(r"^\W*LESSONS?\W*:\s*(.+)", re.I)
BEND_RE = re.compile(r"(rather than (?:with )?(?:a|the) fresh|instead of (?:a|the) (?:fresh|method|rule)|"
                     r"\bI did (?:this|it)(?: \w+)? myself|skipped (?:the|a) (?:check|test|step)|deviat\w* from|"
                     r"did not follow|could not (?:run|spawn))", re.I)


def scan_lessons(text: str) -> list[str]:
    """`LESSONS:` lines and rule-bend sentences in a subagent's report (none/nothing values dropped)."""
    out = []
    for ln in str(text).splitlines():
        ln = ln.strip()
        m = LESSON_RE.match(ln)
        if m:
            v = m.group(1).strip()
            if v.lower().rstrip(".") not in ("none", "nothing", "n/a"):
                out.append("lesson: " + v[:220])
        elif BEND_RE.search(ln):
            out.append("bend: " + re.sub(r"\s+", " ", ln)[:220])
    return out


def subagent_ships(sub_dir: Path) -> list[str]:
    """Shipping commands run by this session's subagents (their transcripts sit beside the session's)."""
    out = []
    for f in sorted(sub_dir.glob("*.jsonl")) if sub_dir.is_dir() else []:
        for line in f.open(encoding="utf-8", errors="replace"):
            if not SHIP_RE.search(line):
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            msg = o.get("message") if isinstance(o, dict) and isinstance(o.get("message"), dict) else {}
            for c in msg.get("content") if isinstance(msg.get("content"), list) else []:
                if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in SHELL_TOOLS:
                    cmd = str((c.get("input") or {}).get("command") or "")
                    if SHIP_RE.search(cmd):
                        out.append("[subagent] " + _norm_line(cmd, 140))
    return out


META_PREFIXES = ("<command-","<local-command", "Caveat:", "<system-reminder>", "<task-notification>", "[Request interrupted")
ERROR_WORD_RE = re.compile(r"(Error|Exception|error:|fatal:|denied|not found|not recognized|No such file|failed)", re.I)
CMD_RE = re.compile(r"<command-name>/?([A-Za-z0-9:_-]+)</command-name>")
SLOW_SECONDS = 60
# shell syntax and the read-only plumbing every session runs; a repeat of these is not a script candidate
SHELL_WORDS = {"do", "done", "then", "else", "elif", "fi", "if", "while", "until", "for", "in", "{", "}", "(", ")", "!", "&"}
PLUMBING = {"cd", "echo", "printf", "set", "export", "Set-Location", "true", "false", "sleep", "cat", "head", "tail",
            "grep", "rg", "sed", "awk", "wc", "sort", "uniq", "cut", "ls", "dir", "find", "date", "pwd", "test", "tee",
            "xargs", "tr", "Write-Output", "Get-Content", "Select-Object", "Select-String"}
INTERPRETERS = {"python", "python3", "py", "node", "bash", "sh", "pwsh", "powershell", "npx", "uv", "uvx", "dotnet"}


def claude_dir() -> Path:
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(env).expanduser() if env else Path.home() / ".claude"


def find_session(arg: str | None) -> Path | None:
    """A path, a session id, or (none given) the calling session: Claude Code names it in CLAUDE_CODE_SESSION_ID.
    Without that, the most recently written top-level transcript, which is wrong while another session is running."""
    if arg and Path(arg).is_file():
        return Path(arg)
    root = claude_dir() / "projects"
    if not root.exists():
        return None
    if arg:
        hits = list(root.glob(f"*/{arg}.jsonl"))
        return hits[0] if hits else None
    own = os.environ.get("CLAUDE_CODE_SESSION_ID")
    hits = list(root.glob(f"*/{own}.jsonl")) if own else []
    if hits:
        return hits[0]
    files = [p for p in root.glob("*/*.jsonl")]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") if isinstance(c, dict) and c.get("type") == "text" else
                         (c if isinstance(c, str) else "") for c in content)
    return ""


def _result_text(c: dict) -> str:
    v = c.get("content")
    return v if isinstance(v, str) else _text(v)


def _ts(s) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def _norm_line(s: str, n: int = 120) -> str:
    """The line that names the failure (a traceback's last error line, not its header), with paths, hashes and numbers
    masked so the same failure groups across calls."""
    lines = [x.strip() for x in s.splitlines() if x.strip()]
    named = [x for x in lines if ERROR_WORD_RE.search(x) and not x.startswith("Traceback")]
    line = named[-1] if named else (lines[0] if lines else "")
    line = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*|/[^\s'\"]*/[^\s'\"]*", "<path>", line)
    line = re.sub(r"\b[0-9a-f]{7,40}\b", "<hex>", line)
    line = re.sub(r"\d+", "N", line)
    return line[:n]


def command_shapes(cmd: str) -> list[str]:
    """The shape of each segment of a shell command: the program and up to two words after it, paths cut to their
    base name, flags, quoted text and numbers dropped. `cd X &&` and variable assignments are skipped."""
    out = []
    cmd = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?^\s*\1\s*$", "", cmd, flags=re.S | re.M)  # heredoc bodies
    cmd = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'", "\"\"", cmd, flags=re.S)  # quoted text, inline code included
    for seg in re.split(r"&&|\|\||;|\||\n", cmd):
        toks = [t for t in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", seg.strip()) if t]
        while toks and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]) or toks[0] in ("sudo", "time", "&", "env")):
            toks = toks[1:]
        if toks and toks[0] in ("for", "foreach"):
            continue
        while toks and toks[0] in SHELL_WORDS:
            toks = toks[1:]
        if not toks or toks[0] in PLUMBING or toks[0].startswith(("#", "[", "$(", "`")):
            continue
        shape = []
        for t in toks:
            if len(shape) == 3 or t.startswith(("-", "\"", "'", "$", "<", ">", "2>")) or re.fullmatch(r"[\d.]+", t):
                break
            shape.append(re.split(r"[\\/]", t.rstrip("\\/"))[-1] or t)
        if shape and not (len(shape) == 1 and shape[0] in INTERPRETERS):
            out.append(" ".join(shape))
    return out


def git_root(p: Path) -> Path | None:
    for d in [p] + list(p.parents):
        if (d / ".git").exists():
            return d
    return None


def unit_of(p: Path, stop: Path | None) -> Path | None:
    for d in list(p.parents):
        if (d / "evergreen.json").exists():
            return d
        if stop is not None and d == stop:
            break
    return None


def harvest(path: Path, top: int = 8) -> dict:
    uses: dict[str, dict] = {}            # tool_use id -> {name, input, ts}
    usage_seen, tok = set(), Counter()
    user_turns, corrections, interrupts, denials = 0, [], 0, []
    errors: dict[tuple, dict] = {}
    results = []                          # (chars, tool, summary)
    slow = []
    order = []                            # finished calls in order {name, input, sent, done, err, key}, for retry detection
    step = 0                              # position in the transcript: a retry is sent after its error came back
    skills, slash, web, agents = Counter(), Counter(), [], []
    files, reads = set(), set()
    compactions, first_ts, last_ts, cwd = 0, None, None, None
    ships, lessons = [], []
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if not isinstance(o, dict) or o.get("isSidechain"):
                continue
            ts = _ts(o.get("timestamp")) if o.get("timestamp") else None
            if ts:
                first_ts = first_ts or ts
                last_ts = ts
            cwd = cwd or o.get("cwd")
            if o.get("isCompactSummary"):
                compactions += 1
                continue
            msg = o.get("message") if isinstance(o.get("message"), dict) else {}
            content = msg.get("content")
            if o.get("type") == "assistant":
                u = msg.get("usage") or {}
                key = o.get("requestId") or msg.get("id")
                if u and key not in usage_seen:
                    usage_seen.add(key)
                    tok["context"] += sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                    tok["output"] += int(u.get("output_tokens") or 0)
                    tok["turns"] += 1
                for c in content if isinstance(content, list) else []:
                    if not isinstance(c, dict) or c.get("type") != "tool_use":
                        continue
                    name, inp = str(c.get("name")), c.get("input") or {}
                    step += 1
                    uses[str(c.get("id"))] = {"name": name, "input": inp, "ts": ts, "sent": step}
                    if name == "Skill" and inp.get("skill"):
                        skills[str(inp["skill"])] += 1
                    elif name in EDIT_TOOLS and (inp.get("file_path") or inp.get("notebook_path")):
                        files.add(str(inp.get("file_path") or inp.get("notebook_path")))
                    elif name == "Read" and inp.get("file_path"):
                        reads.add(str(inp["file_path"]))
                    elif name == "WebSearch":
                        web.append("search: " + str(inp.get("query", ""))[:100])
                    elif name == "WebFetch":
                        web.append("fetch: " + str(inp.get("url", ""))[:100])
                    elif name in ("Agent", "Task"):
                        agents.append(str(inp.get("description") or inp.get("subagent_type") or "")[:80])
            elif o.get("type") == "attachment" and isinstance(o.get("attachment"), dict):
                # a message the user typed while the agent was working (Claude Code: a queued_command attachment
                # absorbed mid-turn); it is nearly always steering, so it is a correction candidate whatever its words
                a = o["attachment"]
                if a.get("type") == "queued_command" and (a.get("origin") or {}).get("kind", "human") == "human":
                    prompt = a.get("prompt")
                    parts = prompt if isinstance(prompt, list) else [prompt]
                    # the harness can prepend a tagged block (<browser_instruction>...) to the user's words
                    text = "\n".join(t for t in (_text([p] if isinstance(p, dict) else p).strip() for p in parts)
                                     if t and not t.startswith(META_PREFIXES) and not HARNESS_TAG_RE.match(t)).strip()
                    if text:
                        user_turns += 1
                        corrections.append("[mid-turn] " + re.sub(r"\s+", " ", text)[:220])
            elif o.get("type") == "user":
                if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
                    for c in content:
                        if not isinstance(c, dict) or c.get("type") != "tool_result":
                            continue
                        u = uses.get(str(c.get("tool_use_id")), {"name": "?", "input": {}, "ts": None})
                        text = _result_text(c)
                        summary = summarize_input(u["name"], u["input"])
                        results.append((len(text), u["name"], summary))
                        if u["ts"] and ts and (ts - u["ts"]).total_seconds() >= SLOW_SECONDS:
                            slow.append((int((ts - u["ts"]).total_seconds()), u["name"], summary))
                        is_err = bool(c.get("is_error"))
                        step += 1
                        order.append({"name": u["name"], "input": u["input"] if isinstance(u["input"], dict) else {},
                                      "sent": u.get("sent", step), "done": step, "err": is_err, "key": None})
                        cmd = str(u["input"].get("command") or "")
                        if not is_err and u["name"] in SHELL_TOOLS and SHIP_RE.search(cmd):
                            ships.append(_norm_line(cmd, 140))
                        if u["name"] in ("Agent", "Task"):
                            lessons.extend(scan_lessons(text))
                        if is_err and DENIAL_RE.search(text):
                            denials.append(f"{u['name']}: {summary} -> {_norm_line(text, 160)}")
                        elif is_err:
                            k = (u["name"], _norm_line(text))
                            e = errors.setdefault(k, {"tool": u["name"], "line": k[1], "count": 0, "example": summary, "retried": False})
                            e["count"] += 1
                            order[-1]["key"] = k
                    continue
                if "<agent-message" in _text(content) or "[Subagent hand-back]" in _text(content):
                    lessons.extend(scan_lessons(_text(content)))  # a background agent's report (isMeta), not the user
                    continue
                if o.get("isMeta"):
                    continue
                text = _text(content).strip()
                for m in CMD_RE.finditer(text):
                    slash[m.group(1)] += 1
                if text.startswith("[Request interrupted"):
                    interrupts += 1
                    continue
                if not text or text.startswith(META_PREFIXES):
                    continue
                user_turns += 1
                if user_turns > 1 and CORRECTION_RE.search(text):
                    corrections.append(re.sub(r"\s+", " ", text)[:220])
    # a retry: the same tool called again right after its error
    for i, c in enumerate(order):
        if c["key"] is None:
            continue
        e = errors[c["key"]]
        if i + 1 < len(order) and order[i + 1]["name"] == c["name"]:
            e["retried"] = True
        worked = worked_after(order, i)
        if worked and e.get("worked", SAME_CALL) == SAME_CALL:  # a changed call says more than the same one passing later
            e["worked"], e["example"] = worked, summarize_input(c["name"], c["input"])
    shapes, exact = Counter(), Counter()
    for u in uses.values():
        if u["name"] in SHELL_TOOLS and u["input"].get("command"):
            cmd = str(u["input"]["command"])
            exact[re.sub(r"\s+", " ", cmd.strip())[:200]] += 1
            for s in set(command_shapes(cmd)):
                shapes[s] += 1
    repos: dict[str, dict] = {}
    for f in sorted(files):
        p = Path(f)
        root = git_root(p.parent) if p.parent.exists() else None
        key = str(root or p.parent)
        r = repos.setdefault(key, {"files": 0, "ai_docs": False, "agents_md": False, "units": set(), "kinds": Counter()})
        r["files"] += 1
        if root:
            r["ai_docs"] = (root / "ai-docs").is_dir()
            r["agents_md"] = (root / "AGENTS.md").is_file()
        unit = unit_of(p, root)
        if unit:
            r["units"].add(str(unit))
        n = p.name.lower()
        r["kinds"]["skill" if n == "skill.md" else "script" if p.suffix in (".py", ".ps1", ".sh", ".js", ".mjs", ".ts")
                   else "doc" if p.suffix in (".md", ".txt") else "other"] += 1
    sub_dir = path.with_suffix("") / "subagents"
    return {
        "session": path.stem, "file": str(path), "cwd": cwd,
        "start": first_ts.isoformat(timespec="minutes") if first_ts else None,
        "minutes": int((last_ts - first_ts).total_seconds() // 60) if first_ts and last_ts else None,
        "tokens": dict(tok), "user_turns": user_turns, "interrupts": interrupts, "compactions": compactions,
        "corrections": corrections[:top * 2],
        "denials": denials[:top],
        "errors": sorted(errors.values(), key=lambda e: -e["count"])[:top],
        "repeats": [{"shape": s, "count": n} for s, n in shapes.most_common() if n >= 3][:top],
        "exact_repeats": [{"command": c, "count": n} for c, n in exact.most_common() if n >= 2][:top],
        "token_sinks": [{"tokens": ch // 4, "tool": t, "call": s} for ch, t, s in sorted(results, reverse=True)[:top] if ch >= 8000],
        "slow": group_slow(slow)[:top],
        "skills": dict(skills), "slash_commands": dict(slash),
        "repos": {k: {**v, "units": sorted(v["units"]), "kinds": dict(v["kinds"])} for k, v in repos.items()},
        "web": web[:top * 2], "web_count": len(web), "agents": agents[:top],
        "subagent_transcripts": len(list(sub_dir.glob("*.jsonl"))) if sub_dir.is_dir() else 0,
        "ships": (ships + subagent_ships(sub_dir))[:top * 2], "lessons": list(dict.fromkeys(lessons))[:top * 2],
        "notes": notes_touched(files, reads, top),
    }


# Knowledge bases no skill or plugin owns (an Obsidian vault, a folder of reports, a notes tree) are not looked for:
# the wrap-up writes to one only when the session or the user makes the right one clear. The harvest reports which ones
# the session itself edited or read, as that hint; nothing searches the disk.
KB_MARKERS = (".obsidian", "graphify-out")


def _inside(f: str, root: str) -> bool:
    try:
        Path(f).expanduser().resolve().relative_to(Path(root).expanduser().resolve())
        return True
    except (ValueError, OSError):
        return False


def kb_root_of(p: Path) -> Path | None:
    """The nearest folder above p that is a knowledge base by its marker (a vault, a graph), unless a git repository
    comes first: a vault that holds whole repositories does not own their files."""
    for d in p.parents:
        if (d / ".git").exists():
            return None
        if any((d / m).is_dir() for m in KB_MARKERS):
            return d
    return None


def notes_touched(files: set, reads: set, top: int = 8) -> list[dict]:
    """Knowledge outside any repository that the session edited or read: markdown files grouped by their vault, else
    by their folder. Files inside a git repository belong to it and its own stores, and are left out."""
    g: dict[str, dict] = {}
    harness = str(claude_dir())
    for kind, paths in (("edited", files), ("read", reads)):
        for f in paths:
            p = Path(f)
            if p.suffix.lower() != ".md" or _inside(f, harness):  # the harness's own config and memory route elsewhere
                continue
            root = kb_root_of(p)
            if root is None and (not p.parent.exists() or git_root(p.parent)):
                continue
            key = str(root or p.parent)
            r = g.setdefault(key, {"path": key, "vault": root is not None, "edited": 0, "read": 0})
            r[kind] += 1
    return sorted(g.values(), key=lambda r: -(3 * r["edited"] + r["read"]))[:top]


def group_slow(slow: list) -> list[dict]:
    """Slow calls grouped by what was called, costliest in total first: nine four-minute builds are one row worth
    36 minutes, which is the saving estimate the wrap-up needs."""
    g: dict[tuple, dict] = {}
    for sec_, tool, call in slow:
        r = g.setdefault((tool, call), {"tool": tool, "call": call, "count": 0, "total": 0, "seconds": 0})
        r["count"] += 1
        r["total"] += sec_
        r["seconds"] = max(r["seconds"], sec_)
    return sorted(g.values(), key=lambda r: -r["total"])


def summarize_input(name: str, inp: dict) -> str:
    for k in ("command", "file_path", "pattern", "url", "query", "skill", "description", "prompt"):
        if inp.get(k):
            return re.sub(r"\s+", " ", str(inp[k]))[:110]
    return name


WORKED_WINDOW = 8  # how many later calls of the same tool may still be the retry of a failed one


def _call_words(cmd: str) -> list[str]:
    """A shell command as words for comparing two calls: a leading `cd` dropped, each path cut to its last part."""
    cmd = re.sub(r"^\s*cd\s+(\"[^\"]*\"|'[^']*'|[^\s;&]+)\s*(&&|;)\s*", "", cmd)
    words = (w.strip("\"'`(){}[],;") for w in re.split(r"[\s|&;<>=]+", cmd))
    return [re.split(r"[\\/]", w.rstrip("\\/"))[-1] for w in words if w.strip("\\/")]


def same_job(name: str, a: dict, b: dict) -> bool:
    """Whether call b looks like another try at what call a failed to do. Shell: half the words shared, at least one
    of them besides the program. Other tools: one text argument kept as it was, or the only argument mostly kept."""
    if name in SHELL_TOOLS:
        x, y = _call_words(str(a.get("command") or "")), _call_words(str(b.get("command") or ""))
        if not x or not y:
            return False
        shared = set(x) & set(y)
        return bool(shared - {x[0], y[0]}) and 4 * len(shared) >= len(set(x)) + len(set(y))
    if any(isinstance(v, str) and v and b.get(k) == v for k, v in a.items()):
        return True
    x, y = (set(re.findall(r"\w+", " ".join(str(v) for v in d.values()).lower())) for d in (a, b))
    return bool(x and y) and len(a) == len(b) == 1 and 4 * len(x & y) >= len(x) + len(y)


def describe_retry(name: str, a: dict, b: dict) -> str:
    """The working call: the command for a shell, the arguments that changed for any other tool."""
    if a == b or (name in SHELL_TOOLS and a.get("command") == b.get("command")):
        return SAME_CALL
    if name in SHELL_TOOLS:
        spaced = str(a.get("command")).split() == str(b.get("command")).split()
        return ("only spaces or line breaks changed: " if spaced else "") + summarize_input(name, b)

    def cut(d: dict, k: str) -> str:
        return re.sub(r"\s+", " ", str(d[k]))[:50] if k in d else "(none)"
    return ", ".join(f"{k}: {cut(a, k)} -> {cut(b, k)}" for k in dict.fromkeys([*a, *b]) if a.get(k) != b.get(k))[:220]


SAME_CALL = "the same call, later (something in between fixed it, or it is flaky)"


def worked_after(calls: list[dict], i: int) -> str | None:
    """The first later call of the same tool that did the job call i failed to do, or None. Only a call sent after the
    failure was known counts: one sent in the same batch is not a retry."""
    bad, seen = calls[i], 0
    for c in calls[i + 1:]:
        if c["name"] != bad["name"] or c["sent"] < bad["done"]:
            continue
        seen += 1
        if not c["err"] and same_job(bad["name"], bad["input"], c["input"]):
            return describe_retry(bad["name"], bad["input"], c["input"])
        if seen >= WORKED_WINDOW:
            break
    return None


def find_tw() -> Path | None:
    """tokenwright's tw.py: $TOKENWRIGHT_TW, the installed plugin cache, or a sibling checkout. None if absent."""
    env = os.environ.get("TOKENWRIGHT_TW")
    if env and Path(env).is_file():
        return Path(env)
    hits = sorted(claude_dir().glob("plugins/**/skills/tokenwright/scripts/tw.py"), key=lambda q: q.stat().st_mtime)
    if hits:
        return hits[-1]
    sib = Path(__file__).resolve().parents[2] / "tokenwright" / "skills" / "tokenwright" / "scripts" / "tw.py"
    return sib if sib.is_file() else None


def tw_sinks(path: Path, top: int) -> dict | None:
    """Waste ranked by carried cost, from tokenwright. Optional: the T section stands on its own without it."""
    tw = find_tw()
    if not tw:
        return None
    try:
        r = subprocess.run([sys.executable, str(tw), "score", str(path), "--json", "--top", str(top)],
                           capture_output=True, text=True, timeout=120)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def render(h: dict) -> str:
    t = h["tokens"]
    out = [f"# Wrap-up harvest: session {h['session']}",
           f"started {h['start']}, {h['minutes']} min, {h['user_turns']} user turns, {t.get('turns', 0)} model turns, "
           f"{t.get('context', 0):,} context tokens read, {t.get('output', 0):,} output tokens, "
           f"{h['interrupts']} interrupts, {h['compactions']} compactions",
           f"transcript: {h['file']}"]
    if h["compactions"]:
        out.append("note: the session was compacted; what came before the summary is only in this harvest and the summary")

    def sec(title, rows):
        out.append(f"\n## {title}")
        out.extend(rows if rows else ["(none)"])
    sec("Corrections and stated preferences (C)", [f"- C{i}: {c}" for i, c in enumerate(h["corrections"], 1)])
    sec("Refused tool calls (D)", [f"- D{i}: {d}" for i, d in enumerate(h["denials"], 1)])
    sec("Errors (E)", [f"- E{i}: {e['tool']} x{e['count']}{' (retried)' if e['retried'] else ''}: {e['line']} | e.g. {e['example']}"
                       f"{' | worked: ' + e['worked'] if e.get('worked') else ''}"
                       for i, e in enumerate(h["errors"], 1)])
    sec("Repeated command shapes (R)", [f"- R{i}: `{r['shape']}` x{r['count']}" for i, r in enumerate(h["repeats"], 1)] +
        [f"- R{len(h['repeats']) + i}: exact repeat x{r['count']}: `{r['command'][:140]}`" for i, r in enumerate(h["exact_repeats"], 1)])
    sec("Token sinks, results over ~2k tokens (T)", [f"- T{i}: ~{s['tokens']:,} tokens from {s['tool']}: {s['call']}" for i, s in enumerate(h["token_sinks"], 1)])
    w = h.get("waste")
    if w:
        sec(f"Waste by carried cost (W, tokenwright tw.py score: ~{w.get('carried_cache_read_tokens', 0):,} cache-read tokens carried)",
            [f"- W{i}: ~{x['tokens']:,} tokens, carried ~{x['carried']:,}: {x['kind']}: {x['what']} | fix: {x['fix']}"
             for i, x in enumerate(w.get("sinks", []), 1)])
    sec(f"Slow calls, {SLOW_SECONDS} s or more, by total time (S)",
        [f"- S{i}: {s['total']} s total ({s['count']}x, longest {s['seconds']} s) {s['tool']}: {s['call']}" for i, s in enumerate(h["slow"], 1)])
    sec("Skills and commands used", [f"- {k} x{v}" for k, v in sorted({**h["skills"], **{'/' + k: v for k, v in h["slash_commands"].items()}}.items())])
    rows = []
    for repo, r in h["repos"].items():
        stores = [s for s, ok in (("ai-docs/", r["ai_docs"]), ("AGENTS.md", r["agents_md"])) if ok]
        rows.append(f"- {repo}: {r['files']} files ({', '.join(f'{k} {v}' for k, v in r['kinds'].items())}); stores: "
                    f"{', '.join(stores) or 'none'}" + (f"; evergreen units: {', '.join(r['units'])}" if r["units"] else ""))
    sec("Files changed, by repository", rows)
    rows = [f"- K{i}: {n['path']}{' (vault)' if n['vault'] else ''}: {n['edited']} edited, {n['read']} read" for i, n in enumerate(h["notes"], 1)]
    sec("Notes and vaults outside any repository, edited or read (K)", rows)
    sec(f"Web research ({h['web_count']} calls)", [f"- {w}" for w in h["web"]])
    sec("Shipped: merges, releases, publishes (P)", [f"- P{i}: {s}" for i, s in enumerate(h.get("ships", []), 1)])
    sec("Subagent lessons and rule bends (L)", [f"- L{i}: {s}" for i, s in enumerate(h.get("lessons", []), 1)])
    if h["agents"] or h["subagent_transcripts"]:
        sec("Subagents", [f"- {a}" for a in h["agents"]] + [f"- {h['subagent_transcripts']} subagent transcripts beside the session (not harvested)"])
    out.append("\nNext: gate each candidate (skills/evergreen-wrapup Step 2); most lines are noise.")
    return "\n".join(out)


def cmd_wrapup(a):
    path = find_session(a.session)
    if not path:
        print("[evergreen] wrapup: no session transcript found (Claude Code keeps them under ~/.claude/projects); "
              "harvest from the conversation instead", file=sys.stderr)
        raise SystemExit(1)
    h = harvest(path, a.top)
    h["waste"] = tw_sinks(path, a.top)
    print(json.dumps(h, indent=1, default=str) if a.json else render(h))


def gate_reason(data: dict, mark_dir: Path) -> str:
    """Stop-hook body: once per session that shipped something and ran no wrap-up, a block asking for one; else ''."""
    if data.get("stop_hook_active") or os.environ.get("EVERGREEN_WRAPUP_GATE") == "0":
        return ""
    path = Path(str(data.get("transcript_path") or ""))
    if not path.is_file():
        return ""
    h = harvest(path)
    if not h["ships"] or any("wrapup" in k or "wrap-up" in k for k in list(h["skills"]) + list(h["slash_commands"])):
        return ""
    marker = mark_dir / (str(data.get("session_id") or path.stem) + ".asked")
    if marker.exists():
        return ""
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(datetime.now().isoformat(), encoding="utf-8")
    shown = "; ".join(h["ships"][:3]) + (" ..." if len(h["ships"]) > 3 else "")
    reason = (f"evergreen: this session shipped ({len(h['ships'])}: {shown}) and has not been wrapped up. Before "
              "ending, run the wrap-up (evergreen-wrapup): its harvest now lists what shipped (P) and the lessons and "
              "rule bends the subagents reported (L); gate them and route the survivors. Nothing worth keeping: say "
              "so in one line. Turn this off with EVERGREEN_WRAPUP_GATE=0.")
    return json.dumps({"decision": "block", "reason": reason})


def cmd_gate(a):
    try:
        data = json.loads(sys.stdin.read() or "{}")
        home = Path(os.environ.get("EVERGREEN_HOME") or Path.home() / ".evergreen")
        out = gate_reason(data if isinstance(data, dict) else {}, home / "wrapup-asked")
    except Exception:
        out = ""  # a hook never fails the session
    if out:
        print(out)


def add_parsers(sp, common):
    g = sp.add_parser("wrapup-gate", parents=[common], help="Stop hook body (stdin JSON): ask once for a wrap-up when the session shipped")
    g.set_defaults(fn=cmd_gate)
    s = sp.add_parser("wrapup", parents=[common], help="harvest a session transcript for the wrap-up: corrections, refusals, errors, repeats, token sinks, slow calls, files and stores touched")
    s.add_argument("--session", help="a session id or a transcript path (default: the most recently written transcript, the current session)")
    s.add_argument("--json", action="store_true")
    s.add_argument("--top", type=int, default=8, help="rows per section (default 8)")
    s.set_defaults(fn=cmd_wrapup)


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd")
    add_parsers(sub, argparse.ArgumentParser(add_help=False))
    args = p.parse_args(["wrapup"] + sys.argv[1:])
    args.fn(args)
