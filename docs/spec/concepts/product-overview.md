---
type: concept
updated: 2026-12-27
---

# Product overview

**Promise:** add one action block, and slower code is caught before it reaches the main branch.

**Problem.** Maintainers who care about speed have no easy way to catch slowdowns in CI. A benchmarking service is
too much for one library, and timing something locally does not stop a merge.

**Users.** Maintainers of Python libraries and applications, usually alone or in a small team. They already use
pytest and GitHub Actions, and do not want to run benchmark infrastructure.

**Answer.** The action runs the project's own pytest-benchmark suite, compares it, posts one table on the pull
request and fails the job on a slowdown. Results are kept in the project's repository.

**First user.** The action is built for `indexed`. That project dropped it because stored results were too noisy on hosted
runners, and uses it again since v1.1.0, with `compare: base`. See [milestones](milestones.md).

See [principles](principles.md) and [requirements](requirements.md).
