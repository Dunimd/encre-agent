# `desktop/renderer/src/ui/scrollbar-reveal.ts`

| Field | Value |
|---|---|
| Size | 481 lines |
| Source | [scrollbar-reveal.ts](../../../../desktop/renderer/src/ui/scrollbar-reveal.ts) |

## Purpose

App-wide zero-layout-cost overlay scrollbars. Native scrollbars are width/height 0
(see the Scrollbar block in `styles/130-settings-pages.css`; no `scrollbar-gutter`
reservations anywhere). A single rAF-throttled `mousemove` listener walks up to
`MAX_ANCESTORS` ancestors and picks the nearest scrollable ancestor near the right
(vertical) or bottom (horizontal) edge. For that host, a fixed-position thumb
appended to `<body>` is shown above the container content; it is hidden
(`opacity: 0; pointer-events: none`) otherwise, and supports drag + wheel while
visible. Containers with `scrollbar-width: none` opt out (e.g. `#chat-container`,
`.header-tabs`, `.time-picker-col`, `.summary-panel-body`); elements marked
`data-native-scrollbar` are also skipped because they paint their own native
slim scrollbar (e.g. `.si-review-tree-scroll`).

The thumb is painted on the scroll host's border-box edge, so a scrollable
region that lives inside a padded or max-width-centered card must let the
scroll host span the card's full inner width and keep the horizontal content
inset as padding on the scroller itself; otherwise the visible track floats
inside the card. Connector-auth stage-2 config (`260-connectors.css`) and the
model-selection list (`140-views-automation.css`) follow this contract.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `initScrollbarReveal` | function | `export function initScrollbarReveal(): void {` | PUBLIC |

## INTERNAL — non-exported functions

`canReveal`, `isVerticallyScrollable`, `isHorizontallyScrollable`, `setHost`, `layoutBar`, `refreshBar`, `hideBar`, `showBar`, `findUnderPointer`, `update`, `onThumbPointerDown`, `onThumbPointerMove`, `finishDrag`, `onThumbWheel`, `createThumb`
`layoutBar`, `refreshBar`, `hideBar`, `showBar`, `findUnderPointer`, `update`,
`onThumbPointerDown`, `onThumbPointerMove`, `finishDrag`, `onThumbWheel`, `createThumb`