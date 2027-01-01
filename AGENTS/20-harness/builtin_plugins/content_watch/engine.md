# `harness/encre/builtin_plugins/content_watch/engine.py`

**Purpose** — Generic content-watch engine: schedules and persists watchers keyed by a shared watch-provider `kind`, validates/polls the registered provider, records recent changes (last 20) and publishes `content_changed` events through the shared trigger registry. The engine no longer hardcodes webpage/RSS logic; builtin and plugin providers supply observations.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.content_watch` |
| Size | 388 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../../harness/encre/builtin_plugins/content_watch/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ContentWatchEngine` | class | `class ContentWatchEngine` | Registry-backed poller for external content subscriptions. | PUBLIC |
| `get_engine` | function | `def get_engine() -> ContentWatchEngine` | Process-wide engine; registers builtin providers and the process-wide watch service. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MAX_SNIPPET`, `_Watcher`

## Classes

### `_Watcher`

Visibility: **INTERNAL** · One content subscription, persisted across restarts.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | |
| `kind` | `str` | |
| `template_id` | `str` | `''` |
| `target` | `str` | |
| `interval` | `float` | |
| `notify_policy` | `str` | |
| `name` | `str` | |
| `params` | `dict[str, Any]` | `field(default_factory=dict)` |
| `provider_state` | `dict[str, Any]` | `field(default_factory=dict)` |
| `last_poll` | `float` | `0.0` |
| `last_success` | `float` | `0.0` |
| `last_error` | `str` | `''` |
| `failures` | `int` | `0` |
| `changes` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `created_at` | `float` | `field(default_factory=time.time)` |

`from_dict` migrates legacy `url` / `last_hash` / `last_seen_ids` records in place to
`target` and `provider_state`.

### `ContentWatchEngine`

Visibility: **PUBLIC** · Registry-backed poller for external content subscriptions.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `providers` | `def providers() -> list[dict[str, Any]]` | List registered watch providers (builtin + plugin-contributed). | PUBLIC |
| `templates` | `def templates() -> list[dict[str, Any]]` | List ready-made subscription templates from all providers (registry-aggregated, JSON-safe). | PUBLIC |
| `add` | `async def add(kind: str='', target: str='', params: dict[str, Any] \| None=None, *, template_id: str='', name: str='', interval: float \| None=None, notify_policy: str='') -> dict[str, Any]` | Resolve an optional `template_id` (unknown template raises `ValueError`; template fills kind/target/params/interval/policy, explicit params override template params), validate through the provider, clamp interval ≥30s, validate policy and persist a watcher. Returned `added`/`exists` rows include `template_id`, `notify_policy` and `interval`. | PUBLIC |
| `remove` | `async def remove(watcher_id: str) -> dict[str, Any]` | Remove a watcher. | PUBLIC |
| `list` | `def list() -> list[dict[str, Any]]` | List watchers with provider availability/source, fingerprint and health. | PUBLIC |
| `updates` | `def updates(watcher_id: str='', limit: int=20) -> list[dict[str, Any]]` | Recent detected changes, newest first. | PUBLIC |
| `resume` | `def resume() -> None` | Start polling persisted watchers when an event loop is running. | PUBLIC |
| `check` | `async def check(watcher_id: str='') -> list[dict[str, Any]]` | Poll one watcher (or all) immediately; returns per-watcher status. | PUBLIC |
| `_poll` | `async def _poll(w: _Watcher) -> dict[str, Any]` | Resolve provider, record failures, compare fingerprint, emit changes. | INTERNAL |
| `aclose` | `async def aclose() -> None` | Stop the poller task. | PUBLIC |

`content_changed` payload: `{watcher_id, kind, target, name, source, summary, notify_policy}`
where `source` is the provider owner (`builtin` for builtins, plugin name for plugin providers).
