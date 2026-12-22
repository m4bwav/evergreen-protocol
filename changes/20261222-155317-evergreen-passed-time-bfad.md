### C-20261222-8 · 2026-12-22 · A late check counts the time that passed
because: R-20261222-4; the owner's decision of 2026-12-22 ("Count the time that really passed, at most twice the planned gap")
files: scripts/evergreen.py (RULE late_max, compute_next), protocol/INTERVALS.md (hand rule step 0, worked example, How the rule compares), scripts/bench_intervals.py (--late, LATE), README.md, scripts/test_evergreen.py (IntervalRule)
A check that comes a day or more late starts the next interval from the days since `last_checked`, at most twice the old interval; then the usual steps apply. A `fast` unit at 5 days that is checked after 20 and found quiet goes to 12.5 days, not 6.25. Checks on time or early, failed refreshes, contradictions and verify-at-use units are as before.
Copies of the hand rule in a unit's own MAINTENANCE.md lack step 0. They stay valid (the script is canonical) and get the line at the unit's next refresh.
verified: full suite; the benchmark on three seeds, on time and late.
