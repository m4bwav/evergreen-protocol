### L-20261221-1 · 2026-12-21 · A unit that is not in the registry is overdue in silence
- Trigger: ten units of one plugin, six of another and four more were 10 to 64 days overdue on 2026-12-21 although the sweeps of 2026-12-18 and 2026-12-21 had both ended with nothing due
- Hypothesis: nothing registers a unit that only exists on disk, a refresh run in a worktree used to register the worktree's path, which was later deleted, and the shallow walk of the session-start audit does not reach `<repo>/skills/<unit>`
- Rule: end a sweep on the full `audit`, not on `audit --brief`, and register or unregister every unit its closing line names
- Evidence: registry copies of 2026-10-15 (three of them listed at worktree paths) and 2026-11-03 (gone)
- Scope: scripts/evergreen.py (discover, audit), evergreen-audit
- Status: active · helpful 0 · harmful 0 · last_confirmed 2026-12-21
