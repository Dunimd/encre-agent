# `desktop/renderer/src/features/firmiana/firmiana.ts`

Renderer transport bridge for Firmiana, the product-layer personal agent. Personal
state (profile, goals, tasks, watches, briefing, activity) lives in the product layer,
not in the evolution engine. Every request is a fire-and-forget `send` whose reply
arrives as an `encre-firmiana-*` DOM signal dispatched by `core/stream.ts`.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `loadFirmianaStatus` | function | `export async function loadFirmianaStatus(): Promise<FirmianaStatusEvent["status"]>` — adopts a status carrying personal snapshot even when the evolution engine reports an error | PUBLIC |
| `vetoFirmianaTask` | function | `export async function vetoFirmianaTask(taskId: string, reason: string): Promise<FirmianaVetoEvent["result"]>` | PUBLIC |
| `authorizeFirmiana` | function | `export async function authorizeFirmiana(scope: string, granted: boolean, reason = ""): Promise<FirmianaAuthorizeEvent["result"]>` | PUBLIC |
| `updateFirmianaProfile` | function | `export async function updateFirmianaProfile(patch: { style?: string; proactivity?: string }): Promise<FirmianaProfileEvent["result"]>` | PUBLIC |
| `goalAction` | function | `export async function goalAction(op: string, payload = {}): Promise<FirmianaGoalEvent["result"]>` | PUBLIC |
| `taskAction` | function | `export async function taskAction(op: "list" \| "pause" \| "resume" \| "cancel", jobId = ""): Promise<FirmianaTaskEvent["result"]>` | PUBLIC |
| `watchAction` | function | `export async function watchAction(op: "list" \| "templates" \| "add" \| "remove" \| "check" \| "updates", payload = {}): Promise<FirmianaWatchEvent["result"]>` — sends `firmiana_watch`, listens for `encre-firmiana-watch`; refreshes full status after successful mutations (`add`/`remove`/`check`) | PUBLIC |
