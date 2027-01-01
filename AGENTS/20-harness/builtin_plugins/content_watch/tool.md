# `harness/encre/builtin_plugins/content_watch/tool.py`

**Purpose** — ``content_watch`` tool: discover watch providers (`providers`) and templates (`templates`), and manage subscriptions (`add` / `remove` / `list` / `check` / `updates`).

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.content_watch` |
| Size | 221 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/content_watch/tool.py) |

## Schema notes

- `action`: `providers | templates | add | remove | list | check | updates`.
- `add` accepts either `template_id` (kind/target/params/interval/policy default from the template, optional `target` where the template has none) or generic `kind` (default `url_diff` when omitted and no template) + `target` + optional JSON object `params` (validated by the provider). With neither `template_id` nor `target` it errors explicitly. `providers` reports each kind's `target_label`, `params_schema.required`, source (builtin/plugin) and description; `templates` lists ready-made subscriptions with optional `category` filter (`id [category/kind] label target=... interval=Ns :: description`).
- `list` includes `last_ok` and `health` (`ok`, error message + failure count, or `provider unavailable`); watcher rows carry `template_id`.
- `check` polls one watcher or all immediately (bypasses interval).
- Change payloads use `target` (no `url` field); UI keys are `target`, `name`, `watcher_id`, `kind`.

## Internal-only symbols

Do not import these across components: `_content_watch_execute`, `_format_time`

## Module constants

| Name | Value |
|---|---|
| `content_watch_tool` | `build_tool(name='content_watch', ...)` |
