# `harness/encre/watch/registry.py`

**Purpose** — Thread-safe process-wide watch-provider registry keyed by `kind`; unique owners (builtin/plugin), `register` returns undo restoring the previous provider, plus `get`/`kinds`/`source_of`/`specs`/`templates`/`template`.

| Field | Value |
|---|---|
| Package | `harness.encre.watch` |
| Size | 162 lines |
| Tag | — |
| `__all__` | WatchProviderRegistry, get_watch_provider_registry, reset_watch_provider_registry |
| Source | [registry.py](../../../harness/encre/watch/registry.py) |

`register(provider, source=..., builtin=False)` rejects a kind already owned by another source; re-registering the same kind/source replaces it and undo restores the old owner. `specs()` returns JSON-safe metadata (`kind`, `label`, `description`, `target_label`, `params_schema`, `source`, `builtin`).

`templates()` aggregates every provider's `WatchTemplate`s (accepting dataclass or dict), normalizes ids to lowercase, injects `kind`, clamps interval to ≥30s, dedups within a provider then globally by template id (first wins), and sorts by `(category, id)`; results are JSON-safe dicts. `template(template_id)` returns one normalized template dict or `None`.
