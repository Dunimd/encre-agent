# `harness/encre/logging_config.py`

**Purpose** — Canonical logging pipeline for Encre Agent (harness, product layer, plugins, native bridge).

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Tag | KERNEL SEAM |
| Source | [logging_config.py](../../harness/encre/logging_config.py) |

## Public API

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `setup_logging` | function | `def setup_logging(level: str='INFO', json_format: bool=False, log_file: str='', rotation: str \| None='10 MB', retention: str \| None='7 days', intercept_stdlib: bool=True, console: bool=True) -> None` | Configure the unified loguru pipeline (stderr sink, optional rotating file sink, stdlib interception, native Rust sink). Idempotent: calling again replaces every prior handler/sink. |
| `get_logger` | function | `def get_logger(name: str='encre') -> Any` | Return a `_LoguruCompat` logger bound to the canonical name (`encre.*`, `encre_agent.*`, else `encre.plugin.*`). |
| `canonical_logger_name` | function | `def canonical_logger_name(name: str) -> str` | Canonicalize a logger name; `encre`/`third_party` and other dotted namespaces are preserved, `ea_*` plugin names become `encre.plugin.<name>`. |
| `log_context` | context manager | `def log_context(**fields: Any) -> Iterator[None]` | Bind structured fields (`session_id`, `request_id`, `ws_id`, `turn_id`, `tool`, `plugin`, `platform`, `duration_ms`, `error_code`, `scope`, `event`) to every record emitted inside the block (ContextVar, explicit `extra=` wins). |
| `logger` | constant | `get_logger('encre')` | Module-level convenience logger. |

## Record formats

Text line:

```
2026-12-31T14:03:21.123+08:00 | INFO     | encre_agent.server.session | session_manager.py:522 | session completed | session_id=abc123 duration_ms=842
```

- `ts`: ISO-8601 local time with millisecond precision and offset.
- `level`: 8-char padded level name.
- `logger`: canonical logger component (`extra.logger_name`), never the caller module path.
- `module:line`: caller source location; Rust bridge records show the native module/line.
- `message`: rendered message (`%s` or `{}` placeholders supported).
- trailing `k=v` pairs for non-standard structured extras; traceback lines follow when an exception is attached.

JSON line: `ts`, `level`, `logger`, `module`, `function`, `line`, `message`, optional `extra` (non-standard keys only) and `exc`.

## Behaviour notes

- `setup_logging` owns both the stderr sink and the optional rotating file sink; the host decides
  the file path and rotation/retention policy. `core/encre_agent/server/service.py` and
  `core/encre_agent/server/app.py` pass `<data_root>/encre.log` with `10 MB` / `7 days`.
- Stdlib `logging` is intercepted into the same pipeline: `encre.*` / `encre_agent.*` keep their
  names, `ea_tools` paths map to `encre.plugin.*`, everything else to `third_party.*`; noisy
  third-party loggers (watchfiles, websockets, asyncio, httpx, httpcore) are clamped centrally.
- `_LoguruCompat` accepts stdlib-style `%s` args, brace-style `{}` args, `exc_info=True`, and
  arbitrary keyword extras; `bind`/`opt` return new wrappers.
- When `encre._native` is available, `setup_logging` installs the Rust log sink
  (`native_api.set_log_sink`) so `encre.log_warn!`/`log_*!` records enter the same pipeline.
- Product log paths (`get_log_dir`, `get_log_file`, `get_recent_logs`) live in the product layer
  (`core/encre_agent/paths.py` / plugin system facades), not in this module.
