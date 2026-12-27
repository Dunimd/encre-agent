# `desktop/renderer/src/core/ws.ts`

| Field | Value |
|---|---|
| Size | 370 lines |
| Source | [ws.ts](../../../../desktop/renderer/src/core/ws.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `abortConnect` | function | `export function abortConnect(): void {` | PUBLIC |
| `getWorkspaceIntent` | function | `export function getWorkspaceIntent(): "open" \| "close" \| "" {` | PUBLIC |
| `connect` | function | `export async function connect(onEvent: EventHandler): Promise<void> {` | PUBLIC |
| `send` | function | `export function send(msg: ClientMessage): Promise<void> {` | PUBLIC |
| `sendRetry` | function | `export function sendRetry(branch_id: string, user_message_index: number, mode?: "normal" \| "detailed" \| "concise"): void {` | PUBLIC |
| `sendSwitchBranch` | function | `export function sendSwitchBranch(branch_id: string): void {` | PUBLIC |
| `sendRollback` | function | `export function sendRollback(branch_id: string, message_id: string, session_id?: string): void {` | PUBLIC |
| `sendSetCdpUrl` | function | `export function sendSetCdpUrl(url: string): void {` | PUBLIC |
| `disconnect` | function | `export function disconnect(): void {` | PUBLIC |
| `sendDocumentEdit` | function | `export function sendDocumentEdit(` | PUBLIC |
| `sendMessageFeedback` | function | `export function sendMessageFeedback(payload: {` | PUBLIC |

## INTERNAL — non-exported functions

`drainQueue`, `openSocket`, `deliver`, `startPing`, `stopPing`, `scheduleReconnect`

## Inbound decode (order vs. latency)

`socket.message` starts `decrypt()` **eagerly for every frame** (WebCrypto runs
off the main thread) and only the *application* is serialised on
`inboundChain`. The boot snapshot is a burst of large frames (`sessions_all`,
`models_list`, `config_data`); decoding one frame per chain turn made a later
`session_ready` wait for all of them, which showed up as a multi-second session
open. Decode is now parallel, application order is unchanged, and the chain
still yields every ~8 ms so the shell stays interactive.

## Connect retries

`connect()` retries every 120 ms for the first 25 attempts, then every 400 ms
until `CONNECT_TIMEOUT_MS`. The backend listener appears a moment after the
window does, so the slow cadence only belongs to the "still booting" case.

## Transport scheme

`connect()` asks the main process for the backend scheme through
`window.electronAPI.getServiceStatus()` and builds
`<scheme>://localhost:7110/ws`, where `scheme` is `wss` whenever the backend was
started with TLS and `ws` only for a host-local development loop. The product
default is `wss://` with a pinned self-signed certificate; the application-layer
AES-GCM envelope is applied on top of either transport either way, so the
payload is never plaintext.
