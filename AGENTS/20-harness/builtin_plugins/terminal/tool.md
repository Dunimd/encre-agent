# `harness/encre/builtin_plugins/terminal/tool.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.terminal` |
| Size | 714 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/terminal/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_DEFAULT_MAX_CHARS`, `_terminal_probe_summary`, `_network_policy_violation`, `_record_network_block`, `_record_git_block`, `_default_shell_cwd`, `_mask_snapshot`, `_AVAILABLE_TERMINALS`, `_DEFAULT_TERMINAL`, `_bash_execute`, `_bash_output_execute`, `_bash_kill_execute`, `_bash_list_execute`, `_process_kill_execute`, `_process_list_execute`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_MAX_CHARS` | `30000` |
| `_AVAILABLE_TERMINALS` | probed at import time by `_terminal_probe_summary()` |
| `_DEFAULT_TERMINAL` | probed at import time by `_terminal_probe_summary()` |
| `terminal_tool` | `build_tool(name='bash', ...)` |
| `bash_output_tool` | `build_tool(name='bash_output', ...)` |
| `bash_kill_tool` | `build_tool(name='bash_kill', ...)` |
| `bash_list_tool` | `build_tool(name='bash_list', ...)` |
| `process_list_tool` | `build_tool(name='process_list', ...)` |
| `process_kill_tool` | `build_tool(name='process_kill', ...)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_terminal_probe_summary` | `def _terminal_probe_summary() -> tuple[str, str]` | Return the host-probed terminal names and current default shell for tool descriptions/errors. | INTERNAL |
| `_network_policy_violation` | `def _network_policy_violation(command: str, terminal: str='auto') -> str` | Return a rejection message when *command* violates the network policy via `get_network_policy` and the shared safety parser. | INTERNAL |
| `_record_network_block` | `def _record_network_block(reason: str) -> None` | Record a network-policy denial through `record_permission_decision`. | INTERNAL |
| `_record_git_block` | `def _record_git_block(reason: str) -> None` | Record a Git-policy denial through `record_permission_decision`. | INTERNAL |
| `_default_shell_cwd` | `def _default_shell_cwd(session_id: str) -> str` | Workspace directory when `fs.is_dir` confirms it, else the session files directory. | INTERNAL |
| `_bash_execute` | `async def _bash_execute(**kwargs: Any) -> str` | Resolve shell, enforce network/Git/plugin grants and CLI readiness (`ensure_cli_ready_for_plugin` after `resolve_cli_grants`; not-ready returns `cli_<stage>_required` + `readiness`, ready recomputes grants/env), then run through `BackgroundShellManager`/`TerminalSessionManager`/`run_oneshot`. | INTERNAL |
| `_mask_snapshot` | `def _mask_snapshot(value: Any) -> Any` | Redact credentials recursively from background-shell snapshots. | INTERNAL |
| `_bash_output_execute` | `async def _bash_output_execute(**kwargs: Any) -> str` | Read new output from a background shell. | INTERNAL |
| `_bash_kill_execute` | `async def _bash_kill_execute(**kwargs: Any) -> str` | Stop a background shell by shell id. | INTERNAL |
| `_bash_list_execute` | `async def _bash_list_execute(**_kwargs: Any) -> str` | List background shells tracked in this session. | INTERNAL |
| `_process_kill_execute` | `async def _process_kill_execute(**kwargs: Any) -> str` | Terminate a process tree through SDK `terminate_process_tree`. | INTERNAL |
| `_process_list_execute` | `async def _process_list_execute(**kwargs: Any) -> str` | List host processes through SDK `list_processes`. | INTERNAL |

## SDK-only notes

- No direct `os`, `psutil`, `shutil`, `loop`, or telemetry access: shell discovery uses `encre.pluginapi.process.discover_shells`/`default_shell_name`, shell resolution uses `resolve_shell` (unavailable selectors return an error listing the probed set, never a hardcoded fallback), process listing/termination uses `list_processes`/`terminate_process_tree`, directory checks use `encre.pluginapi.fs.is_dir`, and network/telemetry use `encre.pluginapi.runtime.get_network_policy`/`record_permission_decision`.
- Tool description and `terminal` schema enumerate the probed terminals at import time; no fixed shell-name list is embedded in the plugin.
- Background shell state/output is masked with `encre.pluginapi.system.mask_secrets` before returning to the model.

<!-- sandbox-cli-grants -->
## Plugin CLI sandbox routing

- `_bash_execute` resolves `resolve_cli_grants(command)` after the git policy check and before the background branch. A denied decision returns `{success: False, error: reason, command, plugin, summary: "blocked by plugin permissions"}` without spawning; an allowed decision passes `decision.grants` and trusted manifest `decision.env` (e.g. `GH_PROMPT_DISABLED=1`) to `BackgroundShellManager.spawn`, `TerminalSessionManager.execute`, and the degraded `run_oneshot` fallback.

## Sandbox escalation arguments (P0, 2026-12-31)

- The `bash` schema declares optional `sandbox_permissions` (`"require_escalated"` only) and `justification`; the description tells the model to retry once with them after a confined command is denied.
- `_bash_execute` forwards `kwargs["sandbox_posture"]` (written only by the permission gate after user approval, never read from model args) as `posture=` to `BackgroundShellManager.spawn` and `TerminalSessionManager.execute`, so an approved escalation runs that single call with `danger-full-access`; the config default remains untouched.

