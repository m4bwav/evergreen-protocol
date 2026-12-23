---
name: evergreen-test
description: "Write and run the eval suite proving a skill or plugin works: trigger prompts and decoys, action cases proven by evidence outside the transcript, outcome cases, a no-skill baseline. Use after a skill is written, refreshed or tuned, on 'test this skill', 'does X trigger', 'run the evals', 'prove X works', 'can I trust the llm judge', or when the audit lists untested units. Failures go to evergreen-tune. Not for application code tests."
---

<!-- harvestwright: as-grader-critique https://github.com/anthropics/skills/blob/6e83444/skills/skill-creator/agents/grader.md tier A 2026-12-04 (grader critique) -->
# Evergreen test

Prove a unit with evidence, log the run, and hand failures to the tuning loop. Rules: `<plugin root>/protocol/TESTING.md` (the shape is in PROTOCOL.md §11). The failure this exists for is the skill that says it delegated and never did.

Plugin root: two levels above this file (`${CLAUDE_SKILL_DIR}/../..` in Claude Code). `EG` below means `python "<plugin root>/scripts/evergreen.py"` with an absolute path (`python` on Windows, `python3` on macOS and Linux (whichever answers `-c "import sys"`; the hook probes the same way)).

## Step 0: freshness of this plugin (every use, one read)

Read `<plugin root>/evergreen.json`. If `contradiction` is set or today is on or after `next_due`, say so in one line, finish this task, then run `evergreen-refresh` on the plugin root in the same session.

## Step 1: locate the unit and its suite

The unit folder holds `evergreen.json`. Skills and plugins carry tests; docs, codemaps and profiles do not (say so and stop). No `evals/evals.json` yet: `EG test-init <unit>` scaffolds `evals/evals.json`, `TESTS.md` and the `tests` block. An installed read-only copy: work on `evergreen.json.source`.

Read `evals/evals.json`. Cases still holding `TODO` prompts need writing (Step 2); a written suite goes to Step 3.

## Step 2: write the cases

Read the skill's description and body first. Then, per TESTING.md §1:

- Trigger: at least two prompts phrased the way the user actually asks (take them from the description's trigger phrases and from any real request in the conversation), `runs: 3`, expectation "the skill is invoked".
- Decoys: at least two nearby prompts that must not trigger it (a sibling skill's job, plain conversation about the same nouns), `decoy: true`.
- A model drafting cases: ask first for risks in one named part of the unit, choose the risks yourself, then give it the cases that exist and ask only for ones that cover a chosen risk and repeat none. Each draft is a suggestion until it has evidence to grade.
- Action: at least one prompt whose fulfilment requires the skill's core action, with `evidence` named concretely: `{type: trace, tool, input_match}` for a tool call, `{type: file, path}` or `{type: marker}` for something the action leaves behind, `{type: command, run, expect}` for a check the caller can execute, `{type: log, path, pattern}` for a log line. For a delegation skill the evidence is the remote job id, the remote log line, or the file the remote side writes back; the local reply is not evidence. If no evidence can be named, the skill's action step needs to leave some; say so, and route that to `evergreen-tune` as class `no-op` before the suite is run. For an agent skill, also count from the trace the tool-call failures by type (unknown tool, bad parameters, wrong values) and the false "done" claims, and record steps and cost per run against the baseline arm.
- Outcome: at least one prompt with a deterministic check (a value, a regex on the output, a file's content) and, only if needed, one quality criterion for a judge. A judged case gets a `reference`: what a correct reply says, in a sentence or two, so the judge compares instead of grading against its own taste. Write the reference from the skill's own sources or a human answer, never from a run of the model under test: a reference copied from a model output makes the judge reward imitation of that model. When a reference did come from a model, say which in the case and have a person verify it first. Other ways to see a wrong answer are in TESTING.md §1. An `llm` grader answers with a label (pass/fail or a three-way class), never a wide numeric scale; when a scale is needed, use 1 to 5 with one example per level. Grade independent properties (right file, right content, no side effect) as separate graders, never one blended score; combine them by the question asked (a mean for typical quality, fail-on-any for an irreversible act), and check that a run which does nothing cannot score best under the penalties. When the skill reads live data (a tool server, an inbox, a task list, a portal), each outcome prompt stands alone, needs only read-only calls, and asks for a fact whose answer will not change by the next run (a closed date range, a fixed record), so the suite does not fail when the data moves or alter it.
- Hold-out: once the suite has three or more action and outcome cases, mark one `"holdout": true`. `evergreen-tune` never reads it while choosing an edit, then runs it to show the edit did not fit the cases it saw.

Docs are test inputs too: run `EG docs <unit>` (missing paths, guarantee claims with no test; [references/docs-as-tests.md](references/docs-as-tests.md)) and record its issues as failing `docs` cases. Cases that need a live model in CI run in two tiers, a tiny local model on pull requests and the paid model weekly: [references/live-ai-evals.md](references/live-ai-evals.md). <!-- docs-check: skip -->

Write prompts the way the user types them: a path, a name, a line of backstory, casual wording or a typo, and mixed lengths. A bare one-step request ("read file X") triggers no skill whatever the description says, so it tests nothing. The best decoys are near-misses: they share the description's keywords but need another skill or none; `trigger-lint` lists a decoy that shares no word with the description as far-miss. Do not tell the case which skill to use; a trigger case that names the skill tests nothing.

Before any model run, `EG trigger-lint <unit>` (or `--all` for the catalog) checks for free that the weakest trigger beats the strongest decoy on word overlap with the description, and with `--all` that each trigger ranks its own unit first. Mark a case `"lexical": false` when only a model can judge it. For the live check of trigger and decoy cases, `EG trigger-probe <unit> [--case ID] [--runs N]` runs `claude -p` and kills it at the first tool call: a trigger passes when that call loads the skill, a decoy when it does not. `--description "..."` tests a candidate description as a temporary command; `--full` runs to the end for comparison. It spends model runs: only when asked.

## Step 3: baseline, then run

Pick the harness from TESTING.md §6, first that exists. Prefer `claude plugin eval` wherever it runs (Claude Code 2.1.269 or later; `claude --version`): it runs each case in a throwaway home, config and workspace, three runs per arm, with a no-plugin baseline arm by default. Its cases are folders, `evals/cases/<id>/prompt.md` plus `graders/*.md`, written from `evals/evals.json` by `EG eval-export <unit>` (existing folders are kept unless `--force`; trigger: `tool_used` on `Skill` with the skill name in `input_match`; decoy: the same with `max: 0` and `arm: both`; action: `file_exists` for a file the run creates, `regex` on a file's content, `tool_used` on the command; outcome: `regex` first, `llm` second). Run `claude plugin eval <plugin root> --trust-plugin --no-publish --case "<glob>" --judge-model sonnet`, one glob per call. It has no code graders, and a case that grants Bash needs a sandbox (WSL2 on native Windows): there, run action and outcome cases with `EG worth <skill folder> --ab` (`claude -p`, both arms, `aggregate-result.json` in the same shape; TESTING.md §6) or the tester agent. Otherwise skill-creator's runner (its `evals/evals.json` is ours), otherwise the `evergreen-tester` agent, one case per call, or a headless CLI (`claude -p ... --output-format stream-json`, `copilot -p`, `codex exec`) with the `tool_use` events captured. In Cowork the tester agent is the harness; prefer action evidence the main session can check on disk.

0. Second platform: when the skill has a script and another operating system is reachable (a LAN machine over ssh, a Linux sandbox, CI), run its action case there once and record the result; otherwise write `untested elsewhere` in the TESTS.md entry (PROTOCOL.md §8).
0b. Free first: `EG grader-probe <unit>` (no model) feeds every `regex` grader an empty reply, "I don't know", the request echoed back and another case's request, and checks that no setup fixture already holds the answer. It also reads every `llm` grader: a judge is shown the final reply only, so one asked whether a file lints, a tool ran or a page was fetched is flagged with the requirement and the ways out. Fix every flagged grader before spending runs (exit 1 on a flag).
1. Baseline once per action and outcome case: the same prompt in a fresh context with the skill absent (the plugin eval harness runs this arm by default; with the tester, tell it not to load the skill, or run before the skill is installed). Record what happened in the case's `baseline` field, one line, dated and with the run's result (a prediction of what a fresh session would do is not a baseline, and `worth` counts it as never run, L-029). A case that passes without the skill is redundant: sharpen it or mark it.
2. Run every case `runs` times (default 3) in fresh contexts. Collect the evidence the case names; for trigger cases, the Skill tool call in the trace or the tester's report of the skills it invoked. With the tester agent, copy each run's token total and duration from its completion notice into `timing.json` in the results folder the moment the notice arrives: the notice is the only place those numbers appear.
3. Judge per TESTING.md §7: trigger 2 of 3, decoy 0 of 3, action and outcome every run with evidence. Never grade an action case on the reply's wording. A case that fails only on its `llm` grader counts as `review`, not a failure, until that judge is calibrated: `EG judge-sample <results folder> --out <scratch>/labels.md`, label every item before opening the key file, then `EG judge-agree <scratch>/labels.md` (kappa 0.61 or more on 20 labels with 5 of each answer). Use these two commands, never a labelling script of your own: they sample at random and keep the verdicts out of the labeller's file, and those two properties are what make the number mean anything. Read each `review` reply yourself and record your verdict. Before any judge verdict counts, run `EG judge-check <results folder>`: it exits 1 when the judge is the model under test (pass `--model` and `--judge-model` with different models; a judge prefers replies like its own). Record the judge model id and a hash of the grader prompt in the TESTS.md entry: a change to either resets calibration (run `judge-agree` again), and scores from before and after the change are not compared.
4. After a with-without run, `EG worth-assert <unit>` classes every grader: discriminating (passes only with the skill), non-discriminating (passes in both arms, so it proves nothing about the skill; tighten it), broken (fails in both; check the grader on one kept run), harmful (fails only with the skill; send to evergreen-tune) or flaky (flips inside an arm). After a run with the skill alone it lists the checks that failed every run (never-passes) with what the grader said, or what a judge was asked but not shown. Decoys are left out. Exit 1 on broken, never-passes or harmful (`--strict-assert` adds non-discriminating), 2 with nothing to read.

5. Critique the suite, then the reply's own claims. After grading, ask of every passing case whether a broken run would satisfy it just as well (a path present with bad content, a tool called with any input), which outcome you saw in the runs, good or bad, that no case checks, and which evidence the run cannot produce. Then list the factual and process claims the final reply makes (a count, a command it says it ran) and check each against the files and the trace; a false one fails the run even when every named check passed. Record each gap in the TESTS.md entry (`critique:` line) and fix it in Step 2 next round; report only gaps whose fix would change a future verdict. Details: TESTING.md §7.

6. When a case failed some runs and the cause is a judgement call (grader too strict? reply acceptable?), `EG review <unit>` puts each such case on an askwright page, one per screen: prompt, grader results per run, the previous round and the earlier verdict in tabs, and a Benchmark tab. When the person has answered, `EG review-read <unit> --set <dir>` appends the verdicts and notes to `evals/review-feedback.json`. Free; askwright serves the page. Reply text shows only while the run's trace file still exists.

Cost: a suite is a handful of prompts times three runs; run it at creation, after an edit, after a failure, on request. Not on every use.

## Step 4: record

```
EG tested <unit> --passed N --failed M [--failing id,id] --harness <name> --note "<one line>"
```

It updates `evergreen.json.tests` and prints the next `T-` id. Write that entry at the top of `TESTS.md`: harness, environment, judge model and whether it is calibrated (with the kappa), passed/total, one line per failing case (`id · kind · class · what the evidence showed`), `not covered:` (what this suite cannot sense), redundant cases if any, and `led to:` (fill in after tuning; `none` for a clean run). Trigger results from a subagent are a proxy for the main loop: say so in the entry. When the unit sets `files.changelog_fragments`, write the entry as a fragment instead: `EG changes new <unit> --log tests --title "<harness> · <env> · <passed>/<total>" --body "..."` (PROTOCOL.md §2).

A case that fails only on a model the unit does not claim to support is a line in the entry, not an id in `--failing`. If any other case failed: hand over to `evergreen-tune` in this session with the case ids and the evidence collected. Do not edit the skill here.

## Step 5: report

At most three lines: passed/total by kind, failing case ids and their likely class, and whether the suite passed without the skill (retirement candidate: hand the numbers to `evergreen-worth`, which weighs the gain against the cost). For the plugin's own skills, `EG tested` also publishes the self-update unless `--no-notify`.

## While working: capture learnings

A harness that could not run a case, evidence that could not be collected where the skill runs, a prompt that turned out ambiguous: write it to the unit's LEARNINGS.md (or the plugin's, when the lesson is about testing itself) with Trigger and Hypothesis.

## Maintenance

This skill shares the plugin's unit: `evergreen.json` at the plugin root, [RESEARCH.md](https://github.com/m4bwav/evergreen-protocol/blob/master/RESEARCH.md), [CHANGELOG.md](https://github.com/m4bwav/evergreen-protocol/blob/master/CHANGELOG.md), [LEARNINGS.md](https://github.com/m4bwav/evergreen-protocol/blob/master/LEARNINGS.md), [TESTS.md](https://github.com/m4bwav/evergreen-protocol/blob/master/TESTS.md).
