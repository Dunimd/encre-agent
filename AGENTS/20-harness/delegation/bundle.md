# `harness/encre/delegation/bundle.py`

**Purpose** — External agent CLI mechanism (argv spawn, minimal environment, process-tree kill) driven by `DelegationEngine` for `DelegationKind.EXTERNAL_CLI` requests.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 510 lines |
| Tag | — |
| `__all__` | SubAgentBundle, build_minimal_child_env, register_bundle, register_subagent_bundle |
| Source | [bundle.py](../../../harness/encre/delegation/bundle.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SubAgentBundle` | class | `class SubAgentBundle` | Turns an external agent CLI into a normal tool in the ToolRegistry. | EXPOSED |
| `build_minimal_child_env` | function | `def build_minimal_child_env(env_allowlist: list[str] \| None=None) -> dict[str, str]` | Minimal child environment shared by external CLI bundles and ACP provider. | EXPOSED |
| `register_bundle` | function | `def register_bundle(registry: Any, bundle: SubAgentBundle) -> Any` | Register ``bundle``'s tool on ``registry`` and return the tool. | EXPOSED |
| `register_subagent_bundle` | function | `def register_subagent_bundle(tool_registry: Any, *, name: str, command: list[str], description: str, timeout_s: float=DEFAULT_TIMEOUT_S, cwd: str='', env_allowlist: list[str] \| None=None, session: Any=None, bus: Any=None, max_output_chars: int=DEFAULT_MAX_OUTPUT_CHARS) -> tuple[SubAgentBundle, Any]` | One-call convenience: build a :class:`SubAgentBundle`, register its tool. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_TRUNCATION_MARKER`, `_IS_WINDOWS`, `_kill_process_tree`

## Module constants

| Name | Value |
|---|---|
| `_TRUNCATION_MARKER` | `'\n... [output truncated by subagent bundle]'` |
| `_IS_WINDOWS` | `sys.platform == 'win32'` |

## Classes

### `SubAgentBundle`

Visibility: **EXPOSED** · Turns an external agent CLI into a normal tool in the ToolRegistry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str, command: list[str], description: str, *, timeout_s: float=DEFAULT_TIMEOUT_S, cwd: str='', env_allowlist: list[str] \| None=None, session: Any=None, bus: Any=None, max_output_chars: int=DEFAULT_MAX_OUTPUT_CHARS) -> None` |  | PUBLIC |
| `_input_schema` | `def _input_schema() -> dict[str, Any]` |  | INTERNAL |
| `to_tool` | `def to_tool() -> Any` | Build the real :class:`~encre.tools.base.EncreTool` for this bundle. | PUBLIC |
| `_event_bus` | `def _event_bus() -> Any` | Return the bus to publish on, or ``None`` (publish only if present). | INTERNAL |
| `_publish` | `def _publish(kind: str, payload: dict[str, Any], session_id: str) -> None` |  | INTERNAL |
| `_build_argv` | `def _build_argv(prompt: str) -> list[str]` | Substitute the prompt into the template, as raw argv elements only. | INTERNAL |
| `_build_env` | `def _build_env() -> dict[str, str]` | Minimal child environment: base set + allowlist, nothing else. | INTERNAL |
| `_resolve_cwd` | `def _resolve_cwd() -> str` | Explicit ``cwd`` > session workspace > the parent's cwd. | INTERNAL |
| `_truncate` | `def _truncate(text: str) -> str` |  | INTERNAL |
| `run` | `async def run(prompt: str, _session_id: str='') -> str` | Run the external agent for ``prompt`` and return the tool result. | PUBLIC |
| `_finish_failure` | `def _finish_failure(session_id: str, *, pid: int, started_at: float, message: str, exit_code: int \| None, timed_out: bool, started: bool) -> str` | Publish ``subagent_finished`` for a pre/post-spawn failure and return ``message``. | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `build_minimal_child_env` | `def build_minimal_child_env(env_allowlist: list[str] \| None=None) -> dict[str, str]` | Minimal child environment shared by external CLI bundles and ACP provider. | EXPOSED |
| `register_bundle` | `def register_bundle(registry: Any, bundle: SubAgentBundle) -> Any` | Register ``bundle``'s tool on ``registry`` and return the tool. | EXPOSED |
| `register_subagent_bundle` | `def register_subagent_bundle(tool_registry: Any, *, name: str, command: list[str], description: str, timeout_s: float=DEFAULT_TIMEOUT_S, cwd: str='', env_allowlist: list[str] \| None=None, session: Any=None, bus: Any=None, max_output_chars: int=DEFAULT_MAX_OUTPUT_CHARS) -> tuple[SubAgentBundle, Any]` | One-call convenience: build a :class:`SubAgentBundle`, register its tool. | EXPOSED |
