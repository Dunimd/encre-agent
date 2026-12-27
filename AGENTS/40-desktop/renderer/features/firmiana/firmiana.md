# `desktop/renderer/src/features/firmiana/firmiana.ts`



| Field | Value |

|---|---|

| Size | 263 lines |

| Source | [firmiana.ts](../../../../../desktop/renderer/src/features/firmiana/firmiana.ts) |



The Firmiana console shell used by the settings `firmiana` panel. It owns no state:

`loadFirmianaStatus` / `vetoFirmianaTask` are fire-and-forget sends whose replies arrive

as `encre-firmiana-status` / `encre-firmiana-veto` DOM signals (dispatched by

`core/stream.ts`). `renderFirmianaCard` paints the snapshot into a host element —

theme-aware brand mark, liveness badge, long-term/buffer/pending counters, the

queued duties plus pending arbitration rows (each with a veto button) and the

tail of the persisted work log (`governor.runs`, newest first). Tool

availability is deliberately absent: Firmiana uses exactly the tools the plugin

system exposes, so there is nothing per-Firmiana to configure.



## Exports



| Symbol | Kind | Declaration | Visibility |

|---|---|---|---|
| `authorizeFirmiana` | function | `export async function authorizeFirmiana(` | PUBLIC |

| `loadFirmianaStatus` | function | `export async function loadFirmianaStatus(): Promise<FirmianaStatusEvent["status"]> {` | PUBLIC |

| `vetoFirmianaTask` | function | `export async function vetoFirmianaTask(\n  taskId: string,\n  reason: string,\n): Promise<FirmianaVetoEvent["result"]> {` | PUBLIC |

| `renderFirmianaCard` | function | `export function renderFirmianaCard(host: HTMLElement): void {` | PUBLIC |

