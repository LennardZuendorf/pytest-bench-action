---
type: area
updated: 2026-12-26
code:
  - scripts/benchmark_ab.py
  - action.yml
---

# Same-job comparison

`compare: base` measures the pull request's base and its merged result one after the other in the same job. The runner's
CPU model no longer matters, which makes this the mode for hosted runners.

- A benchmark counts as slower when its fastest round is slower than `cross-branch-tolerance` allows.
- A slowdown is measured a second time before it fails the job.
- The verdict is `pass`, `regression` or `invalid`. Invalid means the comparison was not fair, and it fails the job.
- `base-ref` compares with another version, such as the last release in a scheduled run.

How it works: [`compare: base`](../tech/compare-base.md).
Why: [same-job comparison is a second mode](../decisions/same-job-comparison-mode.md).
