# `desktop/renderer/src/settings/settings.ts`

| Field | Value |
|---|---|
| Size | 2681 lines |
| Source | [settings.ts](../../../../desktop/renderer/src/settings/settings.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `APP_VERSION` | const | `export const APP_VERSION = "0.5.1";` | PUBLIC |
| `PanelId` | type | `export type PanelId = "account" \| "general" \| "flow" \| "usage" \| "shortcuts" \| "storage" \| "workspace" \| "model" \| "gateway" \| "librar…` | PUBLIC |
| `setDevModeEnabled` | function | `export function setDevModeEnabled(enabled: boolean): void {` | PUBLIC |
| `AssistKind` | type | `export type AssistKind = "terminal" \| "editor" \| "review" \| "browser";` | PUBLIC |
| `DEFAULT_TERM_WORD_SEPARATORS` | const | `export const DEFAULT_TERM_WORD_SEPARATORS = " ()[]{}\",`";` \| PUBLIC \|
| `Settings` | class | `export class Settings {` | PUBLIC |

## INTERNAL — non-exported functions

`isDevModeEnabled`

## Form dialog lifecycle

- `isOpen()` reports `#app.settings-mode`; `close()` returns `boolean | Promise<boolean>` (`true` when closed synchronously, `false` when the unsaved-changes prompt is canceled, a shared promise while the prompt is pending). When no open editor is dirty the close path is synchronous; when one is dirty it awaits the shared discard prompt before tearing down.
- `_formDialogs` is the single tracker for both inline `.panel-editor` editors and modal `.toast-overlay` settings forms: dirty checks, same-panel replacement, `_panelEditorActive`, and `_disposeAllFormDialogs` all read this map, so a modal form is guarded and closed exactly like an inline editor. Inline editors register through `registerPanelEditorSurface`; modal forms register as `panel` surfaces while settings is open (and `app` otherwise) with `restore: true`.

## Settings navigation

- Sidebar settings-nav clicks are bound once by `initSettingsDomEvents` (`events_bind.ts`); `syncSidebarNavActive` (called from `switchPanelImpl` and compact layout events) is the single `.settings-nav-item.active` sync — desktop highlights the current panel, while the compact root page shows no active highlight because no content panel is open.

## Plugin-only rules/contributions (sync)

- `renderRules()` is a read-only table of plugin-contributed rules (`globalRules` filtered by `pluginProvides('rules', …)` / `pluginProviderReady`); add/edit/delete rule dialogs and `save_global_rule` / `delete_global_rule` / `get_global_rule_content` sends were removed.
- `Settings` owns the merged Connector panel mode (`gatewayMode: "im" | "mcp"`, selected before paint through `setConnectorMode(mode)`). The standalone MCP panel id, sidebar entry, inline-editor scope and renderer switch are removed; MCP setup now lives in `#panel-gateway` behind the shared IM/MCP header toggle.
- `renderMcpList()` renders the MCP mode into `#panel-gateway`: the shared `connectorHeaderHtml("mcp")` (title + MCP-only plus button left of the `.seg` IM/MCP switch) is followed directly by the card list or empty state — the old `MCP Servers` subheading is gone. Each editable MCP server reuses `connectorCardHtml` (unified connector icon, name + enabled/disabled status dot, trailing enable toggle, edit/detail button and delete button); the edit dialog itself is unchanged. Servers are wrapped in `.connector-list`; rows are filtered through `mcpServerEditable(srv.name)`: MCP servers contributed by a normal plugin package are hidden from the Connector MCP list (they belong to the owning plugin), while legacy manual entries and product-generated `ea-connector-mcp-*` packages stay editable.
- Saving a manual MCP server sends the unified `{ type: "plugin_install_connector", connector_kind: "mcp", name, config }` message; a rename uninstalls the previous package found via `findPluginByProvide("connectors", existing.name, "mcp")`. `openMcpServerConfig(name)` selects MCP mode and switches to the `gateway` panel before opening the editor; new MCP creation scopes its inline editor to `gateway`.
- `renderSkills()` lists only `pluginSkillsCatalog(state.skillsList)`; the second per-skill `enabledSkills` toggle list and legacy "custom skill" copy are gone — skill enablement is the installed/enabled/activated plugin lifecycle in the market.
- `renderAgent()` lists only `pluginAgentsCatalog(state.subAgents)` and exposes plugin-package removal; its old hand-written edit/create form is removed and creation goes through `openPluginAdd("agent", …)`.
- Provider display names use `isCustomProviderBackend()` (`openai_compatible` / `anthropic_compatible` / `google_compatible`) so every custom compatible provider resolves to its user-defined name.
