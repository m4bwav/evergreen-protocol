# Change files

Every change to this repository is logged as one new file in this folder, not as an entry at the top of
[CHANGELOG.md](../CHANGELOG.md). Two open pull requests then never edit the same lines. This is the plugin's own
changelog fragments (PROTOCOL.md section 2), switched on for the plugin itself in `evergreen.json`.

Add one:

```
python scripts/evergreen.py changes new . --title "One-line summary" --body "because: L-052
files: scripts/evergreen.py (what), scripts/test_evergreen.py
What changed, in a sentence or two."
```

It writes `YYYYMMDD-HHMMSS-evergreen-<summary>-<4 hex>.md` with the next `C-` id. `changes list .` shows what is
waiting. Do not set the version in a pull request either.

A new lesson, research finding or test run is a file here too: add `--log learnings`, `--log research` or
`--log tests`. The id in its heading (`L-`, `R-`, `T-`) says which log the release folds it into.

A release, by a maintainer:

1. `python scripts/evergreen.py changes fold . --version X.Y.Z` moves the files into CHANGELOG.md under
   `## X.Y.Z (date)`, newest first, renumbers a `C-` id two branches both took, and deletes the files.
2. Set `X.Y.Z` in `.claude-plugin/plugin.json` and `plugin.json`.
3. Commit, then push the tag `vX.Y.Z`; the `release` workflow publishes it.
