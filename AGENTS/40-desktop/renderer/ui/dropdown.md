# `desktop/renderer/src/ui/dropdown.ts`

| Field | Value |
|---|---|
| Size | 429 lines |
| Source | [dropdown.ts](../../../../desktop/renderer/src/ui/dropdown.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DropdownOption` | interface | `export interface DropdownOption {` | PUBLIC |
| `DropdownVariant` | type | `export type DropdownVariant = "default" \| "input-selector" \| "ribbon";` | PUBLIC |
| `renderDropdownImpl` | function | `export function renderDropdownImpl(this: any, id: string, options: DropdownOption[], currentId: string, onChange: (val: string) => void, data?: Record<string, string>, variant: DropdownVariant = "default"): string {` | PUBLIC |
| `placeDropdown` | function | `export function placeDropdown(dropdown: HTMLElement, trigger: HTMLElement): void {` | PUBLIC |
| `bindDropdownImpl` | function | `export function bindDropdownImpl(this: any, id: string, onChange: (val: string) => void, root?: ParentNode): void {` | PUBLIC |

## INTERNAL — non-exported functions

`optionContentHtml`, `triggerClass`, `openMenu`, `closeMenu`, `closeAllMenus`, `bindOutsideClickClose`, `paintBand`, `findTrigger`, `placeOpenMenu`, `scheduleReplaceOpenMenus`, `installAutoPlacement`

`renderDropdownImpl` accepts a `variant` (`"default"` | `"input-selector"` | `"ribbon"`): the `"input-selector"` variant renders `settings-dropdown-trigger input-selector`, adds `input-selector-label` to the trigger span, and omits the chevron. The `"ribbon"` variant renders `settings-dropdown-trigger ribbon` for compact Office ribbon toolbar controls (same markup, binding, placement and Fluent Acrylic menu; the Office CSS only sizes the trigger). Their styles live in one block (`120-settings-controls.css`, plus the `.si-office-rdd` sizing hook in `180-editor-review.css`); callers must not patch the trigger after render or style a container for it.

Every dropdown surface shares one capacity cap: `--dd-cap-h` (`8 * 34px + 8px` = 280px, mirrored by `DROPDOWN_MAX_H` / `capDropdownHeight` in `ui/context-menu.ts`). `placeDropdown` measures the natural height after applying that cap and writes `--dd-max-h = min(cap, available band)` so long menus scroll instead of showing every item; all dropdown families (`.settings-dropdown`, `.mention-dropdown`, `.tab-add-dropdown`, `.encre-menu-dropdown`, automation/history/browser flyouts, model-picker list/subpages, time-picker columns) consume the same variables. `paintBand` skips clipping ancestors when the menu's computed `position` is `fixed` (e.g. the Office ribbon dropdowns), using the window as the band.

The optional `root` lets a caller bind a detached dropdown before mounting it (id lookup scoped to `root` first, then `document`); the Office ribbon uses it when building controls inside a detached holder, otherwise the trigger/item listeners would never attach.

Every option (and the closed trigger) is rendered by `optionContentHtml`: optional icon, `.settings-dropdown-item-label` (left, always shown at its full natural width — never ellipsized), and optional `.settings-dropdown-item-hint` (right-aligned, dimmed, capped and ellipsized; `bindDropdownImpl` rebuilds the same shape when a selection is made). Only the secondary hint truncates. `DropdownOption.iconHtml` is an optional trusted inline glyph rendered as `.settings-dropdown-item-glyph` (used by the Office compact ribbon group menus for lucide icons). Hint-bearing menus cap at 420px (`120-settings-controls.css`); hint width caps at `min(360px, 45vw)`. The trigger's label span flexes to fill the button, so the hint is right-aligned in both menu rows and triggers. Workspace pickers (Worktrees header, automation dialog) use `label: name` + `hint: path`, the same shape as model + provider.

The global capture-phase outside-click closer ignores clicks inside `.settings-dropdown-wrap`, `.settings-dropdown` and `.settings-color-picker-panel` themselves, not just the wrap: body-portaled menus (review panel's `...` menu with its in-place sub-pages) have no wrap ancestor, so their own item listeners must receive the click instead of the menu being closed underneath it.
