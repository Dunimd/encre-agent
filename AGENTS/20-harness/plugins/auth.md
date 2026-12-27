# `harness/encre/plugins/auth.py`

**Purpose** — Declarative plugin authentication: normalise `manifest.auth`, store submitted credential fields in the encrypted `plugin_config/<plugin>/auth` record, materialise them into the CLI's own profile through declared `apply` steps, probe live login status, and derive child-process env vars for matching CLI commands.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 650 lines |
| `__all__` | — |
| Source | [auth.py](../../../harness/encre/plugins/auth.py) |

## Public API

| Symbol | Signature | Purpose |
|---|---|---|
| `AUTH_FIELD` | `str = "auth"` | Manifest field name. |
| `AUTH_CONFIG_KEY` | `str = "auth"` | Per-plugin config record key segment (`plugin_config/<plugin>/auth`). |
| `auth_declaration` | `def auth_declaration(manifest: Any) -> dict[str, Any]` | Return the manifest's `auth` dict (empty when absent). |
| `auth_fields` | `def auth_fields(decl: dict[str, Any]) -> list[dict[str, Any]]` | Normalise declared fields (`key`, `label`, `type`, `required`, `secret`, `placeholder`, `description`, `env`). |
| `has_auth_declaration` | `def has_auth_declaration(manifest: Any) -> bool` | True when the declaration exposes any usable auth surface. |
| `stored_auth_values` | `def stored_auth_values(plugin: str) -> dict[str, str]` | Plaintext saved fields (host-only). |
| `declared_auth_env` | `def declared_auth_env(decl: dict[str, Any], values: dict[str, str]) -> dict[str, str]` | Resolve `auth.env` templates plus field-level `env` into env vars. |
| `auth_env` | `def auth_env(manifest: Any, *, allowed_keys: set[str] \| None = None) -> dict[str, str]` | Auth-derived env vars, optionally filtered by the effective `environment` grant. |
| `clear_auth_status_cache` | `def clear_auth_status_cache(plugin: str \| None = None) -> None` | Drop cached probe results (all plugins when omitted). |
| `auth_status` | `def auth_status(manifest: Any, *, refresh: bool = False) -> dict[str, Any]` | Masked auth status + field descriptors; secrets only expose `has_value`, non-secrets include `value`. Cached 60s unless `refresh=True`. |
| `materialize_stored_auth` | `def materialize_stored_auth(manifest: Any) -> list[str]` | Re-run declared `apply` steps from the saved copy after activation/bootstrap; trusted tiers only. |
| `set_auth_config` | `def set_auth_config(manifest: Any, incoming: dict[str, Any]) -> dict[str, Any]` | Merge/validate fields, run `apply` (trusted tiers), persist the encrypted copy, invalidate cache, return fresh status. |
| `clear_auth_config` | `def clear_auth_config(manifest: Any) -> dict[str, Any]` | Best-effort declared `logout` steps, then delete the encrypted copy and return fresh status. |

## Behaviour

- **Storage**: `plugin_config/<plugin>/auth` holds `{"kind", "values", "updated_at"}` in the existing encrypted plugin-config group. The record is read through an mtime-validated cache; writes/deletes invalidate it.
- **Merge semantics**: omitted/`null` fields keep their saved value; a blank secret keeps the existing secret (clear through `plugin_auth_clear`); a blank non-secret clears it. Required fields must be non-empty. Unknown field keys are rejected.
- **Apply ordering**: declared `apply` steps run before the new record is persisted, so a failed CLI write never replaces a working saved copy. `apply`/`logout` commands execute only for trusted tiers (`mandatory` / `system-default`); user-tier packages still store encrypted values and get declared env injection.
- **Probe**: `auth.status` accepts a command string, argv list, or object (`command`, `timeout`, `ok_codes`, `account_pattern`, `env`). It runs with `os.environ` + trusted `manifest.env` + saved auth env. A plugin with fields but no probe reports `authenticated == configured`.
- **Connector delegation**: `kind: "connector" | "mcp"` (with `connector: {"kind", "name"}`) reports `delegated: true`, `authenticated: null`, `configured: false`, and rejects `set_auth_config`.
- **`cli_grants` integration**: `resolve_cli_grants` merges `auth_env(manifest, allowed_keys=<effective environment grant>)` into `CliGrantDecision.env`; the existing terminal/sandbox env propagation carries it to the spawned CLI.
- **Registry snapshot**: entries with a declared `auth` include `auth` (declaration) and `auth_status` (masked live status); plugins without `auth` keep neither key.
- **Generic config snapshot**: `_build_config_data` filters `plugin_config/*/auth` out of `ui_settings`; secrets only travel through the masked `plugin_auth_*` frames.

## Product-layer frames

- Client → server: `plugin_auth_get` (`name`, optional `refresh`), `plugin_auth_save` (`name`, `values`), `plugin_auth_clear` (`name`).
- Server → client: `plugin_auth_loaded` / `plugin_auth_saved` / `plugin_auth_cleared` (`name`, `status`), `plugin_auth_error` (`name`, `message`).
- Save/clear handlers run the auth operations off the event loop, send the reply, then broadcast `plugin_changed` with fresh snapshots.