# `desktop/renderer/src/features/computer-control.ts`

| Field | Value |
|---|---|
| Size | 134 lines |
| Source | [computer-control.ts](../../../../desktop/renderer/src/features/computer-control.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ensureComputerControlOverlay` | function | `export function ensureComputerControlOverlay(): void {` | PUBLIC |

## Purpose

Window-wide "Agent is driving your computer" overlay for the `computer` tool.

The browser feature owns an overlay **per embedded webview** (see
[browser.md](browser.md)), mounted into `.browser-webview-wrap`. That host
cannot show anything when the Agent operates the *native desktop* through the
`computer` tool — there is no webview to cover. This module is the second host:
it subscribes to the same global `agent-control-state` broadcast and, when the
active target has **no webview owner** (`webContentsId == null`), mounts the
shared overlay over the whole application window via
`createAgentControlOverlay({ variant: "desktop" })`
([agent-control.md](agent-control.md)) rather than duplicating the pill/phase
machine.

## Scope limitation

This covers the **Encre window only**, not the operating system. Covering every
display needs a transparent, always-on-top, click-through window in the main
process — a separate piece of work, not done here.

## Internal symbols

| Symbol | Kind | Purpose |
|---|---|---|
| `AgentControlState` | interface | Shape of the main-process broadcast (`active`, `webContentsId`, `takenOver?`, `request?`). |
| `handle` / `bound` / `takenOver` | module state | Overlay handle, idempotency guard, takeover phase. |
| `api` | function | `(window as any).electronAPI` accessor. |
| `hide` | function | Destroy + clear the overlay. |
| `show` | function | Create-on-demand the desktop overlay, apply phase, surface takeover / release / control-request. |

## Behavior notes

- **Idempotent.** `ensureComputerControlOverlay()` binds at most one
  `onAgentControl` listener; the app bootstrap calls it once after the locale
  resolves ([app.md](app.md)).
- **Only desktop states activate it.** A state with `webContentsId != null`
  belongs to a browser view and is handled by the browser host; this overlay
  tears down for those so it never fights the webview overlay.
- **Takeover is presentation + intent.** Unlike the browser relay (which main
  gates), the computer tool keeps running while taken over; the pill switch
  informs main via `setAgentTakeover` and surfaces control-request answers via
  `respondAgentControlRequest`.
- The overlay teardown happens on any inactive state, so a turn boundary
  broadcast (`agentControlUpdate(false)`) hides it.
