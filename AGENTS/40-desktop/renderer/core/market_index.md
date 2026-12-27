# `desktop/renderer/src/core/market_index.ts`

| Field | Value |
|---|---|
| Size | 84 lines |
| Source | [market_index.ts](../../../../desktop/renderer/src/core/market_index.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `MarketIndex` | interface | `export interface MarketIndex {` | PUBLIC |
| `setMarketIndex` | function | `export function setMarketIndex(payload: { source?: string; index_version?: string; generated_at?: string; plugins?: MarketCatalogEntry[]; }, signature?: string): void {` | PUBLIC |
| `marketIndex` | function | `export function marketIndex(): MarketIndex \| null {` | PUBLIC |

`setMarketIndex(payload, signature)` ignores a replayed signature. Without one,
it also ignores an otherwise identical frame whose plugin array is the same
reference, preserving the existing object identity for late subscribers.
