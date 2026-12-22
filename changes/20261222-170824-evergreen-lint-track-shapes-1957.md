### C-20261222-10 · 2026-12-22 · Lint reads search tracks in every usual shape
because: a search plan written as a list ("- Subject:"), with the queries on the same line, or under headings was reported as missing all four tracks. Of 152 units with a plan 13 were flagged, nine of them although they name every track.
files: scripts/evergreen.py (lint), scripts/test_evergreen.py
A track is a line, a list item or a heading that starts with its name. Words in a sentence still do not count.
verified: the new test fails with the old pattern; on the same 152 units five are left, each with a track that is really missing.
