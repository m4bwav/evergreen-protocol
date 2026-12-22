### C-20261222-1 · 2026-12-22 · A date in evergreen.json always counts, and lint reads the state file
because: L-20261221-1, second time. Fifteen units written by hand set both `verify_at_use` and `next_due`. The audit showed them as `n/a` whatever the date said; eight were 2 to 62 days past it.
files: scripts/evergreen.py (freshness, state_problems, lint, CLAIM_KEYS), scripts/test_evergreen.py (Freshness, two tests), protocol/PROTOCOL.md (section 3), skills/evergreen-audit/SKILL.md, LEARNINGS.md
A unit counts as `n/a` only when its date is gone, which is what the interval rule writes when it stops a schedule. The rule itself is unchanged. `lint` now names four values nothing can use: an unknown tier, both kinds of schedule at once, a claim whose date sits under a name nothing reads, and a magnitude that is not a number from 0 to 1.
verified: three deliberate faults each fail a new test; full suite.
