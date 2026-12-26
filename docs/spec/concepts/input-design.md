---
type: concept
updated: 2026-12-26
---

# Input design

- Inputs and outputs use lowercase words with hyphens. Renaming one breaks callers, so it needs a new major version.
- Only what the action cannot guess is required.
- `compare: baseline` stays the default within `v1`, because another default would change results for everyone on `@v1`.
  Fixes can still change when a baseline is saved; the changelog names them.
- A switch must not turn regression checks off for a whole repository. Use the label for one pull request.

The full list of inputs is in the [README](../../../README.md) and `action.yml`.
