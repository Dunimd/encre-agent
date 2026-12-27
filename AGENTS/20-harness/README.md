# Harness — Encre Agent Harness (`harness/encre/`)



Pure Python agent library (distribution `encre-harness`). It knows nothing about IM

platforms or the desktop UI. **All agent behavior lives here.**



Internal codename: **Firmiana**.



## Public entry points



| Entry | File | Notes |

|---|---|---|

| `EncreLoop.run()` | `harness/encre/loop/runner.py` | The turn engine: one `run()` per user turn |

| `EncreAgent` | `harness/encre/agent.py` | Facade wiring tools, skills, plugins, session, loop |

| `EncreSDK` | `harness/encre/sdk.py` | Embedding SDK returning `SDKRunResult` |

| `create_backend()` | `harness/encre/backend.py` | Builds a `BaseBackend` from config |

| `EncreConfig` | `harness/encre/config.py` | Central config model |

| `encre.native_api` | `harness/encre/native_api.py` | Sole Rust bridge (`encre.native` is a compat facade) |



## Turn loop (`loop/`)



`EncreLoop` is assembled from mixins. Phases are registered in

`loop/phase_registry.py` (`PhaseRegistry`) and defined in `loop/phases/`:



| Phase file | Class | Job |

|---|---|---|

| `prompt.py` | `SessionStartPhase`, `SystemPromptPhase` | Build/cache system prompt |

| `model.py` | `ModelPhase` | Prepare backend request + stream one model slot |

| `tools.py` | `PrepareToolsPhase`, `SecondaryToolsPhase` | Tool prep, gating, intra-turn tools |

| `execute.py` | `ExecuteToolsPhase`, `UndoStack` | Execute gated tool calls |

| `compact.py` | `PreModelCompactPhase`, `PostToolCompactPhase` | Pre-API compression, milestone summaries |

| `recovery.py` | `PostStreamPhase` | Post-stream decisions, finish gates |

| `end_of_turn.py` | `EndOfTurnPhase` | Turn tail (persistence, telemetry) |



Supporting modules:



| File | Symbols |

|---|---|

| `loop/phase_api.py` | `LoopPhase`, `PhaseContext`, `PhaseAction`, `PhaseResult`, `PhaseProtocol` |

| `loop/state.py` | `LoopState`, `LoopStateMachine` (ledger-backed, crash-recoverable) |

| `loop/turn_state/` | `LoopTurnState`, `StateManager`, `TokenBudget`, `TurnTransition`, collapse helpers, stop hooks |

| `loop/stability.py` | `SteerQueue`, `BudgetState`, retry/repair predicates |

| `loop/working_set.py` | `WorkingSetManager` |

| `loop/trajectory.py` | `TrajectoryRecorder` |

| `loop/context.py` | `PromptCache`, `ContextBuilder` (recall query expansion: `_expanded_recall_query`) |

| `loop/commands.py` | `CommandManager` |

| `loop/skills.py` | `SkillManager` |

| `loop/sub_agent.py` | `SubAgentRunner` |

| `loop/control.py` | `LoopControlMixin` (modes, permissions, reviews) |

| `loop/hot_reload.py` | `apply_config_reload()` |

| `loop/wiring.py`, `loop/support.py` | Constructor/runtime mixins |



## Self-evolution & Firmiana (`improve/`)



Memory and evolution are one system: the memory graph (`memdir/`) is the

substrate, `improve/` is the process that grows it. One process-level

singleton owns every learning component:



- `evolution.engine.SelfEvolutionEngine` (`get_shared_evolution_engine`) —

  one lifecycle, one config source, one audit chain. Exposes the **Firmiana

  control plane**: `request_reflect` / `request_verify` / `request_memory_review` (bounded, deduped; a memory review is model-driven via `memory_*` tools)

  duty queue), `submit_veto` (user veto = real graph op: drop pending,

  undo landed verdict, restore/archive nodes), `pending_control_requests`.

- `autonomy.governor.AutonomyGovernor` (`get_shared_autonomy_governor`) — the ONE

  heartbeat of the self-evolution system. It replaced four uncoordinated

  triggers (loop autonomy heartbeat, dream timer thread, Firmiana memory poll,

  core `CommitmentWatcher` scan loop): every tick runs control requests →

  commitment scan → dream window (`NightlyConsolidator.maybe_run`, no

  thread of its own) → autonomy duty. Self-runs go through the delegation

  engine as isolated child loops with `AgentMode.IDLE`; the governor yields

  whenever any live loop has a turn in flight.

- `autonomy.bus.ProactiveReportBus` + `autonomy.gate.ProactiveReportGate` — gated, evidence-typed

  proactive reports on the `firmiana-main` surface (`uncertainty_check` with
  `task_id`, `memory_followup`). Firmiana's authority ledger
  (`FirmianaAuthority`; scopes `memory` / `evolution` / `proactive` / `files`
  / `browser` / `computer` / `system`) gates `firmiana_speak` and
  `firmiana_create_task` under `proactive`; autonomous plans are
  deny-by-default per duty (`memory_groom` → `memory`, `commitment` /
  `self_directed` → `proactive`), and the governor may open a rate-limited
  `self_directed` window for Firmiana's own initiative when no duty is due.

  For autonomy-origin sessions (`session.metadata["origin"] == "autonomy"`),
  `encre.loop.tool_execution.non_interactive_ask` (invoked through
  `SecondaryToolsMixin._non_interactive_ask`) fails every `ask` closed to
  `PermissionDeny(policy_id="permission.autonomy_no_human")`; `allow` verdicts
  pass through and `deny` verdicts and the safety engine are untouched.

- Closure points: a completed delegation queues a reflect duty

  (`delegation/engine.DelegationEngine._request_evolution_reflect`); the

  manage tool exposes `evo_status` / `evo_reflect` / `evo_veto` actions;

  `loop/context.py` expands the recall query with recent user turns so

  anaphoric queries still seed retrieval.



## Capability seams (`services/`)



The loop never constructs its swappable collaborators inline. Every one is

registered in a `ServiceRegistry` under a stable dotted name and the loop

holds a `ServiceRef` (a live read-through handle), so replacing a provider

takes effect immediately on every consumer without re-wiring.



| Seam | Built-in provider | Consumers |

|---|---|---|

| `compact.engine` | `compact.engine.CompactEngine` | compaction + model phases, recovery |

| `compact.pipeline` | `compact.pipeline.CompactionPipeline` | pre-model / post-tool compaction |

| `context.compiler` | `context_compiler.ContextCompiler` | prompt phase |

| `prompt.builder` | `prompts.base.EncrePromptTemplate` | prompt phase |

| `rollback.git` | `rollback.EncreRollbackGit` | write checkpoints |



Plugins replace a provider with `context.services.register(name, provider)`

(manifest permission `loop:intercept` or `*`); activation records an undo so

deactivation restores the previous provider. See

[`services/registry.md`](services/registry.md).



## Module map



| Package | Responsibility | Key files / symbols |

|---|---|---|

| `agents/` | Built-in sub-agent definitions | `builtin.get_builtin_sub_agents` |

| `backends/` | LLM protocols, routing, retries | `base.BaseBackend`, `adapter_api.BackendAdapter`/`BackendConfig`, `adapter_registry.AdapterRegistry`/`register_backend_adapter`, `registry.BackendRegistry`/`ModelInfo`, `provider_profile.ProviderProfile`/`ProfileAdapter`, `failover.FailoverBackend`, `router.RouterBackend`/`CostTracker`, `retry.retry_with_backoff`, `stream_adapter.SSEStreamAdapter`, `adaptive.CapabilityPlan`, `model_profiles.resolve_model_profile`, `connection.ConnectionHealthMonitor`, `auth.AuthManager` |

| `backends/` providers | Harness-owned backends; product keeps only the UI catalog | `harness/encre/backends/provider_{ollama,copilot,local,bedrock}.py`, `core/encre_agent/provider_catalog.py` (`PROFILES`, `PROVIDERS`, `install_providers`) |

| `capabilities/` | Process + LSP capability seams | `process/sandbox.py` (`ConfinedProcess`, `remap_tool_path`, `spawn_confined`), `process/spawn.py` (`create_subprocess_*`, `run_oneshot`, `kill_tree`), `process/shell_manager.py` (`BackgroundShellManager`), `process/terminal_manager.py`, `search/lsp/` (`EncreLSPClient`, `EncreLSPManager`) |

| `compact/` | Context compression | `engine.CompactEngine` (decision + microcompact + summary), `pipeline.CompactionPipeline` (strategy chain incl. `cache_edits_stage`) |

| `computer/` | Browser automation (desktop UI control lives in the `ea-tool-computer-use` plugin) | `browser.EncreBrowserSession`, `cdp.CDPTransport`, `ocr.ocr_image`, `engine_bridge.EngineRequester` |

| `contracts/` | Frozen kernel contracts | `ports` (`ModelPort`, `ToolPort`, `MemoryPort`, `EventPort`, `PolicyPort`, `StorePort`, `DelegationPort`, `EvolutionPort`, `EvolutionStrategy`), `delegation.DelegationRequest`/`DelegationResult`/`DelegationHandle`, `tools.ToolSpec`, `events.EventEnvelope`, `decisions.PolicyDecision`, `version` |

| `dag/` | DAG workflow orchestration | `executor.DagExecutor`, `NodeResult` |

| `delegation/` | Delegation engine | `engine.DelegationEngine` (durable claims/status/results), driving `loop.SubAgentRunner` + `delegation.bundle.SubAgentBundle` |

| `device/` | Device-context providers | `context/manager.DeviceContextManager`, providers: battery, display, gpu, hardware, location, network, platform, sensors |

| `events/` | Event bus + wire format | `stream.EventStream`, `ledger.EventSourcedBus`, `wire.WireFrame`/`SessionSnapshot`, `lifecycle` typed events |
| `execution/` | Durable cross-process ownership | `kernel.ExecutionKernel`, `ExecutionClaim`, `ExecutionRecord`, `ExecutionStatus`, `get_execution_kernel` |

| `features/` | Lazy feature adapters | `adapters.source_of`, `adapters.has` |

| `git/` | Git repo/diff helpers | `repo.EncreGitRepo`, `diff.EncreGitDiff` |

| `hooks/` | Hook registry + storage | `system.EncreHookSystem`, `store.*`, `file_loader` |

| `improve/` | Self-evolution, learning, eval | `evolution.SelfEvolutionEngine`, `learning.LearningEngine`/`SkillGenerator`, `feedback.EncreFeedbackLearner`, `verification.SkillVerifier`, `eval.EvalRunner`, `autonomy.governor.AutonomyGovernor`, `autonomy.bus.ProactiveReportBus`, `autonomy.gate.ProactiveReportGate`, `autonomy.persona.steward_brief` |

| `kernel/` | Process-wide service locator | `services.shared_skill_registry`, `shared_plugin_registry`, `ensure_plugins_discovered`, `reset_shared_services`, `set_persona_provider` / `create_persona` (host-injected persona seam), `set_store` / `get_store` (host-injected persistence seam), `set_secret_codec` / `protect_secret` / `unprotect_secret` (per-value secrets), `set_summary_db_provider` / `create_summary_db` (local SQLite sidecar) |

| `memdir/` | Memory graph | `system.EncreMemorySystem`, `layers.MemoryLayerStore` (single store + `search()` index), `recall.RecallEngine`, `judgment.SignificanceJudge`, `semantic.SemanticMemorySearch` (one lexical scorer), `consolidation.NightlyConsolidator`, `curator.MemoryCurator`, `observe`, `arbitration`, `groom` (idle maintenance) |

| `modes/` | Run modes | `mode_manager.ModeManager`, `mode_profiles.AgentMode`/`ModeProfile`/`get_mode_profile`, `spec.EncreSpecEngine`, `goal.ActiveGoal` |

| `notebook/` | Notebook session | `session.EncreNotebookSession` |

| `pluginapi/` | **Frozen** third-party plugin API | `EncrePlugin`, `PluginManifest`, `PluginSource`; facades: `gateway`, `runtime`, `process`, `web`, `media`, `device`, `system`, `ui`, `orchestration`, `encoding`, `native_glob`, `git_policy`, `ssh` |



| `plugins/` | Plugin runtime | `registry.PluginRegistry`, `discovery.PluginDiscovery`, `activation.PluginActivation`, `resources.PluginResources`, `transport` (`LocalTransport`/`ProcessTransport`/`RemoteTransport`), `manifest.DeclarativePlugin`, `auth` (declarative login/credentials), `packaging` (`PackageSpec`, `install_package`, `uninstall_package`), `signing` (Ed25519 sidecars), `integrity`, `hot_reload.PluginHotReloader`, `discovery_cache`, `audit`, `guard`, `state.PluginStateStore`, `tool_meta.collect_tool_meta` |

| `prompts/` | Prompt system | `base.EncreBasePrompt`, `system.EncrePromptBuilder`, `coding`/`data`/`general`/`research`, `loader.PromptLoader`, `classifier` |

| `recovery/` | Error recovery | `engine.RecoveryEngine` (model rounds + post-stream + tool calls), `RecoveryAction`/`RecoveryDecision`, `PostStreamAction`/`PostStreamDecision`, `RetryableExecutor`, `RetryBudget`; classification lives in `errors` |


| `safety/` | Safety engine | `engine.EncreSafetyEngine`, `analyze_bash_command`, `autosafety.EncreAutoSafetyClassifier`, `policy.EncreSafetyPolicyReflow` |

| `sandbox/` | Container sandbox | `container.EncreContainerSandbox`, `types.SandboxMode`/`NetworkPolicy`/`ResourceConfig`/`SeccompConfig` |

| `search/` | Search manager | `manager.EncreSearchManager` |

| `session/` | Session state | `runtime.EncreSession`, `persistence.SessionPersistence`/`persistence_export`, `checkpoints.SessionCheckpoints`, `undo`, `run_state`, `turn_meta` |

| `skills/` | Skill registry | `registry.EncreSkillRegistry`, `types.SkillContext`/`BundledSkillDefinition`, `bundled.create_bundled_skills` |

| `storage/` | Base storage seam | `memory.MemoryStore` (in-process default; the harness writes nothing to disk) |

| `sub_agent/` | Sub-agent isolation helpers | `cache.CacheContext`, `worktree.WorktreeIsolation` |

| `swarm/` | Multi-agent orchestration | `session.EncreSwarmSession`, `roles.RoleRegistry`, `planner.EncreTaskPlanner`, `mailbox.EncreMailbox`, `blackboard.EncreBlackboard`, `dialogue` |
| `telemetry/` | Usage telemetry | `recorder.EncreTelemetry`, `otlp.OTLPExporter` |

| `thinking/` | Reasoning budget | `config.resolve_thinking_config`, `get_thinking_budget_tokens` |

| `tools/` | Tool system | `base.EncreTool`, `registry.ToolRegistry`, `discovery.ToolDiscovery`, `tool_ui.ToolUi`, `fault`, `path_guard`, `validation`, `runtime` (loop context), `mcp.MCPClient`, `mcp_manager.MCPManager`/`_MCPDiscoveredTool`, `mcp_stdio`/`mcp_http`/`mcp_sse`/`mcp_auth`/`mcp_reverse`; `tools/builtin/` (goal_complete, submit_review); in-tree builtin plugins live in `builtin_plugins/` |

| `a2a/` | Agent-to-Agent protocol server/client | `server.create_a2a_app`, `card.create_agent_card`, `models.AgentCard`, `client` |
| `builtin_plugins/` | In-tree built-in plugins (`EncrePlugin` packages) | `file_read`, `file_write`, `file_edit`, `manage`, `memory`, `terminal`, `web_search`, `content_watch`, `plugin_api` |
| `rules/` | Rule-file loader | `loader` |
| `services/` | Capability-seam registry | `registry.ServiceRegistry` |
| `triggers/` | Event trigger model + registry | `model`, `registry` |
| `utils/` | Shared helpers | `types` (stream event dataclasses), `tokens`, `text`, `store`, `idgen`, `msg_shape`, `loop_helpers`, `backend_clone`, `verification_ledger` |



## Root modules (`harness/encre/*.py`)



| File | Purpose |

|---|---|

| `agent.py` | `EncreAgent` facade |

| `backend.py` | `create_backend()` |

| `config.py` | `EncreConfig`, `ModelConfig`, `ProviderConfig`, `AgentConfig`, `SubAgentConfig`, `PermissionsConfig`, `PermissionRule`, `NetworkPolicyConfig` |

| `config_store.py` | Settings file groups/overlays |

| `context_compiler.py` | `ContextCompiler` (cross-turn snapshot + compile), `compile_context()`, `ContextInputs`, `CompiledContext`, budget allocation |

| `contract.py` | Architecture contract read/write (`save_architecture_contract`) |

| `file_store.py` | File-backed `StorePort` for the harness |

| `errors.py` | `AgentError`, `ErrorCode`, `ErrorCategory`, `WithheldError` |

| `goal.py` | `EncreGoalLoop`, `GoalDefinition`, `GoalResult`, `GoalTurn`, `GoalStatus`, `GoalEvent`, `DelegationGoalExecutor` |

| `lifecycle.py` | Session/workspace paths, purge helpers |

| `logging_config.py` | `setup_logging`, `get_logger`, log paths |

| `model_gateway.py` | `ModelGateway`, `create_model_port()` |

| `native.py` | Rust bridge |

| `paths.py` | `get_data_dir()` |


| `policy_version.py` | Shipped policy artifact versions |
| `spec.py` | Specification document helpers |
| `native_api.py` | Python-side `_native` re-export table |
| `network_policy_proxy.py` | Network policy proxy handler |
| `time_format.py` | Shared timestamp formatting helpers |
| `codex_compat.py` | Codex compatibility adapter |

| `proxy_env.py` | `apply_network_proxy` |


| `replay.py` | Session replay (`ReplayPlayer`) |

| `rollback.py` | `EncreRollbackGit` |

| `scheduler.py` / `scheduler_models.py` | `EncreScheduler`, `ScheduledJob`, `WakeIntent`, cron models |

| `sdk.py` | `EncreSDK` |

| `slash_commands.py` | `EncreCommandRegistry`, `SlashCommandDef` |

| `ssrf.py` | `EncreSSRFGuard` |

| `capability_gateway.py` | `CapabilityGateway` — one admission/execution/journal surface for tools |

| `tool_output_store.py` | `apply_tool_result_budget()` |

| `tracing.py` | Optional OpenTelemetry spans |

| `effects.py` | Effect intent/observation contracts |



## Extension points



- **New LLM backend**: subclass `BaseBackend` (or `OpenAICompatibleBackend`) and register

  via `encre.backends.adapter_registry.register_backend_adapter`.

- **New tool**: `EncreTool` + `ToolRegistry.register`; UI metadata in `tools/tool_ui.py`.

- **New skill**: `EncreSkillRegistry`; bundled skills via `skills/bundled/`.

- **New plugin capability**: use the frozen `encre.pluginapi` facade only.

- **New loop behavior**: prefer a new `LoopPhase` registered in `PhaseRegistry` over

  editing `runner.py`.



## Harness gotchas



- `_native.pyd` is compiled output; never hand-edit.

- Permissions and bash safety decisions are Rust-side; Python only calls `encre.native_api`.

- Shared registries come from `kernel/services.py`, not from `agent.py` (avoids loop →

  agent dependency).

