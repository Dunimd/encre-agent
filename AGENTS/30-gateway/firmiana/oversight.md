# `core/encre_agent/firmiana/oversight.py`

**Purpose** — Firmiana's read-only oversight over the user's other agent sessions. The server registers the live `SessionManager.oversight_activity_snapshot` provider here; the briefing prompt and the `evolution.watch_due` host hook share the same rows. Firmiana holds the highest authority the user grants it, so observing another session's state, mode, standing Goal/Spec progress and recent messages is a core capability without a second permission model. Strictly read-only: it never writes into or interrupts another session.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_session_snapshot_provider` | function | `def set_session_snapshot_provider(provider: Callable[[], list[dict[str, Any]]] \| None) -> None` | Register/clear the live read-only snapshot provider (server-owned). | PUBLIC |
| `set_wake_callback` | function | `def set_wake_callback(callback: Callable[[], Any] \| None) -> None` | Register/clear the callback invoked after a fresh session-activity signal (server wires it to `AutonomyGovernor.wake()`). | PUBLIC |
| `active_sessions` | function | `def active_sessions(*, limit: int = 10) -> list[dict[str, Any]]` | Return sanitized snapshot rows: `session_id`, `name`, `state`, `mode`, `channel`, `last_active`, `message_count`, `preview`, `goal`, `recent` (last 2 messages); cap 1–50; provider errors degrade to `[]`. | PUBLIC |
| `notify_session_activity` | function | `def notify_session_activity(session_id: str = '', reason: str = '') -> int` | Record one session activity signal from `SessionManager`/protocol handlers: ignores Firmiana-owned sessions, dedups by row signature (state/name/message count/goal fields), advances the event sequence, keeps a bounded journal (20) and invokes the wake callback; returns the current sequence. | PUBLIC |
| `recent_session_events` | function | `def recent_session_events(limit: int = 8) -> list[dict[str, Any]]` | Newest-first copy of recent activity journal rows (`seq`, `at`, `session_id`, `name`, `reason`, `state`, `goal`), limit clamped 1–20. | PUBLIC |
| `watch_due` | function | `def watch_due() -> dict[str, Any] \| None` | Hook `evolution.watch_due`: returns `{"due": True, "reason", "firmiana_goals", "session_goals", "running_sessions"}` when Firmiana has active goals, another session has an in-progress Goal/Spec, or any agent session is running/awaiting approval. A fresh journal event (≤600s) also makes it due and adds `event_seq`; when it is the only trigger the dict is still returned with `due: True`. Cadence, urgency and budget stay in the harness governor. | PUBLIC |

## Internal notes

- `_goal_in_progress(goal)` — dict goal with `complete` false and `total > 0`.
- `_RUNNING_STATES = {"running", "awaiting_approval"}`.
- `_EVENT_FRESH_SECONDS = 600.0`; fresh events carry `event_seq` in `watch_due()`.
- `briefing.build_briefing` consumes `active_sessions(limit=10)` into `sessions` and adds a priority-58 `session_goal` item per incomplete session goal; `briefing_brief` renders the "Agent sessions (read-only oversight)" block. It also embeds `session_events` and renders recent session events (newest first) in `briefing_brief`; `summary` reports `session_events_recent`.
