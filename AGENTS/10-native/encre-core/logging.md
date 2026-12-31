# `native/crates/encre-core/src/logging.rs`

**Purpose** — Unified native logging facade bridging Rust records into the Python canonical pipeline.

| Field | Value |
|---|---|
| Package | `encre-core` |
| Tag | KERNEL |
| Source | [logging.rs](../../../../native/crates/encre-core/src/logging.rs) |

## Public API

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `Level` | enum | `Debug = 10`, `Info = 20`, `Warn = 30`, `Error = 40` | Canonical severity; `as_str()` and `parse()` helpers. |
| `LogRecord` | struct | `level`, `target`, `module`, `line`, `message` | One canonical record; `Display` renders `ts \| LEVEL \| target \| module:line \| message`. |
| `LogSink` | type | `Arc<dyn Fn(&LogRecord) + Send + Sync>` | Host callback receiving every emitted record. |
| `set_log_sink` | fn | `pub fn set_log_sink(sink: Option<LogSink>)` | Install or clear the host sink; falls back to stderr when unset. |
| `set_log_level` | fn | `pub fn set_log_level(level: Level)` | Override the minimum level at runtime (default from `ENCRE_LOG_LEVEL`, else `INFO`). |
| `enabled` | fn | `pub fn enabled(level: Level) -> bool` | Level filter check. |
| `logger_target` | fn | `pub fn logger_target(module_path: &str) -> String` | Maps `encre::search` to `encre.native.search`. |
| `log` | fn | `pub fn log(level: Level, module_path: &str, module: &str, line: u32, message: impl Into<String>)` | Emit one record. |
| `log_debug!` | macro | `log_debug!(fmt, ...)` | Emit a DEBUG record from the calling module/line. |
| `log_info!` | macro | `log_info!(fmt, ...)` | Emit an INFO record. |
| `log_warn!` | macro | `log_warn!(fmt, ...)` | Emit a WARNING record. |
| `log_error!` | macro | `log_error!(fmt, ...)` | Emit an ERROR record. |

## Python bridge

- `native/crates/encre-py/src/lib.rs` exposes `set_log_sink(callable)` and `set_log_level(level)`.
- `harness/encre/native_api.py` re-exports both through `_reexport`.
- `harness/encre/logging_config.py` `setup_logging()` installs `_native_log_sink`, forwarding Rust
  records to `get_logger(target)` with `native_module` / `native_line` extras so the canonical
  formatter prints the Rust source location instead of the callback frame.
- Without a sink, Rust records are written to stderr in the canonical text format.

## Behaviour notes

- Search/permission warning sites (`search.rs`, `permission.rs`) use `crate::log_warn!`.
- No external logging crate is used; timestamps are UTC RFC3339 via std `SystemTime`.
