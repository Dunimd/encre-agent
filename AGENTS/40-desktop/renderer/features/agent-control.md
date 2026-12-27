# `desktop/renderer/src/features/agent-control.ts`

| Field | Value |
|---|---|
| Size | 207 lines |
| Source | [agent-control.ts](../../../../desktop/renderer/src/features/agent-control.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `AgentControlPhase` | type | `export type AgentControlPhase = "operating" \| "taken-over";` | PUBLIC |
| `AgentControlOverlayHandle` | interface | `export interface AgentControlOverlayHandle {` | PUBLIC |
| `AgentControlOverlayOptions` | interface | `export interface AgentControlOverlayOptions {` | PUBLIC |
| `createAgentControlOverlay` | function | `export function createAgentControlOverlay(opts: AgentControlOverlayOptions): AgentControlOverlayHandle {` | PUBLIC |

## `AgentControlOverlayOptions`

| Field | Type | Meaning |
|---|---|---|
| `onTakeover` | `() => void` | User clicked "take over" — host must release input isolation. |
| `onRelease` | `() => void` | User clicked "hand back" — host must re-engage isolation. |
| `variant` | `"browser" \| "desktop"` (optional, default `browser`) | Which surface is operated. `browser` = embedded webview (subtle 10 % tint, page wording). `desktop` = whole application window (22 % tint + inset edge ring + top banner, computer wording), used by [computer-control.md](computer-control.md). |
