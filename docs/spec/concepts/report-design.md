---
type: concept
updated: 2026-12-26
---

# Report design

- **One comment.** A new report replaces the old one, so outdated tables do not collect. `compare: baseline` looks for the old one in the first
  30 comments only.
- **Result first.** `compare: base` states the verdict in its heading. `compare: baseline` has a banner only for a slowdown;
  a skipped comparison and a first run are named below the table.
- **A waiver stays visible.** The slowdown is still listed when the label allows it.
- **Report before failing.** The comment and the uploaded results are published before the job fails for a slowdown.
- **Also outside pull requests.** `compare: base` writes its report to the job summary too.

The parts are described in [pull request report](../areas/pull-request-report.md).
