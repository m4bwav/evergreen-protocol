### C-20270101-2 · 2027-01-01 · A subagent can harvest its own transcript
because: every row of a subagent's transcript is marked as a side chain, and the harvest skips those rows. A subagent that wrapped up its own work got an empty report with (none) in every section, which reads like a clean session.
files: scripts/evergreen_wrapup.py (harvest), scripts/test_evergreen.py
The first turn of the file decides: when it is a side row, the file is the subagent's own and all rows count. In a session's file, side rows are still left out.
verified: a new test, red on the old code; on a real subagent transcript the report went from 0 to 47 model turns.
