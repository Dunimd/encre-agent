# `harness/encre/watch/provider.py`

**Purpose** — Generic watch-source contract: `WatchProvider` identity/validation/poll interface, `WatchTemplate` ready-made subscription metadata and `WatchObservation` result (fingerprint, summary, provider state).

| Field | Value |
|---|---|
| Package | `harness.encre.watch` |
| Size | 91 lines |
| Tag | — |
| `__all__` | WatchObservation, WatchProvider, WatchTemplate |
| Source | [provider.py](../../../harness/encre/watch/provider.py) |

## Contract

- `WatchTemplate` frozen dataclass: `id`, `label`, `description`, `category` (`general`), `target` (fixed target, or empty when the user supplies one), `target_label`, `params` dict, `interval` (default 300.0), `notify_policy` (`on_change`), `tags` tuple; `to_dict()` emits JSON-safe metadata (the registry injects `kind` and normalized fields).
- `WatchProvider` class attrs: `kind`, `label`, `description`, `target_label`, `params_schema`, `templates` (tuple of `WatchTemplate`, default empty).
- `validate(target, params)` checks non-empty target, dict params, and `params_schema.required`.
- `async poll(target, params, state)` returns `WatchObservation(fingerprint, summary, state)`; state is persisted per watcher and passed back next poll.
