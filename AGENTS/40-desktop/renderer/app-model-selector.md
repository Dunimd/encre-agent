# `desktop/renderer/src/app-model-selector.ts`

| Field | Value |
|---|---|
| Size | 736 lines |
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

The model selector owns four stacked sub-pages: `thinking`, `permission`,
`sandbox`, and `workspace`. The main actions row lists permission mode and then
sandbox isolation with the live posture label; the `sandbox` page renders the
three `SANDBOX_POSTURES` entries through `guardSandboxPosture` (danger confirm
for `danger-full-access`) and persists the choice with
`update_agent { sandbox_posture }`. Reopening the selector hides every
non-main page via `PAGE_IDS`.
