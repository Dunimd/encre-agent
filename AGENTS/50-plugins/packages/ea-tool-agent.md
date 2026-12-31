# `ea-tool-agent`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_agent.plugin:create_plugin` |
| Module dir | `ea_tool_agent` |
| Source | [ea-tool-agent/](../../../core/ea_tools/ea-tool-agent) |

The single delegation and orchestration entry point (`agent` tool): single and parallel sub-agent runs, detached background runs, DAG workflow mode (`workflow`) and team team mode (`team`). The package is split by responsibility:

- `tool.py` — tool contract (description, schema, provider-format adapters, `build_tool`); keeps the model-facing schema compact and points to the packaged `tool-agent` skill via `skill(name="tool-agent")` for full parameter guidance, timing, limits, and pitfalls.
- `constants.py` — shared concurrency caps and default orchestration budgets.
- `roles.py` — sub-agent roster lookups, role profiles, unknown-role validation and roster description. Built-in roles come from the host's unified `RoleRegistry` (`architect`, `coder`, `reviewer`, `tester`, `researcher`, `debugger`, `general`); omitting `agent_name` gives the unrestricted general profile, while an explicit unknown role returns an error instead of silently degrading.
- `delegation.py` — execution engine (single, parallel `tasks`, detached `async`, mode dispatch).
- `workflow/` — `light.py` (DAG), `team.py` (team), `progress.py` (live transcript tracker), `__init__.py` (dispatcher).

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_AgentPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_full_description`, `_agent_to_openai_format`, `_agent_to_anthropic_format`, `agent_tool`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
- Contract size: `agent_tool.description` stays under 700 characters and the full input schema under 2,000 JSON characters so discovery and tool payloads stay compact; detailed usage lives in `ea_tool_agent/skills/tool-agent.md` and is indexed as the `tool-agent` tool guide when the tool is active.

### `constants.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `MAX_PARALLEL_SUB_AGENTS`, `NODE_MAX_TURNS`, `DEFAULT_LIGHT_TIMEOUT_SECONDS`, `DEFAULT_TEAM_TIMEOUT_SECONDS`

### `roles.py`

- PUBLIC classes: —
- PUBLIC functions: `agent_roster`, `find_sub_agent`, `resolve_agent_role`, `role_error`, `role_display_name`, `build_agents_list`
- INTERNAL symbols: —

### `delegation.py`

- PUBLIC classes: —
- PUBLIC functions: `run_one_sub_agent`, `execute_agent`
- INTERNAL symbols: —
- Failure surfacing: a failed `DelegationResult` (or failed async background start) is normalized into `content` starting with `Error: <reason>` plus `error=True, failed=True`, so the sync `agent` tool reports the claim/launch failure instead of empty content; timeout text uses `(timed out after <seconds>s)`.

### `workflow/__init__.py`

- PUBLIC classes: —
- PUBLIC functions: `run_workflow_goal`
- INTERNAL symbols: —

### `workflow/progress.py`

- PUBLIC classes: `WorkflowProgress` (methods `emit`, `set_status`, `merged_messages`, `node_callback_factory`)
- PUBLIC functions: `divider_status`, `consensus_to_dict`
- INTERNAL symbols: `_DIVIDER_STATUS`

### `workflow/light.py`

- PUBLIC classes: —
- PUBLIC functions: `run_light_workflow`
- INTERNAL symbols: —

### `workflow/team.py`

- PUBLIC classes: —
- PUBLIC functions: `run_team_session`
- INTERNAL symbols: —

## Host access

- SDK-only through `encre.pluginapi.orchestration` (`submit_delegation`, `spawn_background_sub_agent`, `list_sub_agents`, `get_sub_agent_depth`, `is_team_leader`, `get_parent_cache_context`, `create_sub_agent_task_divider`, `DelegationRequest`, `CacheContext`, `DagExecutor`, `run_team_task`, `EncreTaskPlanner`, `NodeResult`, `TaskNode`), `encre.pluginapi.runtime` (`MAX_SUB_AGENT_DEPTH`, `get_session_id`, `get_workspace`), `encre.pluginapi.system` (`get_logger`, `is_contract_role`, `save_architecture_contract`) and `encre.pluginapi.tools` (`build_tool`).
- No `loop` attribute access, direct filesystem/network/subprocess calls, or product-layer imports; every node (single, parallel, DAG, team) delegates through `submit_delegation` and carries a role identity in `origin_metadata` so it joins the host peer-dialogue channel.
- Manifest permissions: `tools:register`, `skills:register`. Manifest resources: `network: ["*"]`, `file_read: ["**"]`, `file_write: ["**"]`, `process_spawn: ["*"]` — the capability envelope required by delegated sub-agents (model calls, workspace reads/writes, local commands). List wildcards now compile to effective in-process guard policy (`network_default="allow"`, `allowed_commands=("*",)`); delegated sub-agent runs and watchers execute under the host guard boundary, while plugin callbacks re-enter the plugin guard.