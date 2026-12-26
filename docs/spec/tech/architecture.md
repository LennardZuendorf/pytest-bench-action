---
type: tech
updated: 2026-12-26
applies:
  - action.yml
  - scripts/*
---

# Architecture

| Part | Responsibility |
|---|---|
| `action.yml` | inputs, outputs, order of steps, comments, the step that fails the job |
| `scripts/benchmark_ab.py` | `compare: base`: measure, judge, save, report |
| `scripts/benchmark_compare.py` | comparison with a stored baseline, update check, hardware key |
| `scripts/benchmark_baseline.py` | save, load and list stored baselines |
| `scripts/changes.py` | this repository's CI: which checks to run, and the final gate |
| `scripts/selftest.sh`, `bench/` | the pipeline against a real benchmark suite |
| `tests/` | unit tests, real pytest-benchmark output, real git repositories, step wiring |

**Rules**

- Scripts import only the standard library. See [the decision](../decisions/composite-action-stdlib-only.md).
- Scripts talk to the shell through [exit codes](exit-codes.md) and `$GITHUB_OUTPUT`, never through parsed messages.
- Steps are safe to run again. Saving overwrites the same file.
- Files are read and written as UTF-8.
- New steps pass inputs to the shell through environment variables. The `baseline` steps still expand them in the script.

Third-party actions are listed in `action.yml`: checkout, setup-python, add-and-commit, github-script, upload-artifact.
