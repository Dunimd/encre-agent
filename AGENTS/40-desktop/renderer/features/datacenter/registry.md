# `desktop/renderer/src/features/datacenter/registry.ts`

| Field | Value |
|---|---|
| Size | 250 lines |
| Source | [registry.ts](../../../../../desktop/renderer/src/features/datacenter/registry.ts) |

## Module tables and icons

`SESSION_COLUMNS` is the shared channel column of the two conversation modules.
`SUBAGENT_COLUMNS` (task / messages / turns / updated) and `AUTOHISTORY_COLUMNS`
(task / state / result / started) give the two record modules a real table; automation
history also sets `filter: "name"`, so the page's dropdown becomes the automation panel's
"all tasks" picker. The logs category keeps only the four real backend modules
(`runlog`, `events`, `telemetry`, `audit`); `EVENT_COLUMNS`, `TELEMETRY_COLUMNS` and
`AUDIT_COLUMNS` feed their readers (session ledgers, cumulative per-model usage, and the
audit JSONL stream), and `runlog` stays on the shared `ui/log_view.ts` view.

Icons are lucide names, with one deliberate exception: `subagents` uses the pseudo-name
`subagent`, which `category.ts` draws as the shared sub-agent glyph
(`ui/primitives.ts::subagentGlyph`) instead of a lucide lookup. `workspaces` uses `monitor`,
the glyph the workspace manager itself draws.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `CATEGORIES` | const | `export const CATEGORIES: CategoryDef[] = [` | PUBLIC |
| `categoryById` | const | `export const categoryById = (id: string): CategoryDef \| undefined =>` | PUBLIC |
| `MODULES` | const | `export const MODULES: Record<string, ModuleMeta> = {` | PUBLIC |
