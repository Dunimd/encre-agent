# `desktop/renderer/src/settings/model-panels.ts`

| Field | Value |
|---|---|
| Size | 340 lines |
| Source | [model-panels.ts](../../../../desktop/renderer/src/settings/model-panels.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderModelImpl` | function | `export function renderModelImpl(this: any): void {` | PUBLIC |
| `connectorHeaderHtml` | function | `export function connectorHeaderHtml(mode: "im" | "mcp"): string {` | PUBLIC |
| `ConnectorCardOptions` | interface | `export interface ConnectorCardOptions {` | PUBLIC |
| `connectorCardHtml` | function | `export function connectorCardHtml(opts: ConnectorCardOptions): string {` | PUBLIC |
| `renderGatewayImpl` | function | `export function renderGatewayImpl(this: any): void {` | PUBLIC |

`connectorHeaderHtml(mode)` is the single Connector heading shared by the IM and MCP
modes: the unified `CONNECTOR_ICON` (`connector`) + localized Connector title on the
left and the `.seg` IM/MCP switcher (`[data-connector-mode]`, text labels only — no
IM/MCP icons) on the right. In MCP mode only, a plus button (`#btn-goto-create-mcp`,
still adding an MCP server) sits in the header action group immediately to the left
of the switcher; IM mode renders no plus button. `connectorCardHtml(opts)` is the one
shared connector card shell used by both the IM adapter list and the MCP server list:
direct leading icon (platform img for IM, unified connector SVG for MCP; no background
tile), name + status dot, and trailing controls; the card has no description line and
is a border-only row with `background: transparent` (covered only by hover/focus states, no Fluent material fill).
The card keeps its resting border but draws no hover/focus border highlight. `renderGatewayImpl` dispatches to `renderMcpList()`
when `gatewayMode === "mcp"`; the IM mode renders the adapter cards in `.connector-list`
under the `"im"` header. A connection error is surfaced only through the status dot's
`aria-label`/`data-tooltip` (masked in demo mode); the stale `adapterDesc*` locale keys
were removed with the description line.

Provider labels in model panels use the shared `isCustomProviderBackend()` helper, so
configured `anthropic_compatible` / `google_compatible` providers display their
user-defined name instead of the generic catalog label.
