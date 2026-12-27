# `desktop/renderer/src/settings/adapter-dialog.ts`

| Field | Value |
|---|---|
| Size | 414 lines |
| Source | [adapter-dialog.ts](../../../../desktop/renderer/src/settings/adapter-dialog.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `showAdapterConfigDialogImpl` | function | `export function showAdapterConfigDialogImpl(this: any, defId: string): void {` | PUBLIC |
| `qrAreaHtmlImpl` | function | `export function qrAreaHtmlImpl(this: any, defId: string): string {` | PUBLIC |
| `adapterFieldRowsHtmlImpl` | function | `export function adapterFieldRowsHtmlImpl(` | PUBLIC |
| `bindQrScanStageImpl` | function | `export function bindQrScanStageImpl(this: any, defId: string, root: HTMLElement, close: () => void): void {` | PUBLIC |
| `cleanupQrStageImpl` | function | `export function cleanupQrStageImpl(this: any): void {` | PUBLIC |
| `adapterConfigStageImpl` | function | `export function adapterConfigStageImpl(this: any, defId: string, getClose?: () => (() => void) \| undefined): ConnectorAuthConfigS…` | PUBLIC |
| `adapterUnbindKeysImpl` | function | `export function adapterUnbindKeysImpl(this: any, defId: string): Record<string, any> {` | PUBLIC |

## Notes

- `connectorFieldRules(fields)` derives per-field validation rules from each
  field's key/type/placeholder and hands them to the connector config stage as
  `fieldRules`: URL (`http/https/ws/wss`), e-mail, host name, port
  (`1–65535`), JSON object, webhook path (`/…`), and phone-number checks.
  Messages come from the shared `common.invalid*` locale keys.
