---
type: concept
updated: 2026-12-26
---

# Principles

1. **Easy to adopt.** One action block and two required inputs. No service, no configuration file.
2. **Only fair comparisons.** Never compare numbers from different hardware. If a fair comparison is impossible, say so.
3. **A missing verdict is not a pass.** A crash or an invalid measurement fails `compare: base`. Where a stored baseline
   cannot be compared, the report says that it was skipped.
4. **Results stay in the repository.** They are versioned, readable in a diff and need no other storage.
5. **Quiet when fine, clear when not.** One comment per pull request. A failure shows the table that explains it.
6. **Exceptions are small and visible.** A waiver covers one pull request and stays in its report.
7. **Nothing to install.** The action's own scripts use only the Python standard library.
