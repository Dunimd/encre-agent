# `desktop/renderer/src/ui/icon-button.ts`

| Field | Value |
|---|---|
| Size | 100 lines |
| Source | [icon-button.ts](../../../../desktop/renderer/src/ui/icon-button.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `IconButtonOpts` | interface | `export interface IconButtonOpts {` | PUBLIC |
| `iconButton` | function | `export function iconButton(opts: IconButtonOpts = {}): string {` | PUBLIC |
| `docsLinkHtml` | function | `export function docsLinkHtml(` | PUBLIC |

`docsLinkHtml(url, opts)` is the shared external-docs text anchor (`docs-link`
class, localized `settings.viewDocs` label, `target=_blank`); returns empty for
non-http(s) URLs so every card renders docs consistently without a bespoke icon.
