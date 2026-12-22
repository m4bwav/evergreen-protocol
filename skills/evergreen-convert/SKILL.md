---
name: evergreen-convert
description: "Convert an existing skill, plugin, knowledge document or repo doc into a self-maintaining evergreen unit: adds RESEARCH, CHANGELOG, LEARNINGS, evergreen.json, for skills TESTS.md and evals, and a Maintenance section or MAINTENANCE.md. Use on 'make X self-maintaining', 'convert X to evergreen', 'evergreen-ify', 'make this skill keep itself current', or for skills that still refresh ad hoc (a hand-rolled state file, a 'refresh every N days' note)."
---

# Evergreen convert

Bring an existing unit into the protocol without rewriting it. Protocol: `<plugin root>/protocol/PROTOCOL.md`; tiers: `protocol/INTERVALS.md`; modes: `protocol/PORTABILITY.md`.

Plugin root: two levels above this file (`${CLAUDE_SKILL_DIR}/../..` in Claude Code). `EG` below means `python "<plugin root>/scripts/evergreen.py"` with an absolute path (`python` on Windows, `python3` on macOS and Linux (whichever answers `-c "import sys"`; the hook probes the same way)).

## Step 0: freshness of this plugin (every use, one read)

Read `<plugin root>/evergreen.json`. If `contradiction` is set or today is on or after `next_due`, say so in one line, finish the conversion, then run `evergreen-refresh` on the plugin root in the same session.

## Step 1: understand the unit

Read the main file (SKILL.md, or the doc) and anything it points to. Answer:

- Topic: what would web research keep current? One line. Nothing researchable (personal preferences, private facts, project procedure) → tier `none`.
- Tier: from the INTERVALS.md rubric ("if wrong for a month, how bad?", "how often did the source change last year?"). Confirm with the user via one question when the choice is not obvious.
- Existing maintenance: a hand-rolled state file, a "refresh every N days" note, a research section, a changelog? Preserve their content, migrate their state (last refresh date, interval, history) into `evergreen.json`, and remove the duplicate mechanism so there is one source of truth.
- Time-sensitive claims: list the claims in the main file that could go stale. They seed the subject track of the search plan and, for very volatile ones, `volatile_claims`.
- Tooling and practice: does the unit re-implement something the ecosystem now ships as a skill, plugin, MCP server or script? One pass of the tooling queries (PROTOCOL §4) answers that; the result goes into RESEARCH.md as the first tooling finding, and a supersession is worth telling the user about before converting.
- Evidence: for a skill, what does its core action leave behind that a test could check (a tool call, a file, a remote record)? If the answer is nothing, the skill narrates and the first test will say so; note it now for Step 3.
- Mode: can the unit reach the plugin's `protocol/` by relative path (it lives in or next to the plugin, or a repo that vendors it under `.agents/`)? Then link it. Otherwise, default to pointer mode (`--pointer`): `evergreen.json.protocol` is the word `plugin`, resolved through the store's registry to the one installed plugin, and a short `MAINTENANCE.md` says how to find it plus the few stable rules needed if it is missing. The unit then never changes when the protocol does. Use full standalone (`--standalone`, a complete `MAINTENANCE.md` copy) only for a unit that will travel to machines with no plugin at all.
- Writable? If the folder is an installed copy (a Cowork plugin or saved skill, a marketplace install), convert the source folder instead and set `--source`. A saved skill with no source folder: use the data folder it already reads as the unit, with that absolute path in its Step 0 (L-008).

## Step 2: scaffold

```
EG init <unit-dir> --name <name> --topic "<topic>" --kind skill --tier <tier> --main SKILL.md \
   --last-checked <date of the research behind the current content> \
   [--pointer | --standalone | --protocol ../../protocol/PROTOCOL.md] [--source <path>] --append-maintenance
```

`init` never overwrites existing files: it writes the missing companions from templates (for skills also `TESTS.md` and `evals/evals.json`), appends the Step 0 / learnings / Maintenance sections to the main file, sets the schedule, and registers the unit. A unit converted before the testing pillar existed gets the suite with `EG test-init <unit>`. `--last-checked` matters: set it to when the content was actually researched, so a stale-on-arrival unit is caught by the next audit instead of being trusted for a full interval.

No shell reaching the folder? Copy the templates from `<plugin root>/templates/` by hand and fill the `{{PLACEHOLDERS}}` (`DATEID` is the date without dashes); write `evergreen.json` using the plugin's own as a model.

While converting, note anything platform-bound in the skill's scripts or instructions (backslash paths, `%USERPROFILE%`, PowerShell-only steps, CRLF in a `.sh`) and either fix it or record it as a learning; the protocol prefers cross-platform compatibility wherever it is not onerous (PROTOCOL.md §8).

Then `EG scout offer <unit>` (PROTOCOL.md §8, "A beat for a new unit"): silent exit 1 means say nothing; otherwise ask the printed question once, then `EG scout create <unit>` on yes (and finish the beat with `everscout-beat`) or `EG scout decline <unit>` on no. When converting many, offer per unit as each is converted, never as a batch afterwards.

A skill that calls anything outside itself (an executable, an import, an environment variable, a URL, a model, an MCP server) gets a `SETUP.md` too: `EG setup <unit> --init`, then the Needs table from what Step 1 found, linked from the main file (PROTOCOL.md §12).

## Step 3: fill, do not stub

- RESEARCH.md: write Current understanding from what the main file already asserts; put the time-sensitive claims into the Search plan's subject track as concrete queries and fill in the tooling, practice and testing tracks from the template with `<topic>` replaced; list best primary sources; add an `R-` entry summarizing the research basis of the current content, plus one for what the tooling pass found (or did not find) (even if that basis is "written from model knowledge on <date>", say so; that is exactly what the first refresh should check).
- CHANGELOG.md: the conversion entry, plus any history you migrated. When the unit's repository merges many parallel branches (several agents, a pull request per change), offer `"changelog_fragments": "changes/"` in the `files` map so each change is its own file (PROTOCOL.md §2).
- LEARNINGS.md: migrate any lessons already embedded in the main file as tips or warnings if they carry a reason; otherwise leave the file with its header only. Do not invent lessons.
- evals/evals.json (skills): write the trigger cases from the description's own phrases, two decoys from neighbouring skills, one action case with the evidence found in Step 1, one outcome case. Do not run the suite unasked; offer it (`evergreen-test`), since a first run on an old skill often finds the no-op the user converted it to fix.
- Main file: keep the author's structure. If it had its own staleness or refresh section, replace it with the appended Maintenance section and a pointer, then log that in the changelog.

## Step 4: verify

`EG links <unit>` and `EG lint <unit>`. Fix anything reported. Then `EG status <unit>`: if the unit is already past due (old research), tell the user and offer to run `evergreen-refresh` now; if it has a suite that has never run, offer `evergreen-test`. For a skill, `EG worth <unit>` too: a SUSPECT or CUT reading goes to the user before the maintenance layer is added, since a skill not worth keeping is not worth maintaining.

## Step 5: report

Three lines: what was added, the tier and next due date, and whether a reinstall or republish is needed for an installed copy (Cowork `save_skill` skills need `save_skill overwrite`; Cowork plugins need the `.plugin` reinstalled; local-path Claude Code installs need nothing).

## Converting many

When asked to convert several, do them one at a time with the steps above and finish with `EG audit --checks`. Ask before touching skills the user did not name.

## While working: capture learnings

Conversions surface tool quirks (a skill store that is read-only, a template placeholder that did not fit). Record them in the plugin's LEARNINGS.md with Trigger and Hypothesis.

## Maintenance

This skill shares the plugin's unit: `evergreen.json` at the plugin root, [RESEARCH.md](https://github.com/m4bwav/evergreen-protocol/blob/master/RESEARCH.md), [CHANGELOG.md](https://github.com/m4bwav/evergreen-protocol/blob/master/CHANGELOG.md), [LEARNINGS.md](https://github.com/m4bwav/evergreen-protocol/blob/master/LEARNINGS.md), [TESTS.md](https://github.com/m4bwav/evergreen-protocol/blob/master/TESTS.md).
