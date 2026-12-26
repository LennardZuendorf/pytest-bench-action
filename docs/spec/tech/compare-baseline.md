---
type: tech
updated: 2026-12-26
applies:
  - scripts/benchmark_compare.py
  - scripts/benchmark_baseline.py
  - action.yml
---

# `compare: baseline`

The steps are in `action.yml`, the comparison in `scripts/benchmark_compare.py`.

- **Baselines.** Against the target branch: `<baselines-dir>/<target branch>.json` from `origin/<target branch>`, on pull
  requests only. Against the previous commit: the file of the current branch from `HEAD~1`, which is why the checkout has
  depth 2. A missing file skips that comparison.
- **File names.** `/`, `\`, space and `.` in a branch name become `_`.
- **Judgement.** Benchmarks are matched by name and compared on the mean, with `cross-branch-tolerance` for both
  comparisons. Slower than allowed or missing fails; new passes.
- **Hardware key.** CPU model, architecture, core count and system. The hostname counts only when the results have no CPU
  data. A different key gives exit code 3. `enforce-same-node` then skips with a warning (default) or fails.
- **No comparison.** Unreadable results or baselines, bad tolerances and crashes fail the job, and so does different hardware
  with `enforce-same-node`. None of these is a regression: `regression-detected` stays `false` and the label does not
  waive them. A slowdown in the other comparison is still reported.
- **Unusable results.** The results file is first compared with itself. If that fails, the update check and both save steps
  are skipped, so such results are never saved.
- **Update.** On pull requests, results are checked against the target branch's baseline with `update-tolerance`. Faster,
  slower, new and missing benchmarks all count as a change, and so does different hardware.
- **Commit.** A pull request is measured at its branch tip, not as merged, because results can only be pushed to a real
  branch. This is an accepted trade-off. Only for pull requests from the same repository. The file is named after the target branch and lands there
  with the merge.
- **Forks.** The comment step writes the same report to the job summary and makes no API call.
- **Failing.** The last step fails the job, after the comment and the upload. The label waives a slowdown only.

Codes: [exit codes](exit-codes.md). Behaviour for users:
[stored-baseline comparison](../areas/stored-baseline-comparison.md).
