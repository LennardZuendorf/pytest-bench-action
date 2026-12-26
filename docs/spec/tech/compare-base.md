---
type: tech
updated: 2026-12-26
applies:
  - scripts/benchmark_ab.py
  - action.yml
---

# `compare: base`

`scripts/benchmark_ab.py` does everything that needs no GitHub API call. The steps after it post the comment, upload the
raw results and fail the job, in that order.

- **Commits.** `pull_request_target` is refused, because it checks out the target branch. `github.sha` is checked out with
  depth 2. On a pull request it must be the merge of the event's head; its first parent is the base. `base-ref` replaces
  the base.
- **Measuring.** Each side gets a worktree and a virtual environment under `$RUNNER_TEMP`. The base runs completely, then
  the head. Python environments from before the action are dropped from `PATH`, and `GITHUB_WORKSPACE` is the side's
  worktree. Otherwise both sides could measure the head and always pass. GitHub's output, env, path and summary files are
  scratch files for these commands.
- **Confirming a slowdown.** If a benchmark is slower, only the run command runs again, base then head. Each benchmark
  keeps its faster measurement per side, which is also what is saved. A removed benchmark needs no second run. A second
  run that fails or has other benchmarks is invalid.
- **Verdict.** Benchmarks are matched by `fullname` and compared on `stats.min`. A crash leaves `verdict` empty, which the
  last step fails even with the label.
- **Saved results.** `<baselines-dir>/<target branch>/<hardware key>.json`. Drift is shown against the file in the base commit.
  Whether to save is decided against the file in the pull request head, so an unchanged run commits nothing. Results are
  saved only on a pass or a waived regression.
- **Commit.** Built with a temporary index on top of the tested head, so it holds one file. It is pushed without force, and
  a failed push is a warning. If an earlier attempt of the same run already pushed one, `baseline-commit` names it, so a
  re-run can correct the status on it.

Codes: [exit codes](exit-codes.md). Behaviour for users: [same-job comparison](../areas/same-job-comparison.md).
