---
type: decision
updated: 2026-12-26
---

# Two tolerances

**Decision:** `cross-branch-tolerance` (20%) decides whether a job fails. `update-tolerance` (5%) decides whether new results are saved.
**Why:** with one value, small changes caused constant baseline commits.
**Instead of:** one shared tolerance.

Callers with noisy benchmarks can raise `update-tolerance` to get fewer commits. See [saved results](../areas/saved-results.md).
