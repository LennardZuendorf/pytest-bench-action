---
type: lessons
updated: 2026-12-26
---

# pytest-bench-action — Lessons & Gotchas

Mistakes made and rules to prevent repeating them. Review at the start of every
session. Tags make entries retrievable — scan for tags matching the work in hand.

---

## Hard-Learned Rules

### 1. `[skip ci]` is non-negotiable
The action commits baselines back to the repo. Without `[skip ci]` in the commit message, the push triggers another CI run, which triggers another baseline commit, forever. This has burned us before. Every baseline commit message must end with `[skip ci]`.

### 2. Gate comparability on hardware, not the hostname — and never fake a cross-machine comparison
The original gate compared `machine_info.node` (the runner hostname). That was the *wrong signal*: GitHub-hosted runners randomize the hostname every job, so cross-run comparison **false-failed forever after the first run** — the core feature was broken on the most common runner. Fix: key comparability on a **CPU/system fingerprint** (`machine_key()` = `cpu.brand_raw` + `arch` + `count` + `system`), falling back to `node` only when no `cpu` block exists. Same hardware compares even with a fresh hostname; genuinely different hardware is still rejected. Gotcha found in review: don't blend `system` into the fingerprint when there's no `cpu` block — a legacy payload with `system` but no `cpu` would key differently from a node-only payload; require a real `cpu` block before fingerprinting, else fall back to `node`. The script still exits with a **dedicated code (`3` = `NODE_MISMATCH_EXIT`)**, not `1`, so the action tells "cannot compare" from "regressed", and `enforce-same-node` (default `"false"`) skips-with-`::warning::` vs hard-fails (`"true"`). The rule that survives everything: **never emit a comparison across different machines** — skip it or fail, never fake it.

### 3. Stdlib only in `scripts/`
The action scripts run inside the caller's environment. We have no control over what's installed. Adding any `import requests` or similar will silently break every caller that doesn't have it. `json`, `pathlib`, `sys`, `datetime` — that's the full list.

### 4. `fetch-depth: 2` on checkout
`git show HEAD~1:...` for sequential baseline loading requires at least 2 commits of history. The default `fetch-depth: 1` (shallow clone) will cause `git show HEAD~1` to fail silently. Always specify `fetch-depth: 2`.

### 5. PR from fork can't commit
Forks don't have write access to the upstream repo. The baseline commit step is conditional on `github.event_name == 'push'`, not `pull_request`. Never remove that condition.

### 6. Default `python-version: "3.14"` may break
Python 3.14 may not be available on older runner images. When helping users debug, the first thing to check is whether `python-version` needs to be pinned to `"3.12"` or `"3.13"`. Decision (2026-06-10): the default tracks the latest stable Python; the README documents pinning.

### 7. `shell: bash` steps run under `-eo pipefail`
GitHub injects `bash --noprofile --norc -eo pipefail` for `shell: bash`. The pattern `some_command; EXIT_CODE=$?` is dead code — a non-zero exit kills the step before `$?` is read. Capture expected failures with `EXIT_CODE=0; some_command || EXIT_CODE=$?` (or `if some_command; then`). This silently broke regression reporting AND baseline auto-update until the 2026-06-10 audit.

### 8. Don't put column-0 lines inside `script: |` blocks
A multiline JS template literal whose content starts at column 0 terminates the YAML block scalar and makes the whole `action.yml` invalid. Build multiline strings (like the PR comment body) as an array of single-line strings joined with `'\n'`. Always run `python -c "import yaml; yaml.safe_load(open('action.yml'))"` before pushing — the file parsed fine in nobody's head and in no CI until it didn't.

### 9. Read/write files with explicit `encoding="utf-8"`
Bare `open()` / `Path.read_text()` use the locale encoding, which is not guaranteed UTF-8 on every runner. Benchmark JSON can carry non-ASCII test ids. All script file I/O passes `encoding="utf-8"`. (Note: `json.dumps` defaults to `ensure_ascii=True`, so non-ASCII is stored as `\uXXXX` escapes — lossless; assert on parsed values, not raw stdout, in tests.)

### 10. Don't hardcode `main` as the base branch
The cross-branch comparison uses `github.base_ref`, and a repo's default branch may not be `main`. The scratch baseline file is `_cross_baseline.json` (not a branch name) and the PR-comment label uses the real base ref. "Works with any suite, zero friction" includes repos that don't call their integration branch `main`.

### 11. Never template-expand workflow inputs into `run:` scripts
`${{ github.event.inputs.x }}` inside a `run:` block is string-substituted before the shell sees it — a crafted input is shell injection, and it executes *before* any in-script validation. Route inputs through `env:` (`env: VERSION: ${{ inputs.version }}`) and reference `"$VERSION"` in the script. Applied in `release.yml`.

### 12. Waive accepted regressions per-PR, never with a blanket toggle
When a PR is intentionally slower, loosening `cross-branch-tolerance` / `threshold-map` weakens detection for the whole repo. The `override-label` (default `benchmark-override`) waives the regression for **that one PR only** — still reported in the comment (`regression-overridden=true`), just non-blocking, and self-clearing when the label is removed. Read the label from the event payload (`contains(github.event.pull_request.labels.*.name, inputs.override-label)`), not an API call, and gate it on `github.event_name == 'pull_request'`. Never ship a repo-wide "ignore regressions" boolean that can be left on by default.

### 13. Distinct exit codes are the cleanest cross-layer signal
The action layer couldn't tell a node mismatch (`exit 1`) from a real regression (`exit 1`) — both looked identical, so a mismatch false-failed the job. Giving the script a **dedicated exit code** (`3`) for "cannot compare" let the shell branch on it (`[ "$EXIT_CODE" -eq 3 ]`) with no fragile stdout grepping. Matches the repo's "exit codes are the API" philosophy. When a script needs to tell a wrapper *why* it failed, add a code — don't parse messages.

### 14. Timings from another run cannot gate a hosted runner
The CPU gate (lesson 2) removes wrong comparisons, not noise: the same code varied by up to 37% between runs on the same CPU model, and `indexed` dropped the action over it. On hosted runners, measure both sides in one job (`compare: base`) and compare the fastest round, which other load on the machine disturbs least. Stored results are for information there.

A noise burst can still cover every round of one side: one of three local runs of `indexed` showed +65% on unchanged code. So a slowdown is measured once more before it fails.

### 15. No verdict must never look like a pass
The step that fails the job checks for `verdict != 'pass'`, not for a regression. A crash writes no verdict, so it fails, and the override label cannot waive it.

### 16. Two sides in one job can still measure the same code
A project installed before the action, or through `$GITHUB_WORKSPACE`, is head's code. Base then imports it too, every change is 0% and the job is green. Hide the outer Python environments, so such a setup fails with "command not found".

---

## Design Decisions That Felt Weird But Are Correct

- **Two tolerance inputs** (`cross-branch-tolerance` vs `update-tolerance`): the first catches regressions on PRs; the second decides when to update the baseline. Merging them caused false baseline churn in early iterations.
- **Deleting the old PR comment before posting a new one**: just editing the existing comment leaves stale results when the benchmark set changes. Delete + create is cleaner and avoids races with the old body.
- **Stripping `data` arrays on baseline save**: pytest-benchmark stores every sample in `data`. We only need the aggregates (`mean`, `median`, …); stripping reduces file size by ~99%.
