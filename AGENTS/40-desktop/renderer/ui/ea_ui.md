# `desktop/renderer/src/ui/ea_ui.ts`

| Field | Value |
|---|---|
| Size | 635 lines |
| Source | [ea_ui.ts](../../../../desktop/renderer/src/ui/ea_ui.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `translateEaUiClasses` | function | `export function translateEaUiClasses(html: string): string {` | PUBLIC |
| `EaUiCallContext` | interface | `export interface EaUiCallContext {` | PUBLIC |
| `EaUiRpcFn` | type | `export type EaUiRpcFn = (args: unknown[], ctx: EaUiCallContext) => unknown;` | PUBLIC |
| `EA_UI_RPC` | const | `export const EA_UI_RPC: Record<EaUiRpcName, EaUiRpcFn> = {` | PUBLIC |
| `resolveEaUiCall` | function | `export async function resolveEaUiCall(name: string, args: unknown[], ctx: EaUiCallContext): Promise<unknown> {` | PUBLIC |

## INTERNAL — non-exported functions

`reqStr`, `optStr`, `reqNum`, `optNum`, `reqArr`, `reqEl`, `emitEvent`, `putHandle`, `takeHandle`, `reqApp`, `toMenuItemSpec`, `toTooltipModel`, `toTabTooltipData`, `toDropdownOptions`, `toNotificationItem`, `toCrumbLevels`, `toErrorContext`
