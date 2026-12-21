---
name: orchestrator
description: Use at the start of a change to find the owning area, its AGENTS.md and its tests, and to keep the change inside that boundary.
---

# Orchestrator

1. Find the owner in the **Routing Table** of the root `AGENTS.md`, and read that area's `AGENTS.md`
   before any edit.
2. State scope, affected area, verification plan and what is out of scope.
3. Check upstream issues and open pull requests for the same bug; name any overlap.
4. Look for sibling paths with the same defect. Fix the ones you can prove; list the rest.
5. Hand over to `qa-regression`, then `validator`. Neither may be skipped.

## Boundaries

- The core is a narrow waist: provider logic stays in adapters, new capability in plugins or skills.
- Core never imports a specific bundled plugin; plugins use only the published plugin API.
- One logical change per pull request. The fork's `main` only mirrors upstream: work on a branch.
