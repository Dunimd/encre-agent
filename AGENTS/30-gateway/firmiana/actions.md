# Firmiana actions (`core/encre_agent/firmiana/actions.py`)

Host-callable verbs registered through the generic `manage.host_actions` hook and the helpers backing the desktop Firmiana panel. All six manage verbs (`firmiana_speak`, `firmiana_task`, `firmiana_briefing`, `firmiana_goal`, `firmiana_watch`, `firmiana_profile`) are refused unless the runtime session is empty or a Firmiana session (`firmiana-main`, `autonomy-*`, `firmiana-task-*`).

| Symbol | Contract |
|---|---|
| `firmiana_speak(loop, kwargs)` | Proactive message on `firmiana-main`; `proactive` grant + voice gate required. |
| `firmiana_task(loop, kwargs)` | `op=create/list/pause/resume/cancel`. Create requires `title`, `prompt`, and either `cron` or `fire_at` (Unix timestamp or ISO 8601 via `times.parse_timestamp`). Stamps metadata `origin=firmiana`, `session_prefix=firmiana-task-`, `session_record=true`, `recurring`, optional `goal_id`. |
| `firmiana_briefing(loop, kwargs)` | Compact briefing JSON/text, including read-only `sessions` (other agent sessions, their state/mode, Goal/Spec progress and recent messages) and session summary counts. |
| `firmiana_goal(loop, kwargs)` | Goal CRUD; `op=list` keeps the filtered `goals` result and adds unfiltered `summary`. |
| `firmiana_watch(loop, kwargs)` | Async host handler (awaited by the manage tool); delegates to `watch.dispatch_watch_op` for `op=providers/templates/add/remove/list/check/updates`. Requires the `browser` grant; refuses non-Firmiana sessions; audits successful `add`/`remove`/`check` as `watch` and denials as `watch_denied`. Parameters: `template_id`, `category`, `watch_kind` (default `url_diff` when no template), `target`, `params` object, `watch_name`, `interval`, `notify_policy`, `watcher_id`, `limit`. |
| `firmiana_profile(loop, kwargs)` | Read or update Firmiana's explicit personalization defaults (`profile_style`, `profile_proactivity`) after an explicit user request; `profile_name` is rejected because the display name is fixed, and pausing remains a UI-only control. Flows through `FirmianaProfileStore` and audits successful updates as `profile`. |
| `create_task(...)` | Low-level creator delegating to the wired scheduler creator; audits and links the job to its goal. |
| `control_firmiana_task(job_id, op)` | Pause/resume/cancel via the wired controller. |
| `list_firmiana_tasks()` / `summarize_firmiana_tasks(tasks)` | Canonical task view and counts (`total`, `scheduled`, `suspended`, `failed`), shared by panel and briefing. |
| `notify_task_completion(job)` | Completion callback: skips non-Firmiana and `CANCELLED` jobs; recurring results land in activity, one-shot results additionally require `proactive` grant before speaking into the thread. |
