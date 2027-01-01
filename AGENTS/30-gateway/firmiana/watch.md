# `core/encre_agent/firmiana/watch.py`

**Purpose** — Firmiana's single product-layer interface to the harness
`content_watch` capability. Both directions go through this module: inbound
commands (`providers` / `templates` / `add` / `remove` / `list` / `check` / `updates`) and
outbound change reports (`content_changed` trigger events normalized into
`watch_update` Firmiana payloads). It talks only to the generic
`encre.watch.get_watch_service()` service locator and never imports the
content-watch builtin plugin; a missing service degrades to an explicit
`{"ok": false, "error": ...}` or an empty briefing snapshot.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WATCH_OPS` | constant | `('providers', 'templates', 'add', 'remove', 'list', 'check', 'updates')` | Canonical supported command verbs. | PUBLIC |
| `watch_service` | function | `def watch_service() -> Any \| None` | Generic service locator (`encre.watch.get_watch_service`). | PUBLIC |
| `resume_watches` | function | `def resume_watches() -> bool` | Resume persisted watcher polling at server startup. | PUBLIC |
| `providers` | function | `def providers() -> dict[str, Any]` | Provider specs from builtin + plugin-contributed kinds. | PUBLIC |
| `templates` | function | `def templates(category: str = '') -> dict[str, Any]` | Ready-made subscription templates aggregated from all providers, optionally filtered by category. | PUBLIC |
| `list_watches` | function | `def list_watches() -> dict[str, Any]` | Sanitized active watcher rows (including `template_id`). | PUBLIC |
| `recent_updates` | function | `def recent_updates(watcher_id: str = '', limit: Any = 20) -> dict[str, Any]` | Recent detected changes, newest first, cap 1–100. | PUBLIC |
| `briefing_snapshot` | function | `def briefing_snapshot(*, now: float \| None = None, recent_seconds: float = 86400) -> dict[str, Any]` | Watcher rows plus updates within the recent window for the briefing aggregator and desktop status. | PUBLIC |
| `add_watch` | coroutine | `async def add_watch(*, kind='', target='', params=None, template_id='', name='', interval=None, notify_policy='') -> dict[str, Any]` | Create (or return existing) watcher through the watch service; a `template_id` supplies defaults for kind/target/params/interval/policy and may be used without kind/target. | PUBLIC |
| `remove_watch` | coroutine | `async def remove_watch(watcher_id: str) -> dict[str, Any]` | Remove one watcher; missing id returns `ok=false`. | PUBLIC |
| `check_watch` | coroutine | `async def check_watch(watcher_id: str = '') -> dict[str, Any]` | Immediate poll of one watcher or all watchers. | PUBLIC |
| `dispatch_watch_op` | coroutine | `async def dispatch_watch_op(op: str, *, kind='', target='', params=None, template_id='', name='', interval=None, notify_policy='', watcher_id='', limit=20, category='') -> dict[str, Any]` | Uniform command dispatcher used by `firmiana_watch` and the desktop UI handler. | PUBLIC |
| `build_watch_report` | function | `def build_watch_report(event: Any) -> dict[str, Any] \| None` | Normalize a `content_changed` trigger event into a `watch_update` Firmiana report (`on_change`/`always` only, non-empty summary required). | PUBLIC |
| `subscribe_watch_changes` | function | `def subscribe_watch_changes(listener: Callable[[dict[str, Any]], Any]) -> Any` | Create one trigger-registry subscription whose callback delivers normalized reports to `listener`; errors stay out of the publisher. | PUBLIC |

## Integration

- `actions.firmiana_watch` (manage host action **`firmiana_watch`**) exposes
  `dispatch_watch_op` to Firmiana's model; it is refused unless the session is
  a Firmiana session and requires the `browser` authority grant. The raw
  `content_watch` tool is redirected to `firmiana_watch` in Firmiana sessions
  by `authority.session_tool_policy`, so Firmiana has one interface for both
  commands and change events. Mutating ops (`add`/`remove`/`check`) are
  audited as `watch` and denials as `watch_denied`.
- `bus.ProactiveReportBus._attach_trigger_subscriptions` calls
  `subscribe_watch_changes(self._on_watch_report)`, so every `watch_update`
  goes through the shared `ProactiveReportGate` exactly like other proactive
  reports. `bus.py` no longer parses raw trigger events itself.
- `briefing._watch_state` reads through `briefing_snapshot`; watch items use
  the normalized `target` field (`url` was a stale field that was always
  empty).
- `server/app.py` startup resumes persisted watchers through `resume_watches()`.
- The desktop panel calls the same interface through the protocol frame
  `firmiana_watch` (`ClientFirmianaWatch` → `FirmianaHandlers._h_firmiana_watch`):
  the user UI is the principal (no `browser` grant check), ops map to
  `dispatch_watch_op`, successful mutations audit as `watch_ui`, and every success
  frame includes refreshed `watchers`/`updates` plus `templates` for `op=templates`.
- `firmiana_status` includes `watches` and `watch_updates` from `briefing_snapshot`.
