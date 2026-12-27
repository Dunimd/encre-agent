# `desktop/renderer/src/settings/provider-dialog.ts`

| Field | Value |
|---|---|
| Size | 1162 lines |
| Source | [provider-dialog.ts](../../../../desktop/renderer/src/settings/provider-dialog.ts) |

## Save flow

One shared save loop drives both footer buttons.

* **Save & Test** sends `validate_model` with `save_only=false` and
  `multimodal=<per-model toggle>`, so the backend runs the connectivity chat,
  the live multimodal probe and (when thinking is on) the reasoning probe.
  Rows whose persisted `validated_key` still matches are reused without a
  network call; a fresh row persists `context_window` from the probe result.
* **Save Only** sends the same frame with `save_only=true`: the backend
  returns the resolved `context_window` and, if `probe_reasoning` is set, the
  reasoning levels — no multimodal or other capability probe. Failures degrade
  to the previously stored payload instead of blocking the save.
* `_mergeSaveOnlyResult` keeps the stored multimodal verdict and per-kind
  capability map only while the validation stamp still matches. It never
  falls back to the previously stored `context_window`: a probe that resolves
  nothing must not silently keep an old value.
* **No-result defaults**: when the probe resolves no context window at all,
  `_buildValidatedModel` persists `DEFAULT_CONTEXT_WINDOW` (131072 = 128K)
  instead of leaving the row windowless. Thinking is written as
  `{type:"disabled", enabled:false, selectable:false}` unless the probe
  returned a definitive positive (`capabilities.reasoning === "supported"` or
  a non-empty `reasoning_levels`), so an inconclusive probe never enables
  reasoning tokens. A user-entered window still wins over both.
* `multimodal` is persisted as `detail.multimodal && verdict !== "unsupported"`,
  and the model sub-page renders the recorded verdict with the
  `multimodalStatus{Supported,Unsupported,Unknown}` strings so a verified row
  never keeps displaying "unknown".
* `protocol` (OpenAI-family wire protocol) is a stored setting, not a probe
  result: the per-model detail carries it through `_buildValidatedModel` so an
  explicit `openai-chat` choice survives a settings save instead of silently
  falling back to the backend default.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `withLoading` | function | `export async function withLoading<T>(btn: HTMLButtonElement \| null, fn: () => Promise<T>): Promise<T> {` | PUBLIC |
| `renderProviderDialogImpl` | function | `export function renderProviderDialogImpl(this: any, editIdx?: number): void {` | PUBLIC |
