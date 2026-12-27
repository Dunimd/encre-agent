# `harness/encre/config.py`

**Purpose** — Central configuration model for Encre.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 668 lines |
| Tag | — |
| `__all__` | AgentConfig, EncreConfig, ModelConfig, ProviderConfig, SubAgentConfig, cfg_get, get_data_dir, get_env_value, load_env_store, model_pool_key, provider_pool_key, save_env_value |
| Source | [config.py](../../harness/encre/config.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AgentConfig` | class | `class AgentConfig` | Configuration for a single named agent within a session. | EXPOSED |
| `ModelConfig` | class | `class ModelConfig` | Configuration for a single AI model provider. | EXPOSED |
| `ProviderConfig` | class | `class ProviderConfig` | Configuration for one AI service provider. | PUBLIC |
| `load_env_store` | function | `def load_env_store() -> None` | Decrypt-load persisted env values into ``os.environ`` (idempotent). | EXPOSED |
| `get_env_value` | function | `def get_env_value(name: str, default: str \| None=None) -> str \| None` | Return *name* from ``os.environ``, loading the env store first. | EXPOSED |
| `save_env_value` | function | `def save_env_value(name: str, value: str) -> None` | Persist *name* = *value* (encrypted) and expose it in ``os.environ``. | EXPOSED |
| `SubAgentConfig` | class | `class SubAgentConfig` | Configuration for a named sub-agent that can be invoked by the main agent. | EXPOSED |
| `PermissionRule` | class | `class PermissionRule` | A single structured permission rule. | PUBLIC |
| `NetworkPolicyConfig` | class | `class NetworkPolicyConfig` | Outbound network policy for shell commands (``permissions.network``). | PUBLIC |
| `PermissionsConfig` | class | `class PermissionsConfig` | Structured tool permission rules (the ``permissions`` section). | PUBLIC |
| `EncreConfig` | class | `class EncreConfig` |  | EXPOSED |

## Internal-only symbols

Do not import these across components: `_get_config_path`, `_find_config_file`, `_ENV_STORE_NAME`, `_env_store_loaded`, `_env_store_path`, `_read_env_store`

## Module constants

| Name | Value |
|---|---|
| `_ENV_STORE_NAME` | `'env_store.json'` |

## Classes

### `AgentConfig`

Visibility: **EXPOSED** · Configuration for a single named agent within a session.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `description` | `str` | `''` |
| `system_prompt` | `str` | `''` |
| `model_index` | `int` | `0` |
| `permission_mode` | `PermissionMode` | `'bypass'` |
| `max_turns` | `int` | `0` |
| `enabled_skills` | `list[str]` | `field(default_factory=list)` |
| `enabled` | `bool` | `True` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize this agent config to a plain dictionary. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> AgentConfig` | Deserialize an :class:`AgentConfig` from a plain dictionary. | PUBLIC |

### `ModelConfig`

Visibility: **EXPOSED** · Configuration for a single AI model provider.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `model_id` | `str` | `''` |
| `backend_type` | `str` | `''` |
| `protocol` | `str` | `''` |
| `api_key` | `str` | `''` |
| `base_url` | `str` | `''` |
| `max_tokens` | `int` | `4096` |
| `context_window` | `int` | `0` |
| `enabled` | `bool` | `True` |
| `multimodal` | `bool` | `False` |
| `multimodal_support` | `str` | `'unknown'` |
| `reasoning_levels` | `list[str]` | `field(default_factory=list)` |
| `headers` | `dict[str, str]` | `field(default_factory=dict)` |
| `provider_key` | `str` | `''` |
| `capabilities` | `dict[str, str]` | `field(default_factory=dict)` |
| `thinking_config` | `ThinkingConfig \| None` | `None` |
| `temperature` | `float \| None` | `None` |
| `top_p` | `float \| None` | `None` |
| `top_k` | `int \| None` | `None` |
| `validated_key` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict(encrypt_api_keys: bool=True) -> dict[str, Any]` | Serialize this model config to a plain dictionary, optionally encrypting the API key. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ModelConfig` | Deserialize a :class:`ModelConfig` from a plain dictionary. | PUBLIC |

### `ProviderConfig`

Visibility: **PUBLIC** · Configuration for one AI service provider.

| Field | Type | Default |
|---|---|---|
| `backend_type` | `str` | `''` |
| `name` | `str` | `''` |
| `api_key` | `str` | `''` |
| `base_url` | `str` | `''` |
| `headers` | `dict[str, str]` | `field(default_factory=dict)` |
| `temperature` | `float \| None` | `None` |
| `top_p` | `float \| None` | `None` |
| `top_k` | `int \| None` | `None` |
| `models` | `list[ModelConfig]` | `field(default_factory=list)` |
| `enabled` | `bool` | `True` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict(encrypt_api_keys: bool=True) -> dict[str, Any]` | Serialize this provider, optionally encrypting the API key. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ProviderConfig` | Deserialize a :class:`ProviderConfig`, decrypting the API key. | PUBLIC |

### `SubAgentConfig`

Visibility: **EXPOSED** · Configuration for a named sub-agent that can be invoked by the main agent.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `description` | `str` | `''` |
| `system_prompt` | `str` | `''` |
| `hidden` | `bool` | `False` |
| `source` | `str` | `'user'` |
| `tool_policy` | `str` | `'all'` |
| `permission_mode` | `str` | `''` |
| `model_index` | `int \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> SubAgentConfig` |  | PUBLIC |

### `PermissionRule`

Visibility: **PUBLIC** · A single structured permission rule.

| Field | Type | Default |
|---|---|---|
| `tool` | `str` | `'*'` |
| `pattern` | `str` | `'*'` |
| `effect` | `str` | `'ask'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize this rule to a plain dictionary. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> PermissionRule` | Deserialize a :class:`PermissionRule` from a plain dictionary. | PUBLIC |

### `NetworkPolicyConfig`

Visibility: **PUBLIC** · Outbound network policy for shell commands (``permissions.network``).

| Field | Type | Default |
|---|---|---|
| `mode` | `str` | `'allow'` |
| `allowlist` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize this config to a plain dictionary. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> NetworkPolicyConfig` | Deserialize a :class:`NetworkPolicyConfig` from a plain dictionary. | PUBLIC |

### `PermissionsConfig`

Visibility: **PUBLIC** · Structured tool permission rules (the ``permissions`` section).

| Field | Type | Default |
|---|---|---|
| `default_effect` | `str` | `'ask'` |
| `rules` | `list[PermissionRule]` | `field(default_factory=list)` |
| `extra_paths` | `list[str]` | `field(default_factory=list)` |
| `network` | `NetworkPolicyConfig` | `field(default_factory=NetworkPolicyConfig)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize this config to a plain dictionary. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> PermissionsConfig` | Deserialize a :class:`PermissionsConfig` from a plain dictionary. | PUBLIC |

### `EncreConfig`

Visibility: **EXPOSED**

| Field | Type | Default |
|---|---|---|
| `model` | `str` | `''` |
| `host` | `str` | `'localhost'` |
| `port` | `int` | `8000` |
| `api_key` | `str` | `''` |
| `base_url` | `str` | `''` |
| `max_tokens` | `int` | `4096` |
| `max_turns` | `int` | `0` |
| `tool_result_max_chars` | `int` | `80000` |
| `tool_timeout_seconds` | `float` | `300.0` |
| `trust_project_hooks` | `bool` | `False` |
| `permission_mode` | `PermissionMode` | `'auto'` |
| `slash_command_mode` | `str` | `''` (compatibility projection; runtime derives from `RunMode`) |
| `active_command` | `dict[str, Any] \| None` | `None` |
| `sandbox_enabled` | `bool` | `True` |
| `workspace` | `str` | `''` |
| `session_max_age_hours` | `float` | `24.0` |
| `thinking_config` | `ThinkingConfig \| None` | `None` |
| `backend_type` | `str` | `''` |
| `backend_kwargs` | `dict[str, Any]` | `field(default_factory=dict)` |
| `enable_prompt_caching` | `bool` | `True` |
| `enable_streaming_tool_execution` | `bool` | `True` |
| `enable_multi_stage_compact` | `bool` | `True` |
| `enable_unified_recovery` | `bool` | `True` |
| `enable_context_collapse` | `bool` | `True` |
| `enable_project_rules` | `bool` | `True` |
| `enable_file_watcher` | `bool` | `False` |
| `fallback_model` | `str` | `''` |
| `fallback_base_url` | `str` | `''` |
| `fallback_api_key` | `str` | `''` |
| `fallback_backend_type` | `str` | `''` |
| `classifier_model` | `str` | `''` |
| `default_slot_tokens` | `int` | `0` |
| `thinking_prefill_enabled` | `bool` | `False` |
| `token_budget` | `int` | `0` |
| `enable_global_rules` | `bool` | `True` |
| `checkpoint_max_count` | `int` | `10` |
| `telemetry_enabled` | `bool` | `True` |
| `log_level` | `str` | `'INFO'` |
| `active_model_index` | `int` | `0` |
| `providers` | `list[ProviderConfig]` | `field(default_factory=list)` |
| `target_model_ids` | `list[str]` | `field(default_factory=list)` |
| `workspace_pool_state` | `str` | `'off'` |
| `mcp_servers` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `enabled_skills` | `list[str]` | `field(default_factory=list)` |
| `tool_pin` | `list[str]` | `field(default_factory=list)` |
| `system_prompt` | `str` | `''` |
| `default_specialty` | `str` | `'general'` |
| `language` | `str` | `'en'` |
| `language_preference` | `str` | `'auto'` |
| `sub_agent_language_preference` | `str` | `'auto'` |
| `timezone` | `str` | `'system'` |
| `date_format` | `str` | `'YYYY-MM-DD'` |
| `time_format` | `str` | `'24h'` |
| `default_link_behavior` | `str` | `'ask'` |
| `auto_expand` | `bool` | `True` |
| `tool_timeline_mode` | `str` | `'standard'` |
| `sub_agent_auto_open_view` | `bool` | `True` |
| `automation_auto_open_view` | `bool` | `False` |
| `assist_tiles` | `str` | `''` |
| `goal_mode_max_turns` | `int` | `-1` |
| `spec_mode_max_turns` | `int` | `-1` |
| `task_complete_notify` | `bool` | `True` |
| `prevent_sleep` | `bool` | `False` |
| `shortcut_send_mode` | `str` | `'enter'` |
| `default_search_engine` | `str` | `'bing'` |
| `default_search_engine_url` | `str` | `'https://www.bing.com/search?q={query}'` |
| `startup_session_mode` | `str` | `'normal'` |
| `startup_session_behavior` | `str` | `'new'` |
| `terminal_font_size` | `int` | `13` |
| `terminal_cursor_blink` | `bool` | `True` |
| `terminal_scrollback` | `int` | `10000` |
| `terminal_font_family` | `str` | `'default'` |
| `terminal_line_height` | `float` | `1.3` |
| `terminal_cursor_style` | `str` | `'bar'` |
| `terminal_cursor_inactive` | `str` | `'outline'` |
| `terminal_bold_bright` | `bool` | `True` |
| `terminal_bell` | `str` | `'visual'` |
| `terminal_copy_on_select` | `bool` | `False` |
| `terminal_right_click` | `str` | `'menu'` |
| `terminal_cols_mode` | `str` | `'auto'` |
| `terminal_shell` | `str` | `'auto'` |
| `terminal_start_dir` | `str` | `'home'` |
| `terminal_cursor_width` | `int` | `1` |
| `terminal_font_weight` | `str` | `'normal'` |
| `terminal_letter_spacing` | `int` | `0` |
| `terminal_min_contrast` | `int` | `1` |
| `terminal_convert_eol` | `bool` | `False` |
| `terminal_word_separator` | `str` | `' ()[]{}",\'`'` \|
| `editor_font_size` | `int` | `13` |
| `editor_word_wrap` | `bool` | `False` |
| `editor_minimap` | `bool` | `False` |
| `editor_line_numbers` | `bool` | `True` |
| `editor_tab_size` | `int` | `4` |
| `editor_detect_indentation` | `bool` | `True` |
| `editor_render_whitespace` | `str` | `'selection'` |
| `editor_cursor_blink` | `bool` | `True` |
| `editor_font_ligatures` | `bool` | `False` |
| `editor_sticky_scroll` | `bool` | `True` |
| `editor_auto_save` | `bool` | `False` |
| `editor_tab_indent` | `str` | `'indent'` |
| `editor_use_spaces` | `bool` | `True` |
| `editor_word_wrap_column` | `int` | `80` |
| `editor_folding` | `bool` | `True` |
| `editor_glyph_margin` | `bool` | `False` |
| `editor_format_on_paste` | `bool` | `False` |
| `editor_rulers` | `bool` | `True` |
| `editor_cursor_style` | `str` | `'line'` |
| `editor_cursor_blinking` | `str` | `'smooth'` |
| `review_split_view` | `bool` | `False` |
| `review_collapse_unified` | `bool` | `False` |
| `review_wrap` | `bool` | `False` |
| `review_word_diff` | `bool` | `False` |
| `review_hide_whitespace` | `bool` | `False` |
| `review_full_file` | `bool` | `True` |
| `review_default_filter` | `str` | `'all'` |
| `review_max_lines` | `int` | `4000` |
| `browser_homepage` | `str` | `'search'` |
| `browser_record_history` | `bool` | `True` |
| `browser_do_not_track` | `bool` | `False` |
| `browser_deny_site_permissions` | `bool` | `False` |
| `browser_block_popups` | `bool` | `False` |
| `browser_zoom_percent` | `int` | `75` |
| `browser_ask_before_download` | `bool` | `True` |
| `browser_download_dir` | `str` | `'default'` |
| `browser_block_third_party_cookies` | `bool` | `False` |
| `browser_fresh_session` | `bool` | `False` |
| `browser_force_light_page` | `bool` | `True` |
| `browser_identity` | `str` | `'desktop'` |
| `browser_history_limit` | `int` | `5000` |
| `theme` | `str` | `'system'` |
| `theme_skin` | `str` | `'ink'` |
| `account_display_name` | `str` | `''` |
| `esd_sidebar_launcher` | `bool` | `True` |
| `browser_autosave_credentials` | `bool` | `True` |
| `model_pool_fallback_enabled` | `bool` | `True` |
| `model_pool_enabled` | `bool` | `True` |
| `model_pool_cycle_order` | `list[str]` | `field(default_factory=list)` |
| `model_pool_cooldown_ms` | `int` | `-1` |
| `model_pool_recycle_wait_ms` | `int` | `-1` |
| `model_pool_max_fallbacks` | `int` | `-1` |
| `agents` | `list[AgentConfig]` | `field(default_factory=list)` |
| `active_agent_index` | `int` | `-1` |
| `sub_agents` | `list[SubAgentConfig]` | `field(default_factory=list)` |
| `current_tool_policy` | `str` | `'all'` |
| `dangerous_command_patterns` | `list[str]` | `field(default_factory=list)` |
| `adapter_configs` | `dict[str, dict[str, Any]]` | `field(default_factory=dict)` |
| `tracing_enabled` | `bool` | `False` |
| `tracing_endpoint` | `str` | `''` |
| `tracing_service_name` | `str` | `'encre'` |
| `telemetry_otlp_enabled` | `bool` | `False` |
| `telemetry_otlp_endpoint` | `str` | `''` |
| `telemetry_otlp_service_name` | `str` | `'encre-harness'` |
| `telemetry_otlp_export_interval_seconds` | `int` | `30` |
| `permission_settings` | `dict[str, str]` | `field(default_factory=dict)` |
| `permissions` | `PermissionsConfig` | `field(default_factory=PermissionsConfig)` |
| `device_context_enabled` | `bool` | `True` |
| `device_context_cache_ttl` | `int` | `86400` |
| `device_permissions` | `dict[str, bool]` | `field(default_factory=dict)` — per-category app-wide device permission map (`system`, `hardware`, `gpu`, `display`, `network`, `location`, `sensors`, `battery`, `input`); missing entries default to allowed and the master switch still gates every category |
| `network_proxy_mode` | `str` | `'system'` |
| `network_proxy_scheme` | `str` | `'http'` |
| `network_proxy_host` | `str` | `''` |
| `network_proxy_port` | `int` | `0` |
| `network_proxy_username` | `str` | `''` |
| `network_proxy_password` | `str` | `''` |
| `network_proxy_bypass` | `str` | `''` |
| `ssh_default_user` | `str` | `'root'` |
| `ssh_default_port` | `int` | `22` |
| `ssh_connect_timeout` | `int` | `15` |
| `ssh_command_timeout` | `int` | `60` |
| `ssh_transfer_timeout` | `int` | `120` |
| `ssh_host_key_policy` | `str` | `'accept-new'` (`accept-new`, `strict`, `off`) |
| `ssh_known_hosts_path` | `str` | `''` (defaults to `~/.ssh/known_hosts`) |
| `ssh_default_key_path` | `str` | `''` |
| `ssh_hosts` | `dict[str, dict[str, Any]]` | `{}` (host profile aliases) |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `models` | `@property def models() -> list[ModelConfig]` | Flattened runtime view over :attr:`providers`. | PUBLIC |
| `models` | `@models.setter def models(value: list[ModelConfig] \| None) -> None` |  | PUBLIC |
| `get_enabled_models` | `def get_enabled_models() -> list[ModelConfig]` | Return all enabled models ordered by priority (indicator first). | PUBLIC |
| `get_model_by_id` | `def get_model_by_id(model_id: str) -> ModelConfig \| None` |  | PUBLIC |
| `resolve_model_candidates` | `def resolve_model_candidates(tried: set[str] \| None=None, cooldowns: dict[str, float] \| None=None) -> list[ModelConfig]` | Return an ordered list of candidate models for a new API call. | PUBLIC |
| `get_active_model` | `def get_active_model() -> ModelConfig` | Return the currently-active (indicator) model, or a minimal fallback. | PUBLIC |
| `apply_active_model` | `def apply_active_model() -> None` | Pull the active model's fields into the flat config properties. | PUBLIC |
| `active_model_sampling_overrides` | `def active_model_sampling_overrides() -> dict[str, float \| int]` | Return the active model's configured sampling parameters. | PUBLIC |
| `get_active_agent` | `def get_active_agent() -> AgentConfig \| None` | Return the currently-active agent, or ``None`` when unset. | PUBLIC |
| `get_permission_rules` | `def get_permission_rules() -> tuple[list[PermissionRule], str]` | Return the permission rules and default effect (cached). | PUBLIC |
| `get_network_policy` | `def get_network_policy() -> tuple[str, list[str]]` | Return the shell network policy as ``(mode, allowlist)`` (cached). | PUBLIC |
| `from_file` | `@classmethod def from_file(path: str \| None=None) -> EncreConfig` | Load an :class:`EncreConfig`. | PUBLIC |
| `from_env` | `@classmethod def from_env() -> EncreConfig` |  | PUBLIC |
| `to_dict` | `def to_dict(encrypt_api_keys: bool=True) -> dict[str, Any]` |  | PUBLIC |
| `save` | `def save(path: str \| None=None) -> None` | Persist *self* to disk. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `provider_pool_key` | `def provider_pool_key(provider: ProviderConfig) -> str` | Return the stable provider half of a qualified pool member key. | EXPOSED |
| `model_pool_key` | `def model_pool_key(model: ModelConfig) -> str` | Return the provider-qualified identity of a pool member. | EXPOSED |
| `load_env_store` | `def load_env_store() -> None` | Decrypt-load persisted env values into ``os.environ`` (idempotent). | EXPOSED |
| `get_env_value` | `def get_env_value(name: str, default: str \| None=None) -> str \| None` | Return *name* from ``os.environ``, loading the env store first. | EXPOSED |
| `save_env_value` | `def save_env_value(name: str, value: str) -> None` | Persist *name* = *value* (encrypted) and expose it in ``os.environ``. | EXPOSED |

## Flagship hardening (2026-12-27)

- `slash_command_mode` is a read-only compatibility projection derived from canonical `RunMode` at runtime; writes to the raw config field are deprecated and do not create a second state.
- `EncreConfig` exposes nine SSH settings fields (`ssh_enabled`, `ssh_host`, `ssh_port`, `ssh_username`, `ssh_password`, `ssh_key_path`, `ssh_key_passphrase`, `ssh_timeout`, `ssh_known_hosts_path`) used by `encre.capabilities.ssh`; `api_snapshot.json` was refreshed for this public surface.
