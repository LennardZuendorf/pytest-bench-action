---
type: concept
updated: 2026-12-27
---

# Milestones

| Milestone | Closed when | State |
|---|---|---|
| **1. Usable action** | Comparison, comment and saved baseline work on a real suite, and `@v1` resolves | Done: v1.0.0 to v1.0.3 are tagged |
| **2. Reliable on hosted runners** | v1.1.0 is published, and `indexed` uses `compare: base` from that release: as a blocking check on pull requests, and weekly against its last release | Current: only the first weekly run is missing |

**Evidence for milestone 2:** v1.1.0 is published. Since 2026-12-26, `indexed` pins it with
`compare: base`. It has run successfully on pull requests there, where a failure blocks the merge. The weekly workflow is
set up the same way against the last release, but has not run yet.

**Current focus:** see that weekly run succeed, then close milestone 2.

What comes next is the owner's open decision. Milestone 3 is not chosen yet; candidates are in
[strategy questions](../questions/strategy-questions.md).
