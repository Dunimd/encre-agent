# `desktop/renderer/src/ui/slash-commands.ts`

| Field | Value |
|---|---|
| Source | [slash-commands.ts](../../../../desktop/renderer/src/ui/slash-commands.ts) |

## Exports

| Symbol | Kind | Declaration |
|---|---|---|
| `SlashCommand` | interface | `export interface SlashCommand {` |
| `ServerSlashCommand` | interface | `export interface ServerSlashCommand {` |
| `SLASH_COMMANDS` | let | `export let SLASH_COMMANDS: SlashCommand[] = [];` |
| `applyUnifiedCommands` | function | `export function applyUnifiedCommands(serverCmds: ServerSlashCommand[]): void` |
| `commandChipLabel` | function | `export function commandChipLabel(cmd: SlashCommand): string` |
| `findSlashCommand` | function | `export function findSlashCommand(name: string): SlashCommand \| undefined` |
| `parseSlashInput` | function | `export function parseSlashInput(text: string): { command: SlashCommand; rest: string; exact: boolean } \| null` |
| `matchingSlashCommands` | function | `export function matchingSlashCommands(query: string, _mode?: string): SlashCommand[]` |
| `commandMatchesQuery` | function | `export function commandMatchesQuery(cmd: SlashCommand, query: string): boolean` |

## INTERNAL — non-exported functions

`normalizeServerCommand`, `localizedCopy`, `rebuildSlashCommands`, `pluginCommandAvailable`

There is no local builtin command table and no second custom/project merge layer. `applyUnifiedCommands` replaces the active catalogue with the backend's single `slash_commands` snapshot (core + product + custom settings + project + plugin commands). `rebuildSlashCommands` filters out the backend product `/help` entry (it only re-opened the More slash-command page, so the desktop UI hides it from the list, autocomplete, search and parsing) and drops plugin-owned entries whose plugin is not installed, enabled and activated, and reruns on `PLUGIN_STATES_CHANGED`.

This module contains pure slash commands only. Goal and Spec are session modes handled by `ui/session-modes.ts`; they do not appear in `SLASH_COMMANDS`, `matchingSlashCommands`, `findSlashCommand`, or typing completion. `commandChipLabel(cmd)` returns the command title (localised presentation copy for `steer` / `init`). `normalizeServerCommand` preserves the server-provided `icon` (falling back to `wand-2`).