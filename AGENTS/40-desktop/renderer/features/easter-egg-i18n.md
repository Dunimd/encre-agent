# `desktop/renderer/src/features/easter-egg-i18n.ts`

| Field | Value |
|---|---|
| Size | 1236 lines |
| Source | [easter-egg-i18n.ts](../../../../desktop/renderer/src/features/easter-egg-i18n.ts) |

## Summary

Complete localization table for the ESD easter egg. `STRINGS` is typed as
`Record<Locale, EggLocaleStrings>` over all 11 renderer locales (`ar, de, en,
es, he, ja, ko, pt, tr, zh, zh-Hant`), so a missing locale or a missing body id
fails typecheck instead of silently falling back to English.

Each locale block carries:

- `copy`: hold hint and ignition strings, a compact persistent HUD controls
  legend (`hudHint`: drag thrust, right-drag orbit, Shift+right pan, wheel zoom
  and Tab target; the old separate `dragHint`, `Esc` and autopilot segments were
  removed), UFO toast, four star-exploration quote fragments (`finaleQuotes`:
  localized `text` only, no author field; four connected beats flowing into the
  localized final “为了你 / For You” line, with spaces and `\n` line breaks
  instead of commas or full stops; there is no footer string since the finale
  overlay shows no key-hint row, and the former `finaleKicker` "star map
  complete" string was removed from the interface and all 11 locales),
  post-finale homecoming copy (`earthSatellite` for the temporary Earth-orbit
  ORBIT row, concise `homeTitle` / `homeSub` for the arrival toast), Voyager 1
  toast/subtitle and its three rotating record facts, localized `landed(name)`,
  short `orbitLive`, `orbitEscape`, and the Sun/Voyager orbit summaries. The
  `orbitOf(name)` builder was removed when the ORBIT row switched to
  `body.name · orbitDisp`.
- `hud`: HUD label words (`sun` placeholder, `radius`, `mass`, `orbit`,
  `explored` for the progress row — renamed from `bodies`; the unused `star`
  and `cls` fields were removed, `thr`, `pos`, `vel`, `zoom`, `grav`, `au`,
  `kmPerSec`, `selectTarget` for the target-picker trigger and listbox
  (renamed from `cycleTarget` when the picker replaced cycling), `autoNavigate`
  for the accessible label/title of the bearing-arrow button that toggles
  autopilot (replacing the removed `auto` / `toggleAutopilot` fields), and
  `resetView` appended after the `R` reset key in the bottom legend (no
  standalone reset button exists). HUD rows use CSS grids, so the old `sep`
  field was removed. The top-left readout itself is no longer a mono spec table.
- `classes`: translations for all 17 `cls` values used by the 34 catalog bodies;
  `G2V` is expanded to a descriptive “yellow dwarf · G2V” label in each locale
  because it is now the top-left eyebrow. The separate `kinds` table and
  `EggKindLabel` type were removed with the redundant kind row.
- `names` and `taglines`: localized display names and polished, concise
  one-line descriptions for all 34 body ids (`EGG_BODY_IDS`) in every locale —
  Sun, planets, major moons, main-belt asteroids, Kuiper dwarfs, Halley and
  Voyager 1. These taglines are the sole description source; the old inline
  `taglineEn/Zh` fallbacks in `easter-egg.ts` were deleted.
- `discoveries`: localized special discovery titles for the 12 bodies whose
  toast title is not the generic `LANDED · name` form (Sun, Moon, Io, Europa,
  Ganymede, Enceladus, Titan, Triton, Haumea, Eris, Halley, Voyager 1); CJK
  titles use ` · ` as the separator.

`mountEasterEgg` calls `eggStringsFor(locale)` once, assigns localized fields
onto each `Body` (`name`, `cls`, `tagline`, `discovery`), and swaps
`sun` / `voyager1` orbit strings to the localized copy. All 11 locale tables are
authored translations, not English passthroughs. Every locale's `finaleQuotes`
is a literary rendition in that language, keeping the four connected beats and
the punctuation-free, line-broken layout. Chinese unit conversion (`km` → 公里,
`kg` → 千克, orbit units; `localizeOrbitZh` keeps ` · ` separators) remains in
`easter-egg.ts`; Latin-digit grouping and `× 10ⁿ` mass formatting plus RTL bidi
isolation for orbit values are also handled there.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `EGG_BODY_IDS` | const | `export const EGG_BODY_IDS = [...] as const;` | PUBLIC |
| `eggStringsFor` | function | `export function eggStringsFor(locale: Locale): EggLocaleStrings {` | PUBLIC |

## Exported types

`EggBodyId`, `EggClassLabel`, `EggFinaleQuote`, `EggCopy`, `EggHudCopy`,
`EggLocaleStrings`.