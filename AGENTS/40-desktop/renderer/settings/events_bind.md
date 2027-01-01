# `desktop/renderer/src/settings/events_bind.ts`

| Field | Value |
|---|---|
| Size | 734 lines |
| Source | [events_bind.ts](../../../../desktop/renderer/src/settings/events_bind.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `initSettingsDomEvents` | function | `export function initSettingsDomEvents(this: any): void {` | PUBLIC |

The Connector panel's delegated click listener on `panels.gateway` owns the IM/MCP mode switch (`[data-connector-mode]` → `setConnectorMode` + `renderGateway`, guarded while a `gateway` panel editor is open) as well as MCP delete/edit/create. The create trigger `#btn-goto-create-mcp` lives in the MCP-mode header immediately left of the mode switch; the edit (`[data-action='edit-mcp']`) and delete (`[data-action='delete-mcp']`) triggers live on the MCP connector cards. MCP delete, edit and enable-toggle handlers check `mcpServerEditable(srv.name)` and ignore servers contributed by a normal plugin package (resetting the toggle to its persisted state), so the settings panel cannot uninstall the owning plugin or turn its embedded MCP contribution into a separate MCP plugin. Delete/rename look up the owner via `findPluginByProvide("connectors", name, "mcp")`; the toggle sends `{ type: "plugin_install_connector", connector_kind: "mcp", name, config }`. The `mcpServers` subscription and `gatewayStatus` subscription both refresh the merged panel only when the matching Connector mode is active.

Skills/Agent panels share the plugin-backed catalogues: the old `.skill-toggle` / `update_skills` writer and the old agent edit-form route are removed; agent delete reads `data-name` and uninstalls the providing plugin. A `PLUGIN_STATES_CHANGED` listener re-renders the open Skills/Agent panel immediately while `plugin_changed` triggers a fresh config snapshot.

`initSettingsDomEvents` also owns the single settings-nav click binding and listens to `COMPACT_CHANGE_EVENT` / `COMPACT_SUBPAGE_EVENT` to re-run `syncSidebarNavActive`: the compact sidebar root page has no content panel open, so it shows no active nav highlight; desktop layout (and switching back from compact) restores the highlight on the current panel.
