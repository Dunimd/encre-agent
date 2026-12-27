# Agent

Spawns one or more sub-agents for independent sub-tasks, or orchestrates a complex goal as a workflow — each sub-agent runs as a full autonomous session with its own tool budget and results are aggregated.

## What it does

A single `agent` tool with six execution modes (plus `resume_session_id` to continue a persisted, parent-owned sub-agent session): `sync` (wait for results), `async` (detached background run, returns immediately), `background` (same detached lifecycle as `async`), `isolated` (sandboxed git worktree), `workflow` (dependency-aware task DAG), and `team` (role-specialised swarm). Each sub-agent runs as a complete autonomous session. `sync` results return inline; `async`/`background` runs are owned by the parent loop's background sub-agent manager, so normal turn completion does not cancel them. On completion the result is injected into the active turn's next model call, or wakes an idle conversation in a synthetic turn; the full transcript stays in the sub-agent session.

- **Fan-out:** pass a `tasks` array to run sub-agents concurrently, capped at 4 in flight. Transcripts are split per task with `task_divider` markers (`queued` / `running` / `done` / `error`) so the desktop sub-agent view can focus one task at a time; references and handoff follow-ups from every task are merged back into the parent result.
- **Workflow mode:** `mode: "workflow"` plans a task DAG through `EncreTaskPlanner` and executes it over `DagExecutor` with dependency-output injection and retries; nodes are capped at 4 in flight and stream per-node progress with the same divider protocol. Overall budget: `timeout_seconds` (default 1800s).
- **Team mode:** `mode: "team"` runs the goal over `EncreSwarmSession` — role-specialised teammates, a reviewer gate, a shared blackboard, and proposal-vote consensus — emitting `workflow_*` / `swarm_consensus` progress events. Overall budget: `timeout_seconds` (default 3600s).
- **Role profiles:** an `agent_name` (matched case-insensitively against the configured sub-agents, built-ins included) applies that role's tool policy, system prompt, approval mode, and pinned model. `Explore` is read-only, `Plan` is no-writes, and omitting `agent_name` gives an unrestricted sub-agent.
- **Peer collaboration:** each sub-agent — single, parallel, detached, and workflow/team nodes — joins the host's session-scoped peer dialogue channel registered under its role identity (`<role>-<run-suffix>`, e.g. `Explore-3fa9c2d1`), so same-role siblings stay individually addressable. Sub-agents coordinate directly with `list_peers` / `send_peer_message` / `send_to_group` / `create_group` / `leave_group` / `mute_peer`; the main agent keeps the moderation tools (`list_team_status`, `terminate_sub_agent`, `forbid_peer_communication`, `dissolve_group`, `suspend_peer_channel`). The channel only spans sub-agents of the same parent session and workspace. Detached `async` / `background` runs carry the same role identity on the peer roster; workflow nodes use their task name as the role label and swarm teammates use their assigned role.
- **Aggregation:** results from all sub-agents or orchestrated nodes are combined into one return value for the caller.

## How to use

Use it when a goal splits into independent workstreams (e.g. research X while coding Y), when you want to fan out exploration across multiple angles, or when a long sub-task would otherwise block the main thread. Each prompt is the complete instruction — be specific about inputs, expected output, and constraints.

Use `mode: "workflow"` for a sequenced pipeline whose stages depend on each other's output (pass the complete goal as `prompt`). Use `mode: "team"` for role-specialised multi-agent work with review gates and consensus (also pass the complete goal as `prompt`). Both modes reject a combined `tasks` array and ignore `agent_name`, `resume_session_id`, and `isolated`; `timeout_seconds` is their overall budget.

**Not for:** a single linear task — do it inline. A separate `workflow` tool no longer exists; workflow and team orchestration are `agent` modes.

**Language:** sub-agents reply in their own configured reply language (English by default). Write each prompt in the language the sub-agent is set to reply in; the parent relays the result in its own reply language.

**Pitfalls:** sub-agents cannot spawn further sub-agents (single level of delegation only); concurrency is per-call, not global.

## Layout

- `ea_tool_agent/tool.py` — tool contract: description, schema, format adapters, `build_tool`.
- `ea_tool_agent/constants.py` — shared caps and default budgets.
- `ea_tool_agent/roles.py` — role roster lookups, profiles, roster description.
- `ea_tool_agent/delegation.py` — single, parallel, detached and dispatch execution.
- `ea_tool_agent/workflow/` — `light.py` (DAG), `team.py` (swarm), `progress.py` (live transcript tracker).

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup.