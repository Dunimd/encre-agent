# `harness/encre/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 534 lines |
| Tag | — |
| `__all__` | Agent, AgentConfig, AgentError, AgentEvent, AgentMode, Backend, BackendError, BackendEvent, BackendFinish, BackendText, BaseBackend, Command, DelegationPort, EncreAgent, EncreConfig, EncreGoalLoop, EncreSDK, EncreScheduler, EncreSession, EncreTaskPlanner, ErrorKind, Event, EventPort, EvolutionPort, EvolutionStrategy, Finish, GoalDefinition, GoalEvent, GoalResult, GoalStatus, GoalTurn, Hook, MemoryLayerStore, MemoryPort, ModelConfig, ModelPort, ModelSwitch, PackageSpec, PermissionDecision, PermissionMode, PermissionRequest, Phase, PhaseContext, PhaseResult, Plugin, Policy, PolicyDecision, PolicyPort, RunMode, RunState, ScheduledJob, Session, SessionSnapshot, Skill, SlashCommandDef, SpecFile, SpecPackage, SpecStatus, Store, StoreEntry, StorePort, SubAgentConfig, SubAgentSpec, TextDelta, ThinkingDelta, Tool, ToolCallEnd, ToolCallStart, ToolPort, ToolRegistry, ToolResult, ToolSpec, delegate, run, stream, tool |
| Source | [__init__.py](../../harness/encre/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: none

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `__getattr__` | `def __getattr__(name: str) -> _Any` | Resolve a public name on first access, then cache it in globals. | INTERNAL |
| `__dir__` | `def __dir__() -> list[str]` | Return the public surface plus already-imported module globals. | INTERNAL |
| `run` | re-export of `encre.agent.run` | Run one turn on a fresh agent and return the concatenated text. | EXPOSED |
| `stream` | re-export of `encre.agent.stream` | Run one turn on a fresh agent and yield its event stream. | EXPOSED |
