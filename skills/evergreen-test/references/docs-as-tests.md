# Docs as tests

A skill's markdown makes claims an agent will act on: "run `scripts/x.py`", "the output is guaranteed sorted". When the file moves or the guarantee stops holding, the doc still says it and the agent follows it. Treat the doc as a test input. <!-- docs-check: skip -->

```
EG docs <unit folder or one .md>          # human lines, exit 1 on issues
EG docs <unit> --json                     # [] when clean; each issue has file, line, code, message, hint
EG docs <unit> --names                    # strict: also bare file names
EG docs <unit> --all                      # also read records: changelogs, research and test logs, dated notes, archives
```

What it checks:

- `moved-path`: a backticked path that git moved. The finding names the new place, the date and the commit, and comes first. Read that change before you edit the line. The new place is usually the repair, but a log file that moved into a folder leaves lines that now mean the folder.
- `missing-path`: a backticked path whose first folder exists in this repo (`scripts/...`, `skills/...`, `references/...`) but whose file does not. Runtime paths (`EVERGREEN_HOME/...`, an output file a run creates) are not anchored in the repo and are left alone; `--names` also checks bare names like `report.html` and will flag runtime files that git does not ignore. When git once had the file, the finding says "deleted" with the date and commit, even if the whole folder is gone. Otherwise it says "git never had it here": a typo, an example, or another project's file. A path that git ignores is made at run time or kept out on purpose, so it is not reported; that a document's own folder is ignored (a skill tracked by force under `.claude/`) excuses none of the paths in it. A shallow clone has no history to ask and gets the plain finding.
- `untested-claim`: a line that says guarantee, guarantees or guaranteed and cites no test in backticks (a name with `test`, `spec`, `evals/` or `cases/`). Either cite the test that proves it or soften the word.

Fenced code blocks are skipped. Records are not read unless you name one or pass `--all`: `CHANGELOG.md`, `RESEARCH.md`, `TESTS.md`, files with a date in the name, and the folders `log/`, `changes/`, `archive/`, `releases/` and `fixtures/`. An old path in them was right when it was written, and a loop that "fixes" it rewrites history. The last line says how many were left out. Add `<!-- docs-check: skip -->` to a line that names a file on purpose as a hypothetical.

Use it in Step 2 (after writing the cases) and in Step 4 (before recording a run): a docs issue is a failing case of kind `docs`, recorded in TESTS.md like any other. Wire it into CI as one more check; the JSON list makes it a loop an agent can close without reading rules first: run, fix each `hint`, run again until `[]`.

The pattern comes from legend-of-alan/spookery, whose integration tests check that code names in its docs exist and that each engine guarantee cites a feature test. This checker is a fresh stdlib rewrite of the idea. <!-- docs-check: skip --> The question to git comes from ReCite (arXiv 2608.03734). Of the function names in Linux kernel comments that match no definition, 86.9% matched none when they were written either.
