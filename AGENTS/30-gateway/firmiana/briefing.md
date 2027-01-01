# `core/encre_agent/firmiana/briefing.py`

**Purpose** — Firmiana's "what needs me now" digest: aggregates active goals
(overdue, due-soon, next step), Firmiana-origin scheduled tasks (failed,
suspended), recent watch updates (read through the unified
`encre_agent.firmiana.watch` interface, no direct import of the content-watch
builtin), other agent sessions from `oversight.active_sessions()` (state, mode, standing Goal/Spec
progress, recent message tail) and latest activity into one structured
briefing. Feeds the desktop `firmiana_status` snapshot, the `firmiana_briefing`
manage action, and the prompt briefs (`session_brief` / `self_run_brief`).
Read-only; speaking stays behind the proactive gate.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `build_briefing` | function | `def build_briefing(*, now: float \| None = None, limit: int = 12) -> dict[str, Any]` | Assemble the actionable digest (`generated_at`, `items`, `sessions`, `session_events`, `summary`, `activity`). Incomplete session goals also become priority-58 `session_goal` items. | PUBLIC |
| `briefing_brief` | function | `def briefing_brief(limit: int = 5) -> str` | Render the compact prompt block appended to Firmiana's conversation/self-run context, including the "Agent sessions (read-only oversight)" lines (state/mode, goal done/total + next pending item, last user/assistant snippet) and the "Recent agent session events (newest first)" lines. | PUBLIC |

`summary` now also reports `sessions_total`, `sessions_running` (state `running` or `awaiting_approval`), `sessions_with_goals` (incomplete goal) and `session_events_recent`.

Watch state is read through `watch.briefing_snapshot()` (`None` service degrades
to empty lists); watch items carry the normalized `target` field (the old
always-empty `url` key was removed).
