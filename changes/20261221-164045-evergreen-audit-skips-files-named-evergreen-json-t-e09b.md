### C-20261221-4 · 2026-12-21 · audit skips files named evergreen.json that are not units, and eval fixtures
because: another tool's results file named evergreen.json, whose `files` was a count, ended `audit` and `audit --json` with an AttributeError
files: scripts/evergreen.py (looks_like_unit, discover), scripts/test_evergreen.py (DiscoverWorktrees)
The walk leaves out an evergreen.json whose `files` is not an object, and folders under evals/fixtures, whose frozen due dates were queued for refresh. A file that does not parse stays in, so a broken unit is still reported.
verified: test_discover_skips_files_that_are_not_units; full suite, 208 tests
