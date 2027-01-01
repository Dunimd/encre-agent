# `desktop/renderer/src/ui/panel_editor.ts`

| Field | Value |
|---|---|
| Size | 359 lines |
| Source | [panel_editor.ts](../../../../desktop/renderer/src/ui/panel_editor.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PanelEditorOptions` | interface | `export interface PanelEditorOptions {` | PUBLIC |
| `panelBackVisibility` | function | `export function panelBackVisibility(chrome?: PanelEditorOptions): boolean {` | PUBLIC |
| `registerPanelEditorDirtyProbe` | function | `export function registerPanelEditorDirtyProbe(root: HTMLElement, probe: () => string): void {` | PUBLIC |
| `serializePanelEditorControls` | function | `export function serializePanelEditorControls(root: HTMLElement): string {` | PUBLIC |
| `PanelEditorGuardOptions` | interface | `export interface PanelEditorGuardOptions {` | PUBLIC |
| `PanelEditorGuard` | interface | `export interface PanelEditorGuard {` | PUBLIC |
| `createPanelEditorGuard` | function | `export function createPanelEditorGuard(root: HTMLElement, opts: PanelEditorGuardOptions): PanelEditorGuard {` | PUBLIC |
| `PanelEditorHandle` | interface | `export interface PanelEditorHandle {` | PUBLIC |
| `MountPanelEditorOpts` | interface | `export interface MountPanelEditorOpts {` | PUBLIC |
| `mountPanelEditor` | function | `export function mountPanelEditor(host: HTMLElement, opts: MountPanelEditorOpts): PanelEditorHandle {` | PUBLIC |
| `registerPanelEditorSurface` | function | `export function registerPanelEditorSurface(editor: HTMLElement, panelKey: string, onClose: () => void): void {` | PUBLIC |

`registerPanelEditorSurface(editor, panelKey, onClose)` is the ONE panel-editor surface declaration: it registers `scope: "panel"`, `panelKey`, `mode: "self"`, `restore: true`, and the shared `.panel-editor-off` shelving callbacks. Settings, the plugin-add editor, and the market's embedded readers all call it instead of duplicating the registration block.
