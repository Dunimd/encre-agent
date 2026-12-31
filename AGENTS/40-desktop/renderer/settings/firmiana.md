# `desktop/renderer/src/settings/firmiana.ts`



| Field | Value |

|---|---|

| Size | 1260 lines |

| Source | [firmiana.ts](../../../../desktop/renderer/src/settings/firmiana.ts) |



The **Firmiana** settings page (panel id `firmiana`). Its header is a skin-accent
scene that bleeds to the top and side edges of the content surface (the
`#settings-view` padding is zeroed for this panel) on the plain `--bg-primary`
paper (no glass backing sheet and no accent halo); `mountFirmianaScene`
(`./firmiana-scene.ts`) appends an inline SVG dot-matrix snow range
(`.firmiana-scene-texture`, `currentColor` = `--accent`) generated on one square
lattice against the banner's live box — faint sky dust (no floating sun
ornament), a pale far ridge, and four balanced snow peaks spanning left and
right evenly, with crisp snow-grain faces
with a continuous snowline-to-rock gradient (whiter base, deeper upper slope,
no jump ring) and a monotonic vertical radius fade from mid-banner down to the
bottom edge (lower snow layers lighten row-by-row with no cut-out gap, keeping
faint dots across the bottom-left avatar/name and bottom-right workbench arrow
with only gentle local softening; `::after` paper veil ≤26%) — no animation and no redraw
needed on skin/mode switches. It fades into the page, followed by the Firmiana identity row, a status-light
dot and live summary from `firmiana_status`. `updateFirmianaStatusLight` maps the
real engine/governor state to `online` (heartbeat running with a live loop or
an in-flight run), `waiting` (enabled but no execution host yet) or `paused`
(autonomy disabled), with a localized tooltip; it polls every 10 seconds while
the panel is active and disconnects through a class-mutation observer when the
panel is left. The Firmiana avatar is a two-dot mark: two equal `r=3.4` dots at
`cx=11` and `cx=21`, `cy=16`, filled with `currentColor`, with no bracket
corners or middle bar; the same mark (compacted viewBox
`4.4 6.4 23.2 19.2`) is used by both the panel avatar and the settings nav
entry (`data-panel="firmiana"`). The card has no text buttons: the workbench
opens from a bare `arrow-up-right` icon button (`#firmiana-open-workbench`,
`btn-icon`, third grid column of `.firmiana-id-main`, same row as the avatar
and name) that dispatches `open-firmiana-overlay`; the former wake button and
the renderer's `wakeFirmiana` client helper are gone (the `firmiana_wake` WS
message stays a server capability). All four id-card stats read one
`firmiana_status` frame: `#firmiana-stat-long-term` / `#firmiana-stat-buffer`
are `engine.long_term` / `engine.buffer` from `SelfEvolutionEngine.status()`
(the visibility-filtered `MemoryLayerStore.visible_entries()` split by the
short-term buffer), `#firmiana-stat-pending` is `engine.arbitration_pending`
(the same `len(queue.pending())` the veto list iterates), and `自主运行`
(`#firmiana-stat-autonomy`) is `status.governor.autonomy_runs_today` — today's
non-`wake`/`speak`/`task`/`verify` records in the persisted work log
(`runtime/autonomy_runs.json`), rendered against the `autonomy_daily_budget`
cap the governor itself enforces on a calendar-day window, so a restart no
longer zeroes it. Content rows open the
**unchanged** memory graph (`#evo-graph-open` -> `_openMemoryEditor`) and the
unified **Work Log** editor (locale key
`settings.evolutionGraph`, renamed from Evolution Graph).
The remaining sections cover the designated model, the unified autonomy system
(autonomy, consolidation consolidation, reports and tools share one switch/quiet
window/budget), and environment awareness plus capability authorization. The
`settings.firmianaGroupModels` group renders first, directly under the ID card,
because the evolution model governs every autonomous call.
All 13 shared config keys are rendered through `settingsItemRow`, the shared
toggle and `renderDropdown`; `_loadEvolutionConfigImpl` reconciles them from
`/evolution/config`. Model rows only offer explicit enabled models; an empty
or stale value is persisted to the first enabled model.

The model picker copies the automation **execution model** contract
(`session/automation.ts`) verbatim: an option id is the model's flat index in
`getState().modelConfigs`, the label is the model name and the dimmed hint is
the provider label from `modelProviderDisplayNameImpl`. A model id is *not*
unique across providers, so keying options by `model_id` collapsed two
same-named models into one row and selected the wrong provider. `FirmianaField`
therefore carries the optional `toOptionId` / `fromOptionId` translation used by
`renderSelect`, and the single `commitEvolutionSelection` helper that both
`bindEvolutionSelect` and the `_loadEvolutionConfigImpl` reconcile pass bind
through: the dropdown speaks option ids, while `evolution_model` is still
persisted (and consumed by the governor, the arbiter and `sub_agent`) as the
model-id string. Validity checks go through `firmianaModelOptionId`.

`_openEvolutionEditorImpl` renders the **Work Log** view fed by `/evolution/tree`,
styled by the shared `.evo-*` system in `270-firmiana.css` (skin tokens,
hairlines, responsive layout; no inline `<style>` block):

* `_beliefCard` renders the growth overview as a single soft panel fixed above
  the work log: an SVG confirmation-rate ring on the left, and on the right
  three inline metrics (confirmed, corrected, recalled) above a responsive CSS
  day-column plot for confidence deltas. The plot uses one column per
  `belief_flow` bucket, so it fills the dialog instead of stretching a fixed
  viewBox SVG; each column exposes its exact numbers via a title tooltip.
  Empty states use the shared `emptyState` widget.
* `renderTimeline` renders the Firmiana work log with no repeated section
  heading (the dialog title already names it) in the same quiet row language
  as the automation history view: local-day date groups (`evo-date-group`),
  borderless rows (`evo-row`) with a 22px circular status icon, title, meta and
  at most a two-line preview; the whole row opens the trace when a session
  exists, with no per-row cards, pills or action buttons. `_runKindMeta` /
  `_runStatusMeta` localize kind and status (including `conversation`,
  `memory_groom`, `self_directed`, `commitment`, `speak`, `wake`, `task`,
  `verify`; legacy
  `DelegationStatus.*` strings are normalized and the status icon/tone picked).
  `_runRecordText` projects `maintenance` / `arbitration` outcome counters
  (promoted, merges queued, archived, evicted, queued, applied, arbitrated,
  dropped, pending) plus `turns` into one record line, while `_runReasonText`
  turns `memory_groom` diagnostics into one readable line (`_deficitChip`).
  Linked memories are inline text links (`evo-text-link`) that open
  `_renderEvolutionTraceImpl`; there is no separate "other memories" section.
* Sub-views (session trace and memory node trace) hide the graph and the
  growth overview so only the requested record is shown; `showGraphView`
  restores both, and the top-bar back arrow returns to the work log.
* The session view reuses the Data Center trace system: `openSession` mounts
  the shared `TracePage` (`features/datacenter/trace.ts`) with a `CoreProvider`
  inside `#evo-session-view` (`embedded: true`, `hideCrumbs: true`, `onTitle`
  sets the dialog title to the session name), so the compact labelled strip,
  event stream, detail tabs, copy and collapse all come from the canonical
  implementation; `destroyTrace` tears it down on back and dialog close, and
  `.evo-root--session` makes the host fill the dialog height. The old custom
  transcript renderer and its `.evo-session-*` / `.evo-turn*` / `.evo-entry*` /
  `.evo-call*` / `.evo-events*` styles and locale keys were removed.
* `_renderEvolutionTraceImpl` draws the node trace as a vertical stepper
  (produce, arbitrate, consolidate, referenced) under a hairline header with
  localized origin badges (`_originLabel`).
* Every work-log locale key exists in all eleven locale files (not only
  `zh.ts` / `en.ts`), so non-Chinese/English locales no longer fall back.



## Exports



| Symbol | Kind | Declaration | Visibility |

|---|---|---|---|

| `renderFirmianaPanelImpl` | function | `export function renderFirmianaPanelImpl(this: any): void {` | PUBLIC |

| `_loadEvolutionConfigImpl` | function | `export async function _loadEvolutionConfigImpl(this: any, panel: HTMLElement): Promise<void> {` | PUBLIC |

| `_saveEvolutionConfigImpl` | function | `export function _saveEvolutionConfigImpl(this: any, key: string, value: unknown): void {` | PUBLIC |

| `_openEvolutionEditorImpl` | function | `export function _openEvolutionEditorImpl(this: any): void {` | PUBLIC |

| `_renderEvolutionTraceImpl` | function | `export function _renderEvolutionTraceImpl(this: any, panel: HTMLElement, node: Record<string, any>): void {` | PUBLIC |

