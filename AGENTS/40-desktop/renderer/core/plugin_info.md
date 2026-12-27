# `desktop/renderer/src/core/plugin_info.ts`

| Field | Value |
|---|---|
| Size | 202 lines |
| Source | [plugin_info.ts](../../../../desktop/renderer/src/core/plugin_info.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PLUGIN_STATES_CHANGED` | const | `export const PLUGIN_STATES_CHANGED = "encre-plugin-info-changed";` | PUBLIC |
| `PluginInfo` | interface | `export interface PluginInfo {` | PUBLIC |
| `setPluginInfo` | function | `export function setPluginInfo(entries: Array<Partial<PluginInfo>>, signature?: string): boolean {` | PUBLIC |
| `pluginStates` | function | `export function pluginStates(): PluginStateEntry[] \| null {` | PUBLIC |
| `PluginProvideKind` | type | `export type PluginProvideKind = "connectors" \| "agents" \| "skills" \| "rules";` | PUBLIC |
| `ConnectorKind` | type | `export type ConnectorKind = "im" \| "mcp";` | PUBLIC |
| `mcpServerEditable` | function | `export function mcpServerEditable(name: string): boolean {` | PUBLIC |
| `findPluginByProvide` | function | `export function findPluginByProvide(kind: PluginProvideKind, name: string, connectorKind?: ConnectorKind): string \| null {` | PUBLIC |
| `pluginProviderReady` | function | `export function pluginProviderReady(kind: PluginProvideKind, name: string, connectorKind?: ConnectorKind): boolean {` | PUBLIC |
| `pluginProvides` | function | `export function pluginProvides(kind: PluginProvideKind, name: string, connectorKind?: ConnectorKind): boolean {` | PUBLIC |
| `pluginContributionReady` | function | `export function pluginContributionReady(kind: PluginProvideKind, name: string, connectorKind?: ConnectorKind): boolean {` | PUBLIC |
| `pluginSkillsCatalog` | function | `export function pluginSkillsCatalog(skills: readonly SkillInfo[] \| null \| undefined): SkillInfo[] {` | PUBLIC |
| `pluginAgentsCatalog` | function | `export function pluginAgentsCatalog(agents: readonly SubAgentConfig[] \| null \| undefined): SubAgentConfig[] {` | PUBLIC |
| `pluginInfo` | function | `export function pluginInfo(name: string \| undefined): PluginInfo \| undefined {` | PUBLIC |
| `pluginContact` | function | `export function pluginContact(name: string \| undefined): { kind: string; value: string }[] {` | PUBLIC |

## INTERNAL — non-exported functions

`normalize`, `provideItemName`, `provideNameKey`, `pluginProviders`

`pluginProviderReady(kind, name)` returns `true` when no lifecycle snapshot has
arrived yet or when no plugin declares the name (user-defined entries). When
one or more plugins claim it in `provides[kind]`, at least one must be
installed, enabled and activated — disabled/uninstalled providers never surface
in pickers.

`mcpServerEditable(name)` returns `false` when the MCP server is declared by a
standard plugin package (any `provides.connectors` provider with `kind: "mcp"`
whose tags are not the product-generated standalone `mcp` + `generated` pair).
Such a server is an internal contribution of that plugin and is never listed or
edited as a separate MCP plugin; no provider (legacy manual entry) or a generated
`ea-connector-mcp-*` package stays editable.

`pluginProvides(kind, name)` is the strict counterpart used by surfaces whose
entries exist only as plugin contributions (the composer's More→Skills page):
it returns `false` when no plugin claims `name` in `provides[kind]`, so a
legacy hand-written skill surfaces nowhere. It returns `true` while no
lifecycle snapshot has arrived, leaving the decision to the backend catalogue.

`setPluginInfo(entries, signature)` returns `false` without replacing state or
emitting `PLUGIN_STATES_CHANGED` when the stream signature is unchanged. Without
a signature, replaying the same array reference is also ignored.

## Plugin-only rules/contributions (sync)

- `PluginProvideKind` covers `connectors`, `agents`, `skills`, `rules`; connector contributions are `{kind: "im" | "mcp", name}` descriptors under `provides.connectors`, and the connector gate takes an optional `connectorKind` so IM and MCP subtypes stay distinct (e.g. `pluginContributionReady('connectors', name, 'im')`).
- `pluginContributionReady(kind, name, connectorKind?)` is the single combined gate used by every plugin-backed picker/panel (`provides` claim + installed/enabled/activated provider).
- `pluginSkillsCatalog(skills)` and `pluginAgentsCatalog(agents)` are the single frontend catalogues for Skills and Sub-Agents: they dedupe, filter through `pluginContributionReady`, sort stable, and hide hidden/legacy entries. Settings, More menu, resource chip resolution and Search all consume these helpers instead of re-filtering their own copies.
- `provideItemName` normalises skill contribution names (lowercase, `_` → `-`) before matching, mirroring the skill registry so manifest stems such as `tool_x` match live skill `tool-x`.


## Settled snapshot flag

`setPluginInfo(entries, signature, settled)` records whether the snapshot is final (`plugin_changed` frame with `warmup_complete === true` or `cached === true`); `pluginStatesSettled()` exposes it so the market renders settled data directly without staggered card insertion.
