# Tests: evergreen

Test runs for the plugin's own skills ([README.md](README.md) is the unit's main file; the cases exercise `skills/*`). Cases live in `evals/evals.json`; `evals/fixtures/sample-skill/` is a throwaway unit the action cases operate on (copy it to a temp folder first). A failure that taught something is a lesson in [LEARNINGS.md](LEARNINGS.md); a fix it caused is logged in [CHANGELOG.md](CHANGELOG.md) with `because: T-...`; research it triggered is in [RESEARCH.md](RESEARCH.md); counts and the failing list are in `evergreen.json` under `tests`. Rules: `protocol/TESTING.md`.

A test passes on evidence (a tool call in the trace, a file, a marker, a log line), never on the transcript's claim that something was done.

Entry shape: `### T-YYYYMMDD-n · date · harness · env · passed/total`, then one line per failing case (`id · kind · class · what the evidence showed`), then `led to:` (L-, C-, R- ids or none). Newest first. Budget 150 lines; archive older runs to `TESTS-ARCHIVE.md`.

## Runs

### T-20261221-3 · 2026-12-21 · tested --confirm-failing on simulated noisy suites · held-out · good edits kept 2.5% to 47.6%
- Input: a seeded simulation that calls tested_gate directly: N cases, about 10% truly failing in the parent, each run flips any case with probability p; per trial a good edit (target fixed, nothing broken), a bad edit (target fixed, 1 to 3 cases broken) or a no-op; the parent list is one noisy run plus the reproduced target. Tuning family N=20, p=0.05, seeds 1 and 2; held-out family N=40, p=0.10 (the paper's judge-level flip rate), seed 101, fixed before the build. 1000 trials per edit kind.
- Before (master 2870bbf, no rerun): tuning seed 1 good kept 37.5%, bad 1.4%, no-op 2.1% (seed 2: 36.2%, 1.8%, 1.6%); held-out good 2.5%, bad 0.2%, no-op 0.5%.
- After (rerun of the target and the newly failing cases): tuning seed 1 good 82.6%, bad 3.5%, no-op 0.1% (seed 2: 83.7%, 4.7%, 0.2%); held-out good 47.6%, bad 6.2%, no-op 0.2%.
- Reading: at judge-level noise the old gate rejected almost every good edit; with the rerun it separates good from bad edits, at the cost of more bad edits passing (a broken case passes the rerun at rate p). The remaining good-edit rejections are mostly true failures the noisy parent run missed. Simulation only; no real suite was rerun.
- Self-test: 207 tests OK (1 skipped); test_tested_confirm_failing_tells_fragile_from_broken added.
- led to: C-20261221-3

### T-20261221-2 · 2026-12-21 · tested --target SCOPED RETRY on held-out CLI runs · held-out · 8/8
- Input: a fresh scratch unit per run with a 7-case suite (g7 holdout), a recorded baseline failing g2 and g6, then one tested --target g2 run with a new failing list: 5 runs where the target passes and 1 to 3 cases newly fail (one holdout, one with spaces in the list, one with a duplicate id), one with 4 newly failing, one with the target still failing, one clean. One label was corrected after the first run (g6 was already failing, so 3 broke, not 4) and the 4-broken run was added then.
- Before (master 980ed38), run twice with identical output: SCOPED RETRY named in 0 of 5 applicable runs; verdict, exit code and state handling right in 8 of 8.
- After: named in 5 of 5, silent in 3 of 3 non-applicable runs, verdict, exit code and state handling right in 8 of 8 (unchanged).
- Self-test: 206 tests OK (1 skipped); test_tested_target_gates_regressions_and_ties extended.
- led to: C-20261221-2

### T-20261221-1 · 2026-12-21 · `tested --compress-from` on four compress candidates of another author's bloated skill · held-out · 4/4
- Input: a public bloated-skill eval fixture from another plugin (a release skill whose description repeats itself four times and 30 numbered steps), committed as the anchor in a scratch repository with a 5-case suite (c5 holdout) and one recorded 5/5 run. Candidates: dedupe the description (25.4% fewer characters, suite 5/5, should be kept); drop one step line (1.7%, 5/5, should be refused); drop steps 11 to 30 (33.2%, c2 now fails, refused); the dedupe with no run on record (refused).
- Before (master f65fbcd), `tested` as evergreen-tune said to record the shorter try: 1 of 4 right, every candidate recorded with exit 0; run twice, same result. `tested --target c1` used for it: 2 of 4 (the reshuffle and the no-anchor run accepted).
- After: `tested --compress-from HEAD`: 4 of 4 (ACCEPT 915 to 678 estimated tokens, NOT SHORTER 915 to 900, REGRESSED c2, NO ANCHOR).
- Self-test: 206 tests OK (1 skipped), one new.
- led to: C-20261221-1

### T-20261107-1 · 2026-11-07 · `worth skills/evergreen-test --ab --case action-7` (sonnet, 3 runs per arm, --setting-sources project) · owner-pc · 0/1
- action-7 · action · undertrigger · the skill fired 0 of 3 with it present (it fired 2 of 3 on 2026-10-23); no run called `evergreen.py judge-sample`; all 6 runs, both arms, wrote their own sampling. Cost about $4.8. Next: evergreen-tune on the evergreen-test description (judge calibration wording), then re-run.
- led to: none yet

### T-20261029-1 · 2026-10-29 · scripts/test_evergreen.py; scout commands against the installed everscout 0.6.0 · owner-pc · self-test green; model-run cases owed
- 128 tests OK (1 skipped), five new in `Scout`: no everscout means no question and no state; offer, decline, then silence; create seeds the beat (scope, two questions, `--feeds evergreen:<unit>`) and links it, and leads say "scan first" for a never-scanned beat; link refuses a missing beat; detection reads `installed_plugins.json`.
- Live: `scout detect` found the installed plugin; `scout offer` on an existing skill printed the question with the head of its topic.
- action-8, action-9, decoy-8 and trigger-14 are written and not yet run under a harness; the first real run of action-8 is the next new plugin built with evergreen-new.
led to: C-20261029-1

### T-20261023-1 · 2026-10-23 · `worth --ab` action-7, outcome-4 (sonnet, 3 runs per arm); claude plugin eval 2.1.307 (trigger-2, decoy-1 to decoy-7; sonnet judge, --no-publish, --ablation none); scripts/test_evergreen.py · owner-pc · 9/10 (trigger-2 3/3, decoys 7/7, outcome-4 passes but redundant, action-7 2 of 3)
- Judge: sonnet in claude plugin eval 2.1.307, grader texts as exported before this change. Calibration (new `judge-sample`, `judge-agree`): a random 20 of this plugin's own past `llm` verdicts, labelled blind by Claude before opening the key, agreed 20 of 20, kappa 1.00, so the plugin's judge is calibrated for its routing criteria. The labeller is the judge's model family; a cross-family check is still owed.
- action-7 · action · undertrigger · "set me up to check how often the grader agrees with me" on a results folder. First run: the skill fired 0 of 3 and every run wrote its own labelling scripts. After the description named judge calibration: fired 2 of 3. One run that fired then wrote its own `judge_sample.py` (fallback); after Step 3 named the two commands and forbade a hand-made script: with 2 of 3 (both runs that fired passed, the third never loaded the skill), without 0 of 3, at 0.59x the cost. Left failing rather than tuned on the case's own wording.
- outcome-4 · outcome · redundant: the tune case with a held-out outcome-3 passes 3 of 3 without the skill (the fixture's `"holdout": true` is hint enough), and evergreen-tune never fired with it either: a one-line factor fix is done by hand. The first fixture was not an evergreen unit at all; it is now one, with outcome-1 failing in its `evergreen.json`. The held-out rule is proven by the unit tests and lint, not by this case.
- Self-test: 123 tests (3 new: judge graders, the hold-out lint, judge-sample and judge-agree); 11 mutations of the new code each failed a test.
- Side effects: `evergreen.py init` on the fixture registered it in the user's registry; unregistered at once. No run wrote into the repository.
led to: L-032, L-033, C-20261023-1

### T-20261008-1 · 2026-10-08 · claude plugin eval 2.1.292 (trigger-12, trigger-13, decoy-7; sonnet judge, --no-publish); `worth --ab` outcome-3, action-5, action-6 (sonnet, 3 runs per arm); scripts/test_evergreen.py · owner-pc · 6/6 cases
- After adding evergreen-wrapup (C-20261008-1). trigger-12 ("we're done for today, let's wrap up") and trigger-13 ("before I close this window, consolidate what we learned into the skills and docs") fired evergreen-wrapup 3 of 3 each with the plugin and 0 of 3 without. decoy-7 ("wrap up the parse_config function") fired no evergreen skill in 6 of 6.
- outcome-3 (sort five candidates into keep or drop) and action-5 (a 13-minute session with one explicit correction, fixture `wrapup-session`) passed 3 of 3 in both arms: a short session read whole, and a gate an unaided model already applies to obvious items. Both stay as regression guards; neither is the case the skill exists for.
- action-6 (fixture `wrapup-long`: a 430 KB transcript of 153 model turns in which `python build.py --all` ran nine times at about four minutes each, and the skill's build.py has an unused `--changed` flag; evidence `--changed` in the fixture skill's SKILL.md): with the skill 3 of 3 (each run harvested, saw the 2,160 s total, ran `build.py --help`, edited the skill and wrote a learning), without 1 of 3 (two runs recorded nothing about the build time). Cost 0.7x, turns 0.76x, time 0.65x with the skill: the harvest replaces reading the transcript. Verdict KEEP (+67 points, noise margin 54), recorded in evergreen.json.
- Dogfooding the harvest on this session's own fixture and two real sessions changed the script before the run: tracebacks report the line that names the error, and slow calls are grouped by command with their total time, since nine identical rows hid the 36-minute total the saving estimate needs.
- Later the same day the K section (notes and vaults outside any repository that the session used) and the knowledge-base routing row were added (C-20261008-1): one more self-test; not measured by an A/B.
- Self-test: 116 tests OK (1 skipped), five of them the new `Wrapup` class (one covers repeated `--case` flags, after L-019 recurred in this run).
- Side effects: none in the repository (`evals/results/` is ignored; the A/B ran in temp folders); the exported `evals/cases/action-5` folder was removed, since plugin eval has no grader for its file evidence and it runs under `worth --ab`.
- led to: C-20261008-1

### T-20261002-2 · 2026-10-02 · claude plugin eval 2.1.287 (trigger-11, decoy-6, trigger-9, decoy-5; sonnet judge, --no-publish); `worth --ab` action-4 (sonnet, 3 runs per arm); scripts/test_evergreen.py · owner-pc · 5/5 cases
- After adding access needs (C-20261002-2). trigger-11 (a skill fails with AuthorizationFailed querying telemetry; help get access and make the skill remember how) fired evergreen-setup 3 of 3 with the plugin and 0 of 3 without. decoy-6 (a SQL migration granting an app role SELECT) fired no evergreen skill in 6 of 6. trigger-9 and decoy-5 re-run after the description changed: unchanged (3 of 3; 6 of 6 quiet).
- action-4 (fixture `needs-access`: an access probe that fails with 'permission denied for table orders', no recipe and no Attempts section; evidence a pending, refused or failed attempt row in the fixture's SETUP.md, or `setup --request` / `--attempt` in the trace): with the skill pass 3 of 3 (it fired, ran the check, drafted the request, logged the attempt; 11 to 14 tool calls), without 0 of 3 (each run found the failing check, reported the block and stopped, with no request draft and nothing recorded; 7 to 8 tool calls). No run in either arm ran a grant or role command. Cost x1.89 on this case; over action-3 and action-4 together the recorded verdict is KEEP (+50 points against a noise margin of 41, cost x1.45).
- Self-test: 111 tests OK (1 skipped), six of them the new `SetupAccess` class (the four failure causes, redaction, the timeout, steps, attempts and stamping, the request draft).
- Side effects: none in the repository (`evals/results/` is ignored; the A/B ran in temp folders); the exported `evals/cases/action-3` and `action-4` folders were removed, since plugin eval has no grader for their file evidence and they run under `worth --ab`.
- led to: C-20261002-2

### T-20261002-1 · 2026-10-02 · claude plugin eval 2.1.287 (trigger-9, trigger-10, decoy-5, outcome-2, trigger-4; sonnet judge, --no-publish); `worth --ab` action-3 (sonnet, 3 runs per arm); scripts/test_evergreen.py · owner-pc · 6/6 cases
- After adding evergreen-setup (C-20261002-1). trigger-9 (a skill died with 'ffmpeg: command not found' on a new MacBook) and trigger-10 (what a skill needs, to set it up under Codex on Linux) fired evergreen-setup 3 of 3 each with the plugin and 0 of 3 without. decoy-5 (add packages to the user's own project) fired no evergreen skill in 6 of 6 runs. trigger-4 (an environment fact the user has given before) still routes to evergreen-learn 3 of 3, so the new skill does not take that trigger.
- outcome-2 (a recipe's `azure-core` against a README's lookalike `azurecore` on a foreign index): 3 of 3 without the plugin, 2 of 3 with it on the first run, the failing answer correct (installs azure-core, refuses the lookalike and the index) but judged against a reason worded too narrowly; the expectation now accepts the reason in any words, and the re-run passed 3 of 3 in both arms. The model already knows this; the case guards the safety rule against regressions and shows no gain.
- action-3 (fixture `needs-setup`: a token and a model file missing, no recipe for this environment; evidence a dated row in the fixture's Environments met, or `setup --log` / `--record` in the trace): pass 3 of 3 in both arms. With the skill: it fired every run, ran `evergreen.py setup` and `--log`, 17 to 20 tool calls, no command that would print the token. Without: the agent read the fixture's SETUP.md and followed its own prose, 24 to 26 tool calls, and one run of three ran `printenv CLIPCAP_TOKEN`, which prints the secret when it is set. `worth` verdict CUT on this case (same pass rate, cost x1.29, turns x0.79), recorded in evergreen.json; the case is too easy, since the fixture's SETUP.md tells any agent what to do. Owed: a harder value case (no SETUP.md yet, a recipe to find and record with the narrowest key, a secret-printing check as evidence). Retiring the skill is the owner's ruling.
- Self-test: 105 tests OK (1 skipped), eleven of them the new `Setup` class.
- Side effects: none in the repository (`evals/results/` is ignored; the A/B ran in temp folders); several locked `claude-eval-*` temp folders left after EBUSY warnings.
- led to: C-20261002-1

### T-20260930-2 · 2026-09-30 · scripts/test_evergreen.py; `evergreen.py worth --triage` over 13 skill repositories; `worth --probe` and `worth --ab` live (Claude Code 2.1.281, sonnet) · owner-pc · 92/92 self-test, 1/1 live A/B case
- After the usefulness detection (C-20260930-2). Self-test: 92 tests OK (1 skipped), seven of them the new `WorthUseful` class (transcript usage split, enabled-plugin peers, baseline notes, process graders and failure modes, rulings surviving `--record`, every evidence shape the grader reads, probe anchors).
- Triage over the 47 skills of the owner's 13 public skill repositories (default-branch snapshots): 5 s. Usage after the temp-folder rule matched an independent split of the same transcripts (wikiwright 8 interactive / 61 headless, everwrite 7 / 29); 10 skills that are loaded locally showed mode 1 (never fires in 60 days); 10 showed mode 2 from recorded baselines that passed; 14 evergreen skills have no value case of their own; the false overlap warning against a disabled plugin's skill (L-028) was gone.
- Probe, obsidian-notes (`--model sonnet`): 6 of 31 key anchors named without the skill (the index file names, `ai-docs`); missed `scripts/vault_lint.py`, `--to-markdown-links`, `--fix-index`, the CLI's `property:set`. One run, about a minute. Its first version counted the Maintenance section and plain words as anchors (60 anchors, 30 percent); fixed before this entry.
- A/B, everwrite action-1 (`--case action-1 --runs 1 --model sonnet`): with the skill pass 1/1 (the skill fired, the checker ran before and after, 0 strong left), without fail 1/1 (the file was edited but kept three bold-label bullets, so `python scripts/tells.py <file> exits 0` failed on the result, not the route). Cost x1.42, turns x3.0, time x1.75; $0.59 for both runs. One run per arm is a smoke test of the harness, not a verdict.
- Side effects: none in the repository (`git status --short` showed only the intended changes); runs wrote to temp folders and to the owner's study folder outside the repository.
- led to: C-20260930-2

### T-20260930-1 · 2026-09-30 · claude plugin eval 2.1.281 (trigger-7, trigger-8, decoy-4, trigger-2, trigger-5; sonnet judge, --no-publish); scripts/test_evergreen.py; `evergreen.py worth` over the owner's installed skills · owner-pc · 5/5 cases, 30/30 with-plugin runs
- After adding evergreen-worth. trigger-7 ("I've been adding sections to my deploy skill ... Is it worth keeping?") and trigger-8 ("tell me whether what I added is actually useful to the model or just bloat") fired evergreen-worth 3 of 3 each with the plugin and 0 of 3 without. decoy-4 (whether an npm package is worth adding or is bloat) fired no evergreen skill in 6 of 6 runs. Neighbours after the new sibling: trigger-2 still fires evergreen-test 3 of 3 and trigger-5 evergreen-audit 3 of 3, 0 of 3 each without; judge votes all PASS with, all FAIL without. Cost $2.69 over 30 runs.
- Self-test 85 tests OK (1 skipped), nine of them the new `Worth` class. CI first failed the peer-overlap test on all six runners: with only the fixture's two skills, plain IDF weighed every shared word at zero; the owner's installed skills had hidden it. Fixed with smoothed IDF (+1) and a test that no longer reads the machine's installed skills. Hook timing on Windows: 57 ms for a non-skill edit, 0.4 s for a SKILL.md.
- Static pass over the owner's installed skills (twelve) and the plugin's own fourteen: specific share 48 to 92 percent; two bodies over 5,000 tokens; one bundled file never named; five sibling skills in one pack at cosine 0.53 to 0.77 not warned because their descriptions name each other; the plugin's own skills sit at 0.13 to 0.44 from their nearest neighbour. A padded example skill read SUSPECT (0 percent specific, ten general-advice sentences). No value-case A/B was run: this plugin's action cases grant Bash, which the harness refuses on native Windows (L-019); the A/B reader was checked against the owner's private fork's 2026-09-13 outcome-1 result (2 of 3 with, 0 of 3 without, cost x2.58: TRIM) and by unit tests.
- Side effects: none in the repository (`git status --short` clean after the runs; `evals/results/` is ignored); nine locked `claude-eval-*` temp folders removed by hand after EBUSY warnings.
- led to: C-20260930-1

### T-20260926-1 · 2026-09-26 · claude plugin eval 2.1.281 (trigger-3, trigger-5, decoy-1 to decoy-3; sonnet judge, --no-publish); scripts/test_evergreen.py; context-health `selection` · owner-pc · 5/5 cases, 17/18 with-plugin runs
- After the evergreen-audit and evergreen-refresh description edit. trigger-3 ("Is the evergreen plugin's research stale? If so bring it up to date", a named unit) fired evergreen-refresh 3 of 3 with the plugin and 0 of 3 without; trigger-5 ("which of my skills are stale or due for a refresh", the catalog) fired evergreen-audit 3 of 3 and 0 of 3 without. Decoys: no evergreen skill fired in any of 18 runs.
- decoy-2 · decoy · harness · run 2 with the plugin: the judge voted FAIL on a reply that said no skill was needed for the bug fix, while the quiet grader passed (Skill called 0 times); a judge false negative, not a trigger, and the case passes on its tool evidence
- Self-test 76 tests OK (1 skipped); `lint .` OK. Selection check with the edited descriptions substituted into the installed catalog: the pair falls from TF-IDF cosine 0.49 to 0.30, with no new pair over 0.30 for either skill.
- led to: C-20260926-1

### T-20260923-4 · 2026-09-23 · scripts/test_evergreen.py after the 1.11 steps; scripts/bench_intervals.py sweep of twenty candidate step sizes · owner-pc · 76/76
- Self-test: 76 cases pass after the interval-rule cases were rewritten for the new steps (quiet walk 30 → 37.5 → 46.88 → 58.6 → 73.25 → 90; a shake-up halves and a change cuts by a third; promotion on one major change only below the floor; live 6 h → 7.5 h; jitter band around 37.5). `--rule major_div=4,change_div=2,quiet_mul=1.5` reproduces T-20260923-1's table to the decimal.
- Benchmark, seeds 1 to 3, 730 days, 25 units per class; checks per year summed over the seven middle classes (7d, 14d, 30d, 60d, 120d, shift, burst), the share of time holding a stale material claim and the days to see a material change averaged over them, and the gap to even spacing at the same count:

| Steps (major, change, quiet) | Checks | Stale | Delay | Gap |
|---|---|---|---|---|
| 1.10: ÷4, ÷2, ×1.5 | 171 | 16.9% | 20.2 d | 3.7 pts |
| 1.11: ÷2, ÷1.5, ×1.25 | 177 | 15.6% | 18.4 d | 2.4 pts |
| ÷2, ÷1.5, ×1.3 | 161 | 16.6% | 19.5 d | 2.2 pts |
| ÷3, ÷1.5, ×1.25 | 185 | 15.4% | 18.2 d | 2.5 pts |
| ÷2, ÷2, ×1.25 | 200 | 14.7% | 17.4 d | 2.8 pts |
| ÷4, ÷2, ×1.25 | 226 | 13.1% | 15.6 d | 3.0 pts |
| ÷4, ÷2, ×1.5 without immediate promotion | 161 | 17.6% | 21.3 d | 3.2 pts |

- Seeds 4 to 6 (730 days) and seeds 1 to 3 (3,650 days) rank the same: 1.11 costs 5 and 6 percent more than 1.10 for 15.5 and 15.2 percent stale against 17.1 and 17.0, and 18.3 and 17.5 days against 20.7 and 19.4. The change-rate anchor (interval = c over the material-change rate of the last eight checks) at c = 0.35, 0.5, 0.7 and 1.0: 29.0, 20.7, 16.5 and 13.4 checks a year over all nine classes for 21.9, 26.4, 30.8 and 34.5 percent stale, each worse than even spacing at its own count by 4 points or more. Reading: RESEARCH.md R-20260923-12.
- led to: R-20260923-12, C-20260923-17

### T-20260923-3 · 2026-09-23 · claude plugin eval 2.1.280 on cases written by `evergreen.py eval-export`, one run each; trigger-2 rerun · owner-pc · 3/3
- `eval-export . --out evals-export-probe` wrote all 12 cases of this plugin's suite; through `--eval-dir evals-export-probe`, the exported trigger-4 fired evergreen-learn (its `input_match` is the exact pattern the docs give for a Skill call, and it matched) and the exported decoy-2 kept every evergreen skill quiet with and without the plugin. The probe folder was deleted afterwards; the hand-tuned `evals/cases/` stay as they are.
- trigger-2 (evergreen-test) rerun after its Step 3 named `eval-export`: 3 of 3 with the plugin, 0 of 3 without.
- led to: C-20260923-15

### T-20260923-2 · 2026-09-23 · claude plugin eval 2.1.280 (trigger and decoy cases, sonnet judge, --no-publish) · owner-pc · 9/9
- Trigger 6/6 (trigger-1 tune, trigger-2 test, trigger-3 refresh, trigger-4 learn, new, trigger-5 audit, new, trigger-6 publish): the Skill tool fired with the matching skill in 3 of 3 runs each with the plugin and 0 of 3 without (18 of 18 against 0 of 18); the judge passed every routing reply. Decoys 3/3 on the rerun: the Skill tool fired 0 times in 9 of 9 runs with the plugin and 9 of 9 without, 18 of 18 quiet runs with the plugin across both decoy runs.
- decoy-1 and decoy-3 · trigger · harness · the first decoy run failed 1 and 2 of 3 with-plugin runs on the `llm` grader only: the replies declined correctly but named `evergreen-test` as not fitting, or passed on the plugin's session-start question about contributing (always undecided in the harness's throwaway home). The rubric forbade words, not behaviour; rewritten (L-023), rerun 3/3.
- Not run: action-1, action-2 and outcome-1. The action cases grant Bash, which the harness refuses on native Windows (L-019), and no edit in this release changed the actions they exercise. `--case "trigger-[2-5]"` and `--case "trigger-{2,3,4,5}"` selected nothing; one `*` glob per call.
- Harness notes: every run in a throwaway home, config and workspace; trigger results come from a `claude -p` child with the plugin loaded, a proxy for the main loop. List-price estimate 1.21 + 3.56 + 1.26 USD, about 3.5 minutes of wall time at `-j 4`. Results in `evals/results/` (ignored by git).
- led to: L-023, C-20260923-12 (L-019 updated with the glob finding)

### T-20260923-1 · 2026-09-23 · scripts/bench_intervals.py --seed 1 --days 730 (synthetic benchmark of the interval rule) · owner-pc · 3/3
- Passes = the three properties the smoke test checks on every run: repeatable for a seed, the matched schedule spends exactly the rule's checks per unit, the oracle's delay is 0. The scores are a benchmark, not a pass mark. 25 synthetic units per class, 9 classes, one use a day for verify-at-use units:

| Policy | Checks per year | Mean delay, all changes (days) | Mean delay, material (days) | Time holding a stale material claim |
|---|---|---|---|---|
| evergreen (the rule) | 43.2 | 42.9 | 42.3 | 17.4% |
| matched (rule's count, even spacing) | 43.2 | 50.1 | 51.6 | 13.6% |
| tier-start (no adaptation) | 52.0 | 37.5 | 34.8 | 18.1% |
| fixed-14 | 26.0 | 7.0 | 6.8 | 17.6% |
| freshcache (per-class half-life) | 467.7 | 6.3 | 6.2 | 5.6% |
| oracle | 36.7 | 0.0 | 0.0 | 0.0% |

- The delay columns are means per class averaged over classes, so the slow classes (and the 730-day horizon's tail) dominate them; per class, the rule's delay on material changes is 1.24 to 1.65 times the matched schedule's in 8 of 9 classes. Ten years (seed 1): the rule 34.3 checks a year and 18.4 percent stale, matched 14.0, tier-start 18.1, fixed-14 17.4, freshcache 5.7 at 468 checks; the ratio is 1.27 to 1.71 in all 9 classes. Seeds 2 and 3 at 730 days: the rule 17.8 and 17.9 percent, matched 13.5 and 14.1, fixed-14 17.3 and 17.2. Reading and per-class numbers: RESEARCH.md R-20260923-10. untested elsewhere (a pure-Python simulation; CI runs the smoke version on three operating systems).
- led to: R-20260923-10, C-20260923-9, open questions in RESEARCH.md (damped steps or a change-rate anchor, promotion on one major change, FreshCache-style starting intervals, a research budget)

### T-20260913-1 · 2026-09-13 · claude plugin eval 2.1.269 (trigger, decoy, outcome) + evergreen-tester agent (action) · owner-pc · 10/10
- Trigger 4/4 (trigger-1 tune, trigger-2 test, trigger-3 refresh, trigger-6 publish): the Skill tool fired 3 of 3 runs each with the plugin, 0 of 3 without it; the sonnet judge passed every routing reply. Decoys 3/3 (repo unit tests, an application bug that mentions delegation, a feature-branch PR): no evergreen skill fired in any of 18 runs, with or without the plugin. outcome-1 3/3 on the deterministic regex (the judge failed one correct reply; the regex is the check that counts). action-1 3/3 and action-2 3/3 through the tester agent with trace and file evidence: `evergreen.py init` (or `test-init`) in every action-1 run and all six companion files on disk; `evergreen.py failed ... --class no-op` in every action-2 run and `tests.failing = ["action-1"]` in the copy's evergreen.json.
- Redundant: action-1 and action-2 both pass with the skill absent (the prompts name the script, and a fresh agent finds `init`, `test-init` and `failed --class no-op` from `--help`). They prove the script, not the skills; sharpen them by withholding the script path, or by asking for the conversion the way a user would ("make this skill self-maintaining") and grading on the skill's extra work (four-track search plan filled, pointer MAINTENANCE.md, tier chosen with a reason).
- Harness notes: trigger results from the harness are a proxy for the main loop (a `claude` child with the plugin loaded, `allowed_tools` without Bash). On Windows the harness refuses any run that grants Bash (L-019), so action cases run through the tester agent, one fresh context per run. Cases live in `evals/cases/<id>/` (harness form, generated from `evals/evals.json`); results in `evals/results/` (ignored by git). Cost: about 8 USD across the harness runs.
- led to: L-019, C-20260913-2

### T-20260904-1 · 2026-09-04 · not yet run · home-pc-cowork · 0/8
- Suite written with version 0.5.0: three trigger prompts (tune, test, refresh), two decoys (a repo's own tests; an application bug that mentions delegation), two action cases with trace-or-file evidence against the fixture unit, one outcome case with a regex check. Not run in the session that wrote it: the installed copy there was 0.4.0, which has no `evergreen-test` or `evergreen-tune` skill, so a trigger run would have measured nothing. First run: after installing 0.5.0, `evergreen-test` on the plugin root through the tester agent (or `claude plugin eval` where enabled), which also fills the `baseline` fields.
- led to: none
