# `desktop/renderer/src/chat/background-terminals.ts`

| Field | Value |
|---|---|
| Size | 104 lines |
| Source | [background-terminals.ts](../../../../desktop/renderer/src/chat/background-terminals.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `registerBackgroundTerminalSource` | function | `export function registerBackgroundTerminalSource(): void {` | PUBLIC |

## Behaviour

Registers the `exec` dock source `terminal` (`square-terminal` icon) that shows only running background shells returned by the harness `BackgroundShellManager` for the active session. Rows are sourced from `state.backgroundShells` (the `background_shells` WS reply); sidebar PTY tabs never appear here. While connected and either the session is running or shells exist, polls `background_shells_list` every 1200 ms and clears stale shells when the active session changes.
