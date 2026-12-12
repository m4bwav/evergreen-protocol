### C-20261212-1 · 2026-12-12 · The plugin logs its own changes as one file per change
because: owner request 2026-12-12. Every pull request added its entry at the top of CHANGELOG.md and set the version, so two open pull requests conflicted there; the union merge in .gitattributes is not applied when a host merges a pull request (section 10).
files: evergreen.json (files.changelog_fragments), changes/README.md (new), AGENTS.md (Style), CHANGELOG.md (header), scripts/test_evergreen.py (FragmentsSync: the copied plugin already has changes/)
The plugin's own unit opts into changelog fragments. A pull request adds one file in changes/ and leaves CHANGELOG.md and the version alone. A release folds the files in with `changes fold . --version X.Y.Z`, sets the version and pushes the tag.
