/**
 * Content geometry helpers for overlays that float over transcript content
 * (status line, future content-anchored chrome).
 *
 * Single contract: a content anchor is derived from **layout geometry** of the
 * last visible content line — never from paint state or decorative chrome.
 * Hover-revealed controls toggle `visibility`, `opacity`, transforms and icon
 * swaps all the time (`.ai-time`, `.assistant-actions`, strip chevrons, branch
 * switcher, code copy buttons). Treating any of those as content either moved
 * the anchor between two bottoms while the pointer rested over a turn, or let
 * a hidden action label become the "last line". Both classes of bug are
 * prevented here once, for every caller:
 *
 *  - text inside UI chrome (`CONTENT_CHROME_SELECTOR`) is ignored outright;
 *  - `display: none` subtrees are ignored;
 *  - every line box is clipped against EVERY `overflow` ancestor's box, and a
 *    line counts only when it paints inside those visible boxes (folded card
 *    bodies at `height: 0; overflow: hidden` and scrolled-out lines inside a
 *    capped `max-height` body are therefore never chosen). We measure per-line
 *    rects (`getClientRects`), never a whole text node's union rect: a long
 *    `.thought-body` text node's union bottom is the bottom of its LAST line
 *    (potentially 1000px below the visible 600px viewport), which used to push
 *    `.chat-status-bar`'s `translateY` way below the strip, stretch
 *    `#chat-container.scrollHeight` into a huge blank tail, and strand the
 *    transcript above a void with the scroll-to-bottom button showing.
 */

/** Chrome that sits inside content blocks but is not transcript content. */
const CONTENT_CHROME_SELECTOR = [
  ".ai-header",
  ".assistant-actions",
  ".user-actions",
  ".msg-actions",
  ".icon-wrap",
  ".open-btn",
  ".branch-switcher",
  ".file-view-btn",
  "button",
  "[aria-hidden='true']",
].join(", ");

/** Maximum candidate text nodes examined per measurement — keeps a huge
 *  streaming markdown block O(1)-ish instead of walking thousands of nodes. */
const MAX_TEXT_CANDIDATES = 64;

/** Returns the visible bottom (viewport Y) of `lineRect` inside `start` and its
 *  ancestors up to and including `root`, or null when the line is not painted
 *  inside those clipping boxes. */
function visibleLineBottom(lineRect: DOMRect, start: HTMLElement | null, root: HTMLElement): number | null {
  let visTop = lineRect.top;
  let visBottom = lineRect.bottom;
  let el = start;
  while (el) {
    const cs = getComputedStyle(el);
    if (cs.display === "none") return null;
    if (cs.overflowY !== "visible" || cs.overflowX !== "visible") {
      const box = el.getBoundingClientRect();
      if (box.width <= 0 || box.height <= 0) return null;
      if (box.top > visTop) visTop = box.top;
      if (box.bottom < visBottom) visBottom = box.bottom;
      if (box.left > lineRect.right || box.right < lineRect.left) return null;
      if (visBottom <= visTop + 0.5) return null;
    }
    if (el === root) break;
    el = el.parentElement;
  }
  return Math.min(lineRect.bottom, visBottom);
}

function findLastVisibleLineBottom(
  node: Node,
  root: HTMLElement,
  budget: { count: number },
): number | null {
  if (budget.count <= 0) return null;
  if (node.nodeType === Node.ELEMENT_NODE) {
    const el = node as HTMLElement;
    if (el.matches(CONTENT_CHROME_SELECTOR)) return null;
    if (getComputedStyle(el).display === "none") return null;
    for (let i = el.childNodes.length - 1; i >= 0; i--) {
      const found = findLastVisibleLineBottom(el.childNodes[i], root, budget);
      if (found !== null || budget.count <= 0) return found;
    }
    return null;
  }
  if (node.nodeType !== Node.TEXT_NODE) return null;
  if (!node.nodeValue || !node.nodeValue.trim()) return null;
  budget.count--;
  const range = document.createRange();
  range.selectNodeContents(node);
  const rects = Array.from(range.getClientRects()).filter((r) => r.width > 0 && r.height > 0);
  // Walk line boxes bottom-up: the last line may be scrolled out of a capped
  // `.strip-body` while an earlier line is still inside its visible viewport.
  for (let i = rects.length - 1; i >= 0; i--) {
    const bottom = visibleLineBottom(rects[i], node.parentElement, root);
    if (bottom !== null) return bottom;
  }
  return null;
}

/**
 * Viewport-relative bottom of the last non-empty, layout-visible content line
 * inside `root`, or null when the block paints no measurable content text
 * (images, cards, header-only turn, or only folded/scrolled-out bodies).
 */
export function lastContentLineBottom(root: HTMLElement): number | null {
  return findLastVisibleLineBottom(root, root, { count: MAX_TEXT_CANDIDATES });
}

/**
 * Y, in `container`'s content coordinates, of the last rendered content line
 * inside `content` (e.g. the transcript `#message-list`), clamped to the
 * content's own content-box bottom.
 *
 * Deliberately not `content.scrollHeight` (a `flex: 1` short list stretches to
 * the pane height and marks the empty tail) and not the last block's BOX bottom
 * (assistant blocks carry bottom padding + trailing margins). The clamp to
 * `content`'s content-box bottom guarantees an absolutely positioned overlay
 * placed below this anchor always sits inside the list's bottom padding and
 * can never enlarge `container.scrollHeight` with phantom blank space.
 */
export function contentBottomInScroll(content: HTMLElement, container: HTMLElement): number {
  let last = content.lastElementChild as HTMLElement | null;
  // Trailing zero-height nodes (hidden action rows) never mark the bottom.
  while (last && last.offsetHeight === 0) {
    last = last.previousElementSibling as HTMLElement | null;
  }
  const cRect = container.getBoundingClientRect();
  const contentRect = content.getBoundingClientRect();
  const padBottom = parseFloat(getComputedStyle(content).paddingBottom) || 0;
  const contentBoxBottom = Math.max(
    0,
    contentRect.bottom - cRect.top + container.scrollTop - padBottom,
  );
  let measured: number;
  if (!last) {
    measured = contentBoxBottom;
  } else {
    const lineBottom = lastContentLineBottom(last);
    measured = lineBottom !== null
      ? lineBottom - cRect.top + container.scrollTop
      : last.getBoundingClientRect().bottom - cRect.top + container.scrollTop;
  }
  return Math.max(0, Math.min(measured, contentBoxBottom));
}
