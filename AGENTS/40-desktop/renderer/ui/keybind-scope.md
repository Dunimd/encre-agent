# `desktop/renderer/src/ui/keybind-scope.ts`

| Field | Value |
|---|---|
| Size | 249 lines |
| Source | [keybind-scope.ts](../../../../desktop/renderer/src/ui/keybind-scope.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `KeybindScope` | type | `export type KeybindScope =` | PUBLIC |
| `KEYBIND_SCOPES` | const | `export const KEYBIND_SCOPES: Record<string, KeybindScope> = {` | PUBLIC |
| `keybindScope` | function | `export function keybindScope(id: string): KeybindScope {` | PUBLIC |
| `setBrowserScopeChecker` | function | `export function setBrowserScopeChecker(fn: () => boolean): void {` | PUBLIC |
| `scopeAllows` | function | `export function scopeAllows(id: string): boolean {` | PUBLIC |
| `scopePreventsDefault` | function | `export function scopePreventsDefault(id: string): boolean {` | PUBLIC |
| `pruneStaleKeybinds` | function | `export function pruneStaleKeybinds<T>(cfg: T): T {` | PUBLIC |

## INTERNAL — non-exported functions

`settingsVisible`, `automationVisible`, `chatViewVisible`

`KEYBIND_SCOPES` no longer lists `settings_mcp`; Connector settings keep the
single `settings_gateway` action alongside `settings_models`, `settings_skills`
and `settings_agent`.
