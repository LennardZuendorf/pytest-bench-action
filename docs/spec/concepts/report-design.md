---
type: concept
updated: 2026-12-26
---

# Report design

- **One comment.** A new report replaces the old one, so outdated tables do not collect. `compare: baseline` looks for the old one in the first
  30 comments only.
- **Result first.** `compare: base` states the verdict in its heading. `compare: baseline` has a banner only for a slowdown or a
  comparison that could not be made; a skipped comparison and a first run are named below the table.
- **A waiver stays visible.** The slowdown is still listed when the label allows it.
- **Report before failing.** The comment and the uploaded results are published before the job fails.
- **Also outside pull requests.** `compare: base` writes its report to the job summary too. `compare: baseline`
  does so for pull requests from forks.

The parts are described in [pull request report](../areas/pull-request-report.md).
