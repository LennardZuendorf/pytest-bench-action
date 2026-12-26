---
type: concept
updated: 2026-12-26
---

# Requirements

The action must:

1. Work with `github-token` and `benchmark-run-command` alone. Every other input has a default.
2. Run any pytest-benchmark suite with the command the project already uses.
3. Compare only results from the same hardware, or measure both sides in one job.
4. Fail the job on a slowdown above the tolerance or a removed benchmark, after the report is published.
5. Accept a new benchmark without failing.
6. Keep results in the caller's repository, without the raw timings.
7. Never push to the target branch, and never start a CI loop with its own commit.
8. Compare and report for pull requests from forks, and commit nothing there. `compare: baseline` does not meet this yet,
   see [limits](non-goals.md).
9. Let a maintainer accept a slowdown for one pull request, with the slowdown still shown.
