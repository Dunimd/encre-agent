# `harness/encre/codex_compat.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 505 lines |
| Tag | — |
| `__all__` | — |
| Source | [codex_compat.py](../../harness/encre/codex_compat.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CodexAgentConfig` | class | `class CodexAgentConfig` | One agent definition from ``agents.<name>`` in a Codex config file. | PUBLIC |
| `CodexContext` | class | `class CodexContext` | Aggregated Codex configuration relevant to an Encre session. | PUBLIC |
| `load_agents_chain` | function | `def load_agents_chain(workspace_path: str, cwd: str \| None=None, fallback_filenames: list[str] \| None=None, max_bytes: int=_DEFAULT_AGENTS_MAX_BYTES) -> list[tuple[str, str]]` | Return ordered ``(path, content)`` pairs for Codex AGENTS.md files. | PUBLIC |
| `load_user_config` | function | `def load_user_config() -> dict[str, Any]` | Load ``~/.codex/config.toml`` if it exists. | PUBLIC |
| `load_project_config` | function | `def load_project_config(workspace_path: str) -> dict[str, Any]` | Load ``<workspace>/.codex/config.toml`` if it exists. | PUBLIC |
| `build_codex_context` | function | `def build_codex_context(workspace_path: str, cwd: str \| None=None) -> CodexContext` | Aggregate Codex configuration for the active workspace. | PUBLIC |
| `approval_policy_to_permission_settings` | function | `def approval_policy_to_permission_settings(approval_policy: Any) -> dict[str, str]` | Translate a Codex ``approval_policy`` into Encre permission settings. | PUBLIC |
| `merge_mcp_servers` | function | `def merge_mcp_servers(existing: list[dict[str, Any]], codex_servers: dict[str, Any]) -> list[dict[str, Any]]` | Merge Codex ``mcp_servers`` into Encre's ``mcp_servers`` list format. | PUBLIC |
| `apply_codex_config` | function | `def apply_codex_config(agent: Any, workspace_path: str, cwd: str \| None=None) -> None` | Apply Codex configuration to a live Encre agent instance. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CODEX_HOME_ENV`, `_DEFAULT_AGENTS_MAX_BYTES`, `_get_codex_home`, `_load_toml_nested`, `_read_text_file`, `_coerce_str_list`, `_find_git_root`, `_load_agents_layer`, `_extract_agents`, `_extract_skill_configs`, `_is_codex_internal_mcp`

## Module constants

| Name | Value |
|---|---|
| `_CODEX_HOME_ENV` | `'CODEX_HOME'` |
| `_DEFAULT_AGENTS_MAX_BYTES` | `32768` |

## Classes

### `CodexAgentConfig`

Visibility: **PUBLIC** · One agent definition from ``agents.<name>`` in a Codex config file.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `description` | `str` | `''` |
| `config_file` | `str` | `''` |
| `nickname_candidates` | `list[str]` | `field(default_factory=list)` |

### `CodexContext`

Visibility: **PUBLIC** · Aggregated Codex configuration relevant to an Encre session.

| Field | Type | Default |
|---|---|---|
| `instructions` | `list[tuple[str, str]]` | `field(default_factory=list)` |
| `agents` | `list[CodexAgentConfig]` | `field(default_factory=list)` |
| `skill_configs` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `approval_policy` | `Any` | `None` |
| `mcp_servers` | `dict[str, Any]` | `field(default_factory=dict)` |
| `fallback_filenames` | `list[str]` | `field(default_factory=list)` |
| `max_bytes` | `int` | `_DEFAULT_AGENTS_MAX_BYTES` |
| `source_paths` | `list[str]` | `field(default_factory=list)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_agents_chain` | `def load_agents_chain(workspace_path: str, cwd: str \| None=None, fallback_filenames: list[str] \| None=None, max_bytes: int=_DEFAULT_AGENTS_MAX_BYTES) -> list[tuple[str, str]]` | Return ordered ``(path, content)`` pairs for Codex AGENTS.md files. | PUBLIC |
| `load_user_config` | `def load_user_config() -> dict[str, Any]` | Load ``~/.codex/config.toml`` if it exists. | PUBLIC |
| `load_project_config` | `def load_project_config(workspace_path: str) -> dict[str, Any]` | Load ``<workspace>/.codex/config.toml`` if it exists. | PUBLIC |
| `build_codex_context` | `def build_codex_context(workspace_path: str, cwd: str \| None=None) -> CodexContext` | Aggregate Codex configuration for the active workspace. | PUBLIC |
| `approval_policy_to_permission_settings` | `def approval_policy_to_permission_settings(approval_policy: Any) -> dict[str, str]` | Translate a Codex ``approval_policy`` into Encre permission settings. | PUBLIC |
| `merge_mcp_servers` | `def merge_mcp_servers(existing: list[dict[str, Any]], codex_servers: dict[str, Any]) -> list[dict[str, Any]]` | Merge Codex ``mcp_servers`` into Encre's ``mcp_servers`` list format. | PUBLIC |
| `apply_codex_config` | `def apply_codex_config(agent: Any, workspace_path: str, cwd: str \| None=None) -> None` | Apply Codex configuration to a live Encre agent instance. | PUBLIC |

## Plugin-only contributions (sync)

- Codex `agents.<name>` and `skills.config` are no longer imported; only `approval_policy` and `mcp_servers` migration remain in `apply_codex_config`.
