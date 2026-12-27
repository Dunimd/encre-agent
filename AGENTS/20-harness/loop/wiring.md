# `harness/encre/loop/wiring.py`



**Purpose** — Constructor wiring mixin for :class:`~encre.loop.runner.EncreLoop`.



| Field | Value |

|---|---|

| Package | `harness.encre.loop` |

| Size | 1320 lines |

| Tag | — |


| Source | [wiring.py](../../../harness/encre/loop/wiring.py) |



## Exposed / public API



_No public top-level classes or functions._



## Internal-only symbols



Do not import these across components: `_LoopWiringMixin`



## Classes



### `_LoopWiringMixin`



Visibility: **INTERNAL** · Builds and wires every collaborator of the agent loop.



| Member | Signature | Purpose | Visibility |

|---|---|---|---|

| `__init__` | `def __init__(config: EncreConfig, session: EncreSession, tool_registry: ToolRegistry \| None=None, hook_system: EncreHookSystem \| None=None, safety: EncreSafetyEngine \| None=None, memory_system: EncreMemorySystem \| None=None, profile_system: Any=None, soul_system: Any=None, skill_registry: EncreSkillRegistry \| None=None, telemetry: EncreTelemetry \| None=None, evolution: EvolutionConfig \| None=None, recovery: RecoveryEngine \| None=None, feedback: EncreFeedbackLearner \| None=None, sub_agent_depth: int=0, mode: AgentMode \| str \| None=None, agent_factory: Any=None) -> None` | Construct the loop and wire up all collaborating subsystems. | PUBLIC |

| `_wire_phase_registry` | `def _wire_phase_registry() -> None` | Register the built-in phase pipeline on the loop's registry. | INTERNAL |

| `_wire_policy_reflow` | `def _wire_policy_reflow() -> None` | Build the learned safety-policy reflow and restore prior policies. | INTERNAL |

| `_emit_plugin_event` | `def _emit_plugin_event(event: str) -> list[str]` | Fire *event* into the plugin registry's lazy-activation machinery. | INTERNAL |

| `_sync_activated_plugin_tools` | `def _sync_activated_plugin_tools() -> None` | Register every activated plugin tool into the loop tool registry. | INTERNAL |

| `_session_has_tool_activity` | `def _session_has_tool_activity() -> bool` | True once any assistant message in this session invoked tools. | INTERNAL |

| `_wire_memory_layers` | `def _wire_memory_layers() -> None` | Bind the loop to the process-wide self-evolution engine (sets `evolution_port`; degraded mode builds the same port from the seed config). | INTERNAL |

| Autonomy wiring (inline in `__init__`) | registers `get_shared_autonomy_governor(engine).ensure_started()` + `get_shared_proactive_report_bus(engine)` | Start the process-wide Firmiana governor (the ONE heartbeat of the self-evolution system) and register the Firmiana trigger bus on the shared evolution engine (both idempotent across loops). | INTERNAL |

| `delegation` | attribute | Single delegation engine (`DelegationEngine`) driving `SubAgentRunner` and `SubAgentBundle`; exposed to callers as `EncreLoop.delegate`. | PUBLIC |
| `execution_kernel` | attribute | Process-wide `ExecutionKernel` bound to the active `StorePort`; owns durable cross-process run claims. | PUBLIC |

| `_build_degraded_evolution_port` | `def _build_degraded_evolution_port() -> Any` | Build the one evolution port when the shared engine is unavailable. | INTERNAL |

| `_emit_evolution` | `def _emit_evolution(signal: Any) -> None` | The day-path entry point: `port.observe(signal)` plus an `evolution.signal` trajectory event. | INTERNAL |

| `_note_turn_outcome` | `def _note_turn_outcome(prompt: str) -> None` | Turn-outcome binder, called once at the start of a turn. Confirms (or, when `looks_like_correction` matches, contradicts the seed memories) what the previous turn used, and emits the `EvolutionSignalKind.CORRECTION` signal — the only producer of it. | INTERNAL |

| `attach_skill_verifier` | `def attach_skill_verifier(verifier: Any) -> None` | Bind a skill verification gate to procedural memory (Task 7.4); the same verifier also reaches the Firmiana governor as a verify-duty executor via `learning.engine._get_verifier`. | PUBLIC |

| `_on_skill_promoted` | `def _on_skill_promoted(artifact: Any) -> None` | Write a promoted skill into the lesson nodes of the memory graph. | INTERNAL |

| `_procedural_skill_exists` | `def _procedural_skill_exists(name: str) -> bool` | Whether the graph already holds a lesson node for skill ``name``. | INTERNAL |

| `_event_ledger_path` | `@staticmethod def _event_ledger_path(session_id: str) -> Path` | Return the backbone ledger path for ``session_id``. | INTERNAL |

| `_emit_pre_model_request_hook` | `async def _emit_pre_model_request_hook(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None) -> Any` | Bridge the phase bus ``pre_model_request`` to the hook system. | INTERNAL |

| `reload` | `def reload(new_config: EncreConfig \| None=None) -> ReloadReport` | Re-apply a configuration to this live loop, without rebuilding it. | PUBLIC |

