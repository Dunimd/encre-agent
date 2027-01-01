# `harness/encre/plugins/cli_readiness.py`

**Purpose** — CLI plugin readiness gate. Probes `requires_bins` installation and `auth` login state for CLI-backed plugins; missing executables run the existing declarative bootstrap (`ensure_plugin_requirements`), missing login broadcasts `plugin_auth_required` to open the desktop plugin login card and polls until the user finishes (or timeout), so the model tool call can resume without a separate wake-up path.

| Symbol | Signature | Purpose |
|---|---|---|
| `CliReadiness` | `@dataclass class CliReadiness` | Snapshot: `plugin`, `display_name`, required/installed/missing/installable bins, `auth_declared`, `authenticated`, `auth_status`, `stage` (`""` / `install` / `login`), `ready`, `message`, `install_errors`; `public_payload()` returns JSON-safe summary. |
| `is_cli_plugin` | `def is_cli_plugin(manifest: Any) -> bool` | True when manifest declares `requires_bins` or an `auth` contract. |
| `read_cli_readiness` | `def read_cli_readiness(manifest: Any, *, refresh: bool = False) -> CliReadiness` | Pure probe: missing bins -> `stage="install"`; `auth_status(manifest, refresh=...)` not authenticated -> `stage="login"`; otherwise `ready=True`. |
| `manifest_for_plugin` | `def manifest_for_plugin(plugin_name: str, registry: Any \| None = None) -> Any \| None` | Look up a registered manifest; optional `registry` defaults to `get_shared_plugin_registry()` (waits for startup discovery, then rescans once on a miss for packages deployed after that pass). |
| `manifest_for_skill` | `def manifest_for_skill(skill_name: str, registry: Any \| None = None) -> Any \| None` | Single resolver for `manifest.provides_skills` (normalised names); also used by the product-layer skill handler with its explicit registry. |
| `notify_auth_required` | `async def notify_auth_required(manifest: Any, state: CliReadiness) -> bool` | Broadcast `plugin_auth_required` via `PluginHost.broadcast` when `PluginHost.can_broadcast` is true; payload includes `name`, `display_name`, `stage`, `message` and readiness fields. |
| `ensure_cli_ready` | `async def ensure_cli_ready(manifest: Any, *, install: bool = True, wait_for_login: bool = True, login_timeout: float = 180.0, poll_interval: float = 1.0) -> CliReadiness` | Gate: install missing bins via `ensure_plugin_requirements` then clear bin cache and re-probe; on login stage notify UI and poll `read_cli_readiness(refresh=True)` until ready / timeout. Returns error details in `message`/`install_errors` for the model. |
| `ensure_cli_ready_for_plugin` | `async def ensure_cli_ready_for_plugin(plugin_name: str, **kwargs: Any) -> CliReadiness \| None` | Public `encre.pluginapi` entry used by `terminal` before spawning a plugin-owned CLI; returns `None` for non-CLI plugins. |
| `ensure_cli_ready_for_skill` | `async def ensure_cli_ready_for_skill(skill_name: str, **kwargs: Any) -> CliReadiness \| None` | Public `encre.pluginapi` entry used by the `skill` tool before activating a plugin skill. |

## Consumers

- `harness/encre/builtin_plugins/terminal/tool.py::_bash_execute` — after `resolve_cli_grants` allows the command, calls `ensure_cli_ready_for_plugin`; not-ready returns `code: cli_<stage>_required` + `readiness`; ready recomputes grants/env so newly saved auth env reaches the child, and re-checks `decision.allowed` in case permissions changed during login.
- `core/encre_agent/protocol/handlers/skills.py::_find_skill_plugin` — delegates skill-to-plugin lookup to `manifest_for_skill(..., registry=registry)` instead of scanning manifests itself.
- `core/ea_tools/ea-tool-skill/ea_tool_skill/tool.py::_skill_execute` — calls `ensure_cli_ready_for_skill(canonical)` before `registry.activate`; not-ready returns JSON `{activated: false, status: "not_ready", stage, readiness, error}`.
- Desktop: `core/stream.ts` dispatches `plugin_auth_required` as DOM event `encre-plugin-auth-required`; `features/plugin_auth.ts` opens the shared `openPluginAuthCard` (same connector-auth card as the market detail action).
