# Two-tier live-AI evals in CI

Cases that need a real model (a skill's script calls a model, an agent loop picks tools) cannot run on every push at frontier prices, and should not be skipped forever either. Run them in two tiers.

| Tier | When | Model | Runner | Pass rule |
|---|---|---|---|---|
| Cheap | every pull request | a tiny local model through Ollama (a 0.5B to 3B instruct model) | a self-hosted runner that already has Ollama, or Ollama installed in the job and the model pulled and cached | mechanical: the run finished, the expected tool call or file exists, the output parses |
| Real | weekly schedule plus manual dispatch | the paid model the skill is meant for | any runner; the API key comes from a repository secret | the same mechanical checks, plus the outcome checks the tiny model cannot meet |

Rules:

1. Skip, do not fail, when the key or the local server is missing. The first step checks for the secret (or `curl` on the Ollama port) and sets an output; later steps run only when it is set, and the job summary says "skipped: no key". Forks and private repos without paid Actions stay green.
2. Mechanical pass, no judge. The tiny model will word things badly; grade on evidence outside the reply (TESTING.md §7): exit code, a file, a tool call in the trace, a schema check. An `llm` grader belongs to the weekly tier only, and only once calibrated (`EG judge-agree`).
3. The tiny tier proves the wiring (prompt assembly, tool schema, parsing, timeouts), not the quality. Do not tune a skill on its results.
4. Pin the model tag and record it in the TESTS.md entry, with the tier. A changed tag starts a new comparison.
5. Cap cost: one run per case on the cheap tier, the suite's `runs` (default 3) on the weekly tier, a job timeout on both.
6. Private repos with no paid Actions: run the cheap tier on the repo's self-hosted runner, the weekly tier from a local scheduled task, and record both with `EG tested --harness <name>`.

Sketch of the workflow shape (adapt names; no secrets inline):

```
on: { pull_request: {}, schedule: [{cron: "0 6 * * 1"}], workflow_dispatch: {} }
jobs:
  cheap:   if: github.event_name == 'pull_request'   runs-on: [self-hosted]  # Ollama up, tiny model pulled
  weekly:  if: github.event_name != 'pull_request'   runs-on: ubuntu-latest  # skips its steps when the key secret is empty
```

Source: legend-of-alan/spookery's live-AI workflow (a tiny Ollama model on pull requests, a paid model weekly, skipped without a key, mechanical assertions). Written fresh from the idea.
