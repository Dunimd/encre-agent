# `harness/encre/modes/mode_profiles.py`

**Purpose** — Per-mode capability profiles for the Encre agent.

| Field | Value |
|---|---|
| Package | `harness.encre.modes` |
| Size | 246 lines |
| Tag | — |
| `__all__` | — |
| Source | [mode_profiles.py](../../../harness/encre/modes/mode_profiles.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AgentMode` | class | `class AgentMode` | The capability profiles of the single Encre engine. | PUBLIC |
| `ModeProfile` | class | `class ModeProfile` | Resolved tuning knobs for one capability profile. | PUBLIC |
| `get_mode_profile` | function | `def get_mode_profile(mode: AgentMode \| str \| None) -> ModeProfile` | Resolve a mode value (enum or string) to its profile. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `GENERAL_PROFILE` | `ModeProfile(mode=AgentMode.GENERAL, auto_continue=True, auto_continue_min_continues=3, auto_continue_min_delta=500, veri…` |
| `WORKSPACE_PROFILE` | `ModeProfile(mode=AgentMode.WORKSPACE, auto_continue=True, auto_continue_min_continues=5, auto_continue_min_delta=1000, v…` |
| `AUTOMATION_PROFILE` | `ModeProfile(mode=AgentMode.AUTOMATION, auto_continue=False, auto_continue_min_continues=3, auto_continue_min_delta=500, …` |
| `IDLE_PROFILE` | `ModeProfile(mode=AgentMode.IDLE, auto_continue=False, auto_continue_min_continues=0, auto_continue_min_delta=500, verify…` |

## Classes

### `AgentMode` (str, Enum)

Visibility: **PUBLIC** · The capability profiles of the single Encre engine.

### `ModeProfile`

Visibility: **PUBLIC** · Resolved tuning knobs for one capability profile.

| Field | Type | Default |
|---|---|---|
| `mode` | `AgentMode` | `AgentMode.GENERAL` |
| `auto_continue` | `bool` | `True` |
| `auto_continue_min_continues` | `int` | `3` |
| `auto_continue_min_delta` | `int` | `500` |
| `verify_on_stop_nudges` | `int` | `2` |
| `forced_reviews` | `int` | `1` |
| `verify_hard_gate` | `int` | `4` |
| `parallel_fan_out` | `int` | `10` |
| `contract_inject` | `bool` | `True` |
| `workspace_delegation` | `bool` | `False` |
| `preserve_verify_evidence` | `bool` | `True` |
| `prompt_gain` | `str` | `''` |
| `extra` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `verify_budget_total` | `def verify_budget_total() -> int` |  | PUBLIC |
| `with_extra` | `def with_extra(**kwargs: Any) -> ModeProfile` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_mode_profile` | `def get_mode_profile(mode: AgentMode \| str \| None) -> ModeProfile` | Resolve a mode value (enum or string) to its profile. | PUBLIC |
