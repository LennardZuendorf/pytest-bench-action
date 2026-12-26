# pytest-bench-action

<img src="docs/assets/icon.svg" alt="" width="96" align="right">

**Fail a pull request when it makes your pytest benchmarks slower.**

[![release](https://img.shields.io/github/v/release/LennardZuendorf/pytest-bench-action?sort=semver&label=release&labelColor=2A2A30&color=FFC53D)](https://github.com/LennardZuendorf/pytest-bench-action/releases/latest)
[![ci](https://img.shields.io/github/actions/workflow/status/LennardZuendorf/pytest-bench-action/ci.yml?branch=main&label=ci&labelColor=2A2A30)](https://github.com/LennardZuendorf/pytest-bench-action/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-5C5C66?labelColor=2A2A30)](LICENSE)

[Usage](#usage) · [Inputs](#inputs) · [Outputs](#outputs) · [How it works](#how-it-works) · [Troubleshooting](#troubleshooting)

A GitHub Action that runs your [pytest-benchmark](https://pytest-benchmark.readthedocs.io/)
suite, compares the results with a baseline stored in your repository and posts a table on the
pull request. There is no server or account to set up: baselines are JSON files that change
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

## Inputs

| Input | Required | Default | Description |
| --- | --- | --- | --- |
| `github-token` | **Yes** | | `${{ secrets.GITHUB_TOKEN }}` |
| `benchmark-run-command` | **Yes** | | Shell command that runs the benchmarks and writes the JSON file |
| `setup-command` | No | `""` | Shell command that installs dependencies |
| `pre-benchmark-command` | No | `""` | Warm-up command, run after the setup command |
| `python-version` | No | `"3.14"` | Python version to set up |
| `benchmark-results-file` | No | `benchmark-results.json` | Path of the JSON file that the run command writes |
| `cross-branch-tolerance` | No | `20` | Slowdown in percent that is allowed before the job fails |
| `update-tolerance` | No | `5` | Change in percent, slower or faster, after which the baseline is updated. New and removed benchmarks always update it |
| `baselines-dir` | No | `.benchmarks/baselines` | Folder in your repository that holds the baselines |
| `threshold-map` | No | `""` | JSON map from part of a test name to a limit in seconds, for example `{"search": 5.0}`. Shown as pass or fail in the comment; it does not fail the job. Tests without a match use 1 second |
| `enforce-same-node` | No | `"false"` | `"true"` fails the job when the hardware differs from the baseline's, `"false"` skips that comparison. See [Runner hardware](#runner-hardware) |
| `override-label` | No | `benchmark-override` | Label that lets one pull request through despite a regression. See [Accept a known regression](#accept-a-known-regression) |

## Outputs

| Output | Description |
| --- | --- |
| `regression-detected` | `"true"` if a benchmark exceeded the tolerance or is missing |
| `regression-overridden` | `"true"` if a regression was waived by the label |
| `comparison-skipped` | `"true"` if a comparison was skipped because the hardware differs |
| `baseline-updated` | `"true"` if the run produced a new baseline for the pull request branch |
| `node` | Host name of the runner, from the benchmark results |

## How it works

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
6. Fail the job if there was a regression. This comes last, so you always get the report.

The action never pushes to the target branch, so it works with rules that require pull requests.
A `push` trigger is not needed.

### Runner hardware

Timings can only be compared on the same hardware. The action identifies hardware by CPU model,
architecture, core count and operating system, not by host name. GitHub-hosted runners get a new
host name for every job, but two runs on the same CPU model still compare.

GitHub's hosted runners use several CPU models, so some runs skip the comparison with a warning.
Shared machines also add noise, which `cross-branch-tolerance` has to absorb. For the most
reliable numbers, use a self-hosted runner and set `enforce-same-node: "true"`, so that a
different machine fails the job.

### Accept a known regression

To merge a pull request that is slower on purpose, add the `benchmark-override` label to it. The
comment and the outputs still report the regression, but the job passes. Remove the label to
enforce the check again.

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
| Python version not available | Set `python-version` to one that your runner image has |
| Baseline commits start other CI systems | The commit message ends with `[skip ci]`. If your CI ignores that, exclude commits that start with `chore(benchmark):` |

## Good to know

- **Fork pull requests never update the baseline**, because the action cannot push to a fork.
  Update it from a branch in your own repository.
- **Any base branch works.** The comparison uses the branch that the pull request targets, and each
  target branch has its own baseline file.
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

[MIT](LICENSE). This is an independent project. It is not affiliated with or endorsed by the
Python Software Foundation or the pytest and pytest-benchmark maintainers.
