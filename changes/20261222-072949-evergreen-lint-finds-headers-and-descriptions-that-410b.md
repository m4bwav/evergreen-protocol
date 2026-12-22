### C-20261222-2 · 2026-12-22 · Lint finds headers and descriptions that make other agents drop a skill
because: R-20261222-1. Two of 206 published skills checked had been missing in four agents for months: their description held an unquoted colon and space, which is not valid YAML. Claude Code showed them all the same. Nine more had a description over 1,024 characters, which Copilot CLI drops.
files: scripts/evergreen.py (yaml_faults, yaml_value_fault, description_of, frontmatter_problems), scripts/test_evergreen.py (three tests, one escape fixed), skills/evergreen-new/SKILL.md (Step 1)
`lint` names front matter that a strict YAML parser refuses, for skills and agents, and a skill description over the limit, counted as Copilot CLI counts it. The YAML check is the same code as tokenwright's rule ST027; both give the same answer on 708 real files.
verified: full suite; the check finds the one bad header and the nine long descriptions left in the author's catalog and nothing else.
