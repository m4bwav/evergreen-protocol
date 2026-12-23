# AGENTS.md

This repo is the evergreen plugin: self-maintaining, self-proving skills and knowledge for AI agents. Read `README.md` for the shape and `protocol/PROTOCOL.md` for the rules. Structure: `protocol/` (spec), `skills/*/SKILL.md` (sixteen skills), `agents/` (three subagents), `scripts/evergreen.py` (stdlib CLI, with `evergreen_sync.py`, `evergreen_worth.py`, `evergreen_setup.py` and `evergreen_wrapup.py` beside it; run `python scripts/test_evergreen.py` before changing the interval rule, and `scripts/bench_intervals.py` to see what a change would do), `templates/`, `setup/RECIPES.md` (the shared install recipes; public, so nothing private in it), `SETUP.md` (the plugin's own needs), `profile/`, `hooks/`, `evals/` and `TESTS.md` (the plugin's own suite and run log).

## Commands

- Self-test: `python scripts/test_evergreen.py`
- Audit with checks: `python scripts/evergreen.py audit --checks`
- Validate plugin structure (Claude Code): `claude plugin validate .claude-plugin/plugin.json`
- Is a skill worth its tokens (static reading, plus the with/without A/B when `claude plugin eval` results exist): `python scripts/evergreen.py worth skills/` or `worth <skill> --against HEAD` for an edit; `worth-gate <skill> --before <dir> --after <dir> --mechanism turns|time` adopts a trim or model change only when quality band, cost margin and the predicted mechanism all pass (exit 1 otherwise); a catalog with `worth <dir> <dir> ... --triage`; `worth-assert <unit>` classes each grader of the latest with-without runs (discriminating, non-discriminating, broken, harmful, flaky; exit 1 on broken or harmful); `worth-knockout <unit>` says per value case whether the score was ever shown to fall without the skill (wired, weak, not-wired, unproven) and counts with-only rounds tuned blind (exit 1 on not-wired or blind rounds); `worth-blind <ab-dir>` packs the both-pass tie pairs as anonymised A/B files for a blind judge (no model call); `--lite` is the free quick scan (adds the case lint); `--probe`, `--ab` and `--heavy` spend model runs (`evergreen_ab.py`), so run them only when asked
- What a unit needs on this machine and how to install it: `python scripts/evergreen.py setup <unit>` (exit 1 when a required need is missing); record what worked with `--record <id> --env <key> --how "..." --verified`; access needs: `--request <id>` drafts the request, `--attempt <id> --result ...` logs how it went
- The everscout beat offer (PROTOCOL.md §8): `python scripts/evergreen.py scout detect`, `scout offer <unit>` (silent exit 1 when everscout is absent or the unit was asked), `scout create|decline <unit>`, `scout link <unit> --beat <slug>`, `scout leads <unit>` (for a refresh)
- Harvest targets (PROTOCOL.md §8): `python scripts/evergreen.py harvest targets [--json]` merges every unit's optional `harvest.json` (the communities a technique harvest checks for it); `harvest lint <unit>`, `harvest add <unit> --kind reddit --sub <name> --keep "..."`
- Harvest a session for the wrap-up (read-only; corrections, refused calls, errors, repeats, token sinks, slow calls, files and stores touched): `python scripts/evergreen.py wrapup [--session <id>] [--json]`
- Benchmark the refresh schedule (synthetic units, the real rule imported): `python scripts/bench_intervals.py`
- Grader health (no model): `python scripts/evergreen.py grader-probe <unit> [<unit> ...]` flags regex graders that pass an empty, "I don't know", echoed or wrong-question reply, answers already in a setup fixture, and judges asked about a file, a call or the trace while they are shown the final reply only (exit 1 on a flag)
- Human review of failing eval cases (no model; askwright serves the page): `python scripts/evergreen.py review <unit> [--all] [--out DIR]` writes an askwright set, one failing case per screen; `review-read <unit> --set DIR` appends the answers to `evals/review-feedback.json`, which evergreen-tune reads first
- Changelog fragments (a unit with `files.changelog_fragments`, PROTOCOL.md §2): `python scripts/evergreen.py changes new <unit> --title "..." --body "because: ..."` writes one file per change; `changes list <unit>`; `changes fold <unit> [--version X.Y.Z] [--dry-run]` moves them into CHANGELOG.md and deletes them (exit 2 when the unit has no fragments folder)
- Free trigger pre-check (no model): `python scripts/evergreen.py trigger-lint <unit>` or `--all`
- Live trigger check that stops at the first tool call (spends model runs, only when asked): `python scripts/evergreen.py trigger-probe <unit> [--case ID] [--runs N] [--description "..."]`
- A stalled tune loop (no model): `python scripts/evergreen.py stall <unit>` or `--all` buckets the failures in TESTS.md and says what each bucket needs
- Skill evals (Claude Code 2.1.269+): `claude plugin eval . --trust-plugin --no-publish --case "trigger-*" --judge-model sonnet` (cases in `evals/cases/`; on native Windows only cases without Bash run)

## Style

- Plain markdown, relative links, no tool-specific syntax in shared files. Imperative voice in skill bodies. No em dashes. Keep SKILL.md bodies under 200 lines and put detail in `protocol/` or `references/`.
- Delta edits only. Never regenerate a RESEARCH, CHANGELOG, or LEARNINGS file.
- Every change to this repo gets a `C-` entry with `because:`, written as one new file in `changes/`: `python scripts/evergreen.py changes new . --title "<summary>" --body "because: ..."`. Never edit the top of `CHANGELOG.md` or the version in a pull request: two open pull requests would conflict there. A release folds the files in (`python scripts/evergreen.py changes fold . --version X.Y.Z`), sets that version in `.claude-plugin/plugin.json` and `plugin.json`, and pushes the tag ([changes/README.md](changes/README.md)).
- This repo is the trunk (protocol 1.7, `PROTOCOL.md` §10). Log entries, state and claim edits may go straight to `master` from a maintainer's clone (`python scripts/evergreen.py publish`); scripts, hooks and protocol changes go through a pull request (`publish --branch`). Never force-push; never rewrite `master`.

## Boundaries

- Always: run the self-test after touching `scripts/evergreen.py`; keep `templates/` and the standalone `MAINTENANCE.md.template` in sync with `protocol/` when the rules change, and re-read every shipped skill against a changed template or rule (`audit --checks`), since the older ones were written before it (L-005). In tests, a stub for another tool copies its real output, every kind of line included (L-044).
- Ask first: changing tier bounds or the interval rule (they are cited by every converted unit); adding a hook event; changing entry ID grammar.
- Never: put secrets, addresses, or health details in `profile/`; write state into an installed copy instead of the `source` path.

## Evergreen (self-maintaining knowledge)

- Preferences: read `profile/AI-PREFERENCES.md` before substantial work. Environment facts: `profile/ENVIRONMENTS.md`.
- Model knowledge is a stale snapshot on anything fast-moving. Search primary sources before asserting time-sensitive facts.
- Research the subject and the AI ecosystem around it (PROTOCOL §4, the four tracks): the goal itself, the skills, plugins, MCP servers, scripts and knowledge graphs built for it, how others use agents on the same goal, and how they test that the job was done.
- Before using any folder that contains `evergreen.json`, read it. If `next_due` has passed or `contradiction` is set, say so in one line, do the task, then refresh in the same session (`protocol/PROTOCOL.md` §4). If `tests.failing` is non-empty, say so and run `evergreen-tune` after the task.
- A skill is proven by evidence outside the transcript (a tool call in the trace, a file, a marker, a record), never by its reply. Run a skill's suite after editing it (`evergreen-test`); when a skill fails in use, reproduce, classify, learn, research if stale, fix, re-run (`evergreen-tune`, `protocol/TESTING.md`).
- When corrected, when the same error happens twice, when a workaround is found, or when an environment fact is discovered, write a learning immediately (`LEARNINGS.md` of the unit in use; else the codemap's Gotchas; else `profile/`). Check existing entries first; include Trigger and Hypothesis.
- Codemaps live in `$EVERGREEN_HOME/maps/<slug>/`. They may be stale, incomplete, or confused: verify load-bearing claims in code and check drift against the stamped sha.
- New skills are evergreen by default unless asked for a plain skill.
- Before finishing a substantial task, ask: did I learn something a future session would need? If yes, record it.
