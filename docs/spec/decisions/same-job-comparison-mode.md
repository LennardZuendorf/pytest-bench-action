---
type: decision
updated: 2026-12-26
---

# Same-job comparison is a second mode

**Decision:** `compare: base` measures both sides in one job. `compare: baseline` stays the default in `v1`. (2026-12-26)
**Why:** on hosted runners the same code varied by up to 37% between runs, even on the same CPU model, so stored results cannot decide there. Changing the default would change results for everyone on `@v1`.
**Instead of:** wider tolerances, or dropping stored results. They are still saved, per CPU model, for information.

An unfair measurement is `invalid` and fails. The label can waive it, or a pull request that changes test data could never merge.

See [`compare: base`](../tech/compare-base.md).
