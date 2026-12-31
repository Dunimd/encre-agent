# `harness/encre/_config_models_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 756 lines |
| Tag | — |
| `__all__` | — |
| Source | [_config_models_part.py](../../harness/encre/_config_models_part.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AgentConfig` | class | `class AgentConfig` | Configuration for a single named agent within a session. | PUBLIC |
| `ModelConfig` | class | `class ModelConfig` | Configuration for a single AI model provider. | PUBLIC |
| `ProviderConfig` | class | `class ProviderConfig` | Configuration for one AI service provider. | PUBLIC |
| `SubAgentConfig` | class | `class SubAgentConfig` | Configuration for a named sub-agent that can be invoked by the main agent. | PUBLIC |
| `PermissionRule` | class | `class PermissionRule` | A single structured permission rule. | PUBLIC |
| `NetworkPolicyConfig` | class | `class NetworkPolicyConfig` | Outbound network policy for shell commands (``permissions.network``). | PUBLIC |
| `PermissionsConfig` | class | `class PermissionsConfig` | Structured tool permission rules (the ``permissions`` section). | PUBLIC |
| `cfg_get` | function | `def cfg_get(cfg: Any, *path: str, default: Any=None) -> Any` | Read a nested configuration value without raising on a missing key. | PUBLIC |
| `provider_pool_key` | function | `def provider_pool_key(provider: ProviderConfig) -> str` | Return the stable provider half of a qualified pool member key. | PUBLIC |
| `model_pool_key` | function | `def model_pool_key(model: ModelConfig) -> str` | Return the provider-qualified identity of a pool member. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_thinking_config_to_dict`, `_thinking_config_from_dict`, `_optional_float`, `_optional_int`, `_group_models_into_providers`

## Classes

### `AgentConfig`

Visibility: **PUBLIC** · Configuration for a single named agent within a session.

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

Visibility: **PUBLIC** · Configuration for a single AI model provider.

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
| `protocol` | `str` | `''` |
| `capabilities` | `dict[str, str] \| None` | `None` |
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

Capabilities are stored twice with distinct jobs: each `ModelConfig.capabilities` is that model's own verdict map (`supported` / `unsupported`) and gates runtime endpoints; `ProviderConfig.capabilities` is only the provider-level summary (union of supported verdicts across models plus manual Save Only declarations). `to_dict` persists each model's `capabilities`; `from_dict` keeps explicit per-model maps, lets legacy rows without the key inherit the provider summary once, and merges model-supported nodes into the provider summary.

### `SubAgentConfig`

Visibility: **PUBLIC** · Configuration for a named sub-agent that can be invoked by the main agent.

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

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `cfg_get` | `def cfg_get(cfg: Any, *path: str, default: Any=None) -> Any` | Read a nested configuration value without raising on a missing key. | PUBLIC |
| `provider_pool_key` | `def provider_pool_key(provider: ProviderConfig) -> str` | Return the stable provider half of a qualified pool member key: non-empty custom provider `name` wins, otherwise `backend_type` (works for every `*_compatible` provider). | PUBLIC |
| `model_pool_key` | `def model_pool_key(model: ModelConfig) -> str` | Return the provider-qualified identity of a pool member. | PUBLIC |
