# `desktop/renderer/src/settings/general.ts`

| Field | Value |
|---|---|
| Size | 1131 lines |
| Source | [general.ts](../../../../desktop/renderer/src/settings/general.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `modeHintImpl` | function | `export function modeHintImpl(this: any, modeKey: string): string {` | PUBLIC |
| `renderGeneralImpl` | function | `export function renderGeneralImpl(this: any): void {` | PUBLIC |
| `renderFlowImpl` | function | `export function renderFlowImpl(this: any): void {` | PUBLIC |
| `shortcutsRowsHtmlImpl` | function | `export function shortcutsRowsHtmlImpl(this: any): string {` | PUBLIC |
| `openShortcutsEditorImpl` | function | `export function openShortcutsEditorImpl(this: any): void {` | PUBLIC |
| `refreshOpenShortcutsEditorImpl` | function | `export function refreshOpenShortcutsEditorImpl(this: any): void {` | PUBLIC |
| `renderShortcutsImpl` | function | `export function renderShortcutsImpl(this: any): void {` | PUBLIC |
| `bindShortcutsCardImpl` | function | `export function bindShortcutsCardImpl(this: any, card: HTMLElement): void {` | PUBLIC |
| `saveSettingImpl` | function | `export function saveSettingImpl(this: any, key: string, value: string): void {` | PUBLIC |
| `saveThemeImpl` | function | `export function saveThemeImpl(this: any, value: string): void {` | PUBLIC |
| `saveSkinImpl` | function | `export function saveSkinImpl(this: any, value: string): void {` | PUBLIC |
| `openFetchDomainPolicyEditorImpl` | function | `export function openFetchDomainPolicyEditorImpl(this: any): void {` | PUBLIC |
| `openNetworkProxyEditorImpl` | function | `export function openNetworkProxyEditorImpl(this: any): void {` | PUBLIC |
| `escImpl` | function | `export function escImpl(s: string): string {` | PUBLIC |
| `_maxTokensDefaultImpl` | function | `export function _maxTokensDefaultImpl(backendType: string, context?: number): number {` | PUBLIC |

## Notes

`renderFlowImpl` renders the Flow panel. Its reply section carries the
`dd-timeline-mode` dropdown (`folded` / `full`), which persists
`tool_timeline_mode` through `saveSetting`; the chat renderer reads that same key
to decide how assistant execution segments are grouped and folded. `full` emits
no segment at all and keeps the plain per-step layout — see
[`../chat/timeline.md`](../chat/timeline.md).

`renderGeneralImpl` also renders the "Time & Date" section with three
dropdowns: `dd-timezone` (`timezone`: `system` or an IANA zone), `dd-date-format`
(`date_format`: `YYYY-MM-DD`, `MM/DD/YYYY`, `DD/MM/YYYY`, `YYYY/MM/DD`,
`DD.MM.YYYY`) and `dd-time-format` (`time_format`: `24h` or `12h`). Each
persists through `saveSettingImpl` (`configure` WS message) and re-renders the
General page. Renderer timestamp display reads the same keys through
`core/format.ts`. The 24h/12h dropdown labels include live examples formatted
from the current time in the configured timezone and refresh every second
while the General panel is open. Changing `language` also applies that locale's
default `timezone`, `date_format` and `time_format` (see
`LOCALE_TIME_DEFAULTS` in `core/format.ts`) in the same configure patch.

The Service section holds `#auto-start-checkbox` (`auto_start`) and
`#prevent-sleep-toggle` (`prevent_sleep`, both persisted through
`saveSettingImpl`). `prevent_sleep` is forwarded by the renderer to the main
process `setPreventSleep` IPC, which holds a `prevent-app-suspension`
powerSaveBlocker and arms the OS shutdown/restart veto — see
[`../../main/main.md`](../../main/main.md).

The "Device Permissions" section is an app-wide authority: its single row
(`#open-device-permissions`) opens `openDevicePermissionsEditorImpl` as an
inline panel editor, the same sub-page pattern as the network proxy. The
sub-page holds the master toggle (`#device-context-enabled`, persisted as
`device_context_enabled`) plus nine category toggles
(`.device-permission-toggle[data-category]`) that persist the
`device_permissions` dict: `system`, `hardware`, `gpu`, `display`, `network`,
`location`, `sensors`, `battery`, `input`. Every switch applies immediately
(there is no draft footer; the back arrow is the only exit), and the master
gates the categories while preserving their values, so re-enabling restores
the previous selection. The values are mirrored to the harness, product layer,
plugins, tools and the desktop browser; the backend clears the system prompt
cache because the Device Context block is part of it.

The General page order is Service → Device Permissions → Domain Fetch Policy →
Network. The domain fetch policy section's single row
(`#open-fetch-domain-policy`) opens `openFetchDomainPolicyEditorImpl` as an
inline panel editor, the same sub-page pattern as the network proxy. There is
no global default verdict: the sub-page edits a list of rule rows only
(`.domain-rule-row`, added via `#domain-add-rule`, removed via
`.mcp-env-remove`) in the model-provider row idiom
(`.prov-model-row` / `.prov-model-main` with `.domain-rule-main` grid: drag
grip `.prov-model-drag` + `runListReorder`, full-width pattern input
`.domain-rule-pattern`, per-row verdict dropdown `dd-domain-verdict-<n>`,
remove button, enable/disable toggle `.domain-rule-enabled`). Save validates
each pattern against the SSRF guard's grammar (`*`, `*.example.com` or an
exact host; rejections toast `common.invalidHost`) and persists
`fetch_domain_policy` as ``{pattern: {verdict, enabled}}`` in one `configure`
patch; Cancel discards the draft. The dialog footer carries Save/Cancel, so
the top-bar back arrow is suppressed (`_showFormDialog` called without
`back: true`).

The Preferences card does not expose the paused compact-mode toggle (removed from the page; compact mode is dormant until development resumes).