---
type: lessons
updated: 2026-12-26
---

# Lessons

Rules learned from failures. Add one entry per lesson.

### Results commits without `[skip ci]` loop forever
**Pattern:** The action commits results back to the repository. Without `[skip ci]` that push started a run, which committed again.
**Rule:** Every results commit carries `[skip ci]`.
**Tags:** ci, baselines
**Date:** 2026-06-08

### The hostname does not identify a runner's hardware
**Pattern:** Comparability was checked on `machine_info.node`. Hosted runners get a new hostname for every job, so every comparison after the first run failed. A second trap: mixing `system` into the key of results without a `cpu` block gives old files a different key.
**Rule:** Compare the hardware key (CPU model, architecture, core count, system). Fall back to `node` only when there is no `cpu` block. Never show a comparison across different hardware.
**Tags:** comparison, runners
**Date:** 2026-07-11

### A third-party import in `scripts/` breaks callers
**Pattern:** The scripts run in the caller's environment, where only Python itself is certain to exist.
**Rule:** Import only the standard library in `scripts/`.
**Tags:** scripts
**Date:** 2026-06-08

### A shallow checkout hides the previous commit
**Pattern:** `git show HEAD~1:...` fails with the default depth of 1, and the failure is silent.
**Rule:** Check out with `fetch-depth: 2`.
**Tags:** git, action
**Date:** 2026-06-08

### Forks cannot push results
**Pattern:** Pull requests from forks get a read-only token, so a commit step fails there.
**Rule:** Commit results only for pull requests from the same repository.
**Tags:** forks, baselines, action
**Date:** 2026-06-08

### The default Python may be missing on old runner images
**Pattern:** The default follows the latest stable Python, which older images may not offer.
**Rule:** When a caller's setup fails, check first whether `python-version` needs a fixed older version.
**Tags:** python, runners
**Date:** 2026-06-08

### `shell: bash` stops at the first error
**Pattern:** GitHub runs these steps with `-eo pipefail`. In `some_command; EXIT_CODE=$?` the second part never runs after a failure. This broke both the regression report and the baseline update without a message.
**Rule:** Capture expected failures with `EXIT_CODE=0; some_command || EXIT_CODE=$?`, or use `if`.
**Tags:** shell, action
**Date:** 2026-06-10

### Unindented text ends a `script: |` block
**Pattern:** A multiline JavaScript string that starts at column 0 ends the YAML block and makes `action.yml` invalid.
**Rule:** Build long texts as a list of lines joined with `'\n'`, and load `action.yml` with a YAML parser before pushing.
**Tags:** action, yaml
**Date:** 2026-06-10

### Files without an explicit encoding depend on the runner
**Pattern:** `open()` and `read_text()` use the system's encoding. Benchmark names can contain other characters.
**Rule:** Pass `encoding="utf-8"` for every file. In tests, compare parsed JSON, because `json.dumps` escapes such characters.
**Tags:** scripts, files
**Date:** 2026-06-10

### The target branch is not always `main`
**Pattern:** A fixed `main` broke the comparison for repositories with another integration branch.
**Rule:** Use `github.base_ref`, and scratch files whose names cannot be a branch.
**Tags:** git, action
**Date:** 2026-06-10

### Expanding inputs inside `run:` allows shell injection
**Pattern:** `${{ inputs.x }}` in a script is replaced before the shell starts, so a crafted value runs as code before any check.
**Rule:** Pass inputs through `env:` and use `"$NAME"` in the script.
**Tags:** security, workflows
**Date:** 2026-06-11

### Loosening limits for one slow pull request weakens all of them
**Pattern:** Raising the tolerance for one intended slowdown lowers the protection for every later change.
**Rule:** Waive the one pull request with the label. Read the label from the event, and only on pull requests.
**Tags:** override, regressions
**Date:** 2026-07-11

### One exit code for two reasons hides the difference
**Pattern:** Different hardware and a real slowdown both ended with 1, so the job failed for the wrong reason. Unreadable files and Python crashes also ended with 1 and were reported as a slowdown.
**Rule:** Give each reason the shell must tell apart its own exit code. Keep 1 away from crashes: catch them and exit with another code. Do not search messages.
**Tags:** exit-codes, scripts
**Date:** 2026-07-11

### Timings from another run cannot decide on a hosted runner
**Pattern:** The hardware check prevents wrong comparisons, not noise: the same code varied by up to 37% between runs on one CPU model. Even within one job a burst of load can hit one side: in one of three local runs, unchanged code looked 65% slower.
**Rule:** On hosted runners measure both sides in one job, compare the fastest round, and measure a slowdown again before failing.
**Tags:** comparison, runners, noise
**Date:** 2026-12-26

### A crash can look like a pass
**Pattern:** A step that fails only on `regression` stays green when the script crashed and wrote no verdict.
**Rule:** Fail on everything that is not `pass`. The label never waives a crash.
**Tags:** verdict, action
**Date:** 2026-12-26

### Both sides of a comparison can run the same code
**Pattern:** A project installed before the action, or found through `$GITHUB_WORKSPACE`, is the head's code. The base then imports it too, every change is 0% and the job is green.
**Rule:** Hide outer Python environments and give each side its own workspace, so a wrong setup fails.
**Tags:** comparison, isolation
**Date:** 2026-12-26

### Editing the old comment leaves outdated rows
**Pattern:** An edited comment kept results of benchmarks that no longer existed.
**Rule:** Post a new comment and delete the old one.
**Tags:** comment, action
**Date:** 2026-06-08
