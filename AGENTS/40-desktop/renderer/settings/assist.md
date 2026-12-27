# `desktop/renderer/src/settings/assist.ts`

| Field | Value |
|---|---|
| Size | 1120 lines |
| Source | [assist.ts](../../../../desktop/renderer/src/settings/assist.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderAssistPanelImpl` | function | `export function renderAssistPanelImpl(this: any): void {` | PUBLIC |
| `_openAssistTilesEditorImpl` | function | `export function _openAssistTilesEditorImpl(this: any): void {` | PUBLIC |
| `_renderAssistTilesBodyImpl` | function | `export function _renderAssistTilesBodyImpl(this: any): string {` | PUBLIC |
| `_bindAssistTilesControlsImpl` | function | `export function _bindAssistTilesControlsImpl(this: any, overlay: HTMLElement): void {` | PUBLIC |
| `_boardCellAtImpl` | function | `export function _boardCellAtImpl(this: any, board: HTMLElement, x: number, y: number): number {` | PUBLIC |
| `_highlightBoardCellImpl` | function | `export function _highlightBoardCellImpl(this: any, board: HTMLElement, e: DragEvent): void {` | PUBLIC |
| `_clearBoardHoverImpl` | function | `export function _clearBoardHoverImpl(this: any, board: HTMLElement): void {` | PUBLIC |
| `_pinTileCellsImpl` | function | `export function _pinTileCellsImpl(this: any): void {` | PUBLIC |
| `_applyBoardPageMoveImpl` | function | `export function _applyBoardPageMoveImpl(this: any, srcIdx: number, targetPage: number): boolean {` | PUBLIC |
| `_applyBoardDropImpl` | function | `export function _applyBoardDropImpl(this: any, srcIdx: number, cell: number): boolean {` | PUBLIC |
| `_resizeShapeImpl` | function | `export function _resizeShapeImpl(` | PUBLIC |
| `_spanCellsImpl` | function | `export function _spanCellsImpl(this: any, r: number, c: number, w: number, h: number): number[] {` | PUBLIC |
| `_tileFitsImpl` | function | `export function _tileFitsImpl(this: any, idx: number, r: number, c: number, w: number, h: number): boolean {` | PUBLIC |
| `_applyResizeShapeImpl` | function | `export function _applyResizeShapeImpl(this: any, idx: number, shape: { r: number; c: number; w: number; h: number }): boolean {` | PUBLIC |
| `_assistToggleRowImpl` | function | `export function _assistToggleRowImpl(this: any, id: string, titleKey: string, descKey: string, value: unknown, def: boolean): stri…` | PUBLIC |
| `_assistNumberRowImpl` | function | `export function _assistNumberRowImpl(this: any, id: string, titleKey: string, descKey: string, value: number, min: number, max: nu…` | PUBLIC |
| `_assistDropdownRowImpl` | function | `export function _assistDropdownRowImpl(this: any, id: string, titleKey: string, descKey: string, options: DropdownOption[], curren…` | PUBLIC |
| `_assistTextRowImpl` | function | `export function _assistTextRowImpl(this: any, id: string, titleKey: string, descKey: string, value: string): string {` | PUBLIC |
| `_assistPathRowImpl` | function | `export function _assistPathRowImpl(this: any, id: string, titleKey: string, descKey: string, value: string): string {` | PUBLIC |
| `_bindAssistPanelControlsImpl` | function | `export function _bindAssistPanelControlsImpl(this: any, root: HTMLElement): void {` | PUBLIC |
| `_assistNum` | function | `export function _assistNum(value: unknown, fallback: number): number {` | PUBLIC |
| `_assistFloat` | function | `export function _assistFloat(value: unknown, fallback: number): number {` | PUBLIC |
