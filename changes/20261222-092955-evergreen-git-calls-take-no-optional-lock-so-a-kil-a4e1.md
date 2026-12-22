### C-20261222-3 · 2026-12-22 · Git calls take no optional lock, so a killed one leaves none behind
because: three empty `.git/index.lock` files in one repository in one night. `git status` takes that lock to save a refreshed index; a time limit that kills it on a busy drive leaves the lock, and every later commit fails until someone removes it.
files: scripts/evergreen.py (GIT_OPTIONAL_LOCKS above `git`), scripts/test_evergreen.py (also test_plugin_own_unit_is_clean)
Every git that the scripts and hooks start runs with `GIT_OPTIONAL_LOCKS=0`, as git's documentation advises for background use. A value that is already set stays.
Two branches that picked the same change id no longer turn master red: the self-test leaves that note to `changes fold`, which renumbers it. It happened with #74, whose entry is C-20261222-4 now.
verified: in a trial repository the lock stayed in 9 of 25 killed runs, and in none of 25 with the variable; full suite.
