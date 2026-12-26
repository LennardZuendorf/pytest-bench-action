---
type: decision
updated: 2026-12-26
---

# Generated baselines are only checked for valid JSON

**Decision:** saved files end with a newline, and pre-commit's whitespace hooks leave `.benchmarks/baselines/` alone. `check-json` still reads it.
**Why:** pre-commit.ci failed on files written by the action.
**Instead of:** formatting generated files, or not checking them at all.

See [saved results](../areas/saved-results.md).
