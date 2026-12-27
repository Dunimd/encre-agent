# `ea-tool-task`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_task.plugin:create_plugin` |
| Module dir | `ea_tool_task` |
| Source | [ea-tool-task/](../../../core/ea_tools/ea-tool-task) |

## Responsibility

Product-layer projection over the single durable delegation engine. The `task`
tool creates, lists, observes and stops agent delegations. It owns no task
registry and no execution path; durable records and ownership come from
`encre.execution.kernel.ExecutionKernel` (`create` -> `DelegationEngine.spawn()`,
`stop` -> `DelegationEngine.cancel_by_id()`).

Actions: `create`, `list`, `get`, `output`, `stop`. The old `update` action and
the in-memory task registry were removed; `surface == "task"` marks delegations
created through this tool.

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_TaskPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `task_tool`, `_TASK_SURFACE`, `_DELEGATION_KIND`, `_STATUS_LABELS`, `_status`, `_is_task_record`, `_task_create`, `_task_list`, `_task_get`, `_task_output`, `_task_stop`, `_task_execute`
- Visibility: everything is **INTERNAL**; the tool is exposed only through `get_tools()`.
