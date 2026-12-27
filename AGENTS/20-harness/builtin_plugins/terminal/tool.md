# `harness/encre/builtin_plugins/terminal/tool.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.terminal` |
| Size | 890 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/terminal/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_DEFAULT_MAX_CHARS`, `_BINARY_PROBE`, `_BINARY_THRESHOLD`, `_NO_FALLBACK`, `_shell_available`, `_resolve_terminal`, `_decode`, `_trunc`, `_envelope`, `_NETWORK_CLIENT_RE`, `_NETWORK_URL_HOST_RE`, `_HOST_LIKE_RE`, `_SCHEME_RE`, `_clean_host`, `_extract_network_hosts`, `_host_allowed`, `_network_policy_violation`, `_record_network_block`, `_record_git_block`, `_default_shell_cwd`, `_bash_execute`, `_bash_output_execute`, `_bash_kill_execute`, `_bash_list_execute`, `_PROTECTED_PIDS`, `_process_kill_sync`, `_process_kill_execute`, `_process_list_execute`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_MAX_CHARS` | `30000` |
| `_BINARY_PROBE` | `1024` |
| `_BINARY_THRESHOLD` | `0.3` |
| `_SHELL_FALLBACKS` | `{'powershell': ('powershell', 'pwsh', 'cmd'), 'pwsh': ('pwsh', 'powershell', 'c…` |
| `_NO_FALLBACK` | `frozenset({'python', 'node', 'irb', 'julia', 'lua', 'php', 'R'})` |
| `_NETWORK_CLIENT_RE` | `re.compile('(?i)\\b(curl\|wget\|ping\|nc\|ncat\|netcat\|telnet\|ssh\|scp\|sftp\|ftp)\\b\\…` |
| `_NETWORK_URL_HOST_RE` | `re.compile('(?i)\\bhttps?://([A-Za-z0-9._-]+)')` |
| `_HOST_LIKE_RE` | `re.compile('^[A-Za-z0-9._-]+$')` |
| `_SCHEME_RE` | `re.compile('(?i)^[a-z][a-z0-9+.\\-]*://')` |
| `terminal_tool` | `build_tool(name='bash', description="Execute a shell command in a terminal. Pre…` |
| `bash_output_tool` | `build_tool(name='bash_output', description='Read new output from a backgrounded…` |
| `bash_kill_tool` | `build_tool(name='bash_kill', description='Stop a backgrounded shell started via…` |
| `bash_list_tool` | `build_tool(name='bash_list', description='List all backgrounded shells (running…` |
| `_PROTECTED_PIDS` | `frozenset({0, 1, 4})` |
| `process_list_tool` | `build_tool(name='process_list', description="List running system processes with…` |
| `process_kill_tool` | `build_tool(name='process_kill', description="Terminate a system process by pid,…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_shell_available` | `@functools.cache def _shell_available(name: str) -> bool` | Return True if *name* resolves to an executable on PATH. | INTERNAL |
| `_resolve_terminal` | `def _resolve_terminal(terminal: str) -> str` | Map ``auto`` and unavailable shells onto a concrete, usable shell. | INTERNAL |
| `_decode` | `def _decode(value: Any) -> tuple[str, dict]` |  | INTERNAL |
| `_trunc` | `def _trunc(text: str, limit: int) -> tuple[str, bool, int]` |  | INTERNAL |
| `_envelope` | `def _envelope(cmd: str, stdout: str, stderr: str, exit_code: int, cwd: str \| None, elapsed_ms: int, sm: dict, em: dict, max_chars: int, interrupted: bool=False, timed_out: bool=False, isolation: str \| None=None) -> str` |  | INTERNAL |
| `_clean_host` | `def _clean_host(token: str) -> str` | Extract a bare hostname from a URL / userinfo / port bearing token. | INTERNAL |
| `_extract_network_hosts` | `def _extract_network_hosts(command: str) -> list[str]` | Best-effort extraction of target domains from a network command. | INTERNAL |
| `_host_allowed` | `def _host_allowed(host: str, allowlist: list[str]) -> bool` | Match *host* against the allowlist (exact or fnmatch wildcard). | INTERNAL |
| `_network_policy_violation` | `def _network_policy_violation(command: str) -> str` | Return a rejection message when *command* violates the network policy. | INTERNAL |
| `_record_network_block` | `def _record_network_block(reason: str) -> None` | Write the interception into the telemetry permission channel. | INTERNAL |
| `_record_git_block` | `def _record_git_block(reason: str) -> None` | Write a Git-policy interception into the telemetry permission channel. | INTERNAL |
| `_default_shell_cwd` | `def _default_shell_cwd(session_id: str) -> str` | Directory a shell runs in when the caller passed no ``cwd``. | INTERNAL |
| `_bash_execute` | `async def _bash_execute(**kwargs: Any) -> str` |  | INTERNAL |
| `_bash_output_execute` | `async def _bash_output_execute(**kwargs: Any) -> str` | Read new output from a backgrounded shell started via bash. | INTERNAL |
| `_bash_kill_execute` | `async def _bash_kill_execute(**kwargs: Any) -> str` | Stop a backgrounded shell started via bash. | INTERNAL |
| `_bash_list_execute` | `async def _bash_list_execute(**_kwargs: Any) -> str` | List all backgrounded shells tracked in this session. | INTERNAL |
| `_process_kill_sync` | `def _process_kill_sync(pid: int, force: bool) -> dict[str, Any]` | Terminate a process tree via psutil; returns a result dict. | INTERNAL |
| `_process_kill_execute` | `async def _process_kill_execute(**kwargs: Any) -> str` | Kill a system process (and its children) by pid. | INTERNAL |
| `_process_list_execute` | `async def _process_list_execute(**kwargs: Any) -> str` | List system processes, sorted by memory usage by default. | INTERNAL |

<!-- sandbox-cli-grants -->
## Plugin CLI sandbox routing

- `_bash_execute` resolves `resolve_cli_grants(command)` after the git policy check and before the background branch. A denied decision returns `{success: False, error: reason, command, plugin, summary: "blocked by plugin permissions"}` without spawning; an allowed decision passes `decision.grants` and trusted manifest `decision.env` (e.g. `GH_PROMPT_DISABLED=1`) to `BackgroundShellManager.spawn`, `TerminalSessionManager.execute`, and the degraded `run_oneshot` fallback.
