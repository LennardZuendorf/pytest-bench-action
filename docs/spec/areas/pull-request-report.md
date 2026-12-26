---
type: area
updated: 2026-12-26
code:
  - action.yml
  - scripts/benchmark_ab.py
---

# Pull request report

- **Comment.** The results and the comparison, replaced on every run. A pull request from a fork gets it as job summary.
- **Limits per test.** In `compare: baseline`, `threshold-map` maps part of a test name to a maximum time in seconds.
  The first match counts, the default is one second. It is shown in the comment only.
- **Waiver.** The label from `override-label` (default `benchmark-override`) lets one pull request pass although it is
  slower. In `compare: base` it also accepts an invalid measurement, but never a crash. In `compare: baseline` it
  does not accept a comparison that could not be made.
- **Outputs.** Later steps can read the result, for example `regression-detected`, `verdict` and `baseline-commit`.
- **Artifact.** The raw results are uploaded.

How it should read: [report design](../concepts/report-design.md).
Why a label: [regressions are waived per pull request](../decisions/waive-per-pull-request.md).
