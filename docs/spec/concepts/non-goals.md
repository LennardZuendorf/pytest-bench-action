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
- Pull requests from forks save no results and get no comment, because their token is read-only. The report is in the job
  summary.

Whether a limit should change is a [strategy question](../questions/strategy-questions.md).
