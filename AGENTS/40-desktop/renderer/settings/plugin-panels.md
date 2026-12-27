# `desktop/renderer/src/settings/plugin-panels.ts`

| Field | Value |
|---|---|
| Size | 65 lines |
| Source | [plugin-panels.ts](../../../../desktop/renderer/src/settings/plugin-panels.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderPluginPanelImpl` | function | `export function renderPluginPanelImpl(this: any): void {` | PUBLIC |

## INTERNAL — non-exported functions

`openInstalledPlugin`, `openAddPlugin`

Both are exposed as window hooks for the market hand-off:
`__encreOpenInstalledPlugin` lands on one plugin's settings page, and
`__encreOpenAddPlugin` opens the add-plugin editor inside this panel after the
market's "Add plugin" button has switched settings to the Plugins panel.
