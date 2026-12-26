---
type: decision
updated: 2026-12-26
---

# Results commits skip CI

**Decision:** every commit made by the action carries `[skip ci]`.
**Why:** otherwise each results commit starts a run that can commit again, forever.
**Instead of:** filters in every caller's workflow.

A required check would then stay pending on that commit. In `compare: base`, `baseline-commit` names it so the caller can report the status there. See [CI](../tech/ci.md).
