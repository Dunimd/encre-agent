# `core/encre_agent/model_selection.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 296 lines |
| Tag | — |
| `__all__` | — |
| Source | [model_selection.py](../../core/encre_agent/model_selection.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `parse_target_model_ids` | function | `def parse_target_model_ids(raw: Any) -> list[str] \| None` | Normalise a stored target-model selection into a list of model ids. | PUBLIC |
| `target_models_from_config_dict` | function | `def target_models_from_config_dict(stored: dict[str, Any]) -> list[str] \| None` | Read the target-model selection out of a per-consumer config dict. | PUBLIC |
| `apply_target_models` | function | `def apply_target_models(cfg: EncreConfig, target_model_ids: list[str] \| None) -> ModelConfig \| None` | Constrain *cfg* to *target_model_ids* and pin it onto a candidate. | PUBLIC |
| `model_identity` | function | `def model_identity(model: Any) -> dict[str, str] \| None` | Build the durable identity of a model, independent of list position. | PUBLIC |
| `resolve_model_index` | function | `def resolve_model_index(cfg: Any, identity: Any) -> int \| None` | Find the model an identity refers to in *cfg*'s current model list. | PUBLIC |

## Pool state semantics

- `models_enabled=False` or an unconfigured legacy record (`models` non-empty
  only when enabled) disables restriction: `parse_target_model_ids` /
  `target_models_from_config_dict` return `None` (unrestricted).
- `models_enabled=True` with no ids (`[]` / `"[]"` / missing) returns `[]`:
  an explicitly enabled empty pool with zero usable models; callers must
  refuse runs (`empty_model_pool`) instead of widening to all models.
- `parse_target_model_ids("[]")` preserves `[]`; `apply_target_models(cfg, [])`
  records `cfg.target_model_ids = []` without pinning a model.
- Workspace and gateway adapter pools both read through
  `target_models_from_config_dict`.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `parse_target_model_ids` | `def parse_target_model_ids(raw: Any) -> list[str] \| None` | Normalise a stored target-model selection into a list of model ids. | PUBLIC |
| `target_models_from_config_dict` | `def target_models_from_config_dict(stored: dict[str, Any]) -> list[str] \| None` | Read the target-model selection out of a per-consumer config dict. | PUBLIC |
| `apply_target_models` | `def apply_target_models(cfg: EncreConfig, target_model_ids: list[str] \| None) -> ModelConfig \| None` | Constrain *cfg* to *target_model_ids* and pin it onto a candidate. | PUBLIC |
| `model_identity` | `def model_identity(model: Any) -> dict[str, str] \| None` | Build the durable identity of a model, independent of list position. | PUBLIC |
| `resolve_model_index` | `def resolve_model_index(cfg: Any, identity: Any) -> int \| None` | Find the model an identity refers to in *cfg*'s current model list. | PUBLIC |
