# `desktop/renderer/src/ui/slash-commands.ts`

| Field | Value |
|---|---|
| Size | 239 lines |
| Source | [slash-commands.ts](../../../../desktop/renderer/src/ui/slash-commands.ts) |

## Exports

| Symbol | Kind | Declaration |
|---|---|---|
| `SlashCommand` | interface | `export interface SlashCommand {` |
| `ServerSlashCommand` | interface | `export interface ServerSlashCommand {` |
| `SlashCommandRuntime` | interface | `export interface SlashCommandRuntime {` |
| `SLASH_COMMANDS` | let | `export let SLASH_COMMANDS: SlashCommand[] = [];` |
| `applyUnifiedCommands` | function | `export function applyUnifiedCommands(serverCmds: ServerSlashCommand[]): void` |
| `commandChipLabel` | function | `export function commandChipLabel(cmd: SlashCommand): string` |
| `findSlashCommand` | function | `export function findSlashCommand(name: string): SlashCommand \| undefined` |
| `parseSlashInput` | function | `export function parseSlashInput(text: string): { command: SlashCommand; rest: string; exact: boolean } \| null` |
| `isSlashCommandAvailable` | function | `export function isSlashCommandAvailable(cmd: SlashCommand, runtime: SlashCommandRuntime): boolean` |
| `matchingSlashCommands` | function | `export function matchingSlashCommands(query: string, mode?: string): SlashCommand[]` |
| `commandMatchesQuery` | function | `export function commandMatchesQuery(cmd: SlashCommand, query: string): boolean` |

## INTERNAL — non-exported functions

`normalizeServerCommand`, `commandAllowsMode`, `rebuildSlashCommands`, `pluginCommandAvailable`

There is no local builtin command table and no second custom/project merge layer. `applyUnifiedCommands` replaces the active catalogue with the backend's single `slash_commands` snapshot (core + product + custom settings + project + plugin commands). `rebuildSlashCommands` filters out the backend product `/help` entry (it only re-opened the More slash-command page, so the desktop UI hides it from the list, autocomplete, search and parsing) and drops plugin-owned entries whose plugin is not installed, enabled and activated, and reruns on `PLUGIN_STATES_CHANGED`.

This module contains pure slash commands only. Goal and Spec are session modes handled by `ui/session-modes.ts`; they do not appear in `SLASH_COMMANDS`, `matchingSlashCommands`, `findSlashCommand`, or typing completion. `commandChipLabel(cmd)` returns the command title (localised presentation copy for `steer` / `init`). `normalizeServerCommand` preserves the server-provided `icon` (falling back to `wand-2`) and `availability` mode gate. `matchingSlashCommands(query, mode)` filters commands whose `availability` excludes the active workspace mode. `isSlashCommandAvailable(cmd, runtime)` is the single runtime gate: `stop` needs a running turn or pending permission, `steer` needs a running turn, `approve`/`deny` need a pending permission prompt, and `compact` needs a non-empty conversation that is idle with no pending prompt; all other commands remain available unless their static mode gate excludes them.