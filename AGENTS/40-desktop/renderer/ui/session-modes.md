# `desktop/renderer/src/ui/session-modes.ts`

| Field | Value |
|---|---|
| Source | [session-modes.ts](../../../../desktop/renderer/src/ui/session-modes.ts) |

Renderer-side catalogue for persistent session modes (Goal / Spec). It is fully independent from `slash-commands.ts`: modes are never stored in `SLASH_COMMANDS` and never returned by `matchingSlashCommands`.

## Exports

| Symbol | Kind | Declaration |
|---|---|---|
| `SessionMode` | interface | `export interface SessionMode {` (`id`, `name`, `slash`, `title`, `description`, `icon`) |
| `ServerSessionMode` | interface | `export interface ServerSessionMode {` (`name`, `slash?`, `title`, `description`, `icon`) |
| `SESSION_MODES` | let | `export let SESSION_MODES: SessionMode[] = [];` |
| `applySessionModes` | function | `export function applySessionModes(serverModes: ServerSessionMode[]): void` — replaces the catalogue from the backend `session_modes` snapshot; localises copy, fills default `icon`/`slash`/`id`. |
| `findSessionMode` | function | `export function findSessionMode(name: string): SessionMode \| undefined` — lookup by id, name, or slash token (case-insensitive, optional leading `/`). |
| `parseSessionModeInput` | function | `export function parseSessionModeInput(text: string): { mode: SessionMode; rest: string; exact: boolean } \| null` — parse leading `/goal` or `/spec` input; unknown `/xxx` returns `null` so command parsing can run. |
| `modeChipLabel` | function | `export function modeChipLabel(mode: string): string` — composer/bubble badge label (`GOAL` / `SPEC` in English, localized short forms elsewhere). |

Mode triggers are parsed before slash-command input in the composer, send path, and manual-submit handler; accepting a mode calls `activateSessionMode` in `app.ts`. Slash commands and modes can coexist as independent chips (only Goal and Spec are mutually exclusive). The config stream applies `session_modes` via `applySessionModes` and rebroadcasts updates when that key changes.