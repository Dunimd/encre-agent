---
name: tool-manage
description: "Plugin system manager for the runtime: discover installed tools/plugins, activate inactive or newly installed plugins, restart or fix plugin lifecycle issues, install new sub-agents / skills / MCP servers as standard plugin packages, and manage the full plugin lifecycle (list, install, uninstall, enable, disable, activate, reload a single plugin, or restart the whole plugin system)."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# manage

Plugin manager for the runtime: search the tool index for what already exists, install new sub-agents / skills / MCP servers, and manage the full plugin lifecycle. Nothing is installed directly: every install_* action first converts the request into a standard plugin package and runs it through the single install pipeline (permission gate, manifest validation, activation gates).

Registration IS activation: every installed, enabled plugin is auto-activated on install and discovery, and all of its tools are registered and directly callable -- there is no per-session hidden-tool zone or activation step. The request's default tool list carries only the host built-in tools (bare signatures); everything else (plugin, MCP and bundled tools such as agent/skill) is explored through `discover`. Discovery is lookup only: it tells you WHAT exists (name, category, parameter card, full schema for non-builtin tools, guide pointer) so you can invoke the right tool directly; it never installs, enables or activates anything.

WHEN to use: before installing anything -- or when the built-in tool list does not cover the task -- run `discover` with a natural-language description of the capability you need; a matching active tool (database, browser, docker, ssh, email, ...) may already exist and is callable directly from its card. Use `plugin_list` to inspect installed plugins and PENDING third-party plugins awaiting confirmation; `plugin_install` installs a local package you wrote from `path` (copies into the plugin root, discovers and activates it in one call) or confirms a pending plugin by `name` (this executes third-party code -- review its permissions first). Use `plugin_restart` / `plugin_reload` to fix discovery or loading problems. Use `plugin_activate` to explicitly activate a registered but inactive plugin (for example a newly written/installed local plugin); for an already-active plugin it returns `already_active` as a no-op, and for disabled plugins it refuses (use `plugin_enable`). Use the install_* actions only when no existing plugin covers the need.
WHEN NOT to use: if a built-in tool already covers the task, prefer it over installing a new one; do not disable or uninstall plugins without a reason -- there is no protected tier, so any plugin (bundled or third-party) can be disabled or uninstalled and will not come back until re-enabled or reinstalled.
TIPS: describe the capability in natural language (e.g. "run SQL queries"), not a tool name; pass `category` to narrow the discover search; give agents a focused system_prompt and a narrow tool_policy to limit blast radius; verify MCP server connectivity with a trivial call right after install_mcp; after plugin_restart check the returned 'failed' map.
PITFALLS: calling `discover` repeatedly for the same capability wastes turns -- search once, then call the matching tool directly; very vague queries may return too many irrelevant matches; for a plugin package you wrote yourself use `plugin_install(path="<package-dir>")` (not `plugin_install(name=...)`, which only approves a PENDING plugin); install_mcp with stdio spawns a long-lived child process, so prefer HTTP transport when available; plugin_disable persists across restarts for user-installed plugins (session-only otherwise).

Actions:
  discover         - Explore/search installed tools/plugins/skills (whole registered inventory) and report matches with real active/enabled flags. Never installs, enables or activates anything; active cards are directly callable. Requires: query. Optional: top_k (default 5, max 15), kind (tool/plugin/skill/all), category (filesystem/search/shell/web/infra/data/code_intel/gui/docs/media/memory/task/delegation).
  install_agent    - Package and install a new named sub-agent. Requires: name, description. Optional: system_prompt, tool_policy (all/readonly/no_writes).
  install_skill    - Package and install a new skill. Requires: name, description, body (skill prompt text).
  install_mcp      - Package and install a new MCP server. Requires: name, and either command (stdio) or url (HTTP). Optional: args, env, cwd, timeout.
  plugin_list      - List all plugins with state/enabled/tier, failed reasons, and PENDING items awaiting confirmation.
  plugin_install   - Install a local package you wrote from `path` (directory with pyproject.toml + ea.plugins entry point; relative paths resolve against workspace/session files): copies into the plugin root, discovers and activates it in one call. Without `path`, confirms and activates a PENDING third-party plugin by `name`. Do not manually copy files or call `plugin_restart` after `plugin_install(path=...)`.
  plugin_uninstall - Logical uninstall (deactivate, unregister, ledger-remove; no files are deleted). Requires: name.
  plugin_enable    - Re-enable a disabled plugin. Requires: name.
  plugin_disable   - Disable a plugin (persists for user-installed plugins). Requires: name.
  plugin_activate  - Activate a registered but inactive plugin (e.g. a newly written/installed local plugin). Requires: name. Active plugins return already_active without re-activation; disabled plugins must be re-enabled with plugin_enable.
  plugin_reload    - Hot-reload one plugin (deactivate, re-import, re-activate). Requires: name.
  plugin_restart   - Rediscover packages and rebuild the live plugin set: enabled auto-activation plugins activate during discovery, previously-active manual plugins are restored, disabled plugins stay disabled. No arguments.

Every install_* result is a standard on-disk plugin package (named `agent-*`, `skill-*`, `mcp-*`) with a complete `encre-plugin.json`: it appears in plugin_list, is recorded in the installed ledger, and can be disabled, uninstalled, or hot-reloaded like any other plugin. A rejected install leaves no package and no ledger entry behind.
