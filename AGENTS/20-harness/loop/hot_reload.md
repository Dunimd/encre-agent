# `harness/encre/loop/hot_reload.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 350 lines |
| Tag | — |
| `__all__` | RELOADED_SURFACES, ReloadReport, apply_config_reload, config_fingerprint |
| Source | [hot_reload.py](../../../harness/encre/loop/hot_reload.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `config_fingerprint` | function | `def config_fingerprint(config: Any) -> str` | Return a stable hash identifying the effective content of *config*. | EXPOSED |
| `ReloadReport` | class | `class ReloadReport` | Outcome of one configuration reload. | EXPOSED |
| `apply_config_reload` | function | `def apply_config_reload(loop: Any, new_config: Any) -> ReloadReport` | Re-apply *new_config* to the live *loop* in place. | EXPOSED |

## Internal-only symbols

`_refresh_project_skills` delegates to `encre.agent.sync_workspace_skills(registry, workspace, force=True)`;
it owns no skill-discovery logic of its own.

Do not import these across components: `_step`, `_swap_config`, `_refresh_mode_profile`, `_refresh_thinking`, `_invalidate_system_prompt`, `_clear_rule_cache`, `_refresh_project_skills`, `_refresh_learned_policies`

## Classes

### `ReloadReport`

Visibility: **EXPOSED** · Outcome of one configuration reload.

| Field | Type | Default |
|---|---|---|
| `config_fingerprint` | `str` | `` |
| `config_changed` | `bool` | `` |
| `surfaces` | `tuple[str, ...]` | `RELOADED_SURFACES` |
| `skills_reloaded` | `int` | `0` |
| `warnings` | `tuple[str, ...]` | `()` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `ok` | `@property def ok() -> bool` | Whether every surface was refreshed. | PUBLIC |
| `to_payload` | `def to_payload() -> dict[str, Any]` | Return the JSON-serialisable event payload for this report. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `config_fingerprint` | `def config_fingerprint(config: Any) -> str` | Return a stable hash identifying the effective content of *config*. | EXPOSED |
| `apply_config_reload` | `def apply_config_reload(loop: Any, new_config: Any) -> ReloadReport` | Re-apply *new_config* to the live *loop* in place. | EXPOSED |
