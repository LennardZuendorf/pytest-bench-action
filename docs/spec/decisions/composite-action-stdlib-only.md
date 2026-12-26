---
type: decision
updated: 2026-12-26
---

# Composite action, standard library only

**Decision:** the action is a composite action, and its scripts import only the Python standard library.
**Why:** scripts run in the caller's environment, where nothing else is certain to be installed. Without a container the job starts faster and is easier to debug.
**Instead of:** a Docker action, or installing packages at run time.

See [architecture](../tech/architecture.md).
