# `desktop/renderer/src/session/office/pptx_deck.ts`

| Field | Value |
|---|---|
| Source | [pptx_deck.ts](../../../../../desktop/renderer/src/session/office/pptx_deck.ts) |

## Purpose

Deck-level OOXML feature engine for the PPT editor: transitions, animations, speaker notes,
hidden slides, backgrounds, slide size, themes, sections, final flag, edit lock and
comments. Deck and per-slide metadata is persisted as JSON in a custom `p:extLst`
extension (`urn:encre:pptx`), while standard PowerPoint parts are written where applicable
(`p:transition`, `p:sld show="0"`, `notesSlide`, `theme1.xml`, `p:bg`, `p:sldSz`, and real
`p14:sectionLst` sections in `ppt/presentation.xml`).

## Exports

| Symbol | Kind | Notes |
|---|---|---|
| `THEME_PRESETS` | const | Six themes (`office-blue`, `wps-red`, `forest`, `ocean`, `sunset`, `mono`) |
| `readDeckInfo` | function | Parses deck size, theme, final, locked, sections and per-slide meta |
| `applyTransition` | function | Writes transition effect / speed / sound / advance settings |
| `applyAnimations` | function | Writes per-slide animation list |
| `setHiddenSlides` | function | Marks slides hidden (`p:sld show="0"` + meta) |
| `setSlideBackground` | function | Solid fill / no fill background (`p:bg`) |
| `setSlideNotes` | function | Creates or rewrites the slide's notes slide |
| `setSlideSize` | function | Updates `p:sldSz` plus deck meta |
| `applyTheme` / `applyThemePreset` | function | Rewrites `clrScheme` and `fontScheme` |
| `setDeckSections` | function | Writes real PowerPoint sections (`p14:sectionLst`) into `p:extLst` |
| `setDeckFinal` | function | Final-show flag (also custom show marker) |
| `setDeckLock` / `getDeckLockSalt` | function | Password hash protection stored in deck meta |
| `addSlideComment` / `deleteSlideComment` | function | Per-slide comment list |

Types: `ThemePreset`, `TransitionSpec`, `AnimationSpec`, `SlideMeta`, `DeckInfo`.
