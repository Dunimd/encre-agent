# `harness/encre/_config_encre_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 385 lines |
| Tag | — |
| `__all__` | — |
| Source | [_config_encre_part.py](../../harness/encre/_config_encre_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_EncreConfigMethodsMixin`

## Classes

### `_EncreConfigMethodsMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_enabled_models` | `def get_enabled_models() -> list[ModelConfig]` | Return all enabled models ordered by priority (indicator first). | PUBLIC |
| `get_model_by_id` | `def get_model_by_id(model_id: str) -> ModelConfig \| None` |  | PUBLIC |
| `resolve_model_candidates` | `def resolve_model_candidates(tried: set[str] \| None=None, cooldowns: dict[str, float] \| None=None) -> list[ModelConfig]` | Return an ordered list of candidate models for a new API call. | PUBLIC |
| `get_active_model` | `def get_active_model() -> ModelConfig` | Return the currently-active (indicator) model, or a minimal fallback. | PUBLIC |
| `apply_active_model` | `def apply_active_model() -> None` | Pull the active model's fields into the flat config properties. | PUBLIC |
| `active_model_sampling_overrides` | `def active_model_sampling_overrides() -> dict[str, float \| int]` | Return the active model's configured sampling parameters. | PUBLIC |
| `get_active_agent` | `def get_active_agent() -> AgentConfig \| None` | Return the currently-active agent, or ``None`` when unset. | PUBLIC |
| `get_permission_rules` | `def get_permission_rules() -> tuple[list[PermissionRule], str]` | Return the permission rules and default effect (cached). | PUBLIC |
| `get_network_policy` | `def get_network_policy() -> tuple[str, list[str]]` | Return the shell network policy as ``(mode, allowlist)`` (cached). | PUBLIC |
| `to_dict` | `def to_dict(encrypt_api_keys: bool=True) -> dict[str, Any]` |  | PUBLIC |
| `save` | `def save(path: str \| None=None) -> None` | Persist *self* to disk. | PUBLIC |
