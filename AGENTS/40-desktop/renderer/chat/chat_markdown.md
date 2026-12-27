# `desktop/renderer/src/chat/chat_markdown.ts`

| Field | Value |
|---|---|
| Size | 688 lines |
| Source | [chat_markdown.ts](../../../../desktop/renderer/src/chat/chat_markdown.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `slugifyHeading` | function | `export function slugifyHeading(text: string): string {` | PUBLIC |
| `renderMarkdown` | function | `export function renderMarkdown(text: string): string {` | PUBLIC |
| `scrollToMarkdownAnchor` | function | `export function scrollToMarkdownAnchor(container: HTMLElement, anchor: string): boolean {` | PUBLIC |
| `MarkdownLinkHandlers` | interface | `export interface MarkdownLinkHandlers {` | PUBLIC |
| `handleCodeCopyClick` | function | `export function handleCodeCopyClick(e: MouseEvent): boolean {` | PUBLIC |
| `handleMarkdownContentClick` | function | `export function handleMarkdownContentClick(` | PUBLIC |
| `normalizeMarkdownWinPaths` | function | `export function normalizeMarkdownWinPaths(text: string): string {` | PUBLIC |

## INTERNAL — non-exported functions

`resolveFenceLang`, `safeDecode`, `resolveWorkspacePath`, `openInAppFileViewer`, `decodeRefEntities`, `parseRefAttrs`, `parseRefFragment`, `refBlockRule`, `refInlineRule`, `inferRefType`, `defaultRefLabel`, `renderRefChip`, `renderMathHtml`

## Math (LaTeX)

Models write formulas as `$…$` / `$$…$$` (occasionally the LaTeX `\(…\)` / `\[…\]` pair), so the instance carries its own math rules instead of a `markdown-it-katex` dependency:

| Rule | Kind | Delimiters | Output |
|---|---|---|---|
| `math_block` | block, before `fence`, `alt: paragraph/reference/blockquote/list` | `$$ … $$`, `\[ … \]`, delimiters on one line or spanning several | `<div class="math-block">` |
| `math_inline` | inline, before `escape` | `$ … $`, `\( … \)`, and mid-sentence `$$ … $$` | `<span class="math-inline">` / `<span class="math-inline math-block--inline">` for the display form |

Both render through `renderMathHtml(tex, displayMode)` → `katex.renderToString({ throwOnError: false, strict: "ignore", trust: false, output: "htmlAndMathml" })`, memoised in `mathCache` (500 entries, cleared when full) because the streaming re-parse re-runs the renderer every ~90 ms. A formula KaTeX rejects stays visible as its source in `.katex-error` (no exception escapes; the renderer also logs it). The `$` form keeps the currency guards — no space just inside the delimiters, no digit immediately after the closing `$` — so `$5 到 $10` stays prose, and math inside fenced code or after `\$` is never touched.

Styling lives with the code-block rules in `styles.css`: `.math-inline .katex` (1.02em), and `.math-block` / `.math-block--inline` (padded, rounded, `overflow-x: auto` so a wide equation scrolls instead of stretching the bubble), `.math-error`. KaTeX itself ships as `renderer/katex.css` + `renderer/katex-fonts/*.woff2`, copied from `node_modules/katex/dist` by `desktop/build.js` with `url(fonts/…)` rewritten to `url(katex-fonts/…)` (the `renderer/fonts/**` tree is excluded from the packaged app).

## Firmiana code blocks

Firmiana is an ordinary conversation: its fenced code blocks keep the copy button.

## Reference chips

A MarkdownIt inline rule (`encre_ref`, registered before `html_inline`) turns the model's single `<ref type target label />` tag into a clickable chip on every surface that calls `renderMarkdown`. A companion block rule (`encre_ref_block`, before `html_block`) handles a tag alone on its line — otherwise markdown-it captures it as raw HTML, visibly so at the start of a list item. The tag is a user-facing hyperlink, not a tool call. `type` is open-ended (`file`, `dir`, `image`, `url`, …); unknown kinds fall back to the neutral link style. Files, images, and unknown local targets route to `onOpenFile` with the optional `data-ref-line` and otherwise fall back to `openInAppFileViewer` (the content sidebar's in-app file viewer); directories are revealed through `electronAPI.openFolder` after `resolveWorkspacePath`; `http(s)`/`mailto` targets always go through `openRoutedLink`, the single link funnel that honors the user's `default_link_behavior` setting. `MarkdownLinkHandlers` therefore only carries `onOpenFile`. `openInAppFileViewer` also accepts scheme-qualified links (`file:///…`, `local:///…`). Unsafe schemes render as plain text.
