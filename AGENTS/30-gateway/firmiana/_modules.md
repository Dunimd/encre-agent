# firmiana — module index

Product-layer built-in personal agent domain (`core/encre_agent/firmiana/`). The harness carries no Firmiana logic; the two meet only through generic host hooks (`encre.contracts.host_hooks`).

| File | Purpose |
|---|---|
| [sessions.md](sessions.md) | Session storage namespace helpers + host hooks (`<data>/firmiana/<session_id>`) |
| [constants.md](constants.md) | Identity and storage namespace constants |
| [registration.md](registration.md) | Registers Firmiana host hooks on package import |
| [authority.md](authority.md) | Capability grants, tool policy hook, extra path roots |
| [briefing.md](briefing.md) | "What needs me now" digest aggregator (goals, tasks, watches, other agent sessions + Goal/Spec progress, activity) |
| [watch.md](watch.md) | Unified content-watch interface: commands (`providers`/`templates`/`add`/`remove`/`list`/`check`/`updates`) + normalized `watch_update` event reports |
| [oversight.md](oversight.md) | Read-only snapshot of other agent sessions; `evolution.watch_due` provider |
| [gate.md](gate.md) | Proactive message restraint gate (quiet hours, budget, min-gap, grant; no idle gate) |
| [times.md](times.md) | Shared Unix / ISO 8601 timestamp parser for task and goal inputs |
| [actions.md](actions.md) | Manage host verbs, scheduled-task bridge, completion reporting, task summaries |

Other package modules: `profile.py`, `goals.py`, `activity.py`, `persona.py`, `prompts.py`, `actions.py`, `bus.py`, `watch.py`, `gate.py`, `__init__.py`. Explicit personalization is exposed to Firmiana through the `firmiana_profile` manage action (prompt guidance lives in `steward_duties.prompt` / `memory_discipline.prompt`).
