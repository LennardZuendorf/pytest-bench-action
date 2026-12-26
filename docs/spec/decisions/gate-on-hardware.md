---
type: decision
updated: 2026-12-26
---

# Comparability depends on hardware, not hostname

**Decision:** stored results are compared only when CPU model, architecture, core count and system match.
**Why:** hosted runners get a new hostname for every job, so a hostname check stopped every comparison after the first run. Numbers from different hardware would be wrong without anyone noticing.
**Instead of:** comparing hostnames, or comparing across machines with a warning.

See [`compare: baseline`](../tech/compare-baseline.md).
