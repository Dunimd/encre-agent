# `desktop/renderer/src/ui/chip.ts`

| Field | Value |
|---|---|
| Size | 536 lines |
| Source | [chip.ts](../../../../desktop/renderer/src/ui/chip.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `isChipSeparator` | function | `export function isChipSeparator(node: Node \| null \| undefined): boolean {` | PUBLIC |
| `removeChipWithSeparator` | function | `export function removeChipWithSeparator(chip: Element): void {` | PUBLIC |
| `rememberComposerCaret` | function | `export function rememberComposerCaret(input: HTMLElement): void {` | PUBLIC |
| `rememberedComposerRange` | function | `export function rememberedComposerRange(input: HTMLElement): Range \| null {` | PUBLIC |
| `ChipPlacement` | type | `export type ChipPlacement = "mode" \| "command" \| "caret";` | PUBLIC |
| `ChipInsertOptions` | interface | `export interface ChipInsertOptions {` | PUBLIC |
| `RESOURCE_CHIP_KINDS` | const | `export const RESOURCE_CHIP_KINDS = ["skill", "subagent", "rule", "connector", "doc"] as const;` | PUBLIC |
| `resourceChipSelectorForCommand` | function | `export function resourceChipSelectorForCommand(commandId: string): string {` | PUBLIC |
| `MODE_CHIP_SELECTOR` | const | `export const MODE_CHIP_SELECTOR = '.command-chip[data-session-mode], .mode-chip[data-mode]';` | PUBLIC |
| `pruneExclusiveChips` | function | `export function pruneExclusiveChips(input: HTMLElement, selector = MODE_CHIP_SELECTOR): void {` | PUBLIC |
| `pruneResourceChips` | function | `export function pruneResourceChips(input: HTMLElement): void {` | PUBLIC |
| `insertChips` | function | `export function insertChips(input: HTMLElement, chips: HTMLElement[], options: ChipInsertOptions): void {` | PUBLIC |
| `pruneChipSeparators` | function | `export function pruneChipSeparators(input: HTMLElement): void {` | PUBLIC |
| `insertChip` | function | `export function insertChip(input: HTMLElement, chip: HTMLElement, options: ChipInsertOptions): void {` | PUBLIC |
| `wireChipClose` | function | `export function wireChipClose(chip: HTMLElement, onClose: () => void): void {` | PUBLIC |
| `chipCaretNeighbors` | function | `export function chipCaretNeighbors(chip: Element): { prevChip: Element \| null; nextVisible: Node \| null } {` | PUBLIC |
| `restoreComposerCaretAfterClose` | function | `export function restoreComposerCaretAfterClose(input: HTMLElement, prevChip: Element \| null, nextVisible: Node \| null): void {` | PUBLIC |
| `chipIconHtml` | function | `export function chipIconHtml(icon?: string, iconSrc?: string): string {` | PUBLIC |
| `chipBodyHtml` | function | `export function chipBodyHtml(icon?: string, label = "", iconSrc?: string): string {` | PUBLIC |
| `ChipSpec` | interface | `export interface ChipSpec {` | PUBLIC |
| `buildChip` | function | `export function buildChip(spec: ChipSpec): HTMLElement {` | PUBLIC |
| `chipLeadingSentinel` | function | `export function chipLeadingSentinel(chip: Element): Text {` | PUBLIC |
| `ensureChipSeparator` | function | `export function ensureChipSeparator(chip: Element): void {` | PUBLIC |
| `CHIP_ZWSP` | const | `export const CHIP_ZWSP = "\u200B";` | PUBLIC |
| `ensureChipSentinels` | function | `export function ensureChipSentinels(chip: Element): void {` | PUBLIC |

## INTERNAL — non-exported functions

`isZwsp`, `composerRange`, `setCaret`, `insertChipsAtCaret`, `adjacentChipBefore`,
`nextVisibleSiblingAfter`

`insertChips` is the single insertion entry point for every composer chip kind. The
placement policy decides the DOM slot (`mode` = group 1, `command` = group 2 after
leading mode/command chips, `caret` = the live/remembered caret) while the shared
pipeline owns caret capture, marker-based restoration, separator insertion, pruning
and remembered caret updates. `replaceSelector` accepts a selector or list of selectors.
Resource chips dedupe by **exact command id** (`skill:foo`, `subagent:bar`, ...):
multiple different skills/sub-agents/rules/connectors/docs coexist inside the same
family, but selecting an already inserted resource replaces that exact chip instead of
stacking a duplicate; `pruneResourceChips` keeps only the last chip per identical
command id (mirroring attachments deduped by normalized path). `rememberComposerCaret` snapshots the selection while
it is inside the composer so menu/picker actions restore the user's caret.
`wireChipClose` handles click-to-close for every chip kind: its icon mousedown is
default-prevented so the caret never enters the chip, and before invoking the close
callback it snapshots the adjacent preceding chip and next surviving node through
`chipCaretNeighbors`, then restores the composer caret via
`restoreComposerCaretAfterClose` after closing. Keyboard/range deletion paths use the
same neighbor snapshot + restore helpers. When the removed chip touched a preceding
chip, the caret is parked after a real separator space so it never collapses onto that
chip's border; otherwise it lands at the next surviving node or the composer end.