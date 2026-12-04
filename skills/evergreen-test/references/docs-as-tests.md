# Docs as tests

A skill's markdown makes claims an agent will act on: "run `scripts/x.py`", "the output is guaranteed sorted". When the file moves or the guarantee stops holding, the doc still says it and the agent follows it. Treat the doc as a test input. <!-- docs-check: skip -->

```
EG docs <unit folder or one .md>          # human lines, exit 1 on issues
EG docs <unit> --json                     # [] when clean; each issue has file, line, code, message, hint
EG docs <unit> --names                    # strict: also bare file names
```

What it checks:

- `missing-path`: a backticked path whose first folder exists in this repo (`scripts/...`, `skills/...`, `references/...`) but whose file does not. Runtime paths (`EVERGREEN_HOME/...`, an output file a run creates) are not anchored in the repo and are left alone; `--names` also checks bare names like `report.html` and will flag runtime files.
- `untested-claim`: a line that says guarantee, guarantees or guaranteed and cites no test in backticks (a name with `test`, `spec`, `evals/` or `cases/`). Either cite the test that proves it or soften the word.

Fenced code blocks are skipped. Add `<!-- docs-check: skip -->` to a line that names a file on purpose as a hypothetical.

Use it in Step 2 (after writing the cases) and in Step 4 (before recording a run): a docs issue is a failing case of kind `docs`, recorded in TESTS.md like any other. Wire it into CI as one more check; the JSON list makes it a loop an agent can close without reading rules first: run, fix each `hint`, run again until `[]`.

The pattern comes from legend-of-alan/spookery, whose integration tests check that code names in its docs exist and that each engine guarantee cites a feature test. This checker is a fresh stdlib rewrite of the idea. <!-- docs-check: skip -->
