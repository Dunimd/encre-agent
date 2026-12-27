# `desktop/renderer/src/core/tool_result_display.ts`

| Field | Value |
|---|---|
| Size | 54 lines |
| Source | [tool_result_display.ts](../../../../desktop/renderer/src/core/tool_result_display.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `stripToolResultEnvelopes` | function | `export function stripToolResultEnvelopes(input: string): string {` | PUBLIC |

## Behavior

Removes model-facing prompt-injection wrappers from tool output before it is
rendered for the user: every `<untrusted_tool_result ...>` / closing tag and the
`[encre.safety] WARNING ... <<<UNTRUSTED_TOOL_OUTPUT>>> ...` fence (keeping the
inner payload; a dangling `source="…"` attribute left by a partially sanitized
opening tag is dropped when a fence follows). Applied repeatedly (up to four
passes) so nested wrappers are fully stripped; non-string input renders as
empty text. Used by `chat/tool_body.ts`, the sub-agent fallback/error paths in
`chat/chat_render_engine.ts`, and at ingestion in `core/state.ts`
(`restoreMessages` / `loadSessionMessages`) plus `core/stream.ts` `tool_result`,
so restored and live tool results never carry safety fences into UI state.