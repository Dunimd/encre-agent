# `desktop/renderer/src/ui/content-layout.ts`

| Field | Value |
|---|---|
| Size | 145 lines |
| Source | [content-layout.ts](../../../../desktop/renderer/src/ui/content-layout.ts) |

## Purpose

Canonical geometry contract for overlays anchored to rendered content (chat status
line and any future content-anchored chrome). Anchors are derived from the **layout
geometry** of the last real content line, never from paint state or decorative
chrome.

- `CONTENT_CHROME_SELECTOR` (internal) excludes header/time, action rows, icon
  wrappers, copy buttons, branch switchers and buttons from content measurement.
- `visibleLineBottom` (internal) intersects a single line-box rect against every
  `overflow` ancestor's box up to `root` and returns `min(line.bottom, clipBottom)`
  (or null if clipped out or horizontally outside). Only layout clipping
  (`display: none`, `overflow` bounds) hides a line; paint-only states
  (`visibility: hidden`, `opacity: 0`) are ignored because hover toggles them.
- `findLastVisibleLineBottom` (internal, bounded to 64 text candidates) walks the
  DOM backwards and inspects per-line rects from `Range.getClientRects()` (never a
  whole text node's union rect, whose bottom is the LAST line of a long scrolled
  `.thought-body` and can sit ~1000px below its visible 600px window — which
  previously pushed `.chat-status-bar` down via `translateY` and inflated
  `#chat-container.scrollHeight` into a huge blank tail).
- `lastContentLineBottom(root)` returns the viewport-relative bottom of the last
  non-empty visible content line.
- `contentBottomInScroll(content, container)` returns that bottom in `container`
  content coordinates (falling back to the last laid-out block box), clamped to
  `content`'s content-box bottom (`border-bottom - padding-bottom`) so an overlay
  anchored below it always sits inside `content`'s bottom padding and can never
  enlarge `container.scrollHeight` with phantom blank space.

Hover contract for content surfaces: hover must stay paint-only on the hit target
(color/background/border/shadow/opacity or reveal inside a reserved fixed slot).
Do not translate a hovered control itself (`translateY(-1px)` makes edge pointers
lose `:hover` and flicker), and do not let hover toggle anything a content anchor
measurement reads — `content-layout.ts` ignores all paint-only states so those
toggles cannot move anchored overlays.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `lastContentLineBottom` | function | `export function lastContentLineBottom(root: HTMLElement): number \| null` | PUBLIC |
| `contentBottomInScroll` | function | `export function contentBottomInScroll(content: HTMLElement, container: HTMLElement): number` | PUBLIC |

## INTERNAL — non-exported functions

`visibleLineBottom`, `findLastVisibleLineBottom`