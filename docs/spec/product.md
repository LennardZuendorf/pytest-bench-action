---
type: hub
updated: 2026-12-26
---

# Product

A GitHub Action that turns an existing pytest-benchmark suite into a merge check. It compares a pull request
with earlier results, shows the difference in one comment and fails when something got slower.

How it is built: [tech.md](tech.md). What comes next: [plan.md](plan.md). How results are shown: [design.md](design.md).

## Direction

- [Product overview](concepts/product-overview.md): the problem, the users and the promise.
- [Principles](concepts/principles.md): the rules every change must keep.
- [Requirements](concepts/requirements.md): what the action must do.
- [Non-goals and limits](concepts/non-goals.md): what it leaves out, and what is untested.

## Areas

- [Same-job comparison](areas/same-job-comparison.md): `compare: base`, for hosted runners.
- [Stored-baseline comparison](areas/stored-baseline-comparison.md): `compare: baseline`, the default.
- [Saved results](areas/saved-results.md): what is committed to the caller's repository.
- [Pull request report](areas/pull-request-report.md): comment, waiver label and outputs.

## Product decisions

- [Results live in the repository](decisions/results-in-the-repository.md)
- [Same-job comparison is a second mode](decisions/same-job-comparison-mode.md)
- [Regressions are waived per pull request](decisions/waive-per-pull-request.md)
- [Two tolerances](decisions/two-tolerances.md)
