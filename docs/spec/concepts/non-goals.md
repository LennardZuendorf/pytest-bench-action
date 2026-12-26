---
type: concept
updated: 2026-12-26
---

# Non-goals and limits

**Non-goals**

- A hosted service or an external results store.
- Comparing absolute timings between machines.

**Limits today**

- Tested on `ubuntu-latest` only. Windows and macOS are untested.
- One results file per run.
- Only the latest result is kept. Older ones are in the git history; there is no trend view.
- Pull requests from forks save no results, because their token cannot push.
- **Known gap:** in `compare: baseline`, the comment step also fails with a fork's read-only token. The job then fails
  without a report. `compare: base` reports in the job summary instead.
- **Known gap:** in `compare: baseline`, unreadable results, and different hardware with `enforce-same-node`, are reported
  as a slowdown.

Whether a limit should change is a [strategy question](../questions/strategy-questions.md).
