# Learnings: evergreen

Procedural lessons about building and running the plugin, for [README.md](README.md) and the skills. Research findings live in [RESEARCH.md](RESEARCH.md); every change is logged in [CHANGELOG.md](CHANGELOG.md); test runs in [TESTS.md](TESTS.md); state in `evergreen.json`. Format and gate: `protocol/LEARNINGS-FORMAT.md`. Retired entries go to LEARNINGS-ARCHIVE.md with a reason.

Lessons about the owner's preferences or environments belong in `profile/`, not here.

## Active

### L-20261221-1 · 2026-12-21 · A unit that is not in the registry is overdue in silence
- Trigger: ten units of one plugin, six of another and four more were 10 to 64 days overdue on 2026-12-21 although the sweeps of 2026-12-18 and 2026-12-21 had both ended with nothing due; one day later fifteen units whose hand-written evergreen.json set both `verify_at_use` and `next_due` turned up as `n/a`, eight of them 2 to 62 days past that date
- Hypothesis: nothing registers a unit that only exists on disk, a refresh run in a worktree used to register the worktree's path, which was later deleted, and the shallow walk of the session-start audit does not reach `<repo>/skills/<unit>`
- Rule: end a sweep on the full `audit`, not on `audit --brief`, and register or unregister every unit its closing line names. Once per sweep compare the audit's list with the `next_due` dates in the files themselves: a status can hide a date
- Evidence: C-20261222-1; registry copies of 2026-10-15 (three of them listed at worktree paths) and 2026-11-03 (gone)
- Scope: scripts/evergreen.py (discover, audit, freshness), evergreen-audit
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-045 · 2026-11-07 · Under WSL2 `claude plugin eval` 2.1.316 every Bash call returned exit 1, so Bash graders count 0
- Trigger: editwright action-4 and pixelwright action-1 scored "Bash called 0x" in both arms; a kept trace showed Bash calls (`ls -la`, `cat`) whose results all read "Exit code 1" with normal output.
- Hypothesis: the WSL sandbox marks every Bash result as an error, and the tool_used grader counts only successful calls.
- Rule: before paying for Bash action cases under WSL, run one with `--runs 1 --keep-temp` and read the trace in the same `wsl` call (the /tmp folder is gone in the next call); a 0x Bash count with Skill fired is a harness fault, not a result.
- Evidence: evergreen-upkeep HANDOFF.md session 12. Retire when a WSL run shows Bash exit 0.

### L-030 · 2026-10-01 · An eval run can measure its own harness; prove the checker and the setup before trusting a number (`eval-measures-its-harness`)
- Trigger: eleven times between 2026-09-13 and 2026-11-07 a suite's result was the harness and not the skill: runs refused for want of a sandbox (L-019), a decoy judged on its words (L-023), runs editing the unit's source (L-025, L-043), a relative plugin path that loaded nothing and paid checks graded by a broken path (this entry, L-040), evidence that existed before the run (L-034), a refused eval folder (L-037), a case filed under another skill (L-042), Bash exit codes under WSL (L-045), a decoy without its peer (L-046)
- Hypothesis: the number looks the same whoever caused it. A 0 percent, a "never fired" or a clean pass says nothing about which part failed
- Rule: before a paid run, `worth --lite` is clean and each checker is proven on a hand-made correct copy, the skill's own output and the untouched fixture. After it, before believing a 0 percent, a "never fired" or a worse-than-baseline verdict, read one transcript (init event, tool results) and re-run the checker by hand in one kept `workdir`. No mode 3 or 4 when both arms fail everything. End with `git status --short` in the unit's source
- Evidence: C-20261001-1 and the entries named above (archive); TESTING.md sections 6 to 8; tests `test_case_lint_finds_what_would_waste_an_ab` and `test_ab_harness_lessons_from_the_obsidian_notes_run`
- Scope: plugin (evergreen-worth, evergreen-test)
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-11-07
