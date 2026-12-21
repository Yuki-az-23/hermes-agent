# Fork guardrails

Adapted from [agent-architecture-seed](https://github.com/Yuki-az-23/agent-architecture-seed) for this
fork. The root `AGENTS.md` and each area's `AGENTS.md` stay the authority; these agents route to them
and gate on them. If they disagree, `AGENTS.md` wins.

| Agent | Job |
|---|---|
| `orchestrator` | picks the owning area, keeps the change inside it |
| `qa-regression` | proves the fix with a test that fails on the base |
| `validator` | read-only gate before a pull request leaves draft |

Every change states: **scope, affected area, verification plan, evidence**.

Left out of the port on purpose: the seed's Forgejo/Argo skills (this fork lives on GitHub), its M1–M7
milestones (they describe another product), and `self_update.py`, which writes placeholder files over
whatever it finds missing.
