### R-20261222-2 · 2026-12-22 · Antigravity reads .agents/skills in a workspace, and caps skill bodies and descriptions
- Summary: Google replaced Gemini CLI with Antigravity for most accounts on 2026-06-18. Its App, CLI and IDE read `.agents/skills` in the workspace, so the layout `export` writes needs no adapter; globally all three read `~/.gemini/config/skills`, and the App and CLI also `~/.agents/skills`. Documented limits: a preloaded SKILL.md body is cut at 24,000 bytes, one file read returns at most 800 lines or 46,080 bytes, and all user skills share a 20,000-token budget with custom subagents, workflows and MCP tools; over it, the largest items keep only their names. Read from the docs, not run.
- Track: subject, tooling
- Sources: https://antigravity.google/docs/skills/, https://antigravity.google/docs/hooks/, https://antigravity.google/docs/cli/gcli-migration/, https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/
- Magnitude: 0.3
- Applied: protocol/PORTABILITY.md, Per-environment notes
