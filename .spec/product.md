---
type: entrypoint
scope: product
children: []
updated: 2026-12-26
---

# pytest-bench-action — Product

A reusable GitHub Action that automates performance regression detection for Python projects. It runs pytest-benchmark on every push and pull request, stores per-branch baselines in the repository, and posts a formatted comparison table as a PR comment — so slow-downs are caught before they merge.

**One-liner:** Drop-in GitHub Action that catches Python performance regressions before they reach main.

---

## Story

Python maintainers who care about performance have no low-friction way to catch regressions in CI. Standing up a benchmarking service is overkill for a single library, and ad-hoc local timing doesn't gate merges. pytest-bench-action turns an existing pytest-benchmark suite into a merge gate: baselines live in the repo, comparisons run on every push and PR, and a regression fails the check with a readable table — no external infrastructure to own.

---

## Requirements

At a project level, pytest-bench-action must:

1. **Adopt with one action block.** Two required inputs (`github-token`, `benchmark-run-command`); everything else defaults.
2. **Compare only like-for-like.** Baselines are tied to runner node identity; cross-machine comparison is blocked, never silently wrong.
3. **Keep state in the repo.** Baselines are committed alongside code — versioned, diffable, no external store.
4. **Fail loudly, pass quietly.** Regressions surface as a failing step with a table; clean runs leave one PR comment and no noise.
5. **Run anywhere without setup.** Action scripts use Python stdlib only — no `pip install` on the runner.

---

## Design Principles

1. **Zero friction to adopt.** One action block, one required command. Works with any pytest-benchmark suite — no config files, no sidecar services, no external storage.
2. **No false positives from environment drift.** Baselines are tied to machine node identity. Cross-machine comparison is blocked by design.
3. **Baselines live in the repo.** Committed alongside code, versioned, diffable. No external state to lose or sync.
4. **Fail loudly, pass quietly.** Regressions surface as a failing step with a clear table. A clean run leaves a single PR comment and no noise.
5. **Stdlib-only scripts.** No `pip install` in the action. Python 3.x stdlib is the only dependency — works on any runner image without setup.

---

## Target User

Python library or application maintainers running pytest who want continuous performance tracking without standing up a dedicated benchmarking service. They're comfortable with GitHub Actions YAML but don't want to own benchmark infrastructure. Primary persona: a solo or small-team open-source maintainer.

---

Feature-level detail was collapsed into this root spec and the code once shipped
(see [tech.md](tech.md) Implementation Map). Priorities:

| Feature | Priority | Lives in |
|---------|----------|----------|
| **Composite action definition** | P0 | `action.yml` |
| **Baseline management** | P0 | `scripts/benchmark_baseline.py` |
| **Comparison engine** | P0 | `scripts/benchmark_compare.py` |
| **PR comment with results table** | P0 | `action.yml` (github-script step) |
| **Per-test threshold map** | P1 | `action.yml` (PR comment) |
| **Configurable node enforcement** (`enforce-same-node`) | P1 | `action.yml` + `scripts/benchmark_compare.py` |
| **Same-job base comparison** (`compare: base`) | P1 | `scripts/benchmark_ab.py` + `action.yml` |
| **Per-PR regression override** (`override-label`) | P1 | `action.yml` |
| **Integration test suite** | P0 (release gate) | `tests/` |
| **Self-test / dogfood CI** | P0 (release gate) | `scripts/selftest.sh`, `.github/workflows/` |
| **Example workflow** | P1 | `docs/example-workflow.yml` |

## Implementation Phases

| Phase | Goal | Exit Criteria |
|---|---|---|
| **1: Core action** | Baseline save/load, comparison, PR comment, baseline commit | Manual end-to-end test passes on a real repo |
| **2: Release hardening** | Tests, example workflow, CHANGELOG, v1 tag, Marketplace listing | CI green, README complete, Marketplace live |

Release-gate sequencing and status live in [plan.md](plan.md).

---

## Product Decisions

1. **Baselines committed to the repo.** Avoids external state and makes baselines auditable via git blame/log. Trade-off: slight repo size growth (mitigated by stripping raw `data` arrays).
2. **Never compare across machines; gate on hardware, not hostname.** A cross-machine comparison is never emitted — silent wrong numbers would be worse than none. But the original gate keyed on `machine_info.node` (the hostname), which GitHub-hosted runners randomize per job, so it false-skipped/failed every run after the first. Comparability is now keyed on a **CPU/system fingerprint** (`cpu.brand_raw` + arch + core count + `system`), so the same hardware compares even when the node name changes; only genuinely different hardware is rejected (falls back to `node` when no `cpu` block exists). On a hardware mismatch, `enforce-same-node` (default `"false"`) skips with a visible `::warning::` + `comparison-skipped` output; `"true"` hard-fails (stable/self-hosted). The script signals a mismatch with a dedicated exit code (`3`) so "cannot compare" is never conflated with "regressed" (`1`). *(Supersedes the earlier "node check is always a hard failure" decision.)*
3. **Accepted regressions are waived per-PR, not repo-wide.** `override-label` (default `benchmark-override`) lets a maintainer merge one intentionally-slower PR without loosening tolerances for everyone. The regression is still detected and shown (`regression-overridden`, PR-comment banner) — only the job failure is suppressed. Opt-in, self-clearing (remove the label), `pull_request`-only; never a blanket toggle.
4. **Single PR comment, deduplicated.** Previous bot comments are deleted before posting to keep PR threads clean. One comment per run, always fresh.
5. **`[skip ci]` on baseline commits.** Prevents infinite CI loops when the action commits an updated baseline. Non-negotiable.
6. **Two compare modes; `baseline` stays the default.** Stored results come from another run, and hosted runners change CPU model between runs; even on one model the same code varied by up to 37%. `compare: base` measures the base and the merged result in one job and judges only that. Results are still saved, per CPU model, and shown as information. An unfair measurement is `invalid` and fails; the label waives it, or a PR that changes test data could never merge. (2026-12-26)
7. **`update-tolerance` separate from `cross-branch-tolerance`.** Baseline updates only trigger when performance genuinely shifts (default 5%), not on every noisy run.

---

## v1 Release Criteria

A release is ready when ALL of the following are true.

### Functionality
- [x] Composite action runs end-to-end on a real pytest-benchmark suite — the full script pipeline is proven against real pytest-benchmark 5.x output by `scripts/selftest.sh` and the real-output unit tests (2026-06-11); the GitHub-hosted run is exercised by the `bench` job in `ci.yml` on the next push/PR
- [x] Regressions fail the job, after the PR comment and artifact are published (2026-06-10)
- [x] Baseline save/load/list works correctly
- [x] Comparison detects regressions and new/missing benchmarks
- [x] PR comment posts and deduplicates correctly
- [x] Baseline commits include `[skip ci]`
- [x] Comparability is gated on a CPU/system fingerprint (not the hostname), so hosted runners compare on the same CPU; a genuine hardware mismatch is handled per `enforce-same-node` — skipped with a `::warning::` + `comparison-skipped` output by default, or hard-failed when `"true"` (2026-07-11)
- [x] Accepted regressions can be waived per-PR via the `override-label` — still reported, non-blocking (2026-07-11)
- [x] Threshold map evaluated per-test in PR comment

### Testing
- [x] `tests/` directory with realistic JSON fixtures exists (incl. a real
  pytest-benchmark 5.x output fixture)
- [x] `tests/test_benchmark_baseline.py` covers save, load, list, sanitization, utf-8
- [x] `tests/test_benchmark_compare.py` covers pass/fail/new/missing/node-mismatch/tolerance
- [x] `tests/test_real_output.py` proves the scripts handle real pytest-benchmark output
- [x] `scripts/selftest.sh` runs the full pipeline against a real suite (`bench/`)
- [x] All tests pass: `python -m pytest tests/` (49 tests, 2026-06-11)

### Documentation
- [x] `README.md` with inputs/outputs table and basic usage
- [x] `README.md` troubleshooting section (first run, node mismatch, fork PRs, `[skip ci]`)
- [x] `docs/example-workflow.yml` — complete reference workflow
- [x] `CHANGELOG.md` — v1 feature set documented

### Release Infrastructure
- [x] `branding:` block added to `action.yml` (`icon: bar-chart-2`, `color: yellow`) — required for Marketplace listing (2026-06-11)
- [x] Release automation: `.github/workflows/release.yml` (test-gated tags + draft Release from CHANGELOG) and `docs/RELEASING.md` runbook (2026-06-11)
- [ ] `v1.0.0` git tag + `v1` floating tag — **one workflow run** after PR #3 merges (Actions → Release → `version: v1.0.0`)
- [ ] GitHub Release published; "Publish this Action to the GitHub Marketplace" ticked; category CI / Testing — **manual by design** (requires 2FA + Marketplace Developer Agreement, see RELEASING.md)
- [ ] Marketplace listing verified live; `uses: lennardzuendorf/pytest-bench-action@v1` resolves

---

## Known Limitations (v1)

- **Linux-only validation.** Tested on `ubuntu-latest` only; Windows/macOS runners untested.
- **Single benchmark file.** Only one `benchmark-results-file` per run; multi-file not in scope.
- **No historical trending.** Baselines track the most recent run only.
- **Fork PRs skip baseline commit.** By design — no write access from forks. Noted in README.
- **Default Python 3.14** may not be available on all runner images; users should pin to a stable version.
