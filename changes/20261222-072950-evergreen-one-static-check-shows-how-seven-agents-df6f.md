### R-20261222-1 · 2026-12-22 · One static check shows how seven agents load a skill
- Summary: NVIDIA's SkillEvaluator (Apache-2.0) records the request that each agent sends to its model and publishes what its loader does with a skill. `skillevaluator harness-check <folder>` then says for Claude Code, Codex, Copilot CLI, Hermes, OpenClaw, OpenCode and pi whether a skill loads, loads in part or is dropped, without a model call: 206 skills in 37 seconds. Causes found: front matter that is not valid YAML, a description over 1,024 characters, a nested SKILL.md that loads as a skill of its own, `${CLAUDE_SKILL_DIR}` left as text outside Claude Code. Its profiles name the version they were checked on and can be out of date: Claude Code 2.1.354 listed a description that the profile calls lost.
- Track: testing, tooling
- Sources: https://docs.nvidia.com/skills/skillevaluator/harness-check, https://docs.nvidia.com/skills/skillevaluator/tier1-reference, https://github.com/NVIDIA/SkillEvaluator
- Magnitude: 0.3 (a fault that no test in one host can show)
- Applied: C-20261222-2
