### T-20261221-2 · 2026-12-21 · tested --target SCOPED RETRY on held-out CLI runs · held-out · 8/8
- Input: a fresh scratch unit per run with a 7-case suite (g7 holdout), a recorded baseline failing g2 and g6, then one tested --target g2 run with a new failing list: 5 runs where the target passes and 1 to 3 cases newly fail (one holdout, one with spaces in the list, one with a duplicate id), one with 4 newly failing, one with the target still failing, one clean. One label was corrected after the first run (g6 was already failing, so 3 broke, not 4) and the 4-broken run was added then.
- Before (master 980ed38), run twice with identical output: SCOPED RETRY named in 0 of 5 applicable runs; verdict, exit code and state handling right in 8 of 8.
- After: named in 5 of 5, silent in 3 of 3 non-applicable runs, verdict, exit code and state handling right in 8 of 8 (unchanged).
- Self-test: 206 tests OK (1 skipped); test_tested_target_gates_regressions_and_ties extended.
- led to: C-20261221-2
