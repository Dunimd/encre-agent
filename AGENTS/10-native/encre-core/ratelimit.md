# `native/crates/encre-core/src/ratelimit.rs`

**Purpose** — Sliding-window rate limiter: the single authority for tool-call
budgets (per minute / hour / day), concurrency slots and retry backoff.

| Field | Value |
|---|---|
| Size | ~165 lines |
| Source | [ratelimit.rs](../../../native/crates/encre-core/src/ratelimit.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `check` | `pub fn check(scope, tool, per_minute: u32, per_hour: u32, per_day: u32) -> (bool, f64, i64)` — `(allowed, retry_after_secs, remaining_today)` |
| `reset` | `pub fn reset(scope: &str)` |
| `active_tools` | `pub fn active_tools(scope: &str) -> Vec<String>` — sorted, last 24 h |
| `try_acquire_slot` | `pub fn try_acquire_slot(scope: &str, max_concurrent: u32) -> bool` |
| `release_slot` | `pub fn release_slot(scope: &str)` — clamped at zero |
| `backoff` | `pub fn backoff(attempts: u32) -> f64` — `2^attempts` capped at 60 s, plus sub-second jitter |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `MINUTE` / `HOUR` / `DAY` | window constants in seconds |
| `LimiterState` | `struct LimiterState { windows: HashMap<String, Vec<f64>>, concurrent: i64 }` |
| `limiters` / `limiters_lock` | process-wide `OnceLock<Mutex<HashMap<String, LimiterState>>>` |
| `now_secs` | wall-clock seconds as `f64` |

## Behaviour notes

* One `scope` string = one limiter instance; the caller chooses the scope key.
  The harness exposes the limiter through `encre.native_api` (`rate_limit_check`,
  `rate_limit_reset`, `rate_limit_active_tools`, `rate_limit_try_slot`,
  `rate_limit_release_slot`, `rate_limit_backoff`) with no Python wrapper class.
* A refused call is not recorded, so retrying after ``retry_after`` succeeds.
* Windows are pruned lazily on every `check` (older than 24 h) and on
  `active_tools`.
