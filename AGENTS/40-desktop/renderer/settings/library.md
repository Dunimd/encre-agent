# `desktop/renderer/src/settings/library.ts`

| Field | Value |
|---|---|
| Size | 772 lines |
| Source | [library.ts](../../../../desktop/renderer/src/settings/library.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `_libIconImpl` | function | `export function _libIconImpl(this: any, type: string): string {` | PUBLIC |
| `_libDisplayNameImpl` | function | `export function _libDisplayNameImpl(this: any, n: import("../core/types.js").LibraryNode): string {` | PUBLIC |
| `_libFormatSizeImpl` | function | `export function _libFormatSizeImpl(this: any, size: number \| undefined): string {` | PUBLIC |
| `_libChildrenMapImpl` | function | `export function _libChildrenMapImpl(this: any, nodes: import("../core/types.js").LibraryNode[]): Map<string, import("../core/types…` | PUBLIC |
| `_libTargetParentIdImpl` | function | `export function _libTargetParentIdImpl(this: any): string {` | PUBLIC |
| `renderLibraryImpl` | function | `export function renderLibraryImpl(this: any): void {` | PUBLIC |
| `_libNewItemsImpl` | function | `export function _libNewItemsImpl(this: any, tFn: any): Array<{ action: string; icon: string; label: string }> {` | PUBLIC |
| `_renderLibTreeHtmlImpl` | function | `export function _renderLibTreeHtmlImpl(this: any, children: Map<string, import("../core/types.js").LibraryNode[]>, parentId: strin…` | PUBLIC |
| `_renderLibCrumbsImpl` | function | `export function _renderLibCrumbsImpl(this: any, sel: import("../core/types.js").LibraryNode \| null): string {` | PUBLIC |
| `_renderLibCrumbActionsImpl` | function | `export function _renderLibCrumbActionsImpl(this: any, sel: import("../core/types.js").LibraryNode \| null, tFn: any): string {` | PUBLIC |
| `_renderLibContentImpl` | function | `export function _renderLibContentImpl(this: any, sel: import("../core/types.js").LibraryNode \| null, children: Map<string, import…` | PUBLIC |
| `_renderLibPaneImpl` | function | `export function _renderLibPaneImpl(this: any): void {` | PUBLIC |
| `_libSelectImpl` | function | `export function _libSelectImpl(this: any, nodeId: string): void {` | PUBLIC |
| `_libScheduleSaveImpl` | function | `export function _libScheduleSaveImpl(this: any, nodeId: string, content: string): void {` | PUBLIC |
| `_libCollectSheetImpl` | function | `export function _libCollectSheetImpl(this: any): string[][] {` | PUBLIC |
| `_bindLibraryInteractionsImpl` | function | `export function _bindLibraryInteractionsImpl(this: any): void {` | PUBLIC |
| `_libHandleNewImpl` | function | `export function _libHandleNewImpl(this: any, action: string): void {` | PUBLIC |
| `refreshLibraryTreeImpl` | function | `export function refreshLibraryTreeImpl(this: any): void {` | PUBLIC |
| `refreshLibraryContentImpl` | function | `export function refreshLibraryContentImpl(this: any): void {` | PUBLIC |
| `_showDocNameDialogImpl` | function | `export function _showDocNameDialogImpl(this: any, defaultName: string, onConfirm: (name: string) => void, tFn: any): void {` | PUBLIC |
| `_showDocUrlDialogImpl` | function | `export function _showDocUrlDialogImpl(this: any, parentId: string): void {` | PUBLIC |
| `_libCrumbLevelsImpl` | function | `export function _libCrumbLevelsImpl(this: any, sel: import("../core/types.js").LibraryNode \| null): CrumbLevel[] {` | PUBLIC |
| `_libBindCrumbsImpl` | function | `export function _libBindCrumbsImpl(this: any, el: HTMLElement, sel: import("../core/types.js").LibraryNode \| null): void {` | PUBLIC |
