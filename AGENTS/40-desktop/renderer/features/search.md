# `desktop/renderer/src/features/search.ts`

| Field | Value |
|---|---|
| Size | 1290 lines |
| Source | [search.ts](../../../../desktop/renderer/src/features/search.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `commandActions` | const | `export const commandActions: Record<string, () => void> = {};` | PUBLIC |
| `SETTINGS_NAV_ITEMS` | const | `export const SETTINGS_NAV_ITEMS: { panel: string; nameEn: string; nameZh: string }[] = [` | PUBLIC |
| `invalidateSearchIndex` | function | `export function invalidateSearchIndex(): void {` | PUBLIC |
| `SEARCH_FILTER_META` | const | `export const SEARCH_FILTER_META: { key: SearchFilterKey; zh: string; en: string }[] = [` | PUBLIC |
| `buildWorkspaceFileIndex` | function | `export async function buildWorkspaceFileIndex(): Promise<void> {` | PUBLIC |
| `runLocalSearch` | function | `export function runLocalSearch(q: string, filter: SearchFilter): SearchResultEntry[] {` | PUBLIC |
| `searchSettingsNavItems` | function | `export function searchSettingsNavItems(q: string): { panel: string; nameEn: string; nameZh: string }[] {` | PUBLIC |
| `searchSeqCounter` | let | `export let searchSeqCounter = 0;` | PUBLIC |
| `nextSearchSeq` | function | `export function nextSearchSeq(): number {` | PUBLIC |
| `Search` | class | `export class Search {` | PUBLIC |

## INTERNAL — non-exported functions

`cjkTokenize`, `dataSourceSignature`, `getIndex`, `haystackOf`, `toEntry`, `isKnownLucideIcon`, `filterKeyOf`, `norm`, `walkWorkspace`

## Plugin-only rules/contributions (sync)

- `project_rule` search kind/filter/result handling removed; `global_rule` now searches plugin-contributed rules.
- Skill and sub-agent search entries and the index signature come from `pluginSkillsCatalog` / `pluginAgentsCatalog`, so Search matches the same plugin-gated rows as Settings and the More menu.
- The standalone MCP settings page is gone: `SETTINGS_NAV_ITEMS` and `APP_ACTION_LABELS` / `ACTION_TO_NAV_PANEL` no longer expose an `mcp` destination or `mcp-servers` action. Configured MCP server entries remain searchable as `mcp_server`; activating one dispatches `open-settings-panel` with `{ panel: "gateway", connectorMode: "mcp" }` so Settings opens the Connector panel's MCP mode.
