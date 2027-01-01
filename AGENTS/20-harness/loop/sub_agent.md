# `harness/encre/loop/sub_agent.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 1228 lines |

Child tool registries copy the parent registry minus `ORCHESTRATOR_TOOL_NAMES`,
`SHARED_COLLAB_TOOL_NAMES`, and `TEAM_LEADER_TOOL_NAMES`; shared collaboration
tools are re-registered by each role's own builder, so a child never inherits
the parent's sender-bound bindings. When the constructed child reaches
`MAX_SUB_AGENT_DEPTH`, the `agent` tool is also removed from that child
registry (`_child_depth >= MAX_SUB_AGENT_DEPTH`), so a depth-one sub-agent
cannot attempt nested delegation.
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
shell confinement resolve to the parent's `<session files>/` directory instead
of an isolated child-only folder. Runs whose `origin_metadata` marks them as
first-class session records (`origin == "autonomy"` or truthy `session_record`)
persist their session tree at `session_storage_key(session_id)` (host-routed;
default `sessions/<id>`, Firmiana routes `firmiana-main`, `autonomy-*` and
`firmiana-task-*` to `<data>/firmiana/<id>`), while ordinary sub-agents stay
under `sub_agents/<id>`.

Isolated runs create a :class:`~encre.sub_agent.worktree.WorktreeIsolation`
and bind the child `config.workspace` to `temp_dir` via the internal
`workspace_override` argument of `_run_impl`. Tool path guards and shell
confinement read `config.workspace`, so isolation no longer relies on a
process-wide `os.chdir` (which raced across parallel sub-agents and left file
tools pointed at the parent workspace). `sync_back` diffs against the
worktree baseline and syncs added/changed/deleted paths back after the child
finishes. If worktree creation itself fails, `run` fails closed with an error
result and never silently runs an `isolated` child in the parent workspace.

Parent cancellation (`asyncio.CancelledError` while consuming the child's
events) stamps the last assistant message with `interruptedReason="cancelled"`,
persists the transcript in `finally`, and re-raises the cancellation. It never
falls through to the normal result path, so a cancelled delegation settles as
`CANCELLED` instead of being reported as completed. The child loop stays in the
parent's `_child_loops`, so `EncreLoop.cancel()` also signals the child's
running-terminal abort event. Cancellation also calls `sub_agent.loop.cancel()` so the child's own terminal subprocesses stop. The `finally` block also awaits
`sub_agent.loop.aclose()` (suppressing cleanup failures) so every child loop's
backend HTTP client, model memory and plugin lifecycle are released instead of
leaking one backend per delegation. A rejected resume (loading the requested
child session fails) also `await`s `sub_agent.loop.aclose()` before returning
the error, since the child loop was already constructed.

## Peer-dialogue domain

Sub-agents register on the session-scoped peer dialogue channel keyed by
`_peer_domain_session_id(metadata, fallback)`: ordinary sub-agents use their
immediate parent session id, while children spawned by a Team Leader (metadata
carries `team_id`) resolve to the root session id in `parent_session_id`.  This
puts the Team Leader, its members and the main agent's other sub-agents in one
peer roster so Team members can communicate with each other and the leader;
`ORCHESTRATOR_TOOL_NAMES` still stay restricted to the root agent.

Jurisdiction split (mandatory, 2026-12-29): the roster entry is bound to the
child's own `team_id` / `team_leader` metadata. Team closure in the domain
makes members addressable only inside their own team (the orchestrator only
through the leader). The orchestrator's moderation tools refuse team members
(`governed_by_leader`); a Team Leader child additionally receives
`build_team_leader_tools(entry, domain)` — member-scoped moderation limited
to its own team — registered right after its peer tools.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `apply_sub_agent_handoff` | function | `def apply_sub_agent_handoff(result: str, handoff: Any, sub_agent_session_id: str \| None, loop: Any) -> str` | Consume a sub-agent's structured handoff (single shared consumer). | PUBLIC |
| `_load_resumed_sub_agent_session` | function | `def _load_resumed_sub_agent_session(parent_session_id: str, resume_session_id: str, config: Any) -> Any` | Load a persisted sub-agent session only when owned by the delegating parent session. | INTERNAL |
| `SubAgentRunner` | class | `class SubAgentRunner` | The in-process delegation mechanism (spawn/isolation/transcript). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_enforcement_loader`, `_get_sub_agent_enforcement`, `_peer_domain_session_id`, `_get_peer_dialogue_prompt`, `_HANDOFF_RE`, `_parse_handoff`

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
