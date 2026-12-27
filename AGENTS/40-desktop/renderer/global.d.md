# `desktop/renderer/src/global.d.ts`

| Field | Value |
|---|---|
| Size | 255 lines |
| Source | [global.d.ts](../../../desktop/renderer/src/global.d.ts) |

## Exports

_No exported top-level declarations._

## Window augmentation

`Window` includes the preload bridge `electronAPI`, the boot-time
`encreInitialAppearance` and `encreLocalAccountInfo` ({ username, hostname,
platform }) handshakes used by the local account settings panel and menu card,
plus the media-card/lucide globals.
