# `desktop/renderer/src/ui/connector_auth.ts`

| Field | Value |
|---|---|
| Size | 422 lines |
| Source | [connector_auth.ts](../../../../desktop/renderer/src/ui/connector_auth.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ConnectorAuthPermission` | interface | `export interface ConnectorAuthPermission {` | PUBLIC |
| `ConnectorAuthField` | interface | `export interface ConnectorAuthField {` | PUBLIC |
| `ConnectorAuthConfigStage` | interface | `export interface ConnectorAuthConfigStage {` | PUBLIC |
| `ConnectorAuthSpec` | interface | `export interface ConnectorAuthSpec {` | PUBLIC |
| `openConnectorAuth` | function | `export function openConnectorAuth(spec: ConnectorAuthSpec): { close: () => void; dismiss: () => void } {` | PUBLIC |

## Notes

- The entry preview renders the connector icon pair, headline, centered
  permission heading (`connector.permsLabel`, with the connector name), then
  every non-default permission as a centered icon-only item, the CTA and the
  privacy footer. Hovering or focusing an icon reveals a centered single-line
  tooltip with its permission name. The old preview description paragraph,
  desc/descKey fields, three-row cap and `ConnectorAuthUiSpec` /
  `DEFAULT_PERMISSIONS` exports remain removed.
- Permission rows come from caller-supplied `ConnectorAuthPermission` items
  resolved through the shared `ui/plugin_permissions.ts` vocabulary, so their
  names and icons always match the plugin manager.
- Both icon tiles (connector and app mark) render directly with no background
  tile or border.
- Stage 2 hides the entry icon pair and headline and can run as a two-page
  wizard through `ConnectorAuthConfigStage.secondPage`: a centered,
  non-interactive stepper header (`connector.stepConfig` /
  `connector.stepModelPool`) reflects progress without a page counter or
  click-to-jump; page 1 validates fields through `ui/form_validation.ts` using
  the caller-supplied `ConnectorAuthConfigStage.fieldRules` and shows Cancel +
  Next, page 2 shows Previous + Save, both pages stay mounted, neither can be
  skipped manually, and the config card keeps one fixed height (560px cap) with
  a borderless footer pinned (`connector-auth-card--config`); footer buttons
  (Cancel, Unbind, Previous, Next, Save) share one 40px height, centered label
  and minimum width, optional destructive Unbind stays a low-emphasis red text
  action with the same geometry, and the stepper check state is hydrated
  through Lucide after page switches.
- Save/connect success adds `connector-auth-card--success`, hides the stepper
  and footer, and centers only the green check icon in the remaining card area
  (no success text).
