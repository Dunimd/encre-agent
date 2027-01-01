# Desktop — Encre Agent Desktop (`desktop/`)

Electron main process + preload + renderer. It renders and relays only; **no agent
logic** belongs here.

## Process topology

```text
desktop/main.ts
├── spawns backend: encre-server (packaged) OR `python -m encre_agent.server.app`
│     args: --port 7110 --service --log-level INFO
│     env:  ENCRE_DATA_DIR=<data>, PYTHONPATH=<repo>
├── mainWindow       -> renderer/index.html
├── trayPopup        -> renderer/tray-popup.html
├── childWindows     -> renderer/index.html?child=<view>&label=<label> (ESD)
└── browser views    -> session partition (encrypted cookies/downloads)
```

- WebSocket/HTTP port constant: `WS_PORT = 7110` in `desktop/main.ts`.
- `startPythonServer()` picks the packaged binary or the Python module.
- `restartService()` kills the PID tree, frees the port, respawns, updates tray state.
- Single-instance lock prevents two apps fighting over port 7110.
- GPU / sandbox fallback: if a start dies before its renderer finishes loading
  (Chromium `GPU process isn't usable. Goodbye.`, or a renderer crash while the
  sandbox initializes), the next start applies `--no-sandbox`, recorded in
  `<data>/gpu-state.json`. The guard is cleared only after `did-finish-load`
  plus a short liveness delay, so a white/crashed renderer cannot be persisted
  as a working mode. `--disable-gpu`, `--use-angle=swiftshader` and
  `--disable-gpu-sandbox` were all verified insufficient on such a machine.
  `ENCRE_GPU_FALLBACK=1` / `=0` force the fallback / reset it. The verified root
  cause on Windows is a stray AppContainer SID (`S-1-15-2-…`) in the app
  folder's DACL (electron/electron#51761); because sandboxing tools can re-add it
  at any time, the app repairs the folder that owns the ACE explicitly at
  startup (`stripZombieAppContainerAces`, inherited copies are never touched) and
  runs the removal in the background, recording per-SID results in
  `<data>/acl-repair.json` (max 3 attempts) so a SID that cannot be removed is not
  retried every boot. A boot whose DACL is still poisoned falls back to
  `no-sandbox` (marked `aclFallback` in `gpu-state.json`) and returns to
  `hardware` once a later start sees a clean folder. Nothing runs on quit.
  Manual cleanup: `icacls <app folder> /remove:g "*S-1-15-2-…"`.
- Linux runs append `--enable-unsafe-swiftshader`: containers/WSL/VMs have no
  usable GL driver, so Chromium blocklists WebGL1 and refuses the SwiftShader
  fallback, which would disable the terminal's `WebglAddon` and WebGL in the
  embedded browser.
- Renderer talks to the backend via `ws://127.0.0.1:7110/ws` (`renderer/src/core/ws.ts`),
  not via IPC.

## Main process files

| File | Purpose |
|---|---|
| `desktop/main.ts` | Windows, tray, backend lifecycle, browser tabs/downloads, 103 `ipcMain.handle` channels |
| `desktop/preload.ts` | `contextBridge.exposeInMainWorld("electronAPI", …)` typed bridge |
| `desktop/build.js` | esbuild bundler + asset copy + native sync + tray icon |
| `desktop/electron-builder.yml` | Installer config (Win/macOS/Linux) |
| `desktop/scripts/` | Helper scripts (`i18n-audit.mjs`, etc.) |
| `desktop/tsconfig.json`, `desktop/renderer/tsconfig.json` | Strict TS, `noEmit` |

## IPC channels (103 `ipcMain.handle` registrations, grouped by prefix)

| Prefix | Count | Covers |
|---|---|---|
| `browser:*` | 37 | Tabs, cookies, session data, downloads, exports, history, site info |
| `tray:*` | 7 | Tray data/theme/mode/session updates, popup actions |
| `git:*` | 7 | status, diff, diff-ex, commit, push, pull, behind, create PR |
| `terminal:*` | 5 | spawn, write, resize, kill, list shells |
| `fs:*` | 4 | File operations |
| `window:*` | 4 | minimize, maximize, close, is-maximized |
| `agent:*` | 3 | Agent control |
| `clipboard:*`, `open:*` | 2 each | Clipboard and shell-open helpers |
| Singles | 1 each | `adminFetch`, `appearance`, `session`, `task`, `toggle`, `app*`, `doc*`, `log*`, `license`, `diagnostics`, `drives`, `pickFiles`, `pickFolder`, `pickDirectory`, `pickAttachments`, `readFile*`, `write*`, `statFile`, `listDirectory`, `listDirectory:stream`, `listDirectory:cancel`, `create*`, `delete*`, `pasteFiles`, `restartService`, `getServiceStatus`, `openChildWindow`, `openFolder`, `openInfoHtml`, `setWinKeyCapture`, `setPreventSleep`, `setAutoStart`, `getAutoStart`, `quit`, `forward`, `clearLogs`, `getServerPort`, `getAppVersions`, `getDownloadsPath`, `readKeyfile`, `readKeyWrapMaterial` |

Note: the window channels are registered as `window-minimize` / `window-maximize` /
`window-close` (preload maps them to `windowMinimize()` etc.).

## Preload API (`window.electronAPI`)

Backend/service: `getServerPort`, `getServiceStatus`, `restartService`, `adminFetch`.
Files: `pickFiles`, `pickAttachments`, `pickFolder`, `pickDirectory`, `getDownloadsPath`, `readFile`,
`stageAttachment` (`attachments:stage`), `readFileBase64`, `statFile`, `readDirectory`, `listDirectory`, `listDirectoryStream`, `cancelDirectoryStream`, `writeFile`,
`writeFileBase64`,
`createFile`, `createFolder`, `deletePath`, `pasteFiles`, `sessionFilesDir`, `getDrives`.
Clipboard: `copyFilesToClipboard`, `readFilesFromClipboard`.
Window/terminal: `windowMinimize|Maximize|Close|IsMaximized`, `onWindowMaximizeChange`,
`toggleDevTools`, `terminalSpawn|Write|Resize|Kill|ListShells`, `onTerminalData|Exit`.
Git: `gitStatus|Diff|DiffEx|Commit|Push|Pull|Behind|CreatePr`.
Tray: `trayLocaleUpdate`, `trayThemeUpdate`, `traySkinUpdate`, `trayModeUpdate`,
`traySessionsPublish`, `trayPopupAction`, `onTrayData`,
`onSwitchSession`, `onSwitchWorkspace`, `onQuitRequest`, `respondQuitConfirm`.
Browser: `browserLanguageUpdate`, `browserAutosaveUpdate`, `browserOptionsUpdate`,
`browserClearSessionData`, `browserSaveCredential`, `browserClearData`, plus
`browser:*` handlers for tabs/downloads.
Crypto: `readKeyfile`, `readKeyWrapMaterial`.

## Renderer (`desktop/renderer/src/`)

**Reality check:** the renderer is an imperative **TypeScript DOM** app bundled by
esbuild. There are currently no `import … from "react"` statements; React 19 remains in
`desktop/package.json` but is not used by the UI code. Do not assume JSX — files are `.ts`.

Bundling: `desktop/build.js` (esbuild) produces `desktop/dist/main.js`,
`desktop/dist/preload.js`, and `desktop/renderer/bundle.js` from the three entry points
(main process, preload, `renderer/src/app.ts`).

| Folder | Files | Responsibility / key modules |
|---|---|---|
| `src/` | 5 | `app.ts` (root wiring), `app-keybinds.ts`, `app-model-selector.ts`, `app-summary-panel.ts`, `global.d.ts` |
| `src/core/` | 26 | `state.ts`, `types.ts`, `ws.ts` (WebSocket), `stream.ts` (event fan-out), `crypto.ts`, `data-load.ts`, `extensions.ts`, `format.ts`, `json.ts`, `market_index.ts`, `motion.ts`, `permission_mode.ts`, `plugin_events.ts`, `plugin_html.ts`, `plugin_info.ts`, `plugin_lifecycle.ts`, `plugin_locations.ts`, `plugin_runtime.ts`, `plugin_surface.ts`, `render_scheduler.ts`, `scope.ts`, `server_signals.ts`, `text.ts`, `transition_gate.ts`, `ui_boundary.ts`, `ui_slots.ts` |
| `src/chat/` | 19 | `chat.ts`, `chat_markdown.ts`, `chat_render_engine.ts`, `chat_item_render.ts`, `chat_actions.ts`, `chat_tool_display.ts`, `chat_review_cards.ts`, `chat_scroll_indicator.ts`, `diff_render.ts`, `firmiana_profile.ts`, `markdown_preview.ts`, `media-viewer.ts`, `mode-transition.ts`, `plugin_error_card.ts`, `queue-panel.ts`, `session-projection.ts`, `timeline.ts`, `tool_body.ts`, `tool_meta.ts` |
| `src/ui/` | 36 | Design-system controls: `animate.ts`, `chip.ts`, `color-picker.ts`, `components.ts`, `connector_auth.ts`, `context-menu.ts`, `crumbs.ts`, `date_range.ts`, `dialog.ts`, `drag.ts`, `dropdown.ts`, `ea_ui.ts`, `icon-button.ts`, `icons.ts`, `info-widgets.ts`, `input-expand.ts`, `input-fold.ts`, `keybind-scope.ts`, `log_view.ts`, `notifications.ts`, `panel_editor.ts`, `permission_picker.ts`, `permissions.ts`, `plugin_assets.ts`, `plugin_permissions.ts`, `primitives.ts`, `progress.ts`, `scrollbar-reveal.ts`, `selection-action-bar.ts`, `shortcut-display.ts`, `slash-commands.ts`, `splash.ts`, `tab-tooltip.ts`, `tooltip.ts`, `transition-helper.ts`, `viewmanager.ts`, `widgets.ts` |
| `src/features/` | 24 | `agent-control.ts`, `agents.ts`, `browser.ts`, `computer-control.ts`, `demo_mode.ts`, `ealoader.ts`, `easter-egg.ts`, `easter-egg-i18n.ts`, `easter-egg-space.ts`, `engine_install.ts`, `files.ts`, `i18n.ts`, `market-hero-art.ts`, `market.ts`, `monaco.ts`, `pending-dock.ts`, `plugin_add.ts`, `plugin_auth.ts`, `plugin_contributions.ts`, `plugin_ui.ts`, `search.ts`, `seti_icons.ts`, `subapp.ts`, `tools.ts` |
| `src/features/firmiana/` | 1 | `firmiana.ts` (Firmiana card) |
| `src/features/datacenter/` | 11 | Data-center panels |
| `src/settings/` | 21 | `settings.ts`, `account.ts`, `general.ts`, `personalization.ts`, `model-panels.ts`, `model-selection.ts`, `provider-dialog.ts`, `adapter-dialog.ts`, `plugin-panels.ts`, `hooks-panel.ts`, `workspace-panel.ts`, `firmiana.ts`, `firmiana-scene.ts`, `library.ts`, `usage.ts`, `assist.ts`, `lifecycle.ts`, `meta-panels.ts`, `events_bind.ts`, `browser-surface.ts`, `pool-dialog.ts` |
| `src/session/` | 6 | `session.ts`, `session_inner.ts`, `workspace.ts`, `automation.ts`, `automation_panel.ts`, `office_viewer.ts` |
| `src/session/office/` | 9 | Office editors behind `office_viewer.ts`: `chrome.ts` (shared quick actions / ribbon / find / status), `word.ts`, `excel.ts`, `pptx.ts`, `pptx_slides.ts`, `pptx_text.ts`, `formula.ts`, `docx_writer.ts`, `xlsx_writer.ts` |
| `src/components/` | 1 | `MemoryGraph.ts` (reusable SVG graph control) |
| `src/locales/` | 12 | Locale bundles |
| `src/plugin_sdk/` | 2 | Renderer-side plugin SDK glue |

Static assets in `desktop/renderer/`: `index.html`, `tray-popup.html`,
`splash-window.html`, `bundle.js`, `styles.css` (ordered import manifest for
`_components.css`, `themes/tokens.css`, and the `styles/` partials), `design-system.css`,
`_components.css`, `styles/` (contiguous domain partials; the numeric filename order is
the cascade order),
`codicon.*`, `devicon.css`, `xterm.css`, `katex.css` + `katex-fonts/*.woff2`
(KaTeX stylesheet and fonts, both copied by `desktop/build.js`), `guest-scrollbar-reveal.js`.

### Streaming events (renderer side)

`desktop/renderer/src/core/stream.ts` subscribes to decoded WS events and dispatches by
type. Session-bound events include: `text_delta`, `thinking_delta`, `tool_call_start`,
`tool_call_delta`, `tool_call_end`, `tool_progress`, `tool_result`, `question_request`,
`permission_request`, `finish`, `error`. `renderer/src/core/stream.ts` is the single place
to add a new renderer-side event branch.

### ESD (Encre Agent Desktop Subwindow)

- Opened from main via IPC `openChildWindow(view, label)`; the child window loads
  `renderer/index.html` with query `child=<view>&label=<label>`.
- The renderer applies the `child-mode` body class; code detects it with
  `document.body.classList.contains("child-mode")` (`session/session_inner.ts`).
- ESD hosts license/legal docs, data center, browser tabs, and easter-egg views.
- Legal-document jurisdiction is resolved only in main. `getDocRegion` returns
  the persisted explicit user choice or one cached deterministic auto-detection
  (timezone first, then OS home country/locale, fallback `us`); `getDocumentContent`
  reads only the requested region. `setDocRegion` persists the choice and broadcasts
  `doc-region-changed`, which `preload.ts` exposes as `onDocRegionChanged` so every
  open legal tab and window follows the same jurisdiction.

## Build / dev commands

```powershell
cd desktop
npm install
npm run build        # node build.js (esbuild + native sync + assets)
npm start            # build then electron .; backend imports in-repo source
npm run sync:python  # rebuild/reinstall encre-harness + encre-agent (optional)
npm run typecheck    # tsc main + renderer; errors block the build
npm run dist         # electron-builder
```

`npm start` does **not** rebuild the Python wheels: the dev backend runs from in-repo
source via `PYTHONPATH` (`harness`, `core`, repo root), so edits take effect on the next
launch. Run `sync:python` only when you need the *installed* `encre-harness` /
`encre-agent` distributions to match the checkout; it builds both wheels and
force-reinstalls them offline.

## Desktop gotchas

- `npm run build` syncs the Rust `_native` binary into `harness/encre/` before bundling;
  it rebuilds with cargo when any `native/**/*.rs`, `*.toml`, or `Cargo.lock` is newer
  than the release artifact, and fails if no native build exists.
- `npm run sync:python` is a manual, optional step: it needs `python` (or `PYTHON`) on
  PATH and runs offline (`--no-build-isolation`, `--no-deps`). Close a running Encre
  Agent instance first on Windows, otherwise `encre/_native.pyd` is locked.
- `renderer/tsconfig.json` is `noEmit`; type errors block `npm run build`.
- `build.js` has hard gates (e.g. mode icon tables) that fail the build on drift.
- `renderer/styles.css` must import every `renderer/styles/*.css` exactly once, in
  lexical order; `build.js` fails otherwise. Add rules to the matching partial and keep
  each slice contiguous — later partials override earlier ones.
- Colour skins: the four themes live in `renderer/themes/<id>.css`
  (`ink`/`song`/`indigo`/`zhu`) and are imported only through `themes/tokens.css`.
  The content-area paper (`--paper-primary`, used by `--bg-primary`) is a global
  invariant owned by `tokens.css` — pure white in light mode, `#0c0c0c` in dark
  mode — and no skin overrides it, so the content background never takes a themed
  tint. Controls, cards, inputs, text, borders, selection, segmented controls,
  chassis, `--accent` plus `--accent-from`/`--accent-to`, status colours, focus
  rings are skinned in each skin file. Glass flyouts use a self-contained surface-reflection material (`--fluent-acrylic-bg` 96% white / 97% neutral `#161616` + `--fluent-glass-sheen` + rim light) with `backdrop-filter: none !important` everywhere in app CSS — zero live blur compute on create, scroll or destroy. Menus close immediately on `.hidden` and `animate.ts` finishes non-animated exits in a microtask. Fluent Acrylic glass is restricted to floating overlays (context menus, dropdowns, popovers, panels, tooltips and modal scrims) using pure-white (`rgba(252,252,254,.96)`) or pure-black (`rgba(22,22,22,.97)` lifted slate with `--fluent-glass-sheen`) glass bases so the tint never shifts grey. Content cards (`.settings-card`, `.connector-card`, `.model-card` etc.), segmented tracks and content paper stay on their normal solid surfaces; `--paper-primary` is locked to `#ffffff` / `#0c0c0c`. `tokens.css` owns the
  shared `--accent-fill` blend used by primary accent buttons. `ink` is strictly
  monochrome (every colour R=G=B). Display names are localized as
  `theme.skin_<id>` in every locale bundle, and `SKIN_SWATCHES` in
  `settings/personalization.ts` mirrors the chassis/accent palettes (with a
  fixed neutral paper) for the four settings cards.
- Do not edit `desktop/dist/` or `desktop/renderer/bundle.js`; they are generated.
- New IPC channel: add `ipcMain.handle` in `main.ts`, expose it in `preload.ts`, and add
  it to the IPC table in this file. Glass is the canonical runtime-sampled system in `renderer/src/ui/glass.ts` (`initDynamicGlass()` from `app.ts` `initTheme()`): targets get `data-glass` and a sampled `--g-surface`, and `[data-glass]` in `styles/000-foundation.css` applies only `backdrop-filter: blur(28px) saturate(180%)` + `background-color: var(--g-surface, var(--glass-tint))` (no added border/shadow/sheen overrides). Each skin sets a 56%-alpha `--glass-tint` in `themes/<skin>.css`. Main/ESD windows keep an opaque `backgroundColor` (`MAIN_BACKDROP = "none"`, `#0c0c0c` dark / `#ffffff` light) because transparent/`backgroundMaterial` windows break page `backdrop-filter` (electron#30077 / #39959); native `acrylic`/`vibrancy` is tray-popup-only. Dropdown triggers use a soft `var(--border)` hairline with `box-shadow: none` and accent-mixed hover/open borders.
