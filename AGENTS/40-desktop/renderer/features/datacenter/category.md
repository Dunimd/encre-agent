# `desktop/renderer/src/features/datacenter/category.ts`

| Field | Value |
|---|---|
| Size | 120 lines |
| Source | [category.ts](../../../../../desktop/renderer/src/features/datacenter/category.ts) |

## Module glyphs

`moduleIcon()` draws a module row's icon: the pseudo-name `subagent` renders the shared
sub-agent glyph (`ui/primitives.ts::subagentGlyph`), every other name is a lucide icon. The
glyph is the same 15 px mark the sub-agent panel and the delegation strips draw, so a
delegated run looks identical everywhere it appears.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `CategoryPageOptions` | interface | `export interface CategoryPageOptions {` | PUBLIC |
| `CategoryPage` | class | `export class CategoryPage {` | PUBLIC |
