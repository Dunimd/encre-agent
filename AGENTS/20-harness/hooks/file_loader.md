# `harness/encre/hooks/file_loader.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre_agent.hooks` |
| Size | 470 lines |
| Tag | — |
| `__all__` | — |
| Source | [file_loader.py](../../../harness/encre/hooks/file_loader.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `HookEntry` | class | `class HookEntry` | A single hook entry as decoded from the YAML config. | PUBLIC |
| `load_hooks_file` | function | `def load_hooks_file(hook_system: EncreHookSystem, path: str) -> int` | Load hook entries from a single YAML file and register them. | PUBLIC |
| `load_project_hooks` | function | `def load_project_hooks(hook_system: EncreHookSystem, workspace_path: str, *, trusted: bool=False) -> int` | Load project-level hook files only when the workspace is trusted. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DEFAULT_HOOK_TIMEOUT_MS`, `_normalize_event_name`, `_parse_matcher`, `_decode_entry`, `_load_yaml`, `_extract_entries`, `_SECRET_ENV_RE`, `_sanitized_hook_env`, `_run_command_entry`, `_make_handler`, `_register_entries`, `_load_json`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_HOOK_TIMEOUT_MS` | `5000` |

## Classes

### `HookEntry`

Visibility: **PUBLIC** · A single hook entry as decoded from the YAML config.

| Field | Type | Default |
|---|---|---|
| `event_type` | `HookEventType` | `` |
| `matcher` | `re.Pattern[str]` | `` |
| `hook_type` | `str` | `` |
| `command` | `str` | `` |
| `timeout_ms` | `int` | `` |
| `source_path` | `str` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `matches` | `def matches(tool_name: str) -> bool` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_hooks_file` | `def load_hooks_file(hook_system: EncreHookSystem, path: str) -> int` | Load hook entries from a single YAML file and register them. | PUBLIC |
| `load_project_hooks` | `def load_project_hooks(hook_system: EncreHookSystem, workspace_path: str, *, trusted: bool=False) -> int` | Load project-level hook files only when the workspace is trusted. | PUBLIC |

## Compatibility notes

External command hooks receive the Claude Code JSON payload on
stdin (`hook_event_name`, `tool_name`, `tool_input`, `tool_response`,
`session_id`, `cwd`, `permission_mode`, ...); stdout accepts both
`hookSpecificOutput` (permissionDecision / updatedInput / additionalContext)
and legacy top-level fields. Runtime fields come from
`EncreHookSystem.runtime_context()`, bound by the loop wiring.
