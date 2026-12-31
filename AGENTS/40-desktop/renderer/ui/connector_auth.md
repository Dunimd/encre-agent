# `desktop/renderer/src/ui/connector_auth.ts`

| Field | Value |
|---|---|
| Size | 548 lines |
| Source | [connector_auth.ts](../../../../desktop/renderer/src/ui/connector_auth.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ConnectorAuthPermission` | interface | `export interface ConnectorAuthPermission {` | PUBLIC |
| `ConnectorAuthField` | interface | `export interface ConnectorAuthField {` | PUBLIC |
| `ConnectorAuthConfigStage` | interface | `export interface ConnectorAuthConfigStage {` | PUBLIC |
| `ConnectorAuthSpec` | interface | `export interface ConnectorAuthSpec {` | PUBLIC |
| `openConnectorAuth` | function | `export function openConnectorAuth(spec: ConnectorAuthSpec): { close: () => void; dismiss: () => void } {` | PUBLIC |
| `setConnectorAuthError` | function | `export function setConnectorAuthError(el: HTMLElement \| null \| undefined, message: string): void {` | PUBLIC |

## Notes

- The entry preview renders the connector icon pair, headline, centered
  permission heading (`connector.permsLabel`, with the connector name), then
  every non-default permission as a centered icon-only item, a full-width CTA
  and the privacy footer. Hovering or focusing an icon reveals a centered single-line
  tooltip with its permission name. The old preview description paragraph,
  desc/descKey fields, three-row cap and `ConnectorAuthUiSpec` /
  `DEFAULT_PERMISSIONS` exports remain removed.
- Permission rows come from caller-supplied `ConnectorAuthPermission` items
  resolved through the shared `ui/plugin_permissions.ts` vocabulary, so their
  names and icons always match the plugin manager.
- Both icon tiles (connector and app mark) render directly with no background
  tile or border. The icon pair — tool icon on the left, flowing link in the
  middle, Encre mark on the right — stays visible and in the same position on
  both preview and config stages, configured or not. The `Connect <name>`
  headline is shown on the preview only; the config/detail stage hides it so
  fields/values sit directly below the icon row.
- `ConnectorAuthSpec.configured` is set only by CLI/plugin-login surfaces: the
  preview keeps the privacy footer slot but swaps its text to
  `connector.configuredHint` (configured + overwrite notice) and changes the CTA
  to `connector.reconfigure`; the config stage shows no configured status line
  at all. Generic connectors do not pass `configured`, so their privacy footer
  is unchanged.
- Stage 2 can run as a two-page wizard through
  `ConnectorAuthConfigStage.secondPage`: a centered, non-interactive stepper
  header (`connector.stepConfig` / `connector.stepModelPool`) reflects progress
  without a page counter or click-to-jump; page 1 validates fields through
  `ui/form_validation.ts` using the caller-supplied
  `ConnectorAuthConfigStage.fieldRules`; both pages stay mounted and neither
  can be skipped manually. The config card keeps one fixed height (560px cap)
  with a borderless footer pinned (`connector-auth-card--config`); the config
  scroll slot spans the card's full inner width and owns the horizontal inset
  as padding so the overlay scrollbar hugs the card edge while the 430px
  content column stays centered. Footer follows the standard dialog pattern:
  dismissive Cancel is anchored far left; Previous / Next / Save are right
  aligned with the primary last in that forward group; Unbind is separated by
  a divider at the far right as a low-emphasis red text action. Footer buttons use the app's compact
  standard-button dimensions (30px height, 13px font, 14px horizontal padding,
  `--radius-sm`; Cancel/Previous/Next share the neutral outlined style, Save is
  the single accent-filled primary action, Unbind stays red text) instead of
  oversized 40px buttons; page switches lock footer clicks
  for 280ms so a rapid double-click on Next cannot fall through onto Save, and
  the stepper check state is hydrated through Lucide after page switches.
- `ConnectorAuthSpec.docsUrl` is NOT shown on the preview stage. When entering
  the config stage it injects the shared `ui/icon-button.ts` `docsLinkHtml` text
  link (`.docs-link`, localized "View docs") at the right edge of the first
  field's `.model-form-label` row, matching the provider API-key link; when that
  field fails validation the error message sits beside the field title while the
  docs link stays pinned to the far right, and save success replaces the slot so
  it disappears with the form. It skips injection when the config HTML already
  carries a `.docs-link` (dynamic plugin-auth method panels inject the same
  shared link on every method switch). QR-scan connectors
  pass no `docsUrl` because the live QR card is self-explanatory.
- The overlay is registered as an `ephemeral` surface in `core/scope.ts` with its
  paint host as parent; view switches close it through the scope system, and
  market-opened cards mount inside the market body so a plugin-detail repaint
  removes the surface with its page instead of needing bespoke close calls.
- `ConnectorAuthSpec.ctaLabel` / `previewError` let callers relabel the single preview CTA and show the shared inline alert on that same default preview surface (used by plugin auth status-load failure with a single Retry CTA).
- Save/connect success adds `connector-auth-card--success`, hides the stepper
  and footer, and centers only the green check icon in the remaining card area
  (no success text).
- `ConnectorAuthConfigStage.onSave` may return `void | boolean | Promise<void | boolean>`:
  sync callers keep the immediate success flash, async callers disable the Save
  button (`is-busy`) until resolution, `false`/rejection keeps the card open and
  shows the message in `.connector-auth-error` (`role="alert"`) above the footer
  as a shared icon + bordered alert box (`setConnectorAuthError`), falling back
  to `connector.saveFailed`. Plugin auth load failures reuse the same helper
  for inline errors. This lets plugin login await
  `plugin_auth_save` without optimistically closing on failure.
- Stage-2 captures a baseline of all controls/model-selection state after mount
  (`serializePanelEditorControls`); Cancel compares the current fingerprint and
  prompts with `connector.unsavedTitle` / `connector.unsavedMessage` before
  discarding changes. Clearing every model-pool option (or switching the pool
  off) counts as a real dirty change and saves as an empty selection.
