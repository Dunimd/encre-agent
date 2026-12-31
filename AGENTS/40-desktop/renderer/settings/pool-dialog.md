# `desktop/renderer/src/settings/pool-dialog.ts`

| Field | Value |
|---|---|
| Size | 514 lines |
| Source | [pool-dialog.ts](../../../../desktop/renderer/src/settings/pool-dialog.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderModelPoolSettingsDialogImpl` | function | `export function renderModelPoolSettingsDialogImpl(this: any, _idx: number): void {` | PUBLIC |

Provider-qualified pool keys use the shared `isCustomProviderBackend()` helper, so custom
Anthropic-compatible and Gemini-compatible providers are keyed by their user-defined
name just like OpenAI-compatible providers.
