# `harness/encre/watch/service.py`

**Purpose** — Process-wide watch service locator; the content-watch engine registers itself here so the product layer (`firmiana.briefing`, `firmiana.watch`, `server.app`) can list/read/resume watches and query ready-made templates without importing a concrete plugin module.

| Field | Value |
|---|---|
| Package | `harness.encre.watch` |
| Size | 61 lines |
| Tag | — |
| `__all__` | get_watch_service, register_watch_service |
| Source | [service.py](../../../harness/encre/watch/service.py) |

The resolved service contract used by the product layer includes `providers()`, `templates()`, `add(..., template_id=..., notify_policy=...)`, `remove`, `list`, `check`, `updates`, `resume`; `firmiana.watch` guards optional methods (e.g. a service without `templates()` returns an explicit unsupported error).
