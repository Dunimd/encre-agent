# `desktop/renderer/src/features/ealoader.ts`

| Field | Value |
|---|---|
| Size | 182 lines |
| Source | [ealoader.ts](../../../../desktop/renderer/src/features/ealoader.ts) |
| Purpose | Reusable loading indicator: default ring mode renders the shared `.ea-spinner` (design-system.css); brand mode (`staticSrc`, splash only) keeps the brand mark / `assets/Encre-load.svg` |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `EALoader` | class | `export class EALoader {` | PUBLIC |

`EALoader.mountCentered(parent)` centres the ring loader in `parent` with no size argument; the ring inherits `--ea-spinner-size: 24px` from `.ea-loader--spinner`.