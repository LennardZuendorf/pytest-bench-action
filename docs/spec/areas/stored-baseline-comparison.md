---
type: area
updated: 2026-12-26
code:
  - scripts/benchmark_compare.py
  - scripts/benchmark_baseline.py
  - action.yml
---

# Stored-baseline comparison

`compare: baseline` is the default. It runs the benchmarks once and compares them with results committed earlier. It
fits machines that stay the same, such as self-hosted runners.

- A pull request is compared with the target branch's baseline.
- Any run is also compared with the previous commit's baseline for its own branch, if there is one.
- Different hardware is never compared. `enforce-same-node` chooses between skipping with a warning and failing.
- If results or a baseline cannot be read, the job fails with its own message. That is not a slowdown.
- Without a baseline there is nothing to compare, and the job passes.

How it works: [`compare: baseline`](../tech/compare-baseline.md).
Why: [comparability depends on hardware](../decisions/gate-on-hardware.md).
