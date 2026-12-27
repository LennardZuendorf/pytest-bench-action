---
type: area
updated: 2026-12-26
code:
  - scripts/benchmark_baseline.py
  - scripts/benchmark_ab.py
---

# Saved results

The action commits results to the caller's repository, below `baselines-dir`.

| Mode | File | Used for |
|---|---|---|
| `compare: baseline` | `<branch>.json` | the comparison itself |
| `compare: base` | `<branch>/<hardware key>.json` | information: how far results drifted |

- `<branch>` is the target branch of the pull request. The commit goes to the pull request's own branch.
- A file is saved when there is none yet, a result changed by more than `update-tolerance`, or the benchmarks changed.
- `compare: baseline` also replaces it when the hardware differs, and saves even when the job fails for a slowdown. It never saves
  unreadable results.
- `compare: base` saves only on a pass or a waived regression.
- Raw timings are removed, which makes the files about 99% smaller.

Why: [results live in the repository](../decisions/results-in-the-repository.md) and
[results are committed to the pull request branch](../decisions/commit-to-the-pull-request-branch.md).
