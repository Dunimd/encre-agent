# Task

Projects durable agent delegations through one `task` tool: create, list, get, output, stop.

## What it does

The `task` tool uses an `action` parameter to create and observe agent
delegations. It owns no task registry and no execution path — every task is a
durable delegation record owned by the Encre execution kernel, while the tool
is a thin product-layer projection over it.

- **create** — spawn a new background agent delegation (`name` and `prompt` required), returning the durable task ID.
- **list** — enumerate task-surface delegations with an optional status filter.
- **get** — one-shot snapshot of a single task's durable state (result truncated to 500 chars).
- **output** — read a task's output with an optional blocking wait (`block=true` by default, `timeout` in milliseconds; result up to 5000 chars).
- **stop** — cancel a running task through `DelegationEngine.cancel_by_id()` (already-terminal tasks return a friendly message).

Records created here carry `surface == "task"`, which separates them from other
delegations in the same kernel.

## How to use

Use it for long-running work that would block the main conversation (builds,
test suites, research delegations) and for parallelizable sub-problems to fan
out to sub-agents. `create` returns the task ID needed by the other actions;
`output` is the way to wait for and retrieve results (since `get` truncates the
result field); use `stop` for cancellations. For short synchronous actions, use
the relevant tool directly; for the model's own task tracking, use the `todo`
tool.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup.
