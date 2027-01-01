# `AGENTS/20-harness/plugins/cli_grants.md`

<!-- sandbox-cli-grants -->
# `harness/encre/plugins/cli_grants.py`

**Purpose** — Map a terminal command whose program matches a plugin's `requires_bins` to that plugin's effective sandbox grants, manifest env and saved auth-derived env. Every matched CLI plugin must declare `process_spawn`; an undeclared plugin is denied before spawning (fail closed).

| Symbol | Signature | Purpose |
|---|---|---|
| `CliGrantDecision` | `@dataclass(frozen=True) class CliGrantDecision` | `plugin`, `program`, `grants` (`dict[str, Any] \| None`), `allowed`, `reason`, `env` (`dict[str, str]`). |
| `command_program` | `def command_program(command: str) -> str` | Extract the leading executable (handles quotes and `KEY=value` prefixes). |
| `_manifest_env` | `def _manifest_env(manifest: Any) -> dict[str, str]` | Manifest `env` defaults for CLI children; only trusted tiers (`mandatory` / `system-default`). User packages get `{}` so they cannot rewrite `PATH` / loader variables. |
| `_spawn_pattern_allows` | `def _spawn_pattern_allows(patterns: list[str], program: str) -> bool` | Match `*` / `prefix*` / exact. |
| `resolve_cli_grants` | `def resolve_cli_grants(command: str) -> CliGrantDecision \| None` | Reads manifests from the populated `get_shared_plugin_registry()` (waits for startup discovery once, so early terminal commands still match their owning plugin and enter the CLI readiness gate). `None` when no enabled plugin with `requires_bins` matches. A matching manifest without `process_spawn` returns `allowed=False`, `grants={}` and a reason (undeclared CLI execution is refused). With `process_spawn`: disabled switch or whitelist miss returns `allowed=False` + reason; otherwise `filter_resource_grants` result. `env` is carried on every matched decision: trusted manifest `env` plus `encre.plugins.auth.auth_env(owner, allowed_keys=effective["environment"])` (saved auth variables are filtered by the effective environment grant, including user-tier packages); it is only consumed when `allowed=True`. |
