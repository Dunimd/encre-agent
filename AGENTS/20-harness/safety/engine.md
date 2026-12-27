# `harness/encre/safety/engine.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.safety` |
| Size | 718 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../harness/encre/safety/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DangerLevel` | class | `class DangerLevel` |  | PUBLIC |
| `BashAnalysis` | class | `class BashAnalysis` | Result of static analysis on a bash command. | PUBLIC |
| `matches_immune_path` | function | `def matches_immune_path(raw_path: str) -> str \| None` | Return the matched immune fragment, or ``None`` if the path is clean. | PUBLIC |
| `analyze_bash_command` | function | `def analyze_bash_command(command: str) -> BashAnalysis` | Perform multi-layer static analysis of a shell command. | PUBLIC |
| `EncreSafetyEngine` | class | `class EncreSafetyEngine` | Centralised safety gate for tool execution. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DANGER_TABLE_LOADED`, `_PROTECTED_PATHS_REGISTERED`, `_register_protected_paths`, `_ensure_danger_table`

## Module constants

| Name | Value |
|---|---|
| `_DANGER_TABLE_LOADED` | `False` |
| `_PROTECTED_DATA_DIRS` | `('config', 'safety', 'skills', 'hooks', 'prompts', 'plugins', 'agents')` |
| `_PROTECTED_PATHS_REGISTERED` | `False` |
| `_CAPABILITY_KEYS` | `frozenset({'network', 'file', 'bash_io', 'docker', 'browser', 'workflow', 'git', 'deploy', 'desktop', 'database', 'misc', 'mcp'})` |
| `_BASH_FLAG_SUBSTITUTION` | `1 << 0` |
| `_BASH_FLAG_REDIRECT` | `1 << 1` |
| `_BASH_FLAG_PIPE` | `1 << 2` |
| `_BASH_FLAG_CHAINED` | `1 << 3` |
| `_BASH_FLAG_NETWORK` | `1 << 4` |
| `_BASH_FLAG_FILE_WRITE` | `1 << 5` |
| `_BASH_FLAG_SYS_MOD` | `1 << 6` |
| `_BASH_FLAG_PRIV_ESC` | `1 << 7` |
| `_BASH_FLAG_ENCODED` | `1 << 8` |
| `_BASH_FLAG_HOMOGLYPH` | `1 << 9` |
| `_BASH_SIGNAL_PATH_VAR_MANIP` | `1 << 0` |
| `_BASH_SIGNAL_IFS_MANIP` | `1 << 1` |
| `_BASH_SIGNAL_IFS_REFERENCE` | `1 << 2` |
| `_BASH_SIGNAL_BACKSLASH_FRAGMENT` | `1 << 3` |
| `_BASH_SIGNAL_BRACE_EXPANSION` | `1 << 4` |
| `_BASH_SHLEX_OK` | `0` |
| `_BASH_SHLEX_UNBALANCED_QUOTE` | `1` |
| `_BASH_SHLEX_INJECTION` | `2` |

## Classes

### `DangerLevel` (Enum)

Visibility: **PUBLIC**

### `BashAnalysis`

Visibility: **PUBLIC** · Result of static analysis on a bash command.

| Field | Type | Default |
|---|---|---|
| `command` | `str` | `` |
| `danger_level` | `DangerLevel` | `DangerLevel.SAFE` |
| `injection_detected` | `bool` | `False` |
| `injection_details` | `list[str]` | `field(default_factory=list)` |
| `contains_substitution` | `bool` | `False` |
| `contains_redirect` | `bool` | `False` |
| `contains_pipe` | `bool` | `False` |
| `contains_chained_command` | `bool` | `False` |
| `contains_network_access` | `bool` | `False` |
| `contains_file_write` | `bool` | `False` |
| `contains_system_modification` | `bool` | `False` |
| `contains_privilege_escalation` | `bool` | `False` |
| `contains_encoded_content` | `bool` | `False` |
| `contains_unicode_homoglyph` | `bool` | `False` |
| `write_targets` | `list[str]` | `field(default_factory=list)` |
| `network_targets` | `list[str]` | `field(default_factory=list)` |
| `subcommands` | `list[str]` | `field(default_factory=list)` |
| `shlex_error_type` | `str` | `''` |
| `danger_hits` | `list[dict[str, str]]` | `field(default_factory=list)` |

### `EncreSafetyEngine`

Visibility: **PUBLIC** · Centralised safety gate for tool execution.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig, sandbox_enabled: bool \| None=None, sandbox_config: SandboxConfig \| None=None, workspace: str='', auto_classifier: EncreAutoSafetyClassifier \| None=None) -> None` |  | PUBLIC |
| `native_sandbox_provides_fs_isolation` | `def native_sandbox_provides_fs_isolation() -> bool` | Return True when `native.sandbox_capabilities()` reports filesystem isolation **and** blocked outbound network on any of the three platforms. | PUBLIC |
| `require_container_sandbox` | `def require_container_sandbox(tool_name: str) -> bool` | Check if a tool call should be routed through the container sandbox. | PUBLIC |
| `execute_in_sandbox` | `def execute_in_sandbox(command: str, timeout: int \| None=None) -> SandboxResult` |  | PUBLIC |
| `analyze_bash` | `def analyze_bash(command: str) -> BashAnalysis` | Expose bash static analysis for pre-execution review. | PUBLIC |
| `is_bash_safe` | `def is_bash_safe(command: str) -> tuple[bool, str]` | Quick check: is this bash command safe to run without sandbox? | PUBLIC |
| `_permission_mode` | `def _permission_mode() -> str` | Return the active permission mode, defaulting to ``default``. | INTERNAL |
| `_dangerous_rule` | `def _dangerous_rule(tool_name: str, tool_input: dict[str, Any]) -> str` | Return the dangerous-command rule this call hits, or ``""``. | INTERNAL |
| `check_tool_permission` | `async def check_tool_permission(tool_name: str, tool_input: dict[str, Any]) -> PolicyDecision` | Unified permission entry point for every non-read-only tool call. | PUBLIC |
| `_engine_check` | `async def _engine_check(tool_name: str, tool_input: dict[str, Any]) -> PermissionDecision` |  | INTERNAL |
| `check_readonly_permission` | `async def check_readonly_permission(tool_name: str, tool_input: dict[str, Any]) -> PermissionDecision` | Permission check for read-only tools; approval requests are no longer downgraded to allow. | PUBLIC |
| `check_immune_path` | `def check_immune_path(tool_name: str, tool_input: dict[str, Any]) -> str \| None` | Return an immune-path fragment the tool call would mutate, or None. | PUBLIC |
| `record_permission_decision` | `def record_permission_decision(tool_name: str, allowed: bool, *, rule: str='', args: dict[str, Any] \| None=None, session_id: str='') -> PermissionRule` | Persist the user's answer to a previous ``Ask`` decision. | PUBLIC |
| `set_policies` | `def set_policies(tools: dict[str, str], capabilities: dict[str, str]) -> None` | Replace the process-wide policy table inside the Rust engine (thin native pass-through for hosts that pass no per-call payload; also drops the cached payload). | PUBLIC |
| `get_policies` | `def get_policies() -> dict[str, dict[str, str]]` | Return the process-wide policy table as ``{"tools": {...}, "capabilities": {...}}``. | PUBLIC |
| `set_permission_rules` | `def set_permission_rules(rules: list[Any], default_effect: str) -> None` | Install the process-wide structured rule table inside Rust (fallback for callers that authorize without a per-call payload). | PUBLIC |
| `invalidate_policy_cache` | `def invalidate_policy_cache() -> None` | Drop the cached per-call policy payload after an in-place settings change. | PUBLIC |
| `check_yolo_permission` | `async def check_yolo_permission(tool_name: str, tool_input: dict[str, Any], conversation_context: str='', tool: Any=None) -> PermissionDecision` | Auto approval: the AI classifier decides, the user is never asked. | PUBLIC |
| `validate_tool_output` | `def validate_tool_output(tool_name: str, output: str) -> str` | Bound and screen a tool result before it reaches the model: truncate to `tool_result_max_chars`, then pass through `screen_tool_output` (always fences text as untrusted data). | PUBLIC |
| `session_permission_rules` | `def session_permission_rules(session_id: str='') -> list[PermissionRule]` | Return this session's remembered scoped rules (copy). | PUBLIC |
| `clear_session_permission_rules` | `def clear_session_permission_rules(session_id: str='') -> None` | Drop remembered scoped rules for one session. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `matches_immune_path` | `def matches_immune_path(raw_path: str) -> str \| None` | Return the matched immune fragment, or ``None`` if the path is clean. | PUBLIC |
| `analyze_bash_command` | `def analyze_bash_command(command: str) -> BashAnalysis` | Perform multi-layer static analysis of a shell command. | PUBLIC |

## Behavior notes

- `_ensure_danger_table` loads `dangerous_commands.txt` into the native
  permission engine. The `eval` rule matches only command-execution positions,
  not the word when it appears as a search pattern or source argument.
- Output-discard redirects to `/dev/null`, `/dev/stdout`, and `/dev/stderr`
  are normalised away before native dangerous-pattern matching.
