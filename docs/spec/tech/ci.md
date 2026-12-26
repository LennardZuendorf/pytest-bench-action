---
type: tech
updated: 2026-12-26
applies:
  - .github/workflows/ci.yml
  - scripts/changes.py
  - Taskfile.yml
---

# CI

`ci.yml` runs on pull requests (drafts are skipped) and on `main`, with the same structure as the `indexed` repository.
Each job but the two benchmark jobs is also a Task command. `uv run task check` picks the same checks locally.

| Job | Runs |
|---|---|
| `changes` | `scripts/changes.py detect`: which parts the changed files can affect |
| `lint` | ruff, ty, actionlint |
| `test` | unit tests, coverage of at least 85% |
| `e2e` | `scripts/selftest.sh` |
| `bench` | the action on itself with `compare: base`; pull requests and manual runs only |
| `bench-baseline` | the same in `baseline` mode with a read-only token; pull requests and manual runs only |
| `ci` | `scripts/changes.py gate`: the one check to require |

- **A rule lists the parts that run for a path.** A path without a rule, or a failed comparison, runs everything. A new
  top-level folder needs a rule and a case in `tests/test_changes.py`.
- **Results commits skip CI.** `bench` may push a `[skip ci]` commit, which would leave a required `ci` check pending
  forever. The `ci` job therefore reports its own result on the commit named by `baseline-commit`.
- **Only `bench` commits.** `bench-baseline` cannot push, so `.benchmarks/baselines/main.json` does not update itself.
  A pull request that removes a benchmark from `bench/` fails both benchmark jobs and needs the `benchmark-override` label.
  Remove the benchmark from that file in the same pull request, or later ones fail too.
