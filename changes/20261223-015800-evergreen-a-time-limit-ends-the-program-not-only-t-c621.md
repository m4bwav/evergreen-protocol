### C-20261223-2 · 2026-12-23 · A time limit ends the program, not only the shell
because: `subprocess.run(timeout=)` ends only the first process. On Windows an access probe that waited for a sign-in held `setup` until the probe gave up, long after its 20 seconds; on macOS and Linux the probe went on behind it. The command an eval case names as its evidence had the same fault, and so had `claude` when it is started through `claude.cmd`.
files: scripts/run_limited.py (new, a copy from pythonwright 0.2.0), scripts/evergreen_setup.py (check_access), scripts/evergreen_ab.py (run_check, grade, run_claude), scripts/test_evergreen.py (TimeLimits)
At the limit everything the command started is ended, and the call is back. On Windows a comparison run that is stopped now takes its claude session with it.
verified: three new tests with a program of 20 s and a limit of 2 s; before the change each call was back after 20.2 s.
