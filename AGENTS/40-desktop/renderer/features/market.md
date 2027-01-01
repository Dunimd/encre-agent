# `desktop/renderer/src/features/market.ts`

| Field | Value |
|---|---|
| Size | 2467 lines |
| Source | [market.ts](../../../../desktop/renderer/src/features/market.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `MarketMode` | type | `export type MarketMode = "remote" \| "installed";` | PUBLIC |
| `MarketOptions` | interface | `export interface MarketOptions {` | PUBLIC |
| `Market` | class | `export class Market {` | PUBLIC |

`Market.close(immediate = false)` flips `isOpen` immediately; `immediate: true` hides `#market-view` synchronously (and force-hides a market that was still fading out from a previous close) when another view takes the content slot.

## INTERNAL — non-exported functions

`resolveSkillPath`, `permMeta`, `grantMeta`, `groupOf`, `itemIconHtml`, `vcmp`, `permIconHtml`, `canonicalResourceKey`, `normalizeProvides`, `normalizeConnectors`

Entries whose local `PluginStateEntry` carries `hidden: true` are dropped from
`items()` (both the local snapshot and the central index), so internal plugins
such as the builtin memory graph never appear in 核心插件, 已安装, search or the
detail view. The flag only reaches this filter because `stream.ts` includes
`hidden` in the `encre-plugin-states` dedupe signature; without it the
authoritative snapshot after the cached replay would be dropped as a duplicate
and the cached copy (which predates the flag) would keep the plugin visible.

The merged catalogue, name lookup, normalized search text and the current
mode's base list are cached together and invalidated only when either data
plane changes. Skill-detail requests are tracked while in flight so repeated
renders cannot issue the same request again.

The store front's "Add plugin" button hands over to settings' Plugins panel
(`__encreOpenSettings("plugins")` then `__encreOpenAddPlugin()`), the same
hand-off as "Installed"; the embedded settings copy shows its own "Add plugin"
button (`openAddPanel` is public for that hand-off). `openAddPanel` delegates
to the shared add-plugin editor in `features/plugin_add.ts` (see
[plugin_add.md](plugin_add.md)) with `panelKey: "plugins"` when embedded, and
re-renders the list on close.

`docsOf(item)` resolves a plugin's official docs URL from the manifest
`docs` field or, for connector packages, the matching gateway adapter's
`ui.docs`; QR-scan connectors (`ui.qr`) resolve to empty and show no docs link.
Only the configuration/auth surfaces use it (plugin-auth card and install
auth card); the plugin detail header and breadcrumb show no docs link.

Market-opened connector/CLI auth cards mount inside `this.body` (`host`), so
repainting a different plugin detail replaces the overlay together with the
page; their `ephemeral` scope registration still handles panel/view switch
cleanup through the shared scope system, with no bespoke close calls in market
navigation methods.

The skill reader and system-settings editor register with the scope host:
embedded in settings → Plugins they use the shared
`registerPanelEditorSurface` helper (`panel` scope keyed to `"plugins"`,
`mode: "self"`, `restore: true`, `.panel-editor-off` shelving on panel hops,
restored on return), and `ephemeral` on the standalone view.
`closeSkillReader` unregisters before removing the node.

The discover hero (`renderHero`) is a full-bleed themed band: flush with the
top bar and both edges, no frame, fading into the list at the bottom. Its
single backdrop picture (`market-hero-backdrop`, built by
[`renderMarketHeroBackdrop()`](market-hero-art.md)) is a shared static inline
SVG: a rotated checkerboard of generic hollow (`is-line`) and solid
(`is-fill`) cells drawn as a 5×5 dot matrix, with no concrete plugin icons or
glyph row. The same composition is used by all four plugin-kind shelves
(Skills, Connectors, Tools, Core) and repaints automatically for ink / song /
indigo / zhu in light and dark modes via `currentColor` + CSS opacity.

## Author and co-creators

The detail header renders the first author (`author`) by default via `authorHtml`; co-creators (`co_authors`, second author onwards) are appended by `coAuthorsHtml` after the localized `market.coCreators` label ("共创者" / "Co-creators"). Both the installed snapshot (`PluginStateEntry.co_authors`) and the central catalogue (`MarketCatalogEntry.co_authors`) feed `MarketItem.coAuthors`; the installed copy wins and the index only fills a blank list.

## Built-in plugin filtering (sync)

- `items()` hides every entry whose state has `hidden: true` or whose `tier` / `source` is `mandatory` (all harness built-ins: file read/write/edit, terminal, web search, manage, plugin API, memory), including same-named central-catalogue rows. Built-ins never appear under Discover, Installed or Core; only uninstallable official packages and third-party plugins do.


## Incremental A→Z fill

The plugin list renders every plugin_changed snapshot as it arrives (coalesced streaming from discovery) and sorts strictly A→Z by package name, with no install/update-state reordering. The plugin-system settings button is only rendered in the settings-embedded shelf, never on the standalone market.

## In-place incremental grid updates

After the list shell is painted, renderList() calls patchGrid() to diff cards by data-market-card: existing nodes keep hover/focus/scroll, new cards are inserted at their A→Z slot ONE per paint tick (95ms scheduleNextInsert cadence; layout reserves the slot immediately, surviving siblings FLIP into place via animateListReflow() in core/motion.ts using --motion-enter (baseline uses transform-independent offsetLeft/offsetTop so in-flight slides never restart positions), and the new card slides in through the shared .ea-list-enter / ea-motion-travel keyframe in 220-motion.css; the empty-shelf shell is painted first so the first streaming batch also cascades instead of dumping all cards at once), only cards whose cardSignature() changed are rebuilt, and renderCats() skips rewriting identical category markup. Only cards never shown before (shownCards set) get the slide-in; already painted cards appear directly when returning from a detail or switching shelves, and the insert timer is paused while a detail page is open. Tag chips are computed from the active shelf only and reset tagFilter on category switch. Full innerHTML swaps happen only on view/category/search transitions.
enderList() calls patchGrid() to diff cards by data-market-card: existing nodes keep hover/focus/scroll, new cards are inserted at their A→Z slot with a one-shot 180ms market-card-enter fade/rise, only cards whose cardSignature() changed are rebuilt, and 
enderCats() skips rewriting identical category markup. Full innerHTML swaps happen only on view/category/search transitions.

## Tool surface in the package detail (sync)

Every package's detail page renders the `tools` section (store and embedded settings alike) —
it is no longer hidden for `ea-tool-*` packages. A CLI-driven tool package ships only
`SKILL.md` instructions; the executables it drives ARE its tools, so the registry snapshot
exposes `requires_bins` and `bin_status` (see `AGENTS/20-harness/plugins/bootstrap.md`) and
`MarketItem.requiresBins` / `MarketItem.binStatus` render CLI status on the tool
section. A `requiresBins` entry whose name matches a callable tool is merged into
that tool row (same icon/title, state dot in the far-right slot, `market-cli-row`
padding) instead of producing a duplicate row; only non-matching executables get a
standalone `cliOffer(a, name)` row. The package's own `pluginIconHtml` icon replaces
the terminal glyph, the title is the executable name with no description line, and
the far-right slot holds only the state dot (green `--success` when resolved, red
`--error` when missing). The probed version is not printed inline: it rides the
dot's `data-tooltip` (CLI name + version, or `pluginAuth.cliMissing` when missing).
Callable tool rows keep `toolOffer` / `settingRow`. The obsolete
`market.cliAutoInstall` / `market.cliManualInstall` locale keys are removed.

## Unified contribution sections (sync)

`Market.providesSections(item, embedded, centralSkillDesc)` is the single renderer for
both the store detail page and the settings-embedded plugin page, replacing the two
parallel section lists that used to live in `renderDetail()`. On the embedded page it
prepends `authSection(a)` when the installed snapshot declares `auth` (with its masked
`auth_status`): one capability row showing only the icon + title, a hover-only status dot
(`market-auth-dot`, green when `authenticated`; its `data-tooltip` carries
`Signed in · account` / `configured` / `signedOut` / error / delegated), and the shared
corner `arrow-up-right` `.btn-icon` (`data-action="plugin-auth"`, tooltip `Login` or
`Manage`) — no description line and no text button. Delegated auth renders the dot only.
Clicking the arrow calls `openPluginAuthCard()` from `features/plugin_auth.ts`, which
opens the shared connector-auth card in single-page mode. It renders every surface
the package declares, in one order: skills (`skillOffer` ↗ SKILL.md reader; every skill row always renders the corner arrow and `openSkillReader` requests `get_skill_detail` on demand while the reader shows the loading state until the reply lands; store adds
`skillFileOffers`), tools + CLI executables (`cliOffer` / `toolOffer` / non-toggling
`settingRow`), connectors (unified `provides.connectors` descriptors, split by subtype:
`kind: "im"` → `gatewayOffer` / `settingRow(..., "connector", ...)`; `kind: "mcp"` →
`mcpOffer` / `settingRow(..., "mcp", s, true, mcpConfigBtn)`), then sub-agents, rules,
hooks, model backends, context providers, UI providers and memory stores (`provideRow`,
switches kind `agent|rule|hook|backend|context|ui_provider|memory` in settings, display
cards in the store), then permission layers (`surface` tokens, `resource`, `ui` grants).
`MarketItem.connectorRefs` holds the normalized `ConnectorDescriptor[]`; `normalizeProvides`
keeps the other surfaces as string lists. `settingRow` takes an optional trailing HTML slot
used for the MCP corner arrow (and the merged CLI state dot) plus an optional extra row
class (`market-cli-row` for merged CLI-backed tools). Permission metadata (`PERM_META`, `GRANT_LABELS`,
`permMeta`, `grantMeta`, `canonicalResourceKey`, `isResourceToken`,
`permIconHtml`) now lives in `ui/plugin_permissions.ts` so connector previews
share the exact same names/icons/locale keys; `market.ts` imports them from
there.

MCP rows carry `data-action="open-mcp"` (`mcpConfigBtn`), which calls the window hook
`__encreOpenMcpServer(name)` (registered in `app.ts` next to `__encreOpenSettings` →
`Settings.openMcpServerConfig(name)` → `setConnectorMode("mcp")` + `switchPanel("gateway")` + `_renderMcpImportDialog(idx)`).
Locale keys added across all 11 packs: `market.surfaceConnectors`, `surfaceMcp` (now
MCP servers), `surfaceAgents/Rules/Hooks/Backends/Context/Ui/Memory`,
`permSkillsRegister`, `permConnectorsRegister`, `permRulesRegister`, `configureMcp`.


## Third-party CLI permission rows (live switches)

Packages with `requiresBins` run under the Rust OS sandbox with the effective plugin grants: every permission/resource row in `providesSections` is an interactive switch (no read-only grey state, no `externalPermTip`). `MarketItem.options` / `Market.items()` seeds `configureState` from the state snapshot (`enabled !== false`) without overriding optimistic local edits. `skills:register` stays hidden from the visible permission list (internal registration token for the Skills section). Resource switches are persisted through `plugin_configure`; `resource/process_spawn` off refuses CLI launches, and other resource switches narrow the sandbox grants.

