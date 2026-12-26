---
type: hub
updated: 2026-12-26
---

# Tech

A composite action: `action.yml` wires the steps, and Python scripts from the standard library do the work.
Code is the source of truth. These notes hold the shape and the contracts.

## Architecture

- [Architecture](tech/architecture.md): files, dependencies and design rules.
- [Exit codes](tech/exit-codes.md): how scripts report to the shell.
- [`compare: base`](tech/compare-base.md): commits, measuring, verdict and saving.
- [`compare: baseline`](tech/compare-baseline.md): stored results, hardware check and update.
- [Runners](platform/runners.md): what the action needs from a runner.

## Delivery

- [CI](tech/ci.md): one change-aware workflow with one required check.
- [Release](tech/release.md): tags, changelog and Marketplace.

## Technical decisions

- [Composite action, standard library only](decisions/composite-action-stdlib-only.md)
- [Comparability depends on hardware, not hostname](decisions/gate-on-hardware.md)
- [Results are committed to the pull request branch](decisions/commit-to-the-pull-request-branch.md)
- [Results commits skip CI](decisions/skip-ci-on-results-commits.md)
- [Generated baselines are only checked for valid JSON](decisions/generated-baselines-in-pre-commit.md)

Mistakes and the rules they led to: [lessons.md](lessons.md).
