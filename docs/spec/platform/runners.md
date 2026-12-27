---
type: platform
updated: 2026-12-26
---

# Runners

- **Linux.** Tested on `ubuntu-latest`. Shell steps use bash.
- **Hosted runners** change CPU model and hostname between jobs. Use `compare: base` there.
- **Self-hosted runners** with fixed hardware can use either mode.
- **Python** comes from `python-version`. The default is 3.14; projects can set another version.
- **The caller installs** pytest-benchmark and its own dependencies through `setup-command`.
- **Token.** Saving results needs `contents: write`, the comment needs `pull-requests: write`.
- **Forks** get a read-only token, so nothing is saved for them and the report goes to the job summary instead of a
  comment.
