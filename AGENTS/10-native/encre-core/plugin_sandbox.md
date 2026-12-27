# `native/crates/encre-core/src/plugin_sandbox.rs`

| Field | Value |
|---|---|
| Size | 115 lines |
| Source | [plugin_sandbox.rs](../../../native/crates/encre-core/src/plugin_sandbox.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `is_sensitive_env_key` | `pub fn is_sensitive_env_key(key: &str) -> bool` — shared credential predicate used by the unified sandbox |
| `plugin_sandbox_prepare_env` | `pub fn plugin_sandbox_prepare_env(extra: HashMap<String, String>, allow: &[String]) -> HashMap<String, String>` — scrubs sensitive env keys except names in `allow` (case-insensitive) |
| `ResolvedLimits` | `pub struct ResolvedLimits` |
| `plugin_sandbox_resolve_limits` | `pub fn plugin_sandbox_resolve_limits(memory_mb: Option<f64>, cpu: Option<f64>) -> ResolvedLimits` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `ENV_SENSITIVE` | `const ENV_SENSITIVE: [&str; 6] = [` |
