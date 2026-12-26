---
type: decision
updated: 2026-12-26
---

# Results are committed to the pull request branch

**Decision:** new results are committed to the pull request's own branch, for pull requests from the same repository. They reach the target branch with the merge.
**Why:** protected branches reject direct pushes, and a second run after the merge would only repeat the work.
**Instead of:** pushing to the target branch after a merge.

See [saved results](../areas/saved-results.md).
