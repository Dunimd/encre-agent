# `harness/encre/contracts/host_hooks.py`

**Purpose** — Generic capability hook registry a host layer fills (session briefs, tool policy, self-run brief, control surface, manage actions).

| Field | Value |
|---|---|
| Package | `encre.contracts` |
| Size | 152 lines |
| Tag | — |
| `__all__` | call_host_hook, host_hook, register_host_hook, unregister_host_hook |
| Source | [host_hooks.py](../../../harness/encre/contracts/host_hooks.py) |

## Contract

One-way dependency: product layer → base contracts. The base never names a
host concept; it calls `call_host_hook(name, ...)` and a missing provider
degrades to the caller's default. `register_host_hook` replaces the previous
provider (one canonical implementation per hook name).

| Hook | Signature | Meaning |
|---|---|---|
| `session.prompt_brief` | `(session_id, *, agent_mode, has_stable_profile) -> str` | Extra system-prompt brief for one conversation. |
| `session.tool_policy` | `(session_id, tool_name) -> str` | Denial reason for one tool call (`""` allows). |
| `evolution.self_run_brief` | `() -> str` | Brief prepended to an unattended self-run plan's prompt. |
| `evolution.control_surface_session` | `() -> str` | Session id receiving evolution control-request notices. |
| `manage.host_actions` | `() -> dict[str, dict]` | Extra manage-tool actions (summary/params/handler). |

Self-evolution scheduling (`encre.improve.autonomy.governor`) and skill
verification (`encre.improve.learning`) are harness-internal and need no hook.
The product layer installs its providers in `core/encre_agent/firmiana/registration.py`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `register_host_hook` | function | `def register_host_hook(name: str, provider: Callable[..., Any]) -> None` | Register/replace one hook provider. | PUBLIC |
| `unregister_host_hook` | function | `def unregister_host_hook(name: str, provider: Any = None) -> None` | Remove one registration (only if it still points at *provider*). | PUBLIC |
| `host_hook` | function | `def host_hook(name: str) -> Callable[..., Any] \| None` | Raw provider lookup. | PUBLIC |
| `call_host_hook` | function | `def call_host_hook(name: str, *args: Any, default: Any = None, **kwargs: Any) -> Any` | Invoke the provider; missing/failing provider returns *default*. | PUBLIC |
