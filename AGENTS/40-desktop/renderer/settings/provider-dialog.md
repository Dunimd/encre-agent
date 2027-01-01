# `desktop/renderer/src/settings/provider-dialog.ts`

| Field | Value |
|---|---|
| Size | 1408 lines |
| Source | [provider-dialog.ts](../../../../desktop/renderer/src/settings/provider-dialog.ts) |

## Save flow

One shared save routine drives two footer buttons: **保存并测试 / Save & Test**
runs the full incremental validation, while **仅保存 / Save Only** skips
connectivity/capability probes and only refreshes dirty context window /
reasoning levels.

* **Provider-level capabilities + protocol entry**: between the model list and
  custom headers, `#prov-capabilities-row` renders the same `prov-sec-row`
  header format as the custom-headers section, with the standard `chevron-right`
  icon as the right-hand action. Clicking opens `#prov-capabilities-view`
  (`openCapabilitiesDetail`), a provider-wide sub-page (no per-model repetition).
  The view follows the keyboard-shortcuts card layout: one `settingsCard`
  (`#prov-capabilities-card`) containing the OpenAI-family protocol row
  (`#prov-cap-protocol-row`) and `CAPABILITY_GROUPS` as muted uppercase
  `.shortcut-category-label` headings, each with an `info` tooltip button
  (`capabilityGroup*Hint` keys), followed by setting rows with `.prov-cap-toggle`
  switches. Read from the provider catalog `supports_protocols` /
  `default_protocol`: `openai` and `openai_compatible` show `openai-chat` /
  `openai-responses`, other providers show no protocol row. The selected
  protocol and provider capability checklist are stored on the provider
  (`protocol`, `capabilities`); the provider `capabilities` map is the summary
  of nodes supported by at least one model (plus manual Save Only declarations).
  Each model also persists its own `capabilities` verdict map (`supported` /
  `unsupported`) and `multimodal` / `multimodal_support` derived from that
  model's own verdicts, never stamped from the provider summary. When the
  `multimodal_input` node is selected, `_storedCapabilityNodes` also keeps the
  probe's derived per-model `multimodal_input_pdf/audio/video` verdicts;
  unchecking `multimodal_input` drops them together with the node.
* **Selective probing (Save & Test)**: diffs the edited provider against the
  saved config and probes only changed items. Connection-level changes
  (`backend_type`, `base_url`, `api_key`, `protocol`, `headers`) invalidate
  everything and re-probe connectivity, context window, reasoning levels and
  every selected capability node. Otherwise: connectivity runs only for new
  models or changed sampling/max_tokens; context window only when new, missing
  or connection-changed (and not manually edited); reasoning only when new,
  connection-changed, thinking was off, no stored levels exist, or the selected
  level is not in the stored levels; capability probes are decided per model and
  cover only selected nodes that row has no definitive verdict for (new model
  or newly checked node); existing per-model verdicts are reused untouched.
  `_selectedVerdicts` filters probed/previous verdicts to the currently selected
  nodes so unchecking a capability removes it from every model. The provider
  checklist after Save & Test is the union of selected nodes confirmed
  `supported` by at least one model.
  `_validationSignature` + `_validationStamp` (`v6:`) record the full state in
  `validated_key`. Probe results are overlaid onto the previous stored fields
  so unchanged items keep their data; models are written in original row order.
* **Save Only**: sends `probe_connectivity=false` and `capabilities=[]`; probes
  only dirty context window / reasoning levels (same diff rules) and persists
  the current provider checklist as user-declared without capability probing.
  Existing per-model verdicts are preserved for still-selected nodes and never
  invented for new/checked nodes. Unchanged configured rows issue no validation
  request at all. It never stamps a row that was not already validated for the
  exact same config.
* **Context-window precedence**: a stored window is only a previous probe result
  unless the user explicitly picked one (`detail.context_window_manual`). Untouched
  rows refresh on every save; manual choices win.
* **Context-window dropdown**: `_contextWindowSelect` keeps `Auto` first and
  inserts an unlisted value below it. `128K` is `128000` (backend default), so no
  duplicate row appears above `Auto`; legacy `131072` folds into `128000`.
* **No-result defaults**: when no window resolves, `_buildValidatedModel` persists
  `DEFAULT_CONTEXT_WINDOW` (128000); thinking stays disabled unless the probe
  returned `reasoning === "supported"` or non-empty levels. A manual window wins.
* **Fetch models fills the blank row first**: `fillOrAppendModelRow` replaces the
  first empty row of a new provider before appending remaining picks.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `withLoading` | function | `export async function withLoading<T>(btn: HTMLButtonElement \| null, fn: () => Promise<T>): Promise<T> {` | PUBLIC |
| `renderProviderDialogImpl` | function | `export function renderProviderDialogImpl(this: any, editIdx?: number): void {` | PUBLIC |

## Custom compatible providers

The provider-name row and duplicate validation use `isCustomProviderBackend()` from
`core/types.ts`, covering `openai_compatible`, `anthropic_compatible`, and
`google_compatible` through one path (no literal `openai_compatible` checks remain).

## Backend and base URL fields

The backend selector and catalog labels come from the product provider catalog
(standard English names). Opening the dialog prefills the endpoint from the provider's
real catalog `base_url`; a legacy built-in provider whose stored URL equals a different
catalog provider's default (the old leaked DeepSeek URL) is repaired to its own official
URL, while genuine custom mirrors are preserved. Switching the backend always replaces
the URL field with the newly selected backend's catalog default, so a previously typed
or inherited endpoint cannot stick across providers. The API-key row and required marker follow the selected
backend's `auth` declaration (hidden for `none` / `aws_iam`), the documentation link
follows its `docs` URL, and switching away from a backend clears its typed key so one
provider's credentials are never submitted to another.
