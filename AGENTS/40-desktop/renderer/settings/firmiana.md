# `desktop/renderer/src/settings/firmiana.ts`

| Field | Value |
|---|---|
| Size | ~1700 lines |
| Source | [firmiana.ts](../../../../desktop/renderer/src/settings/firmiana.ts) |

The **Firmiana** settings page (panel id `firmiana`) keeps its skin-accent
full-width scene and identity header (`.firmiana-settings-scene` bleeding to the
top and side edges, `.firmiana-id-card` overlapping it with avatar, name, status
light and four stats), followed by the standard 720px settings column for the
configuration rows. `mountFirmianaScene` appends the inline SVG dot-matrix snow
range whose dots reach the top edge; the identity card uses a `feather` lucide
avatar, has no user-editable name, and contains `#firmiana-open-workbench`
(`btn-icon` `arrow-up-right`) dispatching `open-firmiana-overlay`. The first
settings card starts directly under the identity card with no section heading
(the style and proactivity rows only). There is no pause control:
Firmiana's proactive contact is permanently on and the product-layer `paused`
profile state was removed. `updateFirmianaStatusLight` maps the real
engine/governor state to `online` (running with a live loop or an in-flight run),
`waiting` (enabled but no execution host yet) or `paused` (autonomy disabled),
with a localized tooltip; it polls every 10 seconds while the panel is active and
disconnects through a class-mutation observer when the panel is left. The four
identity stats come from the same `firmiana_status` frame:
`#firmiana-stat-long-term` / `#firmiana-stat-buffer` are `engine.long_term` /
`engine.buffer`, `#firmiana-stat-pending` is `engine.arbitration_pending` falling
back to `status.pending_tasks?.length`, and `#firmiana-stat-autonomy` is
`status.governor.autonomy_runs_today` rendered against
`autonomy_daily_budget` by `updateFirmianaAutonomySummary`.

The page is grouped by purpose using shared `settingsCard`, `settingsItemRow`,
`settingsItemInfo`, `settingsItemDivider`, `settingsItemControl`,
`renderDropdown` and toggle components:

* **Profile** (no heading): style and proactivity dropdowns whose slots size to
  their content (no fixed `min-width` gap beside the trigger). The display name
  is fixed as Firmiana and cannot be edited. Writes use the `firmiana_profile`
  WS frame with `style`/`proactivity` only; profile dropdowns are bound
  separately from the evolution dropdown map so `_loadEvolutionConfigImpl`
  never resets them.
* **Models** (`settings.firmianaGroupModels`): `decision_model` (arbitration and
  task decomposition) and `execution_model` (autonomous runs, memory grooming,
  background execution). Model rows only offer explicit enabled models; an
  empty or stale value is persisted to the first enabled model. The picker keys
  options by the model's flat index in `getState().modelConfigs` (a model id is
  not unique across providers), and `commitEvolutionSelection` translates
  between option ids and the persisted model-id strings.
* **Autonomous work** (`settings.firmianaGroupAutonomy`, icon `zap`): all real
  rows live directly in one `settingsCard` (no advanced disclosure):
  `autonomy_enabled`, `autonomy_daily_budget`, the quiet window
  (`autonomy_quiet_start`/`autonomy_quiet_end`, rendered with the shared
  automation `.time-picker-dropdown` hour-column picker and committed as whole
  hours), `autonomy_tool_mode` (`readonly`/`write`), `autonomy_idle_after`,
  `autonomy_max_turns`, `autonomy_tick`, `consolidation_interval_hours` and
  `autonomy_tool_budget`. Labels describe real behavior: autonomous work is 24/7
  and never stops for user activity; quiet hours silence only proactive messages;
  0 budget disables autonomous work.
* **Permissions & grants** (`firmiana.authorityTitle`, icon `shield`): a single
  management row (`#firmiana-authority-open`) opening the
  `_openFirmianaAuthorityEditorImpl` sub-page, mirroring General → device
  permissions (`_showFormDialog` with `back: true`, `footer: "none"`, standard
  `settings-card` + `settingsItemRow` + grant toggle rows, no custom ledger
  chrome). `renderFirmianaAuthority` paints `#firmiana-authority-body` with every
  real scope (`memory`, `evolution`, `proactive`, `files`, `browser`,
  `computer`, `system`), localized title/description (`firmiana.scope*Desc`) and
  `input[data-firmiana-grant-scope]` toggle. App and file awareness are plain
  sibling `settingsItemRow` rows directly under `computer` and `files`
  respectively — no custom indent/background. The `files` block also carries a
  standard management row (`#firmiana-env-file-excludes-open`) that opens the
  `firmiana-excludes-editor` sub-view (standard `settings-card` +
  `settingsItemRow` with `settings-item-row--stacked` +
  `input-wrapper--dialog` + `setting-rich-text` textarea,
  `env_file_exclude_paths` one path per line, Cancel/Save actions), limiting
  file-awareness scanning without affecting file read/write tools. The sub-page
  delegates `change` for grant toggles (`authorizeFirmiana`) and awareness
  toggles (`_saveEvolutionConfig`), and `click` for opening/closing/saving the
  excluded-path editor.
* **Work & records** (`settings.firmianaGroupData`, icon `history`): two
  `managementRow` entries — **Work log** (`#firmiana-work-log-open`, key
  `settings.evolutionGraph`) opening `_openEvolutionEditorImpl`, and **Memory
  graph** (`#evo-graph-open`) opening `_openMemoryEditor`.

## Workbench dialog (`_openEvolutionEditorImpl`)

The Work log row opens a sidebar-navigated workbench dialog (`_showFormDialog`
with `footer: "none"`). The left vertical `.firmiana-wb-sidebar` holds four
`.firmiana-wb-nav` tab buttons (`data-wb-tab`): **To-do**
(`firmiana.workbenchTodo`, default), **Subscriptions** (`firmiana.watchesTitle`),
**Activity** (`firmiana.activityTitle`) and **Work log**
(`settings.evolutionGraph`). The right `.firmiana-wb-main` holds the four panes
(`.firmiana-wb-pane`); switching tabs toggles `hidden` and `active` /
`aria-selected`, refreshes status data, and leaving a trace/session sub-view
restores the graph view. On narrow dialogs the sidebar collapses to a horizontal
scroll row.

* **To-do pane** (`#firmiana-wb-todo`): uses the standard settings layout —
  three `settings-section-title` headings (briefing, goals, scheduled tasks),
  each followed by its own `settingsCard`. The goals card keeps
  `#firmiana-goal-input`/`#firmiana-goal-add` above `#firmiana-goals-body`, so
  multiple goals can be added and listed as flat settings rows. Nested
  `.model-table` boxes/headers are flattened by `.firmiana-workbench` CSS in
  `270-firmiana.css`. Briefing/goal/task refreshes come from
  `loadFirmianaStatus()`; goal and task actions use `goalAction` / `taskAction`.
* **Subscriptions pane** (`#firmiana-wb-watch`): a compact `.firmiana-wb-head`
  with an add button (`#firmiana-watch-add-toggle`) revealing
  `#firmiana-watch-form` `settingsCard`: template dropdown
  (`#firmiana-watch-template-slot`, rendered with `renderDropdown` and bound via
  `bindDropdown` from `watchAction("templates")`, options keyed by template id
  with category hint), target row (`#firmiana-watch-target`) auto-filled and
  disabled for templates with a built-in target, and an add button
  (`#firmiana-watch-add`, `watchAction("add")`). The form stays open so several
  subscriptions can be added in a row. `#firmiana-watches-body` renders every
  watcher via `renderFirmianaWatches`; each row carries check/remove actions
  (`data-watch-op`, `watchAction("check"/"remove")`). Template/add failures
  surface as localized toasts.
* **Activity pane** (`#firmiana-wb-activity`): `#firmiana-activity-body` inside
  a standard `settingsCard` under its section heading, refreshed from the
  unified JSONL activity trail.
* **Work-log pane** (`#firmiana-wb-log`): the unchanged `#evo-root` view fed by
  `/evolution/tree` and styled by the shared `.evo-*` system in
  `270-firmiana.css`.

All list renderers (`renderFirmianaBriefing`, `renderFirmianaTasks`,
`renderFirmianaWatches`, `renderFirmianaGoals`, `renderFirmianaActivity`) take
the dialog `overlay` as root and render shared `.model-table` markup
(`.model-table-row`, `.model-cell-name`, `.model-cell-provider`,
`.model-cell-actions`, `.model-active-tag`, `.settings-item-desc`) instead of
bespoke row styles. Watch UI keys exist in every locale file
(`watchTemplateLabel`, `watchTemplateDesc`, `watchTargetLabel`,
`watchTargetDesc`, `watchTargetPlaceholder`, `watchesTitle`, `watchesEmpty`,
`watchAdd`, `watchAddRequired`, `watchAddFailed`, `watchRemove`, `watchCheck`,
`watchUpdateFailed`, `watchNoTemplates`), along with `workbenchTodo`,
`groupData`, and the autonomy-off status strings (`lightPaused` / `PausedDesc`).

## Work-log internals

`_openEvolutionEditorImpl` keeps the work-log subsystem fed by
`/evolution/tree` and styled by `.evo-*` in `270-firmiana.css`:

* `_beliefCard` renders the growth overview: an SVG confirmation-rate ring,
  confirmed/corrected/recalled metrics and a responsive CSS day-column plot for
  confidence deltas with per-column numeric tooltips; empty states use
  `emptyState`.
* `renderTimeline` renders the work log with local-day groups
  (`evo-date-group`), borderless rows (`evo-row`) with status icon, title, meta
  and preview; rows open a session when one exists. `_runKindMeta` /
  `_runStatusMeta` localize run kind/status, `_runRecordText` projects
  maintenance/arbitration counters and `_runReasonText` turns memory-groom
  diagnostics into a readable line. Linked memories (`evo-text-link`) open
  `_renderEvolutionTraceImpl`.
* Sub-views hide the graph/growth overview; the header back arrow returns to the
  work log. `openSession` mounts the shared `TracePage` (`CoreProvider`,
  `embedded: true`, `hideCrumbs: true`, `onTitle` updates the dialog title) in
  `#evo-session-view`; `destroyTrace` tears it down on back and close.
* `_renderEvolutionTraceImpl` draws a node's trace as a vertical stepper
  (produce, arbitrate, consolidate, referenced) under a hairline header with
  localized origin badges.
* The work-log locale keys exist in all eleven locale files.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderFirmianaPanelImpl` | function | `export function renderFirmianaPanelImpl(this: any): void {` | PUBLIC |
| `_loadEvolutionConfigImpl` | function | `export async function _loadEvolutionConfigImpl(this: any, panel: HTMLElement): Promise<void> {` | PUBLIC |
| `_saveEvolutionConfigImpl` | function | `export async function _saveEvolutionConfigImpl(this: any, key: string, value: unknown): Promise<boolean> {` | PUBLIC |
| `_openEvolutionEditorImpl` | function | `export function _openEvolutionEditorImpl(this: any): void {` | PUBLIC |
| `_renderEvolutionTraceImpl` | function | `export function _renderEvolutionTraceImpl(this: any, panel: HTMLElement, node: Record<string, any>): void {` | PUBLIC |
