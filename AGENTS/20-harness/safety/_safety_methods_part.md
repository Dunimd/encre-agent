# `harness/encre/safety/_safety_methods_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.safety` |
| Size | 484 lines |
| Tag | — |
| `__all__` | — |
| Source | [_safety_methods_part.py](../../../harness/encre/safety/_safety_methods_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_EncreSafetyMethodsMixin`, `_EncreSafetyOutputMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.safety.engine')` |

## Classes

### `_EncreSafetyMethodsMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `runtime_guard_scope` | `@contextlib.contextmanager def runtime_guard_scope() -> Any` | Explicitly enter this engine's sandbox policy as a ContextVar scope. | PUBLIC |
| `native_sandbox_provides_fs_isolation` | `def native_sandbox_provides_fs_isolation() -> bool` | Return True when the Rust native sandbox enforces real confinement. | PUBLIC |
| `require_container_sandbox` | `def require_container_sandbox(tool_name: str) -> bool` | Check if a tool call should be routed through the container sandbox. | PUBLIC |
| `execute_in_sandbox` | `def execute_in_sandbox(command: str, timeout: int \| None=None) -> SandboxResult` |  | PUBLIC |
| `set_policies` | `def set_policies(tools: dict[str, str], capabilities: dict[str, str]) -> None` | Replace the process-wide policy table in the Rust engine. | PUBLIC |
| `get_policies` | `def get_policies() -> dict[str, dict[str, str]]` | Return the process-wide policy table as ``{"tools", "capabilities"}``. | PUBLIC |
| `invalidate_policy_cache` | `def invalidate_policy_cache() -> None` | Drop the cached per-call policy payload after a settings change. | PUBLIC |
| `set_permission_rules` | `def set_permission_rules(rules: list[Any], default_effect: str) -> None` | Install structured rules on both this config and the native table. | PUBLIC |
| `_policy_payload` | `def _policy_payload() -> str` | Serialise this session's policy context for the Rust decision. | INTERNAL |
| `_get_auto_classifier` | `def _get_auto_classifier() -> EncreAutoSafetyClassifier \| None` | Return the classifier that reviews tool calls in auto mode. | INTERNAL |
| `check_yolo_permission` | `async def check_yolo_permission(tool_name: str, tool_input: dict[str, Any], conversation_context: str='', tool: Any=None) -> PermissionDecision` | Auto approval: the AI classifier decides, the user is never asked. | PUBLIC |

### `_EncreSafetyOutputMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_check_fetch_domain_policy` | `def _check_fetch_domain_policy(tool_input: dict[str, Any]) -> str` | Enforce ``fetch_domain_policy`` against every URL in the input. | INTERNAL |
| `_iter_tool_urls` | `def _iter_tool_urls(value: Any, depth: int)` | Yield http(s) URLs found in *value* (dict/list/string, depth-limited). | INTERNAL |
| `_is_dangerous` | `def _is_dangerous(tool_name: str, tool_input: dict[str, Any]) -> bool` |  | INTERNAL |
| `validate_tool_output` | `def validate_tool_output(tool_name: str, output: str) -> str` | Bound and screen a tool result before it reaches the model. | PUBLIC |
