# `desktop/renderer/src/settings/ssh.ts`

| Field | Value |
|---|---|
| Size | 334 lines |
| Source | [ssh.ts](../../../../desktop/renderer/src/settings/ssh.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderSshImpl` | function | `export function renderSshImpl(this: any): void {` | PUBLIC |
| `showSshEditorImpl` | function | `export function showSshEditorImpl(this: any, alias: string \| null): void {` | PUBLIC |
| `showSshGlobalSettingsImpl` | function | `export function showSshGlobalSettingsImpl(this: any): void {` | PUBLIC |

## Notes

`renderSshImpl` renders the dedicated **SSH** settings panel (`#panel-ssh`, nav
`data-panel="ssh"` in `index.html`, registered in `PanelId` /
`SETTINGS_NAV_ITEMS` and `switchPanelImpl` / `renderAllImpl`). The page mirrors
the Models panel: a landing table lists every saved connection from the
canonical `ssh_hosts` setting (alias, `user@host:port`) plus local `Host` aliases
from `~/.ssh/config` exposed in the snapshot as `ssh_local_hosts`; saved rows
carry edit/delete actions, local-only rows open a prefilled import editor, and
each row shows a Saved / Local config source badge. Visiting the panel sends
`get_config` so local config edits refresh immediately. The password input has
a localized placeholder explaining key/agent auth when left empty.
The top-right plus button (`#btn-add-ssh-connection`) opens
`showSshEditorImpl`, and the top-right settings button
(`#btn-ssh-global-settings`) opens `showSshGlobalSettingsImpl` for the shared
SSH defaults. Dialog controls reuse the shared `modelFormRow` /
`modelFormLabel` / `model-form-input` / `_showFormDialog` / `_bindEyeToggles`
primitives. `ssh` is registered in `Settings.INLINE_EDITOR_PANELS`, so both
forms mount as isolated `.panel-editor` cards over the Settings content area
with their own draft state (the same in-panel editor used by Models) instead of
full-screen modals, and `_renderPanelBody` repaints the SSH list when the editor
closes. Saving a connection or global defaults sends one `configure` patch
with `ssh_hosts` plus the canonical `ssh_*` keys; the values are consumed live
by the harness SSH service (`encre.capabilities.ssh`) used by the `ssh` tool
plugin. The sidebar, panel header and the `ea-tool-ssh` plugin all use the
project-wide Lucide `terminal` icon.
