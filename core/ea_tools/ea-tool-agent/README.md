# Agent

Spawns one or more sub-agents for independent sub-tasks, or orchestrates a complex goal as a workflow — each sub-agent runs as a full autonomous session with its own tool budget and results are aggregated.

## What it does

A single `agent` tool with five execution modes (plus `resume_session_id` to continue a persisted, parent-owned sub-agent session): `sync` (wait for results), `async` (detached background run, returns immediately), `isolated` (sandboxed git worktree), `workflow` (resumable dependency-aware task DAG), and `team` (this session's persistent Team Leader and team). Each sub-agent runs as a complete autonomous session. `sync` results return inline; `async` runs are owned by the parent loop's background sub-agent manager, so normal turn completion does not cancel them. On completion the result is injected into the active turn's next model call, or wakes an idle conversation in a synthetic turn; the full transcript stays in the sub-agent session.

- **Fan-out:** pass a `tasks` array to run sub-agents concurrently, capped at 4 in flight. Transcripts are split per task with `task_divider` markers (`queued` / `running` / `done` / `error`) so the desktop sub-agent view can focus one task at a time; references and handoff follow-ups from every task are merged back into the parent result.
- **Workflow mode:** `mode: "workflow"` plans a task DAG through `EncreTaskPlanner` and executes it over `DagExecutor` with dependency-output injection and retries; nodes are capped at 4 in flight and stream per-node progress with the same divider protocol. Overall budget: `timeout_seconds` (default 1800s). Node state is persisted in the durable `ExecutionKernel`: pass the returned `workflow_id` on a later call to resume only unfinished nodes.
- **Team mode:** `mode: "team"` sends the task to this session's single persistent Team Leader (role chosen by `agent_name` on first use; default `general`). The leader reuses its session across tasks and manages team members itself through the `agent` tool using the same built-in roles as ordinary sub-agents. Overall budget: `timeout_seconds` (default 3600s).
- **Role profiles:** an `agent_name` (matched case-insensitively against the configured sub-agents, built-ins included) applies that role's tool policy, system prompt, approval mode, and pinned model. Built-in roles are `architect`, `coder`, `reviewer`, `tester`, `researcher`, `debugger` and `general`; `architect`, `reviewer` and `researcher` are read-only. Omitting `agent_name` gives an unrestricted `general` sub-agent; an unknown name returns an error.
- **Peer collaboration:** each sub-agent — single, parallel, detached, and workflow/team nodes — joins the host's session-scoped peer dialogue channel registered under its role identity (`<role>-<run-suffix>`, e.g. `researcher-3fa9c2d1`), so same-role siblings stay individually addressable. Sub-agents (including Team members) coordinate directly with `list_peers` / `send_peer_message` / `send_to_group` / `create_group` / `leave_group` / `mute_peer`; the main agent keeps the moderation tools (`list_team_status`, `terminate_sub_agent`, `forbid_peer_communication`, `dissolve_group`, `suspend_peer_channel`). The channel only spans sub-agents of the same parent session and workspace. Detached `async` runs carry the same role identity on the peer roster; workflow nodes use their task name as the role label and team members use their assigned role.
- **Aggregation:** results from all sub-agents or orchestrated nodes are combined into one return value for the caller.

## How to use

Use it when a goal splits into independent workstreams (e.g. research X while coding Y), when you want to fan out exploration across multiple angles, or when a long sub-task would otherwise block the main thread. Each prompt is the complete instruction — be specific about inputs, expected output, and constraints.

Use `mode: "workflow"` for a sequenced pipeline whose stages depend on each other's output (pass the complete goal as `prompt`). Use `mode: "team"` for persistent multi-role work owned by the session's Team Leader (pass the task as `prompt`; `agent_name` chooses the leader role on the first team task; later calls reuse that leader). Both modes reject a combined `tasks` array; `timeout_seconds` is their overall budget.

**Not for:** a single linear task — do it inline. A separate `workflow` tool no longer exists; workflow and team orchestration are `agent` modes.

**Language:** sub-agents reply in their own configured reply language (English by default). Write each prompt in the language the sub-agent is set to reply in; the parent relays the result in its own reply language.

**Pitfalls:** ordinary sub-agents cannot spawn further sub-agents (one level of delegation); only a Team Leader may manage its own members. Concurrency is per-call, not global.

## Layout

- `ea_tool_agent/tool.py` — tool contract: description, schema, format adapters, `build_tool`.
- `ea_tool_agent/constants.py` — shared caps and default budgets.
- `ea_tool_agent/roles.py` — role roster lookups, profiles, roster description.
- `ea_tool_agent/delegation.py` — single, parallel, detached and dispatch execution.
- `ea_tool_agent/workflow/` — `light.py` (resumable DAG), `team.py` (persistent team dispatch), `progress.py` (live transcript tracker).

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup.