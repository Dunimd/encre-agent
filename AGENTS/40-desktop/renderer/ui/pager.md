# `desktop/renderer/src/ui/pager.ts`

| Field | Value |
|---|---|
| Size | 57 lines |
| Source | [pager.ts](../../../../desktop/renderer/src/ui/pager.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PAGE_SIZE` | const | `export const PAGE_SIZE = 50;` | PUBLIC |
| `pagerPages` | function | `export function pagerPages(total: number, size: number = PAGE_SIZE): number {` | PUBLIC |
| `pagerHtml` | function | `export function pagerHtml(page: number, pages: number): string {` | PUBLIC |

## Purpose

The single data-center pagination contract: every data-center list renders at most
`PAGE_SIZE` (50) entries per page and switches pages instead of extending the page.
`pagerPages(total, size)` returns the page count (minimum 1). `pagerHtml(page, pages)`
renders `.dc-pager` — previous button (`data-page="prev"`), `datacenter.page` label,
next button (`data-page="next"`, tooltips `datacenter.prevPage` / `nextPage`) — and
returns `""` for a single page. Callers own the current page, listen for `[data-page]`
clicks, clamp to the page count, slice their rows, and re-render.

Consumers: `features/datacenter/module.ts` (record tables, session/workspace lists,
automation/sub-agent records and the workspace drill-in), `ui/log_view.ts` (paged mode
when `pageSize` is passed; the data center passes `PAGE_SIZE`, Settings logs keeps the
windowed scroll view) and `features/datacenter/trace.ts` (event stream list).
