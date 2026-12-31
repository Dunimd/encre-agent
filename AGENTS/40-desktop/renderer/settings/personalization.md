# `desktop/renderer/src/settings/personalization.ts`

| Field | Value |
|---|---|
| Source | [personalization.ts](../../../../desktop/renderer/src/settings/personalization.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `currentInterfaceSize` | function | `export function currentInterfaceSize(): InterfaceSize` | PUBLIC |
| `renderPersonalizationImpl` | function | `export function renderPersonalizationImpl(this: any): void` | PUBLIC |
| `applyInterfaceSizeImpl` | function | `export function applyInterfaceSizeImpl(this: any, size: string): void` | PUBLIC |

## Behaviour

- Owns the **Personalization** settings panel (`#panel-personalization`, nav
  `data-panel="personalization"`): light/dark/system preference, colour-skin
  preview cards, and the host interface size.
- Theme/skin persistence reuses `saveThemeImpl` / `saveSkinImpl` in
  `general.ts`; both re-render this panel after saving.
- Skin cards are static miniature window previews painted from
  `SKIN_SWATCHES` (one accent mid tone plus its left/right neighbours and the
  page/chassis swatch per `THEME_SKINS` id in both modes) and call `saveSkin`
  directly. The preview paper is never per skin: it is `#ffffff` in light mode
  and `#000000` in dark mode, matching the global neutral content-area background
  in `themes/tokens.css`. Labels come from `theme.skin_<id>` in the locale bundles.
- Interface size has two options only: `medium` (host zoom 0.85) and `large`
  (0.95, i.e. +10 points). `applyInterfaceSizeImpl` sends
  `appearance-interface-size` to the main process, which applies it to the
  main window and all ESD children and persists it in
  `<data>/ui-interface-size.txt`. The tray popup stays at its own 0.85.
- The renderer keeps the session choice in `sessionInterfaceSize` because the
  contextBridge `encreInitialAppearance` object is read-only.
- This panel holds theme, skin and interface size only. The transcript density
  control (`tool_timeline_mode`) lives in the Flow panel's reply section — see
  [`general.md`](general.md).
- Demo mode disables the theme dropdown and skin cards.
