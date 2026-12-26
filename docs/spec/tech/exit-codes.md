---
type: tech
updated: 2026-12-26
applies:
  - scripts/benchmark_compare.py
  - scripts/benchmark_ab.py
  - action.yml
---

# Exit codes

| Code | `benchmark_compare.py compare-json` | `check-update` | `benchmark_ab.py` |
|---|---|---|---|
| 0 | within the tolerance | no update needed | pass |
| 1 | slower, or a benchmark is missing | update needed | regression |
| 2 | could not compare: unreadable file, bad usage or a crash | the same, update needed | not used |
| 3 | different hardware, cannot compare | different hardware, update needed | invalid measurement |

- Different hardware has its own code, so the action can skip the comparison. With `enforce-same-node` it fails the job.
- Only code 1 is a regression. `action.yml` treats every other code above 0 as "could not compare": the job fails and the
  label does not waive it.
- `check-update` runs only on usable results, so code 2 means an unreadable baseline, which is replaced.
- Python itself exits with 1 when a script crashes. `benchmark_compare.py` turns that into 2. `compare: base` decides on the `verdict` output, which a crash
  leaves empty.
- A new reason that the shell has to tell apart gets a new code.
