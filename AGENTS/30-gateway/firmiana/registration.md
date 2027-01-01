# `core/encre_agent/firmiana/registration.py`

**Purpose** — Installs every Firmiana product provider onto the harness generic host-hook contract once per process (`install_host_hooks()`, idempotent, called on package import). Includes the goal/session watch-duty provider so the always-on governor checks active goals and running agent work.

| Hook | Provider |
|---|---|
| `session.prompt_brief` | `persona.session_brief` |
| `session.tool_policy` | `authority.session_tool_policy` |
| `session.storage_root` | `sessions.session_storage_root` (routes `firmiana-main` and `autonomy-*` to `firmiana`) |
| `session.storage_roots` | `sessions.session_storage_roots` (`["firmiana"]`) |
| `evolution.self_run_brief` | `persona.self_run_brief` |
| `evolution.watch_due` | `oversight.watch_due` |
| `evolution.control_surface_session` | `_control_surface_session` (`firmiana-main`) |
| `manage.host_actions` | `actions.manage_host_actions` |
