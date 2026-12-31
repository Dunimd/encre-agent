# `harness/encre/builtin_plugins/content_watch/engine.py`

**Purpose** — Content-watch subscriptions: let Firmiana (or any embedder) watch an

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.content_watch` |
| Size | 323 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../../harness/encre/builtin_plugins/content_watch/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ContentWatchEngine` | class | `class ContentWatchEngine` | Registry-backed poller for external content subscriptions. | PUBLIC |
| `get_engine` | function | `def get_engine() -> ContentWatchEngine` | Process-wide engine; store lives under the harness data dir. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MAX_SNIPPET`, `_TAG_RE`, `_WS_RE`, `_normalise`, `_Watcher`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `DEFAULT_INTERVAL` | `300.0` |
| `MIN_INTERVAL` | `30.0` |
| `_MAX_SNIPPET` | `600` |
| `_TAG_RE` | `re.compile('<[^>]+>')` |
| `_WS_RE` | `re.compile('\\s+')` |
| `_ENGINE` | `None` |

## Classes

### `_Watcher`

Visibility: **INTERNAL** · One content subscription, persisted across restarts.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | ```` |
| `kind` | `str` | ```` |
| `url` | `str` | ```` |
| `interval` | `float` | ```` |
| `notify_policy` | `str` | ```` |
| `name` | `str` | ```` |
| `last_hash` | `str` | `''` |
| `last_poll` | `float` | `0.0` |
| `last_seen_ids` | `list[str]` | `field(default_factory=list)` |
| `created_at` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> '_Watcher'` |  | PUBLIC |

### `ContentWatchEngine`

Visibility: **PUBLIC** · Registry-backed poller for external content subscriptions.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store_path: str \| Path \| None=None) -> None` |  | INTERNAL |
| `_load` | `def _load() -> None` |  | INTERNAL |
| `_save` | `def _save() -> None` |  | INTERNAL |
| `add` | `async def add(kind: str, url: str, *, name: str='', interval: float=DEFAULT_INTERVAL, notify_policy: str='on_change') -> dict[str, Any]` |  | PUBLIC |
| `remove` | `async def remove(watcher_id: str) -> dict[str, Any]` |  | PUBLIC |
| `list` | `def list() -> list[dict[str, Any]]` |  | PUBLIC |
| `_register_subscription` | `def _register_subscription(w: _Watcher) -> None` |  | INTERNAL |
| `_ensure_loop` | `def _ensure_loop() -> None` |  | INTERNAL |
| `_run` | `async def _run() -> None` |  | INTERNAL |
| `_poll` | `async def _poll(w: _Watcher) -> None` |  | INTERNAL |
| `_poll_url_diff` | `async def _poll_url_diff(w: _Watcher, body: str) -> None` |  | INTERNAL |
| `_poll_rss` | `async def _poll_rss(w: _Watcher, body: str) -> None` |  | INTERNAL |
| `_emit_changed` | `def _emit_changed(w: _Watcher, summary: str) -> None` |  | INTERNAL |
| `aclose` | `async def aclose() -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_engine` | `def get_engine() -> ContentWatchEngine` | Process-wide engine; store lives under the harness data dir. | PUBLIC |
