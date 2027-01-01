# `desktop/renderer/src/features/plugin_add.ts`

| Field | Value |
|---|---|
| Size | 431 lines |
| Source | [plugin_add.ts](../../../../desktop/renderer/src/features/plugin_add.ts) |

The ONE add-plugin editor, shared by the market (settings → Plugins) and the
Sub-Agent / Skills / Connector panels (Connector → MCP uses its fixed `mcp` type).

- `openPluginAddEditor({ type?, panelKey?, onClosed? })` mounts the shared
  `mountPanelEditor` card on `activeContentRoot()`. When `type` is fixed the
  plugin-type dropdown is hidden and only the install-method dropdown remains;
  `agent` / `mcp` offer `manual` (default) + `plugin` + `zip`, `skill` offers
  `plugin` (default) + `zip`, and `tool` / `core` are `plugin` only.
- The agent system prompt uses the project's shared rich-text container
  (`<div class="input-wrapper input-wrapper--dialog"><textarea class="setting-rich-text">`)
  and a new sub-agent defaults to permission mode `auto` (自动批准).
- Manual configuration is converted by the backend into a standard EA Python plugin
  package (`plugin_install_agent` / `plugin_install_connector` with `connector_kind: "mcp"`); a ZIP or plugin package goes
  through `plugin_install` (standard packages install directly; plain skill / legacy
  manifest ZIPs are converted into standard packages)
  with the shared `dropHintHtml({ variant: "plugin", ... })` dropzone (the
  three folded monochrome cards; plugin tile glyph is `layout-grid`).
- Scope: with `panelKey` the editor registers through the shared
  `registerPanelEditorSurface` helper (`panel` scope, `mode: "self"`,
  `restore: true`, `.panel-editor-off` shelving on panel hops, restored on
  return) and sets `data-panel` so settings' `_panelEditorActive` skips
  re-rendering the list underneath; otherwise it is `ephemeral`.
  `closeEditor` unregisters, animates the node out and then runs `onClosed`.
- `closePluginAddEditor()` closes the currently open editor, if any.
- `refreshBody` updates `.market-add-drop-hint` / `.market-add-file-input`;
  the selected file name goes into `.market-add-drop-file`.
- The install-method slot is re-rendered on type changes and must re-run
  `safeCreateIcons(slot)` so the standard dropdown keeps its chevron.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginAddType` | type | `export type PluginAddType = "agent" \| "mcp" \| "skill" \| "tool" \| "core";` | PUBLIC |
| `PluginAddMethod` | type | `export type PluginAddMethod = "manual" \| "zip" \| "plugin";` | PUBLIC |
| `PluginAddEditorOptions` | interface | `export interface PluginAddEditorOptions` | PUBLIC |
| `closePluginAddEditor` | function | `export function closePluginAddEditor(): void {` | PUBLIC |
| `openPluginAddEditor` | function | `export function openPluginAddEditor(opts: PluginAddEditorOptions = {}): void {` | PUBLIC |

## INTERNAL — non-exported functions

`methodOptionsFor`, `defaultMethodFor`, `editorTitle`
