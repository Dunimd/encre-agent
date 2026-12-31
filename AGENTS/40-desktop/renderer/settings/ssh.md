# `desktop/renderer/src/settings/ssh.ts`

| Field | Value |
|---|---|
| Size | 445 lines |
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
from `~/.ssh/config` exposed in the snapshot as `ssh_local_hosts`. Every row has
edit and delete actions; local-only rows open a prefilled import editor so saving
overwrites/creates the Encre `ssh_hosts` profile, saved rows update their existing
profile in place, and deleting a local-only row sends `delete_ssh_host` to remove
the literal alias from `~/.ssh/config`. The connection name input is editable on
every row: renaming a saved profile moves it to the new `ssh_hosts` key (rejecting
collision with another saved alias), while renaming an imported local-only alias
saves the Encre override under the new name. If an alias with the old name also
exists in `ssh_local_hosts`, saving first removes that old literal alias via
`delete_ssh_host` so the renamed row cannot appear twice (the Encre profile is the
single source); otherwise local `~/.ssh/config` is left untouched. Clicking the
row body does nothing.
Saving shows no success toast (only validation errors toast). Visiting the panel
sends `get_config` so local config edits refresh immediately. The password input
has a localized placeholder explaining key/agent auth when left empty.
The top-right plus button (`#btn-add-ssh-connection`) opens
`showSshEditorImpl`; in add mode it first offers an Add method dropdown
(`dd-ssh-add-mode`): `custom` shows the normal custom fields, while `scan`
hides them and mounts the shared `createFetchPicker` from
`../ui/fetch-picker.js` into `#ssh-scan-picker`: a model-fetch-style
`.prov-fetch-*` checkbox list with one checkbox per local `~/.ssh/config` alias
from `ssh_local_hosts` (default checked), alias plus `user@host:port` detail,
empty state, and no select-all header. SSH passes `showSearch: false` so this
instance has no search box and no connection-count text; its list viewport is
fixed to 5 rows and scrolls vertically when more aliases exist. It chooses an
import strategy (`dd-ssh-scan-strategy`): `merge` appends only the selected scanned
profiles to existing `ssh_hosts` (overwriting same-name entries) or `replace`
replaces all saved Encre profiles with the selected scanned set. Importing with
no rows selected is rejected via `sshScanSelectNone`. Edit mode keeps the
normal custom fields only. The top-right settings button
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
