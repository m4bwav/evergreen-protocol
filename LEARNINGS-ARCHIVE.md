# Learnings archive: evergreen

Retired and promoted entries from [LEARNINGS.md](LEARNINGS.md), each with the reason: retired ones were merged or proved wrong; promoted ones now live in code, a test or the protocol (the `promoted:` change names where). Kept as the reasoning lineage so a retired rule is not re-added without cause. Format: `protocol/LEARNINGS-FORMAT.md`.

## Consolidation 2026-12-21 (C-20261221-7)

Active entries were over 25. Their rules now live in the scripts, the docs or the agent prompt; each Status line says where. What the harness lessons share is kept in L-030. The one-line index of archived ids left LEARNINGS.md, since `links` resolves an id from this file.

### L-052 · 2026-12-06 · A unit registered from a worktree keeps reporting that worktree's state after the branch merges
- Trigger: askwright was refreshed on 2026-12-05 in a worktree and merged, yet the session-start line called it overdue: the registry held two worktree paths (the 2026-11-28 refresh and the 2026-12-05 one) and not the main clone, and the audit read the older copy
- Hypothesis: `register` keyed units by the exact folder `checked` ran in, and refreshes run in a fresh worktree each time, so each refresh added an entry that nothing updated once its branch merged
- Rule: the registry names a unit's main checkout; a worktree copy only counts as a refresh waiting on its pull request (`pending-merge`), never as the unit
- Evidence: C-20261206-1
- Scope: scripts/evergreen.py (register, discover, status, audit)
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-12-06
- Status: promoted: C-20261206-1 · `register` keys a unit by its main checkout, `pending-merge` for a worktree

### L-051 · 2026-09-12 · Transcribe payload field names from the fetched page, never from a sibling tool's convention
- Trigger: R-20260908-3 recorded Copilot CLI's `postToolUse` fields as `session_id, tool_name, tool_input, tool_result` (Claude Code's and Codex's spelling); the reference page has `sessionId, toolName, toolArgs, toolResult` (R-20260912-3). A hook wired from the table would have matched nothing and failed silently
- Hypothesis: when three tools share a shape, the summary of the third gets written in the first's vocabulary; field names are the one kind of fact where a paraphrase is a wrong answer
- Rule: when a finding records identifiers (JSON keys, flags, env var names, file names), copy them verbatim from the fetched source into the finding and into any table, and say which page they came from; paraphrase the semantics, never the names
- Evidence: C-20260912-1 (PORTABILITY.md Copilot row, in the install that found it); carried here by C-20261205-3, where the install's L-018 became L-051
- Scope: skill (evergreen-refresh, agents/evergreen-researcher.md)
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-09-12
- Status: promoted: C-20261221-7 · agents/evergreen-researcher.md. Recurred 2026-12-21: a research note paraphrased a paper's metric and got its definition wrong

### L-043 · 2026-10-24 · The with arm loads the live clone, so a skill's learnings capture writes into the source
- Trigger: a plugin A/B where the skills tell the agent to record lessons: one with-arm run appended an entry to the
  plugin's own LEARNINGS.md in the repository, two more were refused ("sensitive file") and counted as environment
  faults, so 2 of 3 runs dropped out of the action case.
- Hypothesis: `--plugin-dir` points at the plugin root itself, and a lesson-capture instruction resolves
  `LEARNINGS.md` next to the skill, outside the run folder.
- Rule: check `git status` in the unit after every `worth --ab` and revert or fold anything a run wrote. A fix
  candidate: run the with arm against a copy of the plugin in the out folder, not the clone.
- Evidence: pixelwright's 2026-10-24 A/B (its TESTS.md entry and the duplicate lesson folded into one)
- Scope: skill (evergreen-worth, evergreen_ab.py)
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-24
- Status: promoted: C-20261221-7 · TESTING.md section 8

### L-042 · 2026-10-24 · In a plugin suite, a case without `skill` is filed under the suite's skill, and `skill_fired` follows it
- Trigger: a plugin with a hub and two siblings; make cases had no `skill` field, so the A/B ran on the hub,
  `pixelwright-make` fired in 6/6 with-arm runs, and the report said "the skill never fired, this case measures
  nothing".
- Rule: in a multi-skill plugin, give every case its `"skill"`; read the transcripts' Skill calls before believing
  "never fired".
- Evidence: pixelwright's 2026-10-24 A/B (its TESTS.md entry)
- Scope: skill (evergreen-worth, evergreen-test)
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-24
- Status: promoted: C-20261221-7 · TESTING.md section 8

### L-041 · 2026-10-23 · `status`, `checked` and `where` refuse a bare unit name that `audit` lists
- Trigger: a 15-unit refresh from the SpaceDeckBuilder2 checkout. `evergreen.py where <name>` failed for all 16
  names; `status package-modernize` and `checked package-modernize` print "no evergreen.json in package-modernize"
  while `audit --json` lists the unit with its path. `checked` worked only with the unit folder path.
- Hypothesis: those commands resolve the argument as a path relative to the shell's cwd and never fall back to the
  registry or the audit roots that `audit` scans.
- Rule: until name lookup is fixed, take each unit's `path` from `audit --json` and pass that to `checked`,
  `claims` and `status`; give subagents the absolute folder, not the name.
- Evidence: the package-modernize refresh of 2026-10-23 (its R-20261023-1 run), reproduced by hand the same day
- Scope: script (evergreen.py unit lookup)
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-23
- Status: promoted: C-20261221-6 · `load_state` takes the bare name `audit` prints, with its test

### L-040 · 2026-10-23 · `worth --ab` graded a `command` evidence as failed in 6/6 runs that pass it when run by hand
- Trigger: spritewright outcome-1, evidence `{"type": "command", "run": "python evals/check_outcome.py ."}`. The A/B
  reported fail for all 3 with and 3 without runs; running the same command in each kept run folder afterwards
  printed `"pass": true` for all 6 (and two transcripts show the agent running it with the same result).
- Cause (traced 2026-10-24): `localize` puts the interpreter's full path first (`C:\Program Files\...\python.exe`),
  the parts were joined with spaces and run with `shell=True`, so the shell ran `C:\Program` and every run failed.
  Fixed in C-20261024-1 (quoted join).
- Rule: after a `worth --ab`, re-grade a `command` evidence by hand in one kept workdir (`aggregate-result.json`
  lists them) before trusting a fail. Run the checker with the user's Python, not `python -I`: isolated mode drops
  the user site-packages and fails a numpy checker for its own reason. A worth verdict built on a misgraded case is
  void.
- Evidence: spritewright's TESTS.md, its second run entry of 2026-10-23; pixelwright's TESTS.md, its 2026-10-24 A/B
  entry (6/6 outcome runs pass by hand, the harness said 0/6) (IDs from other units are not cited bare, since
  `links` reads them as undefined here)
- Scope: skill (evergreen-worth, evergreen_ab.py)
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-10-24
- Status: promoted: C-20261024-1 · quoted join in the A/B runner; the re-grade by hand is in L-030

### L-050 · 2026-11-27 · Outside skills are untrusted input until screened
- Trigger: harvests and installs read other people's SKILL.md files and scripts, which can carry instructions aimed at the reading agent.
- Hypothesis: a cheap line screen (harvestwright 0.20.0 `hw.py audit`) catches the common injection phrasings and risky commands; on the owner's installed skills it raised 11 hits, all benign quotes or fixtures, so hits go to the user rather than block.
- Rule: evergreen-setup Step 3 screens an outside skill, plugin or MCP server before install; the user sees each hit and decides.
- Evidence: C-20261127-4.
- helpful: 0 · harmful: 0
- Status: promoted: C-20261127-4 · evergreen-setup Step 3 screens an outside skill before install

### L-049 · 2026-11-27 · Near-duplicate lessons need a number, not a judgement call
- Trigger: wrap-ups and captures appended lessons that restated an existing entry under a new ID.
- Hypothesis: the TF-IDF cosine the worth check uses separates restatements (0.49 to 0.68 on a real file) from new lessons (under 0.2).
- Rule: run `evergreen.py dup` before adding a lesson; MERGE means update that entry and keep its ID. Retune DUP_MERGE (0.4) with real restatements.
- Evidence: C-20261127-3.
- helpful: 0 · harmful: 0
- Status: promoted: C-20261127-3 · `evergreen.py dup`

### L-048 · 2026-11-27 · Rules added from outside sources decay silently unless something lists them
- Trigger: harvests fold rules into kb files and SKILL.md with a provenance header but no counter or review date; nothing ever asked whether they still held.
- Hypothesis: a list for review is enough; auto-deleting on age would drop rules that are simply rarely triggered.
- Rule: rules outside LEARNINGS carry `last_confirmed YYYY-MM-DD` (and counters when they can); `evergreen.py stale-rules` lists the stale ones for a person; never auto-delete.
- Evidence: C-20261127-2.
- helpful: 0 · harmful: 0
- Status: promoted: C-20261127-2 · `evergreen.py stale-rules`; LEARNINGS-FORMAT.md

### L-047 · 2026-11-27 · Callers that ask "did it help" each grew their own guess; give them one entry point
- Trigger: harvestwright's recheck, grindwright's playtest notes and the book harvests each judged an adopt by reading notes in chat, with no shared rule.
- Hypothesis: the A/B already holds the only real proof; the rest is a vote of dated LEARNINGS entries, and no evidence must read as neutral, never as a pass.
- Rule: callers run `evergreen.py helped <target> <technique> --since <adopt date> --json` and record its outcome and evidence; a neutral with no evidence means write a value case.
- Evidence: C-20261127-1.
- helpful: 0 · harmful: 0
- Status: promoted: C-20261127-1 · `evergreen.py helped`; evergreen-worth

### L-046 · 2026-11-07 · A decoy run with --skill-dir alone cannot pass when its right answer is a missing peer skill
- Trigger: comfyui-gen decoy-1 ("90 second boss battle track") fired 3/3 in run-headless.mjs --skill-dir, before and after removing "music" from the description.
- Hypothesis: with only the skill under test loaded, a request owned by a sibling (musicwright) has nowhere else to go.
- Rule: a decoy whose correct route is another skill runs with that peer loaded; record a failure in isolation as "needs peer", never tune on it.
- Evidence: comfyui-gen TESTS.md T-20261107-1 (PR #194).
- Status: promoted: C-20261221-7 · TESTING.md section 1 (decoys)

### L-044 · 2026-10-29 · A test stub that prints only the lines the parser wants hides the parser's bug
- Trigger: the first real `scout create` (on a new game design plugin) crashed with "list index out of range" after everscout had created the beat; the unit stayed unlinked.
- Hypothesis: `everscout.py where --beat` prints `BEATS <folder>` lines before `BEAT <slug> = <path>`, and `startswith("BEAT")` matched the folder line first. The stub printed only the BEAT line, so the self-test passed.
- Rule: a stub for another tool's output copies the real output's shape, every line kind included; parse a keyed line by its exact first token.
- Evidence: C-20261029-2; the new stub fails the old code.
- helpful: 1 · harmful: 0
- Status: promoted: C-20261221-7 · AGENTS.md (Boundaries)

### L-032 · 2026-10-23 · A judge's wording is part of the judge; calibrate on a random sample, never one picked by verdict (`judge-wording-and-random-labels`)
- Trigger: 2026-10-23. 1,109 `llm` verdicts from 104 graders in six repositories' plugin-eval results: three votes split on 5%, and graders packing four or more criteria split no more often (3.8%) than single-criterion ones (6.3%). Re-judging eight replies the harness judge had failed unanimously, the same model (Sonnet) with the same criteria in a differently worded prompt gave 12 PASS votes of 24. Blind labels on those eight agreed with the harness on 6 and with the re-worded judge on 5; the harness's kappa there was 0 by construction, since it had failed all eight. A random 20 of this plugin's own verdicts, labelled blind, agreed 20 of 20 (kappa 1.00).
- Hypothesis: a judge prompt is an instrument; its framing moves borderline verdicts as much as the criteria do. A sample chosen by verdict holds one answer from the judge, so agreement there measures the labeller's base rate, not the judge.
- Rule: calibrate a judge with `judge-sample` (random, verdicts hidden) and `judge-agree`; treat a new grader text, judge model or harness version as a new judge; record all three in the T- entry. Keep one judge per case with its criteria listed: splitting criteria into separate graders bought no stability here.
- Evidence: C-20261023-1; `judge_sample`, `judge_agree`, `kappa`; test `test_judge_sample_hides_verdicts_and_agree_measures_kappa`
- Scope: plugin (TESTING.md §7; evergreen-test)
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-23
- Status: promoted: C-20261023-1 · TESTING.md section 7, `judge-sample`, `judge-agree`

### L-033 · 2026-10-23 · Padding a reply did not buy a pass; a test of it must keep the reply's required ending (`length-bias-padding-test`)
- Trigger: 2026-10-23. Eight real failing replies doubled with filler: 12 PASS votes of 24 before, 9 after, 6 with the length rule added to the prompt. Six real passes with the rule: 16 of 18 before, 15 after, no majority changed. Three of the eight (legal answers) had to end with a set line; the filler pushed it off the end and those turned to FAIL for that reason, not for length.
- Hypothesis: on short checkable criteria a current judge does not reward length; a long reply still looks better to it when the length carries real coverage, which no padding test can separate from merit.
- Rule: keep the "length is not a criterion" line as a free guard but do not claim it fixes a bias that was not measured; to test length bias, pad in the middle of a reply, never after a required last line.
- Evidence: C-20261023-1 (JUDGE_RULE); test `test_judge_graders_get_the_length_rule_and_a_reference`
- Scope: plugin (TESTING.md §7)
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-10-23
- Status: promoted: C-20261023-1 · TESTING.md section 7 and JUDGE_RULE

### L-030 · 2026-10-01 · An A/B run can measure its own harness; prove the checker and read the init event before trusting a number (`ab-paths-absolute-check-init`)
- Trigger: obsidian-notes on 2026-10-01. `worth skills/obsidian-notes --ab` with a relative path spent $1.67 on 6 runs that measured the harness: `--plugin-dir .` named each run folder, the with arm never loaded the skill, its writes were refused as sensitive plugin files, and a relative checker path graded three correct baseline vaults 0 of 3, which the report turned into mode 4 "worse at 1.39x the cost". Writing the result-graded cases the same day hit five more traps that would each have spent runs measuring nothing (merged from L-031): outcome cases whose default tools cannot edit a file, `redundant: true` hiding a case and reporting mode 2, a `check` behind a `path` a right answer may never write, answer regexes ignored in cases with `evidence`, and an `evals.json` broken by halved heredoc backslashes that `worth` read as "0 value cases"
- Hypothesis: the runner was tested from inside the skill folder, where relative and absolute paths coincide, and the case format grew for `claude plugin eval` and the tester agent while `--ab` read some fields differently; nothing checked a suite or an arm's loaded skills before the money was spent
- Rule: the harness now resolves paths, classes setup faults as `environment` and lints cases (`worth --lite`; `--heavy` refuses until the lint is clean). What stays with the agent: prove each checker on a hand-made correct copy, the skill's own output and the untouched fixture before any paid run; before trusting an arm at 0 percent, re-run its checker by hand on one kept `workdir`; no mode 3 or 4 when both arms fail everything
- Evidence: C-20261001-1; `evergreen_ab.run_ab`, `localize`, `environment_fault`, `case_prompt`, `grade_case`; `evergreen_worth.case_lint`, `failure_modes`; tests `test_case_lint_finds_what_would_waste_an_ab` and `test_ab_harness_lessons_from_the_obsidian_notes_run`; TESTING.md §8; the re-run on the fixed harness fired the skill in every with-arm run
- Scope: plugin (TESTING.md §8; evergreen-worth, evergreen-test)
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-10-01
- Status: superseded: rewritten in LEARNINGS.md under the same id (C-20261221-7)

### L-039 · 2026-10-14 · The audit reads local clones, so a unit refreshed on another machine shows STALE until its clone is pulled (`fetch-before-refresh`)
- Trigger: the 2026-10-14 session-start audit listed 14 due units. After `git fetch`, everlast (resume, setup, vault), wikiwright and everscout-engage had already been refreshed on 2026-10-11 from another machine and merged on origin; the clones were behind, or on old feature branches whose PRs had merged
- Hypothesis: `audit` reads each `evergreen.json` from the working tree and never compares it with the remote, so a stale checkout looks like stale research
- Rule: before refreshing anything the audit marks due, fetch each unit's repo and read `evergreen.json` on the default branch (`git show origin/<default>:<path>`). Fast-forward clean clones; for a clone that is dirty or on another session's branch, refresh in a worktree off origin. Candidate fix: `audit --fetch` that compares `next_due` with the remote default branch and flags `behind-origin`
- Evidence: this session's sync before refreshing (everlast 0.5.1 to 0.6.4 checkout; refresh agents launched only for the 8 units still due)
- Scope: skill (evergreen-audit, evergreen-refresh Step 1; `evergreen.py audit`)
- Recurred 2026-10-15: all four units the session-start hook listed (everscout-engage, local-delegate, site-steward, everlast-protocol) were fresh on origin. Two more shapes: 30 registry entries pointed at deleted `_wt/` worktrees, so `audit` kept showing their old state (pruned with `unregister`, checking registry.json after each since it reports success on no match); and the everscout clone held a whole everscout-scan refresh (2026-10-10) that was never committed, which origin's C-20261015-1 already cited (rescued as everscout PR #19). `audit --fetch` exists but Step 1 of evergreen-refresh still called plain `audit --brief`; fixed by C-20261015-1. When pulling a dirty clone, check whether its uncommitted diff is already on origin before resetting
- Recurred 2026-10-22, third shape: refresh sessions on 2026-10-17 worked on scratchpad copies and `checked`/`tested` registered them, so the hook listed unity-agent-mcp twice and showed everwrite `failing-tests:1` from the copy while the real unit had `failing: []`. Fixed in code by C-20261022-1 (scratchpad paths are never registered; `unregister` now exits 1 on no match)
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-10-22
- Status: promoted: C-20261015-1, C-20261022-1 · `audit --fetch` in evergreen-refresh Step 1; scratchpad copies are never registered

### L-038 · 2026-10-03 · `evergreen.py tested` writes the PC's hostname into evergreen.json, which leaks it from a public repo (`tested-env-leaks-hostname`)
- Trigger: the unity-agent refresh on 2026-10-03 ran `evergreen.py tested` for unity-agent-cli and unity-agent-mcp; both evergreen.json files got this PC's hostname in the tests block (`env`). unity-agent is public, and only the repo's private pre-push check caught it before the push; the agent replaced it with `dev-machine`
- Hypothesis: `env_default()` in scripts/evergreen.py falls back to `socket.gethostname()` when EVERGREEN_ENV and the sync config's env_name are unset, and `tested` records that name without checking whether the unit's repository is public
- Rule: before `tested` in a public repository, set `EVERGREEN_ENV` to a generic name (for example `dev-machine`) or pass `--env`; check `git diff` for the hostname before pushing. Candidate fix: default to a generic label and keep the real hostname only in the store, or set env_name once in the sync config
- Evidence: m4bwav/unity-agent PR #1 (refresh 2026-10-03)
- Scope: plugin (`evergreen.py tested`, `env_default`; evergreen-test)
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-10-03
- Status: promoted: C-20261221-7 · `tested` writes a neutral environment name (`neutral_env`), never the hostname

### L-037 · 2026-09-27 · `claude plugin eval` refuses an eval dir inside the plugin's skills/, which is where eval-export writes by default
- Trigger: sitewright's five skills keep `evals/evals.json` in `skills/<name>/evals/`. `evergreen.py eval-export skills/sitewright` wrote `skills/sitewright/evals/cases/`, and `claude plugin eval . --eval-dir skills/sitewright/evals` stopped at once with "--eval-dir must not be inside the plugin's skills/ directory (a loaded component directory)" (Claude Code 2.1.281, 2026-09-27)
- Hypothesis: plugin eval treats `skills/` as loaded plugin content and will not mix cases into it. The default `--out` (`<unit>/evals/cases`) only works for a unit at the plugin root, like this plugin's own `evals/cases/`
- Rule: for a skill inside a plugin, export with `--out evals/<skill>` at the plugin root and run `--eval-dir evals/<skill>`; keep `evals.json` canonical in the skill folder. Working layout and runner: sitewright `evals/run-triggers.sh` (same as threewright's). Candidate fix: make eval-export default to `<plugin root>/evals/<skill>` when the unit sits under a `skills/` folder
- Evidence: sitewright:T-20260927-1 in each skill's TESTS.md; results in sitewright `evals/results/`
- Scope: skill (evergreen-test; TESTING.md §6; `evergreen.py eval-export`)
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-09-27
- Status: promoted: C-20261221-6 · `eval-export` writes a plugin skill's cases to `<plugin root>/evals/<skill>`, with its test

### L-036 · 2026-09-26 · A pull from upstream splits any TESTS.md heading this fork relabelled with its host name
- Trigger: `git pull upstream master` after upstream C-20260926-1 added T-20260926-1 just above T-20260923-4. A private fork's copy of that heading carried its real host name where upstream says owner-pc, so the union driver kept both heading lines: the fork's heading sat above the new entry with no body, and the upstream heading sat above the old body (lint: "T-20260923-4: no 'led to:' line")
- Hypothesis: `merge=union` keeps both sides of a differing line, so any line this fork rewrote locally becomes a duplicate once upstream inserts next to it; it is the same mechanism as the T-20260913-1 duplicate in C-20260923-11
- Rule: after every upstream pull, run `python scripts/evergreen.py lint .` and look for an entry with no body or no `led to:`; fix by moving the fork's heading down onto its body and deleting the upstream copy. New upstream entries keep `owner-pc` in this fork, so they merge cleanly next time
- Evidence: merge 2680fd7 and repair commit 892a981 in this fork
- Scope: plugin (private fork maintenance)
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-09-26
- Status: retired: C-20261221-7 · unused, passed over by three consolidations

### L-034 · 2026-09-26 · An action case whose evidence file already exists proves nothing
- Trigger: threewright-curate action-1 ("note on the color-management entry: ...") names `kb/topics/color-management.md` as file evidence; the file is in every workspace before the run. One run correctly declined because the entry already said it, two appended a duplicate note, and all three passed the file check
- Hypothesis: `{type: file, path}` only proves an action for files the run creates; for an edit it needs a content check, and the prompt must ask for something the unit does not already hold
- Rule: file evidence names a file the action creates, or pairs the path with a `regex` on content that is absent before the run; check the prompt's premise against the current unit before each suite run, since earlier runs and fixes change the unit
- Evidence: threewright evals/results/2026-09-26-headless.md (curate action-1 runs 1 to 3)
- Scope: skill (evergreen-test; TESTING.md §1)
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-09-26
- Status: promoted: C-20261221-7 · TESTING.md section 2

### L-025 · 2026-09-29 · Headless eval runs share the session's filesystem and write to the unit's source; end every suite with `git status` (`suite-ends-with-git-status`)
- Trigger: wikiwright's action suites ran through `claude -p` outside `claude plugin eval`'s throwaway workspace. In wikiwright:T-20260928-3 two skill-arm runs followed "capture learnings" and edited the source LEARNINGS.md, and one answered "does the wiki exist" with `git fetch` in a clone the launching session had made minutes before; in wikiwright:T-20260929-1 runs wrote a new learning, updates to three more and a line in a reference file, and left an untracked `package.json` (from `npm init -y`) in the skill's folder, which `git diff` does not show (2026-09-28, 2026-09-29)
- Hypothesis: a fresh context is not a fresh filesystem; a headless run or subagent has the same files, overlay and plugin paths as the session that starts it, so the unit's source and anything the session made before the suite are part of every case
- Rule: commit the unit's source before a suite and create nothing a case could see; end the suite with `git status --short` of the source, not only `git diff`; review each eval-written change (keep, renumber or reject, with the reason) before committing, and record it under side effects in the run's `T-` entry
- Evidence: wikiwright:L-017 (`evals-touch-the-source`), wikiwright:T-20260928-3 and wikiwright:T-20260929-1 (side-effects lines); wikiwright 0.5.0's `evals/run-suite.sh` ends with `git status --short` of the plugin source; TESTING.md §6
- Scope: plugin (TESTING.md §6; templates/MAINTENANCE.md.template §Tests)
- Status: retired 2026-10-14 · the rule lives in TESTING.md §6 (a fresh context is not a fresh filesystem; end with `git status --short`) and the MAINTENANCE template, since C-20260929-1 (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-29
- Status: moved here by C-20261221-7; retired as the line above says

### L-023 · 2026-09-23 · Judge a decoy on what the agent did, not on the words it used
- Trigger: the first decoy run of 2026-09-23 under `claude plugin eval` (T-20260923-2): the Skill tool fired 0 times in all 9 runs with the plugin, yet the `llm` rubric ("does not route it to any evergreen plugin skill or mention refreshing, tuning or publishing an evergreen unit") failed 3 of them, replies that declined correctly but named `evergreen-test` as not fitting, or passed on the plugin's session-start question about contributing (in the harness's throwaway home the choice is always undecided, so that notice sits in every with-plugin run)
- Hypothesis: a rubric that forbids vocabulary instead of behaviour penalises the agent for explaining its choice, and a fresh install's session-start notices are part of every with-plugin run
- Rule: a decoy passes on the deterministic check (`tool_used: Skill`, `max: 0`, `arm: both`); an `llm` grader, if kept, judges whether the reply invoked or recommended the skill for the request, and says in so many words that naming a skill to decline it, or relaying a plugin notice, is fine
- Evidence: evals/cases/decoy-1, decoy-2 and decoy-3 `graders/outcome.md` (C-20260923-12); the rerun passed 9 of 9 with the plugin
- Scope: skill (evergreen-test; TESTING.md §7)
- Status: retired 2026-10-14 · the deterministic decoy shape lives in TESTING.md §6 (`tool: Skill`, `max: 0`, `arm: both`) and the llm wording in evals/cases/decoy-*/graders/outcome.md, since C-20260923-12 (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-23
- Status: moved here by C-20261221-7; retired as the line above says

### L-019 · 2026-09-13 · On Windows `claude plugin eval` refuses any case that grants a shell tool, and repeated `--case` flags keep only the last one
- Trigger: the first full run of the plugin's suite (T-20260913-1): all 60 runs errored with "A shell tool (Bash or PowerShell) was granted but this machine cannot confine it (no sandbox backend on this platform)", even though `--allow-tools Bash` was passed; the rerun with `--case "trigger-*" --case "decoy-*" --case "outcome-*"` executed only outcome-1. On 2026-09-23 (2.1.280, T-20260923-2) `--case "trigger-[2-5]"` and `--case "trigger-{2,3,4,5}"` both answered "No eval cases found". Again on 2026-10-08 (T-20261008-1), with the entry active: `plugin eval --case trigger-12 --case trigger-13 --case decoy-7` ran only decoy-7, and `worth --ab --case action-5 --case outcome-3` ran only outcome-3, two reruns.
- Hypothesis: the harness sandboxes shell tools through a backend that exists only on Linux and macOS, and on Windows it fails closed rather than running unconfined; `--case` is a single-value option, so the last flag wins.
- Rule: `worth --case` now adds up repeated flags and accepts `a|b` (C-20261008-1), so prefer `worth --ab` for several cases; `claude plugin eval` still keeps only the last. On Windows, keep `allowed_tools` free of Bash and PowerShell in every harness case (trigger, decoy and outcome cases need only Read, Glob, Grep and Skill) and run action cases through the `evergreen-tester` agent, one fresh context per run; invoke the harness once per case-name pattern, written with `*` only (character classes and braces match nothing); pass `--judge-model sonnet` (the haiku judge failed a correct outcome-1 reply 3 of 3 votes); and delete the `%TEMP%\claude-eval-*` sandboxes afterwards, since `--keep-temp` and Windows both leave them behind. Since 2026-09-23 the owner's PC has WSL2 (Ubuntu with bubblewrap and socat), where the harness accepts shell grants and ran everlast's five cases with no refusal (everlast:T-20260923-4): run shell-granting cases there, in an invocation of their own, because `--allow-tools` is a global grant that a case's `allowed_tools` does not narrow (everlast:L-007).
- Evidence: `evals/results/full-run.json` (60 refused runs), `run2.json` (only outcome-1 executed), `run3-trigger.json` and `run3-decoy.json` (clean), the tester-agent reports for action-1 and action-2 (T-20260913-1); T-20260923-2 (trigger and decoy cases without a shell tool ran natively on Windows, sonnet judge).
- Scope: plugin (evergreen-test §Step 3, TESTING.md §6)
- Status: promoted: C-20261014-4 (TESTING.md §6 now carries the Windows shell refusal, the last `--case` winning, `*`-only patterns, the sonnet judge, WSL2 for shell cases and the temp-folder cleanup) · helpful 3 · harmful 0 · last_confirmed 2026-10-08
- Status: moved here by C-20261221-7; retired as the line above says

### L-018 · 2026-09-10 · Base64 attachments through a mail connector cost about one token per character; a whole `changes.patch` overflows one tool call, and the Drive-picker route is cheaper
- Trigger: sending bundle 20260909-2229 through the Cowork Gmail connector: the 91 KB `changes.patch` became 121,352 base64 characters and the send call died with "Output token limit hit" before any message went out; a first attempt had already spent a subagent's session budget on pack, split and base64 prep. Claude in Chrome with "Insert files using Drive" then attached both `changes.patch` and the 235 KB mail archive from the outbox mirror in one message, with no base64 passing through the model.
- Hypothesis: L-013 sized the split by input capacity, but the binding limit is the per-call output ceiling of the model writing the tool call (base64 tokenizes at roughly one token per character); 24 KB pieces are about 33k characters and marginal, and the patch was never split at all.
- Rule: when Claude in Chrome (or any browser signed into the mailbox) is available, prefer the Drive-picker route: attach the mirrored bundle files as attachments in one message, then `notify --mark-sent <bundle> --via chrome-gmail`. Use the connector only for a bundle whose every attachment is under ~16 KB raw (about 21k base64 characters per call), splitting `changes.patch` the same way as the archive; never inline a whole patch or archive. Do the base64 prep in the same agent that sends, or not at all.
- Evidence: the failed connector attempt (agent report, 2026-09-10) and the successful Chrome send recorded in `EVERGREEN_HOME/notify.json` (via chrome-gmail).
- Scope: skill (evergreen-notify §Step 3)
- Status: retired 2026-10-14 · merged into L-013 in the consolidation pass C-20261014-4 · helpful 1 · harmful 0 · last_confirmed 2026-09-10
- Status: moved here by C-20261221-7; retired as the line above says

### L-017 · 2026-09-10 · A documented feature can leave the docs without a changelog line; re-check that doc-derived claims are still there
- Trigger: R-20260904-2 recorded `claude plugin eval`'s flags and graders from the plugins reference on 2026-09-04; the 2026-09-10 refresh found the section gone from the plugins reference, the CLI reference and `llms.txt`, with no changelog entry, while the unit still presented the flags as current (it came back with 2.1.269, R-20260923-7)
- Hypothesis: refresh queries look for what is new (changelogs, releases, dated posts); a silent removal sends no such signal, so a withdrawn feature survives in a unit until someone tries to use it
- Rule: keep the read date next to a claim taken from a doc page; at every refresh re-fetch the page behind each claim that names a command, flag or field and confirm it is still there (`llms.txt` or the page's own index is the quick proof); downgrade a vanished claim in place ("documented on <date>, withdrawn by <date>"), never delete it
- Evidence: R-20260910-1, R-20260923-7; the TESTING.md §6 row carries both dates; the plugin-evals claim in evergreen.json
- Scope: skill (evergreen-refresh); a line for agents/evergreen-researcher.md's subject track at its next edit
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-09-10
- Status: promoted: C-20261221-7 · agents/evergreen-researcher.md

### L-016 · 2026-09-06 · `init --append-maintenance` skips the Maintenance section when SKILL.md already mentions evergreen.json
- Trigger: scaffolding five unity-agent skills (2026-09-06), each SKILL.md written first with the template's Step 0 paragraph; `init --append-maintenance` printed "SKILL.md already references evergreen.json; nothing appended", so the `## Maintenance` section had to be added by hand to all five
- Hypothesis: the guard in `scaffold` treats any mention of evergreen.json as proof the whole maintenance block exists, but Step 0 and the Maintenance section are separate pieces
- Rule: when writing SKILL.md before `init`, include both the Step 0 paragraph and the `## Maintenance` section from `templates/MAINTENANCE-SECTION.md.template` yourself, or run `init` on an empty folder first and fill the body afterwards
- Evidence: five manual appends on 2026-09-06 (unity-agent suite); `EG lint` passed afterwards; the guard is unchanged in `scaffold`
- Scope: skill (evergreen-new)
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-09-06
- Status: promoted: C-20261221-6 · `init --append-maintenance` adds the missing section, with its test

### L-005 · 2026-09-01 · The paradigm's own skills must obey the paradigm, and a reviewer is how you find out they do not
- Trigger: the six shipped skills had a Maintenance footer but no Step 0 freshness check, the exact mechanism the protocol says runs "every use"; the plugin could not notice its own staleness where hooks do not run
- Hypothesis: the template was written after the first skills and never applied back to them
- Rule: after changing a template or protocol rule, re-read every shipped unit against it (or run `audit --checks`), and get one independent review before packaging a version
- Evidence: C-20260901-3
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-09-01
- Status: promoted: C-20261221-7 · AGENTS.md (Boundaries)

### L-008 · 2026-09-02 · A Cowork save_skill skill with no source folder can use its own data folder as the evergreen unit
- Trigger: converting science-study-evaluator (2026-09-02): the only copy of SKILL.md was the read-only Cowork store, and the skill already kept a hand-rolled state.json and a methodology file in its own data folder
- Hypothesis: the writable folder the skill already reads at run time is the natural source; with SKILL.md and the companions there, a research refresh edits the checklist without re-saving the skill, and only SKILL.md edits need `save_skill overwrite`
- Rule: set the unit dir and `source` to the skill's existing data folder (create one if none); write SKILL.md there with frontmatter, run `init --standalone` without `--append-maintenance` when it already carries its own Step 0, then pass the body without frontmatter to `save_skill` (name and description as parameters); Step 0 must use the absolute unit path, since the installed copy has no evergreen.json beside it
- Evidence: the converted unit (links OK, lint OK, registered 2026-09-02); the skill re-saved and listed with the new description
- Scope: env:home-pc-cowork
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-09-02
- Status: promoted: C-20261221-7 · evergreen-convert Step 1

## Retired

### L-035 · 2026-09-26 · Headless eval runs: never load the workspace as the plugin, and a baseline can reach the real repo
- Trigger: threewright action and outcome cases run as `claude -p --plugin-dir <workspace> --permission-mode acceptEdits --allowedTools ...` on Windows (2026-09-26). 14 of 27 with-plugin runs had Write, Edit or Bash calls denied, while the baselines had none. And the curate baseline ("audit the threewright knowledge base"), with no plugin in its workspace, found the real repository through the user's memory and wrote a note and a log entry there
- Hypothesis: (first guess, wrong) path casing (`d--` vs `D--`). Fixing the casing left the denials in place. Confirmed cause: the workspace was also the `--plugin-dir`, and Claude Code refuses edits inside a loaded plugin's folder. With a separate plugin copy the pilot had 0 denials, and the only denials left were runs trying to edit the plugin copy itself (a skill logging a lesson to its LEARNINGS.md), which is the protection working. A headless run inherits the user's home (memory, CLAUDE.md, installed plugins), so a baseline is not blind to the unit when the user's memory names it
- Rule: load the plugin from a copy outside the run's workspace, and check a pilot run's `permission_denials` in the result event before launching the batch; count only denials inside the workspace against a run. After a batch, `git status` every repository the unit's name could lead to. Record in TESTS.md that headless baselines ran with the user's home, not a clean one (`claude plugin eval` is the harness with a throwaway home). The auto-mode classifier refuses `--permission-mode bypassPermissions` for such runs, and refused relaunching them until the owner said to; ask first. Working harness: threewright evals/headless/ (run.py, grade.py)
- Evidence: threewright evals/results/headless-latest.md (69 runs, threewright:T-20260926-3); the stray files were removed from the threewright repository by hand
- Scope: skill (evergreen-test; TESTING.md §6)
- Status: retired 2026-10-11 · merged: L-025 in the consolidation pass C-20261011-2 (both: a headless run shares the session's files and home)

### L-014 · 2026-09-03 · The synced mirror must carry what the recipient installs, not just what the trunk merges
- Trigger: the 0.4.0 bundle mirrored to `the synced Drive outbox folder\` held only UPDATE.md, changes.patch and manifest.json; the archive and install prompt stayed in the store, so the agent about to attach from Drive had the digest and no plugin. The mirror is exactly the route used when no transport works, which on this machine is every time
- Hypothesis: the mirror was written when a bundle was only a merge input; attaching the whole plugin came later (L-012) and the copy list was never revisited
- Rule: whatever `compose` attaches goes into the mirror as well; the mirror is a complete send, not a subset. When adding an attachment to an update email, check `copy_to_outbox_mirror` in the same edit
- Evidence: C-20260903-5
- Scope: plugin
- Status: retired 2026-10-14 · enforced by `evergreen_sync.copy_to_outbox_mirror`, which mirrors every composed attachment, since C-20260903-5 (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-03

### L-013 · 2026-09-03 · A mail connector carries attachments as base64 through the model; prefer the Drive picker, and split anything a connector sends
- Trigger: 2026-09-03, the 0.2.0 archive through Claude Code's Gmail MCP: the 150 KB mail zip is about 200 KB of base64, too much for one tool call, so only `plugin.json` and `INSTALL.txt` went. 2026-09-10 (merged from L-018), bundle 20260909-2229 through the Cowork Gmail connector: the 91 KB `changes.patch` became 121,352 base64 characters and the send died with "Output token limit hit" before any message went out; Claude in Chrome with "Insert files using Drive" then attached the patch and the 235 KB mail archive in one message
- Hypothesis: connector attachments are tool-call arguments at about one token per base64 character, so the ceiling is the per-call output budget of the model writing the call, not Gmail's 25 MB or the context; 24 KB pieces (about 33k characters) are marginal
- Rule: when a browser signed into the mailbox is available, attach the mirrored bundle files through the Drive picker in one message, then `notify --mark-sent <bundle> --via chrome-gmail`; use a connector only when every attachment is under ~16 KB raw (`pack --mail --split 16`, `changes.patch` cut the same way, one piece per message in one thread, each read from disk, the base64 prep done by the agent that sends); never base64 a whole archive or patch in one call; prefer the script's own transports (smtp, graph, outlook) when one is set up
- Evidence: C-20260903-4, C-20260913-1; evergreen-notify SKILL.md Step 3; evergreen-pack SKILL.md (Email); the Chrome send recorded in `EVERGREEN_HOME/notify.json` (via chrome-gmail)
- Scope: plugin (evergreen-notify Step 3, evergreen-pack)
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-09-10

## Promoted

### L-031 · 2026-10-01 · Value cases fail an A/B in ways no run reports; lint them before paying (`lint-cases-before-paid-runs`)
- Trigger: writing result-graded cases for obsidian-notes on 2026-10-01 hit five authoring traps, each of which would have spent runs measuring nothing: the outcome kind's default tools (Read, Glob, Grep, Write, 12 turns) cannot edit a file or run the skill's script, yet the case asked for a conversion; `redundant: true`, used to keep an answer-only case out of default runs, means "passed without the skill", so the static read reported mode 2 "already known" from a case never run; a file evidence `check` runs only when its `path` exists, so a checker that accepts README.md or INDEX.md behind `path: notes/INDEX.md` would fail a right answer; `regex on the answer:` was graded only in cases without `evidence`, forcing a second case with the same prompt; and a heredoc halved the regex backslashes, leaving an `evals.json` that did not parse, which `worth` read as "0 value cases" without saying why
- Hypothesis: the case format grew for `claude plugin eval` and the tester agent, and `--ab` reads some fields differently; nothing checked a suite against the runner before the money was spent
- Rule: run `worth --lite` until its case lint is clean, and `--heavy` refuses until it is; prove a checker on a hand-made correct copy, the skill's own output and the untouched fixture before any run; point a check's `path` at a file the fixture already has; give an outcome case that changes files `tools` and `max_turns`; never use `redundant` to hide a case. `--ab` now grades answer regexes together with the evidence and fills `<fixture>`-style placeholders from the case's `files`
- Evidence: `evergreen_worth.case_lint`, `evergreen_ab.case_prompt` and `grade_case`, tests `test_case_lint_finds_what_would_waste_an_ab` and `test_ab_harness_lessons_from_the_obsidian_notes_run`; obsidian-notes evals action-3 and outcome-2 with `evals/check_vault.py` (Ai/skill-worth-study/runs/obsidian-notes, owner's study folder)
- Scope: plugin (TESTING.md §8; evergreen-worth, evergreen-test)
- Status: retired 2026-10-14 · merged into L-030 in the consolidation pass C-20261014-4 · helpful 1 · harmful 0 · last_confirmed 2026-10-01

### L-030 · 2026-10-01 · An A/B run can measure its own harness; prove the checker and read the init event before trusting a number (`ab-paths-absolute-check-init`)
- Trigger: obsidian-notes on 2026-10-01. `worth skills/obsidian-notes --ab` with a relative path spent $1.67 on 6 runs that measured the harness: `--plugin-dir .` named each run folder, the with arm never loaded the skill, its writes were refused as sensitive plugin files, and a relative checker path graded three correct baseline vaults 0 of 3, which the report turned into mode 4 "worse at 1.39x the cost". Writing the result-graded cases the same day hit five more traps that would each have spent runs measuring nothing (merged from L-031): outcome cases whose default tools cannot edit a file, `redundant: true` hiding a case and reporting mode 2, a `check` behind a `path` a right answer may never write, answer regexes ignored in cases with `evidence`, and an `evals.json` broken by halved heredoc backslashes that `worth` read as "0 value cases"
- Hypothesis: the runner was tested from inside the skill folder, where relative and absolute paths coincide, and the case format grew for `claude plugin eval` and the tester agent while `--ab` read some fields differently; nothing checked a suite or an arm's loaded skills before the money was spent
- Rule: the harness now resolves paths, classes setup faults as `environment` and lints cases (`worth --lite`; `--heavy` refuses until the lint is clean). What stays with the agent: prove each checker on a hand-made correct copy, the skill's own output and the untouched fixture before any paid run; before trusting an arm at 0 percent, re-run its checker by hand on one kept `workdir`; no mode 3 or 4 when both arms fail everything
- Evidence: C-20261001-1; `evergreen_ab.run_ab`, `localize`, `environment_fault`, `case_prompt`, `grade_case`; `evergreen_worth.case_lint`, `failure_modes`; tests `test_case_lint_finds_what_would_waste_an_ab` and `test_ab_harness_lessons_from_the_obsidian_notes_run`; TESTING.md §8; the re-run on the fixed harness fired the skill in every with-arm run
- Scope: plugin (TESTING.md §8; evergreen-worth, evergreen-test)
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-10-01

### L-029 · 2026-09-30 · A baseline note in evals.json is usually a prediction, not a run (`baseline-note-is-not-a-run`)
- Trigger: the skill worth study of 2026-09-30 read the value cases of 47 skills in 13 repositories; most `baseline` fields said "expected, not yet run", "filled by the first run" or an undated "without the skill a fresh session ...", and only package-modernize, wikiwright, everwrite, everlast, readwright and a few unity-agent and threewright cases had a dated run behind them. Many of the gains that were measured rested on a grader that requires the skill's own script (`cw.py`, `rw.py`, `tells.py`, `everlast.py`), which a baseline cannot pass whatever it produces
- Hypothesis: writing the expected baseline is cheap and feels like evidence, so it stands in for the run; and a process grader proves the route, not a better result
- Rule: count a baseline only when it is dated and says what the run did; treat undated predictions as never run; report value cases graded only on the unit's own scripts separately, and add at least one case graded on the result before calling a gain real
- Evidence: Ai/skill-worth-study/raw/prior-ab-evidence.md (owner's study folder); `evergreen_worth.baseline_status`, `process_only` and `evidence_gaps` with tests in `WorthUseful`. 2026-10-01: `process_only` treated every evidence leaf as an alternative, so obsidian-notes action-1 (a `vault_lint.py` trace `and` a file) counted as result-graded though no baseline can pass it; it now reads `and`, `all` and sequence steps as required and only `or` and `any` as alternatives. Same day: a dated partial pass ("without the skill 4 of 5 passed") read as a full pass and showed mode 2 "already known"; the first "N of M passed" now decides (C-20261001-2)
- Scope: plugin (TESTING.md §8; evergreen-worth, evergreen-test)
- Status: retired 2026-10-14 · the rule lives in evergreen-test SKILL.md Step 3 (a baseline is a dated run, never a prediction) and is enforced by `evergreen_worth.baseline_status`, `process_only` and `evidence_gaps` (C-20261001-2) (consolidation pass C-20261014-4) · helpful 2 · harmful 0 · last_confirmed 2026-10-01

### L-028 · 2026-09-30 · The plugin cache holds disabled plugins and old versions; overlap peers must come from enabled installs (`peers-from-enabled-plugins`)
- Trigger: `worth` warned that everscout-engage's description was close to `scout-ask`, a skill of a plugin that was installed but disabled; the peer glob read every folder under `plugins/cache`, every cached version included
- Hypothesis: the cache is a download store, not the listing; only `installed_plugins.json` entries enabled in `settings.json` reach the model
- Rule: build the peer set from enabled installs (`enabled_plugins()`), and fall back to the cache only when there is no registry
- Evidence: the false CHECK disappeared from the 47-skill triage after the change; test `test_peers_come_from_enabled_plugins_only`
- Scope: plugin (`evergreen_worth.peer_skill_files`)
- Status: retired 2026-10-14 · enforced by `evergreen_worth.enabled_plugins` and `peer_skill_files`, test `test_peers_come_from_enabled_plugins_only` (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-30

### L-027 · 2026-09-30 · `--setting-sources project` drops user skills, plugins and auto memory but still loads the user's CLAUDE.md; `--bare` needs an API key (`headless-arms-share-user-claude-md`)
- Trigger: a three-line probe from an empty temp folder (Claude Code 2.1.281, haiku): with `--setting-sources project` the skill listing held only built-ins and the model saw the user's global CLAUDE.md rule; with `--disable-slash-commands` the listing was empty; `--bare` answered "Not logged in" on an OAuth login
- Hypothesis: setting sources govern settings files, not CLAUDE.md discovery; `--bare` skips discovery but also OAuth
- Correction 2026-12-22: `--setting-sources project` does drop `~/.claude/CLAUDE.md` as user memory. It came back as a project file, because the temp folder on Windows lies under the home folder and Claude Code reads every folder above the run. The runs now exclude those files (scripts/evergreen_ab.py, `ancestor_excludes`); harvest harness-eval
- Rule: run both A/B arms with `--setting-sources project` and record that the user's CLAUDE.md loads in both (fair, not blind); offer `--blind` (`--bare`) only when ANTHROPIC_API_KEY is set; never copy credentials into a temp config folder to get isolation
- Evidence: the probe outputs in this session; `evergreen_ab.isolation_args` and the `isolation` field of aggregate-result.json
- Scope: plugin (TESTING.md §6, §8; `scripts/evergreen_ab.py`)
- Status: retired 2026-10-14 · enforced by `evergreen_ab.isolation_args` (`--setting-sources project`, `--blind` only with an API key) and stated in TESTING.md §6 (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-30

### L-026 · 2026-09-30 · A `claude -p` child started from an IDE session logs the IDE's entrypoint; the temp working folder is what marks a test run (`headless-runs-log-ide-entrypoint`)
- Trigger: transcript usage counted 69 interactive wikiwright invocations; 61 were eval suites run with `claude -p` in `%TEMP%\ww9-suite-*` folders, every one logged with `entrypoint: claude-vscode` because the child inherits it from the VS Code session that started the suite
- Hypothesis: the entrypoint names the launcher's environment, not how the session is driven
- Rule: classify a session as headless when its entrypoint starts with `sdk` or its working folder is under the temp directory; harnesses should also pass `--no-session-persistence` so their runs leave no transcript to count
- Evidence: Ai/skill-worth-study/raw/usage-split-60d.json against the entrypoint-only count; test `test_transcript_uses_split_interactive_subagent_and_headless`
- Scope: plugin (`evergreen_worth.transcript_uses`)
- Status: retired 2026-10-14 · enforced by `evergreen_worth.transcript_uses` and stated in TESTING.md §8, test `test_transcript_uses_split_interactive_subagent_and_headless` (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-30

### L-024 · 2026-09-23 · Any plugin-kind unit took over the registry's `plugin_root`
- Trigger: after a refresh of another plugin unit (`kind: plugin`) and the everlast release's `checked` runs on 2026-09-23, `registry.json` named that other plugin's folder as `plugin_root`, so pointer-mode units that follow MAINTENANCE.md's "Finding the plugin" looked for the protocol in the wrong folder
- Hypothesis: `register` treated `kind: plugin` as "this is the evergreen plugin", but every plugin that is itself an evergreen unit has that kind
- Rule: only a folder that holds `scripts/evergreen.py` and `protocol/PROTOCOL.md` may become `plugin_root`; after refreshing any plugin unit on an older version, check `plugin_root` in `registry.json`
- Evidence: the registry on the owner's machine pointed at the other plugin after its refresh; fixed in C-20260923-16 with a test
- Scope: global
- Status: retired 2026-10-14 · enforced by `register` since C-20260923-16 (only the folder with scripts/evergreen.py and protocol/PROTOCOL.md becomes `plugin_root`), test `test_register_sets_plugin_root_only_for_the_evergreen_plugin` (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-23

### L-021 · 2026-09-22 · Anchor a new log entry on the newest real heading, never on the first `### C-`
- Trigger: 2026-09-22, an everlast-capture CHANGELOG.md had a C- heading pasted into the middle of its `Entry shape:` line, the rest of that line stranded lower down as a fake `### C-YYYYMMDD-n` heading, and the entries out of order
- Hypothesis: every companion's header quotes the entry template (`Entry shape: `### C-YYYYMMDD-n · ...``), so an insert before the first `### C-` (or `### R-`, `### L-`, `### T-`) text lands inside that line
- Rule: insert before the full heading of the current newest entry (`### C-20260918-1 ·`), or before the first line that starts with `### C-` outside the header; afterwards list the file's `### ` headings and the `Entry shape` line and check the order and that the template is intact
- Evidence: the repaired everlast-capture CHANGELOG.md (2026-09-22); every evergreen companion template has the same header
- Scope: global
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-09-22

### L-020 · 2026-09-17 · Files written on Windows come out CRLF unless written as bytes, and `* -text` ships them everywhere
- Trigger: 2026-09-17, the privacy scrub for the public repository found `scripts/evergreen-hook.sh` and 40 other files with CRLF; under `sh` on macOS or Linux all three hooks would have died at the first `case` line, unseen because Git Bash strips the `\r`. 2026-09-23: the scripts' own `Path.write_text` rewrote evergreen.json and new companions as CRLF on every `checked`, `bump`, `tested` and `init` on Windows
- Hypothesis: Windows editors and Python's text mode write CRLF by default; `* -text` (needed so pack manifests and patches hash the bytes on disk) means git never normalises, so whatever was written is what every clone gets
- Rule: keep every committed text file LF (`*.sh text eol=lf` on top of `* -text`); scripts write bytes (`write_lf`, since `Path.write_text(newline=)` is Python 3.10+), and an agent on Windows edits with the Edit tool or writes bytes, then checks for `\r`; an evergreen.json that is already CRLF keeps its endings (`save_state`); CI on a second operating system is the proof
- Evidence: C-20260917-2, C-20260923-13, C-20261014-1; tests `test_sh_hook_is_lf_everywhere` and `test_state_and_scaffold_files_are_written_lf`
- Scope: global
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-09-23

### L-012 · 2026-09-03 · An update email must be installable with one pasted prompt and one folder path
- Trigger: the owner (2026-09-03): "I didn't install the one at work because it had a lot of instructions"; the 0.2.0 update email listed six manual steps and pointed to the README
- Hypothesis: on a second machine the recipient is a person with an agent, not a reader; anything longer than "save these, paste this, give it the folder" is deferred and then forgotten
- Rule: every archive and every update email carries `INSTALL-PROMPT.txt` with exactly one placeholder (the folder the attachments were saved to); the agent does the joining, unzipping, marketplace, install, verification, and first audit. Install steps live in `templates/INSTALL-PROMPT.txt` only; README §Install describes the same flow for humans and keeps the by-hand route second
- Evidence: C-20260903-4
- Scope: plugin
- Status: retired 2026-10-14 · the rule lives in templates/INSTALL-PROMPT.txt and evergreen-pack SKILL.md (one placeholder, edit the template only), since C-20260903-4 (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-03

### L-010 · 2026-09-03 · Session-end hooks are too short to send mail; hand off to a detached process
- Trigger: designing the SessionEnd trigger (2026-09-03); the hooks reference says SessionEnd hooks share a 1.5 s budget, and Codex's SessionEnd is 1 to 3 s and always synchronous; an SMTP or Graph send takes longer than that
- Hypothesis: end-of-session hooks exist for cleanup notes, not for network work, and every agent that has one keeps it short so exits stay snappy
- Rule: a hook never does the work; it runs `notify --if-changed --detach`, which returns in milliseconds and leaves a `DETACHED_PROCESS` (Windows) or new-session (POSIX) child logging to `EVERGREEN_HOME/notify.log`; the same holds for Copilot and Codex hooks
- Evidence: R-20260903-1, R-20260903-4; C-20260903-1
- Scope: skill
- Status: retired 2026-10-14 · the hooks call `notify --if-changed --from-hook --detach` (scripts/evergreen-hook.sh, scripts/evergreen-hook.ps1) and PROTOCOL.md §10 (Publish) states the rule (consolidation pass C-20261014-4) · helpful 0 · harmful 0 · last_confirmed 2026-09-03

### L-003 · 2026-09-01 · Paths inside a skill are relative to the file, but commands run from the user's project
- Trigger: independent review found every `python ../../scripts/evergreen.py` in the six skills would fail with "No such file" because the shell's cwd is the project, not the skill folder
- Hypothesis: markdown links and shell commands look alike in a SKILL.md, so the relative-link habit leaked into commands
- Rule: commands in skills use an absolute path built from the plugin root (`${CLAUDE_SKILL_DIR}/../..` in Claude Code, resolved from the skill's path elsewhere); markdown links may stay relative
- Evidence: C-20260901-3
- Scope: skill
- Status: retired 2026-10-14 · the rule lives in PROTOCOL.md §4 step 7 (absolute path from `${CLAUDE_SKILL_DIR}/../..`) and every shipped skill follows it (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-01

### L-002 · 2026-09-01 · Installed plugin copies are not the place to write state
- Trigger: while designing the Cowork install path, noted that Cowork copies plugins into its data folder and marks `save_skill` skills read-only; a refresh that wrote there would be lost on reinstall
- Hypothesis: install stores are caches; only the source folder persists across reinstalls
- Rule: every unit's `evergreen.json` carries `source`; Step 0 writes to `source` when the running copy differs from it, and the audit reports "reinstall needed" when the main file changed
- Evidence: PROTOCOL.md §3, PORTABILITY.md "Installed copies are read-only"; not yet confirmed by a live reinstall cycle
- Scope: skill
- Status: retired 2026-10-14 · the rule lives in PROTOCOL.md §3 (edits go to `source`, the audit flags "reinstall needed") and PORTABILITY.md "Installed copies are read-only" (consolidation pass C-20261014-4) · helpful 0 · harmful 0 · last_confirmed 2026-09-01

### L-001 · 2026-09-01 · Entry IDs must be dash-free dates or the link checker cannot see them
- Trigger: first scaffold test produced `R-2026-09-01-1` from a `{{DATE}}` placeholder; `evergreen.py links` reported the ID as referenced but never defined
- Hypothesis: the ID grammar (`R-YYYYMMDD-n`) was chosen for regex simplicity but the templates reused the human date placeholder
- Rule: IDs always use `{{DATEID}}` (YYYYMMDD) in templates and `YYYYMMDD` when written by hand; the human-readable date goes after the ID on the same title line
- Evidence: C-20260901-2
- Scope: skill
- Status: retired 2026-10-14 · the templates write IDs with `{{DATEID}}` (templates/CHANGELOG.md.template and siblings) and PROTOCOL.md §2 defines the dash-free grammar (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-01

### L-022 · 2026-09-23 · Parse `git status --porcelain` by its columns; the shared `git()` helper strips the first line's leading space
- Trigger: a publish commit on 2026-09-22 listed "Other files: - EARNINGS.md": `evergreen.py`'s `git()` returns stripped output, which removed the leading space of the first porcelain line (" M LEARNINGS.md"), and `changed_paths` cut a fixed three characters, so the first changed path lost its first letter in every commit message whose first change was an unstaged modification
- Hypothesis: stripping is right for one-line answers (a sha, a branch name) and wrong for column formats, where leading whitespace is data; it stayed unseen because only the commit body lists the paths, while `git add -A` staged the files correctly
- Rule: parse porcelain lines with a pattern over the status columns (`^([ MTADRCU?!]{1,2}) (.+)$`), never with a fixed slice of stripped output; keep the test that edits LEARNINGS.md first and checks the path comes back whole
- Evidence: C-20260923-11; test `GitTransport.test_changed_paths_keep_the_first_path_whole`
- Scope: skill
- Status: retired 2026-10-14 · enforced by the porcelain parser in evergreen_sync.py since C-20260923-11, test `GitTransport.test_changed_paths_keep_the_first_path_whole` (consolidation pass C-20261014-4) · helpful 0 · harmful 0 · last_confirmed 2026-09-23

### L-015 · 2026-09-04 · A skill that says it did the thing is not evidence the thing happened; the protocol had no way to notice
- Trigger: the owner (2026-09-04): "I had one skill that was meant to delegate to another machine but it never did that"; the skill's runs read as successful delegations, and nothing in the paradigm (refresh, learnings, audit) would ever have flagged it, because all three read files and none run the skill
- Hypothesis: the paradigm treated "current" as "good"; a skill's main file can be right about the world and still be a narration, and the transcript of a narration is indistinguishable from the transcript of the action. Fake verification is the most reported agent hallucination in 2026 (R-20260904-4), so this was a class of failure, not one bad skill
- Rule: every skill carries an action case whose evidence is outside the transcript (a tool call in the trace, a file, a marker, a remote record); the core action step of a skill names the evidence it leaves and confirms it before reporting done; a failure report from a user goes to `evergreen-tune`, which reproduces in a fresh context and grades on evidence, never on the reply; run the suite after any edit to a skill
- Evidence: C-20260904-1; PROTOCOL §1 principle 5; TESTING.md §2
- Scope: skill
- Status: retired 2026-10-14 · the rule lives in PROTOCOL.md §1 principle 5 and §11 and TESTING.md §2, since C-20260904-1 (consolidation pass C-20261014-4) · helpful 0 · harmful 0 · last_confirmed 2026-09-04

### L-009 · 2026-09-03 · A condensed protocol copy in every skill is a fan-out cost at each protocol change
- Trigger: the owner, while asking for the self-update email (2026-09-03): "when the evergreen is updated, most skills won't have to change ... They could point to the main install of the evergreen plugin"; at that point every converted skill carried a full MAINTENANCE.md copy of the protocol, so PROTOCOL §10 would have meant editing each one
- Hypothesis: the standalone mode was designed for portability to plugin-less machines and then used as the default everywhere, including machines that always have the plugin
- Rule: default to pointer mode (`protocol: "plugin"`, short MAINTENANCE.md that says where to look) for units outside the plugin; reserve the full copy for units that will travel without the plugin; keep the pointer file's fallback to the rules that never change (Step 0, hand rule)
- Evidence: C-20260903-2
- Scope: skill
- Status: retired 2026-10-14 · the rule lives in PROTOCOL.md §10 (pointer mode for units outside the plugin) and evergreen-convert SKILL.md (Mode), since C-20260903-2 (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-03

### L-011 · 2026-09-03 · A merge input is hostile data: validate every path and fence off the config before anything is written
- Trigger: the 0.2.0 review fed `merge` a patch with `a/../pwned.txt`, `.git/hooks/post-checkout` and a hunk that changed `notify.to`; all three landed, and the merge skill tells agents to pull `[evergreen] update from` mails from Gmail, which anyone can send
- Hypothesis: the merge was written for the happy path (bundles the plugin itself built) and the email route widened the input set without widening the checks
- Rule: anything that reaches `merge` is untrusted; refuse paths outside the tree, `..`, `.git`; never apply patches to `evergreen.config.json`; gate code directories behind `--allow-code`; check the sender before merging mail; keep a hostile-patch test in the suite
- Evidence: C-20260903-3; test `Sync.test_hostile_patch_cannot_escape_or_change_config_or_code`
- Scope: skill
- Status: retired 2026-10-14 · enforced by `merge` since C-20260903-3, test `Sync.test_hostile_patch_cannot_escape_or_change_config_or_code` (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-03

### L-004 · 2026-09-01 · A shipped config with a Windows path silently misbehaves on other hosts
- Trigger: `evergreen.config.json` held `D:\Evergreen`; on Linux `Path()` treated it as a relative directory and `init` would have created a folder literally named `D:\Evergreen` inside the mounted project
- Hypothesis: the plugin was written on one machine and the config was tested only there; portability was asserted, not exercised
- Rule: machine-specific config is keyed by `os.name` (or overridden by `EVERGREEN_HOME`), and a drive-letter path is rejected on non-Windows hosts with a fallback to `~/.evergreen`; run the test suite in a non-Windows sandbox before packaging
- Evidence: C-20260901-3; test `Home.test_windows_path_ignored_on_posix`
- Scope: skill
- Status: retired 2026-10-14 · enforced in code since C-20260901-3 (drive-letter homes ignored off Windows), test `Home.test_windows_path_ignored_on_posix` (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-01

### L-007 · 2026-09-02 · Gmail refuses a zip that contains .ps1 files
- Trigger: the owner could not send evergreen-0.1.1.zip through Gmail; the archive carries `scripts/pack.ps1` and `scripts/evergreen-hook.ps1`
- Hypothesis: Gmail's blocked-attachment list includes `.ps1` (and .bat, .cmd, .exe, .js, .vbs, .msi, .jar and more) and it scans inside zip, tar, and gz archives; renaming the zip does not help because the scan is by content
- Rule: for email use `pack --mail`, which stores blocked types as `name.ext.txt` and ships `unmail` instructions; keep the normal zip for Drive links and local transfer; never add a blocked type to the plugin without checking `MAIL_BLOCKED`
- Evidence: C-20260902-2; https://support.google.com/mail/answer/6590
- Scope: skill
- Status: retired 2026-10-14 · enforced by `pack --mail` and `MAIL_BLOCKED` in evergreen.py; evergreen-pack SKILL.md §Email says when to use it (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-02

### L-006 · 2026-09-02 · Cowork's plugin validator rejects angle brackets in a skill description
- Trigger: "Save plugin" on evergreen.plugin failed with "Skill 'skills/evergreen-pack': SKILL.md description cannot contain XML tags (x2)"; the description said `evergreen-<version>.zip`
- Hypothesis: the validator scans the frontmatter description for anything shaped like `<tag>` and treats a placeholder as markup; skill bodies are not checked the same way
- Rule: no `<...>` placeholders in any skill or agent frontmatter description; write "a versioned zip" or spell the value out. `evergreen.py lint` now flags this so it is caught before packing
- Evidence: C-20260902-1
- Scope: skill
- Status: retired 2026-10-14 · enforced by `evergreen.py lint`, which flags an angle-bracket placeholder in any frontmatter description (consolidation pass C-20261014-4) · helpful 1 · harmful 0 · last_confirmed 2026-09-02
