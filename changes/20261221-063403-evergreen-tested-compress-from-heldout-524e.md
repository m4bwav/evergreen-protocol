### T-20261221-1 · 2026-12-21 · `tested --compress-from` on four compress candidates of another author's bloated skill · held-out · 4/4
- Input: a public bloated-skill eval fixture from another plugin (a release skill whose description repeats itself four times and 30 numbered steps), committed as the anchor in a scratch repository with a 5-case suite (c5 holdout) and one recorded 5/5 run. Candidates: dedupe the description (25.4% fewer characters, suite 5/5, should be kept); drop one step line (1.7%, 5/5, should be refused); drop steps 11 to 30 (33.2%, c2 now fails, refused); the dedupe with no run on record (refused).
- Before (master f65fbcd), `tested` as evergreen-tune said to record the shorter try: 1 of 4 right, every candidate recorded with exit 0; run twice, same result. `tested --target c1` used for it: 2 of 4 (the reshuffle and the no-anchor run accepted).
- After: `tested --compress-from HEAD`: 4 of 4 (ACCEPT 915 to 678 estimated tokens, NOT SHORTER 915 to 900, REGRESSED c2, NO ANCHOR).
- Self-test: 206 tests OK (1 skipped), one new.
- led to: C-20261221-1
