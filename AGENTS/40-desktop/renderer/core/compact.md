# `desktop/renderer/src/core/compact.ts`

| Field | Value |
|---|---|
| Size | 163 lines |
| Source | [compact.ts](../../../../desktop/renderer/src/core/compact.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `CompactModeSetting` | type | `export type CompactModeSetting = "auto" \| "on" \| "off";` | PUBLIC |
| `COMPACT_BREAKPOINT_PX` | const | `export const COMPACT_BREAKPOINT_PX = 720;` | PUBLIC |
| `COMPACT_CHANGE_EVENT` | const | `export const COMPACT_CHANGE_EVENT = "encre-compact-change";` | PUBLIC |
| `COMPACT_SUBPAGE_EVENT` | const | `export const COMPACT_SUBPAGE_EVENT = "encre-compact-subpage-change";` | PUBLIC |
| `getCompactModeSetting` | function | `export function getCompactModeSetting(): CompactModeSetting {` | PUBLIC |
| `isCompactMode` | function | `export function isCompactMode(): boolean {` | PUBLIC |
| `resolveCompactMode` | function | `export function resolveCompactMode(setting: CompactModeSetting, width: number): boolean {` | PUBLIC |
| `showCompactRoot` | function | `export function showCompactRoot(): void {` | PUBLIC |
| `initCompactMode` | function | `export function initCompactMode(): void {` | PUBLIC |

## INTERNAL — non-exported functions

`setCompactSubpage`, `openCompactSubpage`, `syncForcedCompactWindow`, `applyCompactMode`, `onSidebarClick`

## Notes — compact (phone-style) layout

- Single source of truth for whether the app renders the compact layout:
  `compact_mode` (backend config key, `"auto" | "on" | "off"`, default `"auto"`).
  `"on"` forces compact, `"off"` forces desktop, `"auto"` switches when the window
  width is ≤ `COMPACT_BREAKPOINT_PX` (720px). Resolved state is the root class
  `compact-mode` on `<html>` and `<body>` plus `isCompactMode()`; `initCompactMode()`
  (called from `app.ts:start`) subscribes to settings changes and window resize and
  fires `COMPACT_CHANGE_EVENT` on `window` when the state flips.
- Compact navigation is a single-column page stack: the app sidebar is always the
  root page; tapping a session row (outside batch selection) or a sidebar entry
  (new task, automation, agents, market, firmiana, settings nav item)
  pushes `#main-area` as a full-width subpage (`#app.compact-subpage-open`).
  `#btn-compact-back` in the header (toggled by this module) pops back to the root;
  `showCompactRoot()` lets other modules (settings open) land on the root page.
  ESD opens a separate child window and does not push a subpage.
- Styles live in `renderer/styles/280-compact.css` (last import in `styles.css`).
- Compact mode development is paused: the settings General toggle is removed and
  the main/child window minimum sizes are restored to 800×600 / 600×400, so the
  width breakpoint is unreachable and the layout/window-resize code stays dormant
  but preserved. `getCompactModeSetting()` ignores a legacy persisted `"on"` (returns
  `"auto"`), and only `"off"` still disables it.
- Forced compact mode (`"on"`) also drives the native window geometry through
  `window.electronAPI.windowSetCompactMode(enabled)` (`window-set-compact-mode`):
  enabling resizes the main window to a centered 390×844 phone portrait viewport
  (unmaximizing first) and stores the previous desktop bounds, disabling restores
  them (and the maximize state). `"auto"` never resizes the window. The window
  resize then naturally drives `applyCompactMode` back to desktop when needed.
- `setCompactSubpage` dispatches `COMPACT_SUBPAGE_EVENT` on every open/close so
  settings can re-derive the nav highlight without duplicating compact state.

- Compact root renders New task as a floating circular launcher `#btn-compact-new-task` (reusing `.si-float-btn` shape) at the bottom-right; clicking it forwards to the hidden sidebar new-task row so the existing new-session flow and subpage push stay single-pathed.
