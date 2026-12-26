---
type: tech
updated: 2026-12-26
applies:
  - .github/workflows/release.yml
  - CHANGELOG.md
---

# Release

The steps are in the [release runbook](../../RELEASING.md). The rules behind them:

- A release is started by hand from `main`. The workflow repeats lint, unit tests and the end-to-end test first.
- The top section of `CHANGELOG.md` becomes the release notes.
- `vX.Y.Z` tags do not move. The Release workflow moves the major tag (`v1`) to each release it makes, so users
  of `@v1` get it automatically.
- Always release through the workflow. Tags made by hand leave `v1` behind: it stayed on v1.0.1 when v1.0.2 and v1.0.3 were
  tagged.
- A breaking change needs a new major version.
- The owner publishes the draft. The Marketplace needs their account and two-factor login.
