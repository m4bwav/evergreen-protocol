### C-20261221-2 · 2026-12-21 · tested --target prints SCOPED RETRY when an edit fixed its target and broke 1 to 3 cases
because: R-20261221-2, T-20261221-2
files: scripts/evergreen.py (tested_gate, SCOPED_RETRY_MAX, cmd_tested reject message), scripts/test_evergreen.py, skills/evergreen-tune/SKILL.md (Step 6), protocol/TESTING.md (section 5, step 6)
GUARD (arXiv 2611.23476) repairs an edit that fixed its target but broke a few cases by restating the new rule with an explicit when-condition, once, before rejecting it. The gate now prints a SCOPED RETRY line in that case (target passes, 1 to 3 cases newly failing); the verdict stays REGRESSED with exit 3 and the state is untouched, so nothing is accepted that was refused before. evergreen-tune and TESTING.md say to make that one retry, rerun the target and the broken cases, and keep it only if the gate accepts; otherwise undo and try a more general edit.
verified: T-20261221-2
