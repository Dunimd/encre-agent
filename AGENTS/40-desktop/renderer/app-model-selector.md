# `desktop/renderer/src/app-model-selector.ts`

| Field | Value |
|---|---|
| Size | 665 lines |
| Source | [app-model-selector.ts](../../../desktop/renderer/src/app-model-selector.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `modelProviderDisplayNameImpl` | function | `export function modelProviderDisplayNameImpl(this: any, flatIdx: number): string {` | PUBLIC |
| `modelProviderTooltipTextImpl` | function | `export function modelProviderTooltipTextImpl(this: any, flatIdx: number): string {` | PUBLIC |
| `bindInputModelSelectorImpl` | function | `export function bindInputModelSelectorImpl(this: any): void {` | PUBLIC |

`modelProviderDisplayNameImpl` resolves custom compatible providers via
`isCustomProviderBackend()` from `core/types.ts`, showing the user-defined name for
OpenAI-, Anthropic-, and Gemini-compatible custom providers.
