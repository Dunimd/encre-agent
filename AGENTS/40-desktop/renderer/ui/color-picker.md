# `desktop/renderer/src/ui/color-picker.ts`

| Field | Value |
|---|---|
| Size | 301 lines |
| Source | [color-picker.ts](../../../../desktop/renderer/src/ui/color-picker.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DEFAULT_COLOR` | const | `export const DEFAULT_COLOR = "#4f9eff";` | PUBLIC |
| `normalizeHex` | function | `export function normalizeHex(raw: string): string \| null {` | PUBLIC |
| `Hsv` | interface | `export interface Hsv {` | PUBLIC |
| `hexToHsv` | function | `export function hexToHsv(raw: string): Hsv \| null {` | PUBLIC |
| `hsvToRgb` | function | `export function hsvToRgb(h: number, s: number, v: number): { r: number; g: number; b: number } {` | PUBLIC |
| `hsvToHex` | function | `export function hsvToHex(h: number, s: number, v: number): string {` | PUBLIC |
| `renderColorPickerImpl` | function | `export function renderColorPickerImpl(` | PUBLIC |
| `bindColorPickerImpl` | function | `export function bindColorPickerImpl(this: any, id: string, onChange: (hex: string) => void): void {` | PUBLIC |

## INTERNAL — non-exported functions

`rgbToHex`, `bindOutsideClickClose`, `dragNormalized`
