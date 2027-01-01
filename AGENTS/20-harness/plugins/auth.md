# `harness/encre/plugins/auth.py`

**Purpose** — Declarative plugin authentication: normalise `manifest.auth` into login methods (`fields` credential forms and interactive `device` flows), store submitted credential fields in the encrypted `plugin_config/<plugin>/auth` record, materialise them into the CLI's own profile through declared `apply` steps, probe live login status, run interactive CLI login sessions (device code + browser URL + cancel/timeout), and derive child-process env vars for matching CLI commands.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 1502 lines |
| `__all__` | — |
| Source | [auth.py](../../../harness/encre/plugins/auth.py) |

## Public API

| Symbol | Signature | Purpose |
|---|---|---|
| `AUTH_FIELD` | `str = "auth"` | Manifest field name. |
| `AUTH_CONFIG_KEY` | `str = "auth"` | Per-plugin config record key segment (`plugin_config/<plugin>/auth`). |
| `auth_declaration` | `def auth_declaration(manifest: Any) -> dict[str, Any]` | Return the manifest's `auth` dict (empty when absent). |
| `auth_methods` | `def auth_methods(decl: dict[str, Any]) -> list[dict[str, Any]]` | Normalise canonical `methods` (`fields` / `device`); a legacy top-level `fields` declaration becomes one `fields` method. |
| `auth_fields` | `def auth_fields(decl: dict[str, Any]) -> list[dict[str, Any]]` | Union of credential field descriptors across declared methods (used for env derivation, redaction, legacy status `fields`). |
| `has_auth_declaration` | `def has_auth_declaration(manifest: Any) -> bool` | True when the declaration exposes any usable auth surface (including `methods`). |
| `stored_auth_values` | `def stored_auth_values(plugin: str) -> dict[str, str]` | Plaintext saved fields/options (host-only). |
| `declared_auth_env` | `def declared_auth_env(decl: dict[str, Any], values: dict[str, str]) -> dict[str, str]` | Resolve `auth.env` templates plus field-level `env` into env vars. |
| `auth_env` | `def auth_env(manifest: Any, *, allowed_keys: set[str] \| None = None) -> dict[str, str]` | Auth-derived env vars, optionally filtered by the effective `environment` grant. |
| `clear_auth_status_cache` | `def clear_auth_status_cache(plugin: str \| None = None) -> None` | Drop cached probe results (all plugins when omitted). |
| `auth_status` | `def auth_status(manifest: Any, *, refresh: bool = False) -> dict[str, Any]` | Masked auth status, public `fields`, and public `methods` (fields or device options with choices/defaults); secrets only expose `has_value`. Cached 60s unless `refresh=True`. |
| `materialize_stored_auth` | `def materialize_stored_auth(manifest: Any) -> list[str]` | Re-run the fields method's `apply` steps from the saved copy after activation/bootstrap; trusted tiers only. |
| `set_auth_config` | `def set_auth_config(manifest: Any, incoming: dict[str, Any], *, method_id: str \| None = None) -> dict[str, Any]` | Merge/validate fields for the selected (or first) `fields` method, run its `apply` steps (trusted tiers), persist the encrypted copy, invalidate cache, return fresh status. |
| `clear_auth_config` | `def clear_auth_config(manifest: Any) -> dict[str, Any]` | Best-effort declared `logout` steps using defaults overlaid with saved values (including CLI-only browser logins), then delete the encrypted copy and return fresh status. |
| `start_login_session` | `async def start_login_session(manifest: Any, method_id: str = "", options: dict[str, Any] \| None = None) -> dict[str, Any]` | Spawn one declared `device` login command in the background and return its initial session snapshot. |
| `poll_login_session` | `def poll_login_session(plugin: str, session_id: str) -> dict[str, Any] \| None` | Return the current snapshot (`state`, `code`, `url`, `message`, `error`, and refreshed `status` on success). |
| `cancel_login_session` | `async def cancel_login_session(plugin: str, session_id: str) -> dict[str, Any] \| None` | Cancel an active session, kill its process tree, and return the terminal snapshot. |
| `cancel_plugin_login_sessions` | `async def cancel_plugin_login_sessions(plugin: str) -> None` | Cancel all active interactive login sessions owned by one plugin (used before logout/clear). |

## Declaration schema

- `auth.methods`: canonical ordered list of login methods rendered as tabs by the shared plugin auth card.
  - `kind: "fields"` — `id`, `label` / `label_key`, `description` / `description_key`, `fields` (credential rows with `key`, `label`, `label_key`, `type`, `required`, `secret`, `default`, `placeholder`, `placeholder_key`, `description`, `env`), optional `apply` steps. Saving posts `method_id` + `values`.
  - `kind: "device"` — `id`, labels/description keys, `command` argv with `{option}` templates, `options` (`key`, `label`, `label_key`, `description`, `description_key`, `type` = `text|password|select`, `required`, `default`, `placeholder`, `placeholder_key`, `choices`), optional `env` templates, `timeout`, `code_pattern` (regex; group 1 preferred), `url_pattern` (regex; falls back to first `http(s)` URL in output). The CLI runs with the manifest env + method env only — saved auth env is deliberately not injected.
- Top-level `status` (`command`, `timeout`, `ok_codes`, `account_pattern`, `local_files`, `local_account_pattern`, `env`), `env` templates, and `logout` steps are shared across methods. A legacy declaration with only top-level `fields`/`apply` is normalised to a single `fields` method (`id: "fields"`), so existing plugins and tests keep working unchanged.

## Behaviour

- **Storage**: `plugin_config/<plugin>/auth` holds `{"kind", "values", "updated_at"}` in the existing encrypted plugin-config group. The record is read through an mtime-validated cache; writes/deletes invalidate it. A successful device login persists its non-secret options (e.g. `host`) so logout targets the same account/host and replaces any old stored token record.
- **Merge semantics**: omitted/`null` fields keep their saved value (or non-secret field default); a blank secret keeps the existing secret (clear through `plugin_auth_clear`); a blank non-secret clears it. Required fields must be non-empty. Unknown field keys are rejected. When every submitted value is blank and the live status probe reports `authenticated: true` (a CLI login that lives only in the CLI's own credential store), `set_auth_config` returns the fresh status unchanged instead of failing the required check or re-running `apply` with an empty secret.
- **Apply ordering**: declared `apply` steps run before the new record is persisted, so a failed CLI write never replaces a working saved copy. `apply`/`logout`/interactive login commands execute only for trusted tiers (`mandatory` / `system-default`); user-tier packages still store encrypted values and get declared env injection.
- **Probe**: `auth.status` accepts a command string, argv list, or object (`command`, `timeout`, `ok_codes`, `account_pattern`, `local_files`, `local_account_pattern`, `env`). Trusted plugins check declared `local_files` first: a matching local credential file (non-empty; when `local_account_pattern` is declared it must match and its first group becomes `account`) counts as signed in without spawning the status command, so network-gated CLI status commands cannot hang or flip a signed-in CLI to signed out while offline. When no local evidence exists the command runs with `os.environ` + trusted `manifest.env` + saved auth env. A plugin with fields but no probe reports `authenticated == configured`.
- **Interactive login sessions**: each session (12-byte random id) owns one stdin-pipe/stdout-pipe/stderr-merged child process. Lines are ANSI-stripped; the first `code_pattern` match and `url_pattern`/http(s) URL populate `code` / `url` and move `starting` → `waiting`. Exit 0 persists non-secret options, clears the status cache, runs a fresh probe off the event loop, and finishes `success` with `status`; non-zero/timed-out/cancelled finish `failed`/`cancelled`. Active sessions for the same plugin are cancelled before a new one starts; terminal snapshots are pruned after 900s or beyond 32 sessions. The child env always overrides `BROWSER` and `GH_BROWSER` with a host no-op opener (`_noop_browser_command`: `true` on POSIX, a silent zero-exit system executable on Windows; `GH_BROWSER` uses forward slashes on Windows because gh parses it with shell escaping) so device-login CLIs never launch the OS browser themselves; the renderer's `.docs-link` through `openRoutedLink` is the single opener honoring `default_link_behavior`.
- **Connector delegation**: `kind: "connector" | "mcp"` (with `connector: {"kind", "name"}`) reports `delegated: true`, `authenticated: null`, `configured: false`, and rejects `set_auth_config`.
- **`cli_grants` integration**: `resolve_cli_grants` merges `auth_env(manifest, allowed_keys=<effective environment grant>)` into `CliGrantDecision.env`; the existing terminal/sandbox env propagation carries it to the spawned CLI.
- **Registry snapshot**: entries with a declared `auth` include `auth` (declaration) and `auth_status` (masked live status including methods); plugins without `auth` keep neither key.
- **Generic config snapshot**: `_build_config_data` filters `plugin_config/*/auth` out of `ui_settings`; secrets only travel through the masked `plugin_auth_*` frames.

## Product-layer frames

- Client → server: `plugin_auth_get` (`name`, optional `refresh`), `plugin_auth_save` (`name`, `values`, optional `method_id`), `plugin_auth_clear` (`name`), `plugin_auth_login_start` (`name`, optional `method_id`, `options`), `plugin_auth_login_poll` (`name`, `session_id`), `plugin_auth_login_cancel` (`name`, `session_id`).
- Server → client: `plugin_auth_loaded` / `plugin_auth_saved` / `plugin_auth_cleared` (`name`, `status`), `plugin_auth_login_state` (`name`, `session`), `plugin_auth_error` (`name`, `message`).
- Save/clear handlers run the auth operations off the event loop (cancel active login sessions before clear), send the reply, then broadcast `plugin_changed` with fresh snapshots. Poll replies with a `success` session also broadcast `plugin_changed`.
