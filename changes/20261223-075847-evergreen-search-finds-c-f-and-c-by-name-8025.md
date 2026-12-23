### C-20261223-8 · 2026-12-23 · search finds C#, F# and C++ by name
because: a harvest of github.com/sickn33/agentic-awesome-skills, whose own search had lost such names (method only, code written fresh). `search "C#"` found nothing, whatever the logs held: only letters and digits were read, and a lone letter is dropped as noise.
files: scripts/evergreen.py (SIGN_NAME_RE, search_tokens), scripts/test_evergreen.py (test_search_ranks_log_entries_across_registered_units)
One letter followed by # or ++ is now a word of its own, also in C++17 and C#/C++. PR#12, x+y and a drive letter are read as before. `trigger-lint` and `worth` use the same words, so they see these names too.
verified: the new assertions fail on the old code. On the 3,913 public skill descriptions of that repository, 9 name C# and 9 name C++: 0 of 18 found before, 18 of 18 after, nothing else returned.
