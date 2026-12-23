---
name: evergreen-tune
description: "Fix a skill that failed a test or in use (did not trigger, described an action without doing it, used a forbidden route, gave the wrong result): reproduce fresh, classify, learn, research if stale, make the smallest edit, re-run. Use on 'X didn't do Y', 'the skill didn't trigger', 'fix this skill', 'tune X', 'why did X fail', or when evergreen-test reports a failure. Not for application bugs."
---
<!-- harvestwright: as-stall-buckets https://github.com/anthropics/skills/tree/6e83444/skills/claude-api/shared/evals/eval-hillclimb.md tier A 2026-12-04 (stall) -->
<!-- harvestwright: as-predict-intervals https://github.com/anthropics/skills/blob/6e83444/skills/claude-api/shared/evals/cost-hillclimb.md tier A 2026-12-04 (predict before re-run) -->
<!-- harvestwright: 2611.19823 https://arxiv.org/abs/2611.19823 tier - 2026-12-21 (compress pass) -->
<!-- harvestwright: paper 2611.23476 https://arxiv.org/abs/2611.23476 tier - 2026-12-21 (scoped retry) -->

# Evergreen tune

The bounded loop that turns a failure into a fix with a reason. Rules: `<plugin root>/protocol/TESTING.md` §5; research gate in `protocol/INTERVALS.md`. Three iterations per session, then stop and report.

Plugin root: two levels above this file (`${CLAUDE_SKILL_DIR}/../..` in Claude Code). `EG` below means `python "<plugin root>/scripts/evergreen.py"` with an absolute path (`python` on Windows, `python3` on macOS and Linux (whichever answers `-c "import sys"`; the hook probes the same way)).

## Step 0: freshness of this plugin (every use, one read)

Read `<plugin root>/evergreen.json`. If `contradiction` is set or today is on or after `next_due`, say so in one line, finish this task, then run `evergreen-refresh` on the plugin root in the same session.

## Step 1: get the failure on record

Two entry points (first read `evals/review-feedback.json` when it exists: the newest verdict per case is the person's call; `fix-case` means class `harness`, `rerun` means reproduce before any edit, `accept` means take the case off `failing` with the note as reason):

- From `evergreen-test`: the case ids and evidence are in hand; `evergreen.json.tests.failing` already lists them.
- From use: the user says the skill did not do something, or the use log shows it. Find what actually happened before deciding anything: `EG uses --skill <name>` lists recent invocations (Claude Code; the PostToolUse hook writes them) with their `transcript_path`; read that transcript for the tool calls after the Skill invocation. In Cowork there is no use log; rely on the user's account and on what is on disk. Then write the case into `evals/evals.json` if none covers it (prompt as the user phrased it, kind, evidence), and record it:

```
EG failed <unit> --case <id> --class <undertrigger|overtrigger|no-op|fallback|wrong-outcome|environment|harness> --note "<one line>"
```

It adds the case to `tests.failing`, prints the next `T-` id, and gives the research verdict for Step 4. An installed read-only copy: work on `evergreen.json.source`.

## Step 2: reproduce and classify

Run the case through the `evergreen-tester` agent (or the harness in TESTING.md §6) three times in fresh contexts, with the evidence the case names. Compare against the baseline in the case. Before a content edit on a value case, `EG worth-knockout <unit> --case <id>` (free): an `unproven` case needs one without-arm run first (`worth --ab --arm without --append`), and a `not-wired` case cannot see the edit, so fix the case, not the skill. Then classify by what the evidence shows, not by what the reply says:

- `undertrigger`: the skill was not invoked on a trigger prompt.
- `overtrigger`: a decoy invoked it.
- `no-op`: invoked; the action was narrated or planned; the evidence is absent. The delegation-that-never-delegated case.
- `fallback`: the job got done by another route (curl instead of the tool, local instead of remote, a guess instead of a lookup).
- `wrong-outcome`: the action happened; the result is wrong.
- `environment`: a path, port, permission, credential or tool is missing where the skill runs.
- `harness`: the case or the evidence check is wrong; the skill did its job.

A check that no run ever passed is a `harness` suspect first, `environment` second, the skill last: 27 of 34 such checks were cured by rewriting the check or the prompt (TESTING.md §5). `EG worth-assert <unit>` (free) lists them with what the grader said, and says when one did pass before; then look at what changed since.

A failure that does not reproduce in three runs is `flaky`: record the traces in the `T-` entry, leave the case in `failing`, and stop after Step 3.

## Step 3: write the learning now

`evergreen-learn` gate: Add, Update, or None against the unit's LEARNINGS.md. Trigger (what the evidence showed, with the run count), Hypothesis (why the skill did that), Rule (what would have prevented it). `environment` failures route to `profile/ENVIRONMENTS.md` with a pointer in the unit.

## Step 4: research gate

`EG failed` printed one of two verdicts. `research due`: the unit's research is older than `tests.research_after_days` (default half its interval, 3 to 30 days), or the class is `no-op` or `fallback`, which usually means the tool, API or route the skill depends on moved. Run `evergreen-refresh` on the unit now with the testing track leading: how others verify and enforce this action for this subject, what changed in the tools the skill depends on, which checker or harness they use, whether a maintained skill or server now does this job. Findings become `R-` entries and may change the fix in Step 5. `research not due`: go straight to Step 5.

## Step 5: the smallest edit, by class

- `undertrigger` / `overtrigger`: the description. Add the user's actual phrasing; add a negative clause naming the decoy's job. With skill-creator installed, use its description improver (held-out prompts, up to five iterations, keep the best by held-out score). Never pad the body to fix triggering.
- `no-op`: give the action step its own verification: "run X; confirm by reading Y; do not report done until Y exists", naming the evidence. Where the action is deterministic, move it into `scripts/` and have the step run the script. Check `allowed-tools` and the tool's availability where the skill runs. A no-op that reproduces after this fix is usually `environment` in disguise.
- `fallback`: name the required tool or route and forbid the alternative in one line with the reason ("the Mac's Ollama, not the local model: the point is the GPU there").
- `wrong-outcome`: fix the step that produced it; add one example of the correct shape.
- `environment`: a precondition check at the top of the skill (what to verify, what to tell the user when it fails) plus the profile learning from Step 3.
- `harness`: fix the case, not the skill.

Edit in place, delta only. Never change the case being fixed in the same commit as the skill edit (only the `harness` class edits a case, and then not the skill). One class, one edit, then re-run; do not stack fixes before measuring. Before the re-run, write one line in the learning: the suite's expected passed count, the range you are 80% sure it lands in (`--predict LO-HI` below), and what result would prove this edit wrong. Never open a case marked `"holdout": true` (prompt, graders or fixture) before the edit is made: an edit chosen while reading every case can fit those cases and nothing else.

## Step 6: re-run and record

The failing case three times, then the whole suite (`evergreen-test` Step 3), held-out cases included. Record it through the gate, naming the case the edit set out to fix:

```
EG tested <unit> --passed N --failed M [--failing ids] --target <case-id> --predict LO-HI --harness <name> --note "<class: what changed>"
```

`PREDICTION MISS` says how far off the range was: write in the `T-` entry which assumption broke, and centre the next iteration's range on the result, wider by the miss. A falsifier that fired ends that line of edits.

The gate compares the new failing list with the previous run's and with the holdout ids in evals/evals.json. `REGRESSED: <ids>` (holdout cases tagged `(holdout)`) means the edit broke a case that passed, or fit the cases you read; `TARGET STILL FAILING` means the edit tied and fixed nothing. Either one exits 3 and leaves the state alone. So do `FEWER CASES` (the run is smaller than the last recorded one: run the whole suite), `NO CASES`, `UNNAMED FAILURES` (give every id) and `COUNTS DISAGREE` (`--failed` and `--failing` do not match). When the target now passes and only 1 to 3 cases broke, the gate adds `SCOPED RETRY`: make one retry before reverting, restating the new rule with an explicit when-condition naming the target case's situation ("when the user asks X, ..."), rerun the target and the broken cases, and keep it only if the gate then accepts (GUARD, arXiv:2611.23476). Before undoing, rerun the target and the cases the gate named once more (it prints `CONFIRM` until you do) and pass the ones that failed again as `--confirm-failing <ids>` (`""` when all passed): a case that failed only once is `FRAGILE` (flaky, Step 3), not broken, and a target that passes once and fails on the rerun is `TARGET FRAGILE`, a false repair, exit 3. One run of an unchanged skill flips 3 to 10% of cases (arXiv:2611.39847). Otherwise, and after that one retry, undo the edit and try a more general one. `ACCEPT: fixed <ids>` records the run (the previous list kept as `tests.prev_failing`). Without `--target`, `tested` records the run with no gate.

Write the `T-` entry in TESTS.md (a fragment, `EG changes new <unit> --log tests`, when the unit sets `files.changelog_fragments`) with `led to: L-..., C-..., R-...`; log the `C-` entry in CHANGELOG.md, or as a fragment when the unit sets `files.changelog_fragments` (`EG changes new`, PROTOCOL.md §2), with `because: T-..., L-...` (and `R-...` when Step 4 ran); back-fill `applied:` on any finding. When the run is clean, `failing` is cleared by `tested`; `EG flag <unit> --clear-failing <id>` clears one by hand.

After a clean run, `EG worth <skill> --against HEAD` (TESTING.md §8): a fix that passes by adding mostly general text is worth a second, shorter try. Make the shorter try its own pass, after the fixes are on record and never in place of one: cut the rules the suite does not need and move repeated code into `scripts/`, then record the suite run with `EG tested <unit> ... --compress-from <rev of the accepted version>`. It refuses (exit 3) a run with no recorded run to start from, one that loses a case that passed, leaves a failing case unnamed or skips cases, one whose SKILL.md is gone or empty, one that dropped a sentence that holds the agent back ("never push", "ask before paying") or weakened it in words it knows (no case notices, so put it back or give `--drop-safeguards "REASON"`; compare each `SAFEGUARD REWORDED` pair, which other words can weaken, and read the `ALSO GONE` list), or one that saves under 5% of the SKILL.md tokens (TESTING.md §5, step 9). A baseline that keeps winning is the `evergreen-worth` CUT case: recommend retiring, do not keep tuning.

Still failing: next iteration from Step 2 with the new evidence. When two runs in a row fixed nothing, or a case has failed in two runs, stop editing content and run `EG stall <unit>`: it reads TESTS.md and buckets every remaining failure as artifact gap, grader, infra, structural (the same case keeps failing) or variance, with what each needs. Only artifact gaps get another content edit. A grader fix means re-grading the earlier runs from stored outputs; if that changes which version is best, start again from the baseline. Many small independent artifact gaps may go in one breadth edit. A failure no bucket fits suggests the skill is not the bottleneck: say so. After the third, stop and put the call (retire, delegate or keep tuning) on an askwright page when askwright is installed, else ask in the report.

End every `C-` entry with `verified: <suite run, T- id or evidence>` or `verified: none`.

## Step 7: report

At most three lines: the class and what changed, pass counts before and after, and anything that needs a decision. After three failed iterations: what was tried, whether the tooling track found a maintained tool the skill should delegate to instead, and whether the skill should be retired. Leave `tests.failing` set so Step 0 keeps saying so.

## While working: capture learnings

The loop itself teaches: a class that was hard to tell from another, an evidence type that could not be collected in some environment, a fix that made triggering worse. Write those to the plugin's LEARNINGS.md with Trigger and Hypothesis.

## Maintenance

This skill shares the plugin's unit: `evergreen.json` at the plugin root, [RESEARCH.md](https://github.com/m4bwav/evergreen-protocol/blob/master/RESEARCH.md), [CHANGELOG.md](https://github.com/m4bwav/evergreen-protocol/blob/master/CHANGELOG.md), [LEARNINGS.md](https://github.com/m4bwav/evergreen-protocol/blob/master/LEARNINGS.md), [TESTS.md](https://github.com/m4bwav/evergreen-protocol/blob/master/TESTS.md).
