# `harness/encre/loop/sub_agent.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 1140 lines |

Child tool registries copy the parent registry minus `ORCHESTRATOR_TOOL_NAMES`;
when the constructed child reaches `MAX_SUB_AGENT_DEPTH`, the `agent` tool is
also removed from that child registry (`_child_depth >= MAX_SUB_AGENT_DEPTH`),
so a depth-one sub-agent cannot attempt nested delegation.
| Tag | — |
| `__all__` | — |
| Source | [sub_agent.py](../../../harness/encre/loop/sub_agent.py) |

## Delegation provenance

Every run stamps `sub_agent.session.metadata["channel"] = "sub_agent"`. Because the
delegating session's id is known when the run starts, it is also written to
`metadata["parent_session_id"]`: the `parent_session_id` attribute alone is in-memory only,
while the metadata copy survives in the run's `meta.json` and is what the data center's
sub-agent records group runs by. Runs saved before that stamp carry no owner.

Storage roots follow the parent: in workspace mode the child inherits
`config.workspace` when it exists; in general mode the child sets
`loop.files_session_id` to the parent session id so relative file writes and
shell confinement resolve to the parent's `sessions/<id>/files` directory
instead of an isolated child-only folder.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `apply_sub_agent_handoff` | function | `def apply_sub_agent_handoff(result: str, handoff: Any, sub_agent_session_id: str \| None, loop: Any) -> str` | Consume a sub-agent's structured handoff (single shared consumer). | PUBLIC |
| `_load_resumed_sub_agent_session` | function | `def _load_resumed_sub_agent_session(parent_session_id: str, resume_session_id: str, config: Any) -> Any` | Load a persisted sub-agent session only when owned by the delegating parent session. | INTERNAL |
| `SubAgentRunner` | class | `class SubAgentRunner` | The in-process delegation mechanism (spawn/isolation/transcript). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_enforcement_loader`, `_get_sub_agent_enforcement`, `_get_peer_dialogue_prompt`, `_HANDOFF_RE`, `_parse_handoff`

## Module constants

| Name | Value |
|---|---|
| `_HANDOFF_RE` | `re.compile('<handoff>\\s*(\\{.*?\\})\\s*</handoff>', re.DOTALL)` |

## Classes

### `SubAgentRunner`

Visibility: **PUBLIC** · The in-process delegation mechanism (spawn/isolation/transcript).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: Any, tool_registry: Any, memory_system: Any, profile_system: Any, soul_system: Any, skill_registry: Any, hook_system: Any, safety: Any, sub_agent_depth: int, child_loops: set[Any], session: Any, mode: Any=None, agent_factory: Any=None) -> None` |  | PUBLIC |
| `_ensure_orchestrator_tools` | `def _ensure_orchestrator_tools() -> None` | Idempotently register moderation tools on the parent registry. | INTERNAL |
| `run` | `async def run(prompt: str, system_prompt: str='', max_turns: int=0, max_tokens: int=0, model: str='', api_key: str='', base_url: str='', tool_policy: str='all', progress_callback: Any=None, event_callback: Any=None, session_id: str \| None=None, resume_session_id: str \| None=None, cache_context: Any=None, permission_mode: str='', model_index: int \| None=None, origin_metadata: dict[str, Any] \| None=None, mode: Any=None, isolated: bool=False) -> dict[str, Any]` | Run a sub-agent, optionally inside a temporary worktree; `mode` overrides the runner's default; `resume_session_id` continues a persisted parent-owned session. | PUBLIC |

An explicit `model` override is resolved against the inherited provider
registry: when no `api_key`/`base_url` was pinned, the matching `ModelConfig`
becomes the sub-config's active model (`active_model_index` +
`apply_active_model()`), so `backend_type`/`api_key`/`base_url`/context window
come from the chosen model rather than the parent's provider credentials. The
sub-config also takes its own copy of `backend_kwargs`, so this switch never
mutates the parent's runtime state.

Autonomy origin runs get an additional pre-tool fence: `memory_create`,
`memory_update`, and `memory_link` are allowed but capped at
`_AUTONOMY_MAX_MEMORY_WRITES` (8) proposals per run, so a machine run can
propose beliefs through the graph's regular candidate path (dedupe,
provenance, arbitration funnel, gateway veto) without reinforcing itself
without bound. Only the stable profile write (`memory_profile` with a value)
stays blocked: the profile lands structurally in every future prompt, so it
remains user-authored only.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `apply_sub_agent_handoff` | `def apply_sub_agent_handoff(result: str, handoff: Any, sub_agent_session_id: str \| None, loop: Any) -> str` | Consume a sub-agent's structured handoff (single shared consumer). | PUBLIC |
