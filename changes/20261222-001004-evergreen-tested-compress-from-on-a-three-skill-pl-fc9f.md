### T-20261222-1 · 2026-12-22 · `tested --compress-from` on a three-skill plugin, twelve candidates · held-out · 12/12
- Input: the three SKILL.md files of another plugin (about 12,250 estimated tokens) committed as the anchor in a scratch repository, with a recorded run of 10 of 12, k4 and k9 failing. The right decision per candidate was written before the run; a refusal must also leave evergreen.json byte for byte as it was. To keep: a 14.8% cut with the same result, with k9 alone still failing, and against an anchor record without counts. To refuse: a skill emptied, cut to its frontmatter, or deleted; 7 of 12 with no ids; 8 of 12 with only the known ids; 10 of 10 (two cases not run); 10 of 15 with only the known ids; -7 passed; a new failure named.
- Before (master 8c44ce4): 4 of 12, the three to keep and the named new failure; the other eight were recorded with exit 0.
- After (99ac472): 12 of 12.
- Self-test: 220 tests OK (1 skipped), one new, of whose sub-cases 20 fail on master.
- led to: C-20261222-1
