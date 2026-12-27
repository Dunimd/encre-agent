# `desktop/renderer/src/core/plugin_runtime.ts`

| Field | Value |
|---|---|
| Size | 559 lines |
| Source | [plugin_runtime.ts](../../../../desktop/renderer/src/core/plugin_runtime.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginJsModule` | interface | `export interface PluginJsModule {` | PUBLIC |
| `syncPluginRuntime` | function | `export function syncPluginRuntime(modules: PluginJsModule[]): void {` | PUBLIC |
| `stopPluginRuntime` | function | `export function stopPluginRuntime(): void {` | PUBLIC |
| `pluginRuntimeCount` | function | `export function pluginRuntimeCount(): number {` | PUBLIC |

## INTERNAL — non-exported functions

`activatePluginWidgets`, `attachPluginDrag`, `ensureRootSurface`, `attachDomEvents`, `handleRuntimeCall`, `onWindowMessage`, `buildSandboxHtml`, `spawnFrame`, `terminateFrame`

Worker-rendered markup is hosted in a fixed floating root (bottom-right) and
made interactive through delegated events: clicks/changes on
`[data-eaui-action]` become a `dom_event` (`{action, payload, value, tag}`) in
the worker, where the SDK exposes it as `onDom`. Inline handlers are stripped
by the sanitizer.
