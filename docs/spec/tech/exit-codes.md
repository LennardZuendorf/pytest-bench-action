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
| 1 | slower, a benchmark is missing, or unreadable input | update needed, or unreadable input | regression |
| 3 | different hardware, cannot compare | different hardware, update needed | invalid measurement |

- Different hardware has its own code, so the action can skip the comparison. With `enforce-same-node`, `action.yml` reports
  it as a regression, and the label waives it.
- Unreadable input shares code 1 with a slowdown in `baseline` mode.
- Python also exits with 1 when a script crashes. `compare: base` therefore decides on the `verdict` output, which a crash
  leaves empty.
- A new reason that the shell has to tell apart gets a new code.
