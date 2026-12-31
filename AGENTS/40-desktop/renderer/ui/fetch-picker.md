# `desktop/renderer/src/ui/fetch-picker.ts`

| Field | Value |
|---|---|
| Size | 139 lines |
| Source | [fetch-picker.ts](../../../../desktop/renderer/src/ui/fetch-picker.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `FetchPickerItem` | interface | `export interface FetchPickerItem` | PUBLIC |
| `FetchPickerOptions` | interface | `export interface FetchPickerOptions` | PUBLIC |
| `FetchPickerHandle` | interface | `export interface FetchPickerHandle` | PUBLIC |
| `createFetchPicker` | function | `export function createFetchPicker(options: FetchPickerOptions): FetchPickerHandle` | PUBLIC |

## Notes

Shared checkbox-list picker extracted from the model-provider fetch dialog and
reused by both model fetching (`provider-dialog.ts`) and the SSH "scan system
connections" add flow (`ssh.ts`). It builds the `.prov-fetch-wrap` /
`.prov-fetch-list` / `.prov-fetch-item` markup with a checkbox per item, an
optional detail line and an optional "already added" badge/disabled state, plus
`.si-empty-center.prov-fetch-empty` when no items exist. By default
`titleSearch` is a collapsible `.prov-fetch-titlesearch` search control with
inline SVG icons that filters rows by text and closes on Escape; pass
`showSearch: false` to omit it (`titleSearch` is then undefined). The SSH scan
flow does this and additionally constrains its list viewport to 5 rows with
vertical scrolling. The handle returns `contentEl`, `titleSearch`, and
`getSelected()` (checked, non-disabled values).
