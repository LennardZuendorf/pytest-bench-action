# pytest-bench-action

<img src="docs/assets/icon.svg" alt="" width="96" align="right">

**Fail a pull request when it makes your pytest benchmarks slower.**

[![release](https://img.shields.io/github/v/release/LennardZuendorf/pytest-bench-action?sort=semver&label=release&labelColor=2A2A30&color=FFC53D)](https://github.com/LennardZuendorf/pytest-bench-action/releases/latest)
[![ci](https://img.shields.io/github/actions/workflow/status/LennardZuendorf/pytest-bench-action/ci.yml?branch=main&label=ci&labelColor=2A2A30)](https://github.com/LennardZuendorf/pytest-bench-action/actions/workflows/ci.yml)
[![license: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-5C5C66?labelColor=2A2A30)](LICENSE)

[Usage](#usage) · [Compare modes](#compare-modes) · [Inputs](#inputs) · [Outputs](#outputs) · [How it works](#how-it-works) · [Troubleshooting](#troubleshooting)

A GitHub Action that runs your [pytest-benchmark](https://pytest-benchmark.readthedocs.io/)
suite, compares the results with a baseline stored in your repository or with the pull request's
base, and posts a table on the pull request. There is no server or account to set up: baselines are JSON files that change
through normal pull requests.

## Usage

Create `.github/workflows/benchmark.yml` and adjust the two commands to your project:

```yaml
name: Benchmarks

on:
  pull_request:

concurrency:
  group: benchmark-${{ github.event.pull_request.number }}
  cancel-in-progress: true

permissions:
  contents: write
  pull-requests: write

jobs:
  benchmark:
    runs-on: ubuntu-latest
    steps:
      - uses: lennardzuendorf/pytest-bench-action@v1
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
          setup-command: pip install -e ".[dev]"
          benchmark-run-command: >
            pytest tests/benchmarks
            --benchmark-only
            --benchmark-json=benchmark-results.json
```

- Your setup command must install `pytest-benchmark`, and the run command must write the JSON file.
- The action checks out your repository itself, so you need no `actions/checkout` step.
- `contents: write` lets it commit the baseline to the pull request branch. `pull-requests: write`
  lets it post the comment.
- The `concurrency` group stops two runs from pushing a baseline to the same branch at once.

The first pull request has nothing to compare with. The action commits a baseline to its branch,
and comparisons start once that pull request is merged.

[docs/example-workflow.yml](docs/example-workflow.yml) shows every option and how to read the
outputs in a later step.

## Compare modes

`compare` sets what a pull request is judged against.

| Mode | Compares with | Use it when |
| --- | --- | --- |
| `baseline` (default) | Results saved by an earlier run | You have a self-hosted runner with fixed hardware, or running the suite twice takes too long |
| `base` | The pull request's base, measured in the same job | You use GitHub-hosted runners. Their CPU model changes between runs, and so do the timings |

```yaml
      - uses: lennardzuendorf/pytest-bench-action@v1
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
          compare: base
          setup-command: pip install -e ".[dev]"
          benchmark-run-command: >
            pytest tests/benchmarks
            --benchmark-only
            --benchmark-json=benchmark-results.json
```

In `base` mode the action:

1. Checks out the base and the merged result into two folders, each with its own virtual environment.
   It runs your three commands in the first, then in the second.
2. Compares the fastest round of each benchmark. Slower by more than `cross-branch-tolerance`, or
   removed, is a regression. A new benchmark passes. A slowdown is confirmed first: the run command runs
   once more on both sides, and the fastest round of both measurements counts.
3. Reports the result as `verdict`:
   - `pass`: the job passes.
   - `regression`: the job fails.
   - `invalid`: the job fails, because the two sides could not be compared fairly. Causes are a failed
     command, different hardware or Python versions, fewer than `min-rounds` rounds, or changed test
     data in `data-path`. The report names the cause.
4. Saves the results to the pull request branch, one file per target branch and CPU model
   (`.benchmarks/baselines/main/<cpu>.json`). Later runs on the same CPU model show the change since
   then. This is information only and never decides the result.

Things to know:

- **The label waives both failures.** A pull request with `override-label` passes on `regression` and
  on `invalid`. You need it to merge changed test data, or the first pull request that adds
  benchmarks, because its base has none. Invalid results are never saved.
- **Install everything in `setup-command`.** Python environments made before the action are hidden from
  your commands, because they hold the pull request's code for both sides. Use relative paths and no
  literal `${{ github.workspace }}`; `$GITHUB_WORKSPACE` points at the side being measured.
- **`uv sync` with `uv run` works**: each folder gets its own `.venv`. Avoid `uv pip install --system`. It
  bypasses the side's environment and installs both sides into the same Python.
- **Commands run in separate shells.** A `PATH` change in the setup command, also one through
  `$GITHUB_PATH`, does not reach the run command.
- **Use the `pull_request` trigger.** The action stops on `pull_request_target`, which would test the
  target branch.
- **`base-ref` compares with any branch, tag or full commit SHA**, for example the last release in a
  weekly run. Only pull requests save results.
- **Two open pull requests can change the same results file.** GitHub starts no `pull_request` runs while
  a pull request has a merge conflict, so resolve it first. Take the target branch's file; the next run
  updates it if needed.

### Required checks and the results commit

The commit with the saved results is marked `[skip ci]`, so no workflow runs on it. A required check
would stay pending there. The `baseline-commit` output holds its SHA, so you can report the check
yourself. The commit sits directly on the tested commit and changes only files in `baselines-dir`.

```yaml
jobs:
  benchmark:
    runs-on: ubuntu-latest
    permissions:
      contents: write
      pull-requests: write
    outputs:
      baseline_sha: ${{ steps.bench.outputs.baseline-commit }}
    steps:
      - id: bench
        uses: lennardzuendorf/pytest-bench-action@v1
        with:
          compare: base
          # ... the other inputs, as above

  ci: # the required check
    needs: [benchmark]
    if: always()
    runs-on: ubuntu-latest
    permissions:
      statuses: write
    steps:
      - id: gate
        env:
          PASSED: ${{ needs.benchmark.result == 'success' }}
        run: test "$PASSED" = true
      - if: ${{ !cancelled() && needs.benchmark.outputs.baseline_sha != '' }}
        env:
          GH_TOKEN: ${{ github.token }}
          SHA: ${{ needs.benchmark.outputs.baseline_sha }}
          STATE: ${{ steps.gate.outcome == 'success' && 'success' || 'failure' }}
        run: gh api "repos/$GITHUB_REPOSITORY/statuses/$SHA" -f state="$STATE" -f context=ci
```

## Inputs

| Input | Required | Default | Description |
| --- | --- | --- | --- |
| `github-token` | **Yes** | | `${{ secrets.GITHUB_TOKEN }}` |
| `benchmark-run-command` | **Yes** | | Shell command that runs the benchmarks and writes the JSON file |
| `setup-command` | No | `""` | Shell command that installs dependencies |
| `pre-benchmark-command` | No | `""` | Warm-up command, run after the setup command |
| `python-version` | No | `"3.14"` | Python version to set up |
| `compare` | No | `baseline` | `baseline` or `base`. See [Compare modes](#compare-modes) |
| `benchmark-results-file` | No | `benchmark-results.json` | Path of the JSON file that the run command writes |
| `cross-branch-tolerance` | No | `20` | Slowdown in percent that is allowed before the job fails |
| `update-tolerance` | No | `5` | Change in percent, slower or faster, after which the baseline is updated. New and removed benchmarks always update it |
| `baselines-dir` | No | `.benchmarks/baselines` | Folder in your repository that holds the baselines |
| `threshold-map` | No | `""` | JSON map from part of a test name to a limit in seconds, for example `{"search": 5.0}`. Shown as pass or fail in the comment; it does not fail the job. Tests without a match use 1 second. `baseline` mode only |
| `enforce-same-node` | No | `"false"` | `"true"` fails the job when the hardware differs from the baseline's, also with the label. `"false"` skips that comparison. `baseline` mode only. See [Runner hardware](#runner-hardware) |
| `override-label` | No | `benchmark-override` | Label that lets one pull request through despite a regression. See [Accept a known regression](#accept-a-known-regression) |
| `base-ref` | No | `""` | Branch, tag or full commit SHA to measure against. By default the first parent of the tested commit, which on a pull request is its base. `base` mode only |
| `min-rounds` | No | `3` | Fewest rounds a benchmark needs for a valid result. `base` mode only |
| `data-path` | No | `""` | Folder in your repository with benchmark test data. If it differs between the two sides, the result is `invalid`. `base` mode only |

## Outputs

| Output | Description |
| --- | --- |
| `regression-detected` | `"true"` if a benchmark exceeded the tolerance or is missing. A comparison that could not be made is not a regression: the job fails, but this stays `"false"` |
| `regression-overridden` | `"true"` if a regression was waived by the label |
| `comparison-skipped` | `"true"` if a comparison was skipped because the hardware differs |
| `baseline-updated` | `"true"` if the run produced a new baseline for the pull request branch. In `base` mode, only if it was pushed |
| `node` | Host name of the runner, from the benchmark results |
| `verdict` | `pass`, `regression` or `invalid`. Empty in `baseline` mode |
| `baseline-commit` | SHA of the pushed commit with the saved results, or empty. `base` mode only |

## How it works

This describes the default `baseline` mode. [Compare modes](#compare-modes) describes `base`.

1. Load the baseline of the target branch, and the one from the previous commit if there is one.
2. Run your benchmark command.
3. Compare the mean time of each benchmark with both baselines. A benchmark that is in the
   baseline but not in the run counts as a regression. A new benchmark passes.
4. Commit a new baseline to the pull request branch if a benchmark became slower or faster than
   the target branch's baseline by more than `update-tolerance`, was added or was removed. The
   same happens if there is no baseline yet or it comes from different hardware. The new baseline
   reaches the target branch when the pull request is merged.
5. Post the comment, replacing the previous one, and upload the results as an artifact that is
   kept for 30 days.
6. Fail the job if there was a regression, or if results or a baseline could not be read or compared.
   This comes last, so you always get the report. Unreadable results are never saved.

The action never pushes to the target branch, so it works with rules that require pull requests.
A `push` trigger is not needed.

### Runner hardware

Timings can only be compared on the same hardware. The action identifies hardware by CPU model,
architecture, core count and operating system, not by host name. GitHub-hosted runners get a new
host name for every job, but two runs on the same CPU model still compare.

GitHub's hosted runners use several CPU models, so some runs skip the comparison with a warning.
Shared machines also add noise, which `cross-branch-tolerance` has to absorb. For the most
reliable numbers, use a self-hosted runner and set `enforce-same-node: "true"`, so that a
different machine fails the job. That is not reported as a regression, and the label does not waive
it. If you change the machine on purpose, set the input to `"false"` in the pull request that brings
the new baseline. On hosted runners, [`compare: base`](#compare-modes) avoids the
problem by measuring both sides on one machine.

### Accept a known regression

To merge a pull request that is slower on purpose, add the `benchmark-override` label to it. The
comment and the outputs still report the regression, but the job passes. Remove the label to
enforce the check again. In `baseline` mode the label waives regressions only, not a comparison that could
not be made.

By default, GitHub does not start a `pull_request` workflow when a label changes. The label counts from your
next push. To have a label change start a run by itself, add it to the trigger:

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, labeled, unlabeled]
```

This does not help when the last commit on the branch is the action's own baseline commit: GitHub skips
`pull_request` workflows for a head commit marked `[skip ci]`. Push a commit of your own instead.

## Troubleshooting

| What you see | What it means |
| --- | --- |
| "No baseline found" | Expected on the first pull request. Merge it, and later ones are compared |
| "Comparison skipped" | The run used a different CPU than the baseline. See [Runner hardware](#runner-hardware) |
| "Performance regression detected" | A benchmark exceeded `cross-branch-tolerance` or is missing. The comment has the full table. If it is intended, [use the label](#accept-a-known-regression) instead of raising the tolerance for everyone |
| "Different hardware" | The run used a different CPU than the baseline, and `enforce-same-node` is `"true"`. This is not a regression. See [Runner hardware](#runner-hardware) |
| "Could not compare" | `baseline` mode could not read or compare the results or a baseline, or an input such as `cross-branch-tolerance` is not a number. This is not a regression, and the label does not waive it. The log and the comment show the message. Check that your run command writes `benchmark-results-file`. If the baseline is damaged, repair or delete its file on the target branch. If that branch only accepts pull requests, delete the file in one that also sets `compare: base`, which does not read it, and switch back afterwards |
| "The benchmark comment could not be posted" | Expected on a fork pull request. The report is in the job summary |
| "invalid" | `base` mode could not compare the two sides. The report names the cause. See [Compare modes](#compare-modes) |
| Python version not available | Set `python-version` to one that your runner image has |
| Baseline commits start other CI systems | The commit message ends with `[skip ci]`. If your CI ignores that, exclude commits that start with `chore(benchmark):` |

## Good to know

- **Fork pull requests never update the baseline**, because the action cannot push to a fork.
  Update it from a branch in your own repository.
- **Any base branch works.** The comparison uses the branch that the pull request targets, and each
  target branch has its own baseline file.
- **A fork pull request gets its report in the job summary**, because GitHub gives it a
  read-only token that cannot post a comment.
- **Baselines hold the latest results only.** There is no history or trend over time.
- **Tested on `ubuntu-latest`.** macOS and Windows runners are untested.

## Documentation

- [Example workflow](docs/example-workflow.yml), with every option and the reasons behind it
- [Changelog](CHANGELOG.md)
- [Releasing](docs/RELEASING.md), for maintainers

## Contributing

Run the checks that a pull request runs for your changes. They need [uv](https://docs.astral.sh/uv/).
Add `-- --all` to run everything, or run one part with `uv run task lint`, `test` or `e2e`.

```sh
uv run task check
```

Pull requests also run the action on this repository's own benchmarks. Conventions are in
[AGENTS.md](AGENTS.md).

## License

[Apache-2.0](LICENSE). This is an independent project. It is not affiliated with or endorsed by the
Python Software Foundation or the pytest and pytest-benchmark maintainers.
