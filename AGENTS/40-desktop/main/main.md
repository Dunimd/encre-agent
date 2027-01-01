# `desktop/main.ts`

| Field | Value |
|---|---|
| Size | 7591 lines |
| Source | [main.ts](../../../desktop/main.ts) |

## Exports

_No exported top-level declarations._

## EXPOSED — IPC channels (139)

| Channel |
|---|
| `adminFetch` |
| `agent-control` |
| `agent-control-request-respond` |
| `agent-takeover` |
| `attachments:stage` |
| `appearance:get-sync` |
| `appearance-interface-size` |
| `local-account:get-sync` |
| `browser-autosave` |
| `browser-language` |
| `browser-options` |
| `browser:add-bookmark` |
| `browser:add-history-entry` |
| `browser:backfill-bookmark-icon` |
| `browser:bind-unload-guard` |
| `browser:clear-data` |
| `browser:clear-history` |
| `browser:clear-session-data` |
| `browser:copy-file-to` |
| `browser:detect-browsers` |
| `browser:download-open` |
| `browser:download-pause` |
| `browser:download-remove` |
| `browser:download-resume` |
| `browser:download-retry` |
| `browser:download-show` |
| `browser:export-all` |
| `browser:export-binary` |
| `browser:export-file` |
| `browser:get-bookmarks` |
| `browser:get-cdp-port` |
| `browser:get-cookies-for-origin` |
| `browser:get-downloads` |
| `browser:get-history` |
| `browser:get-site-info` |
| `browser:import-data` |
| `browser:list-permissions` |
| `browser:register-cdp-webview` |
| `browser:remove-bookmark` |
| `browser:respond-unload` |
| `browser:save-credential` |
| `browser:save-imported-data` |
| `browser:set-bookmarks` |
| `browser:set-permission` |
| `browser:unregister-cdp-webview` |
| `clearLogs` |
| `clipboard:copy-files` |
| `clipboard:read-files` |
| `forward-to-child` |
| `fs:create-file` |
| `fs:create-folder` |
| `fs:delete` |
| `fs:move` |
| `fs:paste-files` |
| `fs:rename` |
| `fs:reveal` |
| `getAppPath` |
| `getAppVersions` |
| `getAutoStart` |
| `getDiagnostics` |
| `getDocRegion` |
| `getDocumentContent` |
| `getDownloadsPath` |
| `getDrives` |
| `getLicenseContent` |
| `getLogFileInfo` |
| `getLogs` |
| `getServerPort` |
| `getServiceStatus` |
| `gitAddRemote` |
| `gitBehind` |
| `gitBranches` |
| `gitClone` |
| `gitCommit` |
| `gitCreatePr` |
| `gitCreateTag` |
| `gitDiff` |
| `gitDiscard` |
| `gitFetch` |
| `gitInit` |
| `gitPull` |
| `gitPush` |
| `gitRemotes` |
| `gitStage` |
| `gitStash` |
| `gitStatus` |
| `gitSwitchBranch` |
| `gitTags` |
| `gitUndoCommit` |
| `gitUnstage` |
| `gitWorktreeAdd` |
| `gitWorktreeList` |
| `gitWorktreeRemove` |
| `listDirectory` |
| `listDirectory:cancel` |
| `listDirectory:stream` |
| `open-external` |
| `open-settings` |
| `openChildWindow` |
| `openFolder` |
| `openInfoHtml` |
| `openLogs` |
| `pickAttachments` |
| `pickDirectory` |
| `pickFiles` |
| `quit-confirm-response` |
| `readDirectory` |
| `readFile` |
| `readFileBase64` |
| `readKeyWrapMaterial` |
| `readKeyfile` |
| `restartService` |
| `session-files-dir` |
| `setAutoStart` |
| `setDocRegion` |
| `setPreventSleep` |
| `setWinKeyCapture` |
| `statFile` |
| `task-complete-notify` |
| `terminal:kill` |
| `terminal:listShells` |
| `terminal:resize` |
| `terminal:spawn` |
| `terminal:write` |
| `toggle-devtools` |
| `tray-locale` |
| `tray-mode` |
| `tray-popup-action` |
| `tray-sessions` |
| `tray-theme` |
| `window-close` |
| `window-is-maximized` |
| `window-maximize` |
| `window-minimize` |
| `window-set-compact-mode` |
| `writeFile` |
| `writeFileBase64` |

## Directory streaming

`listDirectory` (one-shot invoke) and `listDirectory:stream` (push stream) share
`toDirEntry` for the renderer entry shape. The stream reads through
`fs.promises.opendir` on the worker pool and pushes 64-entry batches over
`listDirectory:stream` with `setImmediate` between batches, so the first rows
paint without waiting for the full directory and the main loop is never held
across a large scan. `listDirectory:cancel` marks the active token cancelled;
the loop checks it (and sender destruction) per entry and closes the dir.

## INTERNAL — non-exported functions

`browserIdentity`, `getBrowserEncryptionKey`, `encryptCookies`, `decryptCookies`, `saveBrowserCookies`, `loadBrowserCookies`, `saveBrowserLocalStorage`, `saveBrowserBookmarks`, `loadBrowserBookmarks`, `loadBrowserDownloads`, `saveBrowserDownloads`, `broadcastDownload`, `downloadFileExists`, `saveBrowserHistory`, `loadBrowserHistory`, `saveBrowserPasswords`, `loadBrowserPasswords`, `saveBrowserCredential`, `loadBrowserLocalStorage`, `ensureBrowserSession`, `preCleanBrowserPartition`, `setupBrowserSession`, `fetchFaviconDataUrl`, `setDownloadState`, `removeFrom`, `findFirefoxProfileDirs`, `findChromiumProfileDirs`, `chromiumProfileLabel`, `readChromePasswordsViaPythonAsync`, `readSqliteViaPythonAsync`, `collect`, `getNodePty`, `getDataDir`, `readPidFile`, `isProcessRunning`, `killServiceByPid`, `killProcessOnPort`, `killAllEncreProcesses`, `startPythonServer`, `restartService`, `resolveStartupLocale`, `persistTrayLocale`, `updateTrayStatus`, `resolveTrayTheme`, `persistResolvedTheme`, `resolveStartupTheme`, `discoverSkins`, `persistTraySkin`, `resolveStartupSkin`, `sendTrayDataToPopup`, `closeTrayPopup`, `cursorOnTrayIcon`, `ensureTrayPopup`, `destroyTrayPopup`, `anchorAndShowTrayPopup`, `toggleTrayPopup`, `getTrayLabels`, `escapeHtml`, `truncate`, `resolveAppIconPath`, `loadAppIcon`, `parkMainWindow`, `raiseMainWindow`, `createTray`, `createWindow`, `readAutoStartFile`, `writeAutoStartFile`, `isOsAutoStartEnabled`, `applyOsAutoStart`, `applyPreventSleep`, `stopSleepBlocker`, `shouldHoldShutdown`, `requestQuitWithTaskCheck`, `execP`, `docsRepoRoot`, `timezoneLegalRegion`, `osHomeCountry`, `systemLegalRegion`, `cachedSystemLegalRegion`, `getDocRegionFilePath`, `readDocRegion`, `writeDocRegion`, `startCdpRelay`, `createCdpRelay`, `stopCdpRelay`, `broadcastAgentControl`, `settleAgentControlRequest`, `handleAgentControlRequest`, `applyBrowserGuestEmulation`, `healthCheck`, `refreshRunningTasksForShutdown`, `startShutdownTaskPolling`, `zombieAppContainerSids`, `stripZombieAppContainerAces`, `readGpuState`, `writeGpuState`, `configureGpuFallback`, `disarmGpuBootGuard`, `cleanupOnQuit`, `toDirEntry`, `streamDirectoryEntries`, `uniqueDestPath`, `isPathInside`, `readFileInfo`

## Transport, TLS and DevTools ownership

- `LOCAL_TLS` (`ENCRE_TLS=1`), `LOCAL_SCHEME`, `WS_SCHEME` are the only place the
  desktop decides how the backend is reached. `localUrl(pathname)` builds the
  base URL and `localFetch(pathname, init)` is the single egress point for every
  main-process request to the backend (admin channel, stats panels, git helpers,
  plugin assets). The TLS path issues the request through `https.request` with
  the generated `tls/cert.pem` as its CA, so exactly one host is trusted instead
  of switching process-wide verification off; `localCertFingerprint` reads the
  same certificate and `setCertificateVerifyProc` pins it for Chromium requests.
  The backend is spawned with `--tls` when `LOCAL_TLS` is on, and
  `getServiceStatus` returns `scheme` so the renderer connects over `wss://`.
- `DevtoolsManager` (`devtools`) is the single owner of the per-WebContents CDP
  session: `attach` is idempotent, `detach` releases exactly once, `command`
  returns the CDP result, `send` swallows failures. Both the CDP relay and the
  browser-guest emulation go through it, so a guest is never attached twice and
  never left without a message forwarder.

## Prevent sleep and OS shutdown / restart interception

The Settings · General · "prevent computer sleep" switch (`prevent_sleep`)
drives both OS protections through `applyPreventSleep()`:

- **Wake lock** — while ON, the main process holds one
  `prevent-app-suspension` `powerSaveBlocker` (`applyPreventSleep(true)`), which
  keeps the system/CPU active so tasks keep running while still allowing the
  display to turn off or lock. `applyPreventSleep(false)` and
  `stopSleepBlocker()` (called from `cleanupOnQuit()`) release it; the handler
  checks `powerSaveBlocker.isStarted()` so a stale/duplicate id never leaks a
  second OS wake lock, and reports `{success, active, error?}`. There is no
  resident app-lifetime wake lock, so turning the switch OFF lets the OS sleep.
- **Shutdown / restart veto** — `shouldHoldShutdown()` returns true when
  `preventSleepEnabled` is ON or a task is running (`runningTasksForShutdown`).
  The app asks the OS to hold off so the run isn't killed mid-flight. It never
  hard-blocks: vetoing only delays the request and hands the decision to the
  operating system, whose prompt lets the USER choose (Windows shows its native
  "This app is preventing shutdown / Force / Cancel" screen; macOS/Linux delay
  the shutdown so the app can exit cleanly).

Two platform mechanisms, because Electron does not emit `before-quit` /
`will-quit` for a system session end:

- **Windows** — `query-session-end` on the main `BrowserWindow`
  (win32-only, attached in `createWindow()`). This is the ONLY point where
  `preventDefault()` can still delay the session end; the sibling
  `session-end` fires too late to veto.
- **macOS/Linux** — `powerMonitor` `"shutdown"`, registered in `whenReady()`
  for non-win32 platforms (`powerMonitor` may only be used after `ready`).
  Electron's `.d.ts` types this listener as `() => void` with no event arg,
  yet the runtime passes an event carrying `preventDefault()` — hence the cast.

Whether a task is running is only knowable from an async `/stats` fetch, but
`preventDefault()` must be called SYNCHRONOUSLY inside the handler. So a
lightweight synchronous cache (`runningTasksForShutdown`) is refreshed by
`startShutdownTaskPolling()` (a 5s poll calling
`refreshRunningTasksForShutdown()`), started in `whenReady()`. A stale cache
can at worst veto once spuriously (the OS prompt still lets the user force
through) or miss a task started within the last interval — acceptable for a
convenience safety net. When the backend is unreachable the cache reads
`false`, so a down service never blocks a legitimate shutdown; the
`prevent_sleep` switch still arms the veto independently of task state.

## GPU / sandbox fallback

`configureGpuFallback()` runs once before `app.whenReady()`, only in the process
holding the single-instance lock. It reads `<data>/gpu-state.json` and picks a
Chromium sandbox mode:

| Mode | Applied |
|---|---|
| `hardware` | normal Chromium sandbox (default) |
| `no-sandbox` | `app.commandLine.appendSwitch("no-sandbox")` |

The boot guard (`bootInProgress: true`) is written before the mode is applied.
It is cleared by `disarmGpuBootGuard()` only after the main window's renderer
fired `did-finish-load` and stayed alive for 1.5 s — revealing the window is not
proof of health, because a crashed renderer still trips the reveal timer and
would otherwise persist a white window. A still-armed guard at the next start
means the previous start died before rendering (`GPU process isn't usable.
Goodbye.`, or a renderer crash during sandbox setup), so the mode switches to
`no-sandbox`.

Notes from field debugging: `--disable-gpu` and `--use-angle=swiftshader` do
**not** recover a GPU process that dies during initialization, and
`--disable-gpu-sandbox` only fixes the GPU process while a broken renderer
sandbox still crashes the renderer (white window). `--no-sandbox` is the only
switch that recovers both.

Known Windows root cause for that exact failure: Chromium's GPU/renderer
processes use an LPAC (AppContainer) sandbox that validates the DACL of the
executable's folder. An unresolvable AppContainer SID (`S-1-15-2-…`) left behind
by a sandboxing tool makes that check abort with `0x80000003`
(see electron/electron#51761), which surfaces as `exit_code=-2147483645` and,
with `--disable-gpu-sandbox`, as a white window.

That ACE is a disk state, not a runtime one: rebooting does not clear it, and the
tool that created it can put it back after a manual `icacls … /remove:g`. So the
app repairs itself. `stripZombieAppContainerAces()` (called before
`configureGpuFallback()`) first reads the DACL of
`path.dirname(app.getPath("exe"))` with `zombieAppContainerSids()`; when that
folder is poisoned it walks to the drive root and picks the highest folder that
carries the ACE **explicitly** (`zombieAppContainerSids(dir, true)` skips
inherited `(I)` entries). Only that folder is repaired — every other folder
inherits the entry from it, and removing inherited copies left the source ACE in
place while making Windows rewrite the ACL of each folder's whole subtree. The
removal itself runs in the background (`execFile icacls <owner> /remove:g
"*<sid>"`, output discarded — piping icacls output makes it hang on large trees,
10-minute ceiling) so startup never waits for the subtree propagation, and
`cleanupOnQuit()` no longer runs a pass at all: blocking `before-quit` on it kept
the single-instance lock held long after the window was gone.

The per-SID outcome is stored in `<data>/acl-repair.json`
(`pending` / `ok` / `failed`, max 3 attempts), so a SID that cannot be removed —
or keeps being re-added by the tool that owns the folder — is not retried on
every boot. Only long package SIDs match; the well-known `S-1-15-2-1` /
`S-1-15-2-2` entries the sandbox needs are never touched. While a removal is in
flight the DACL is still poisoned, so `aclRepairFailed` forces `no-sandbox` for
that boot instead of crashing; `gpu-state.json` records
`aclFallback: true` for such a boot, and once a later start sees a clean folder
`configureGpuFallback()` returns to `hardware` instead of keeping `no-sandbox`
forever. `ENCRE_GPU_FALLBACK=0` still overrides it.

`ENCRE_GPU_FALLBACK=1` forces `no-sandbox`; `ENCRE_GPU_FALLBACK=0` forces
`hardware` and resets the recorded decision. `no-sandbox` disables the Chromium
sandbox for that installation, so it is only ever selected automatically after a
recorded startup failure and stays opt-out-able through the variable above.

On Linux the same function appends `enable-unsafe-swiftshader`: containers, WSL
and VMs expose no usable GL driver, Chromium blocklists WebGL1 there
(`ContextResult::kFatalFailure: WebGL1 blocklisted`) and refuses the SwiftShader
fallback without that switch, which would drop the terminal's WebGL renderer
(`WebglAddon` in `session_inner.ts`) and WebGL in the embedded browser.
Hardware GL still takes precedence when the driver is usable.

## Browser partition lazy init

ensureBrowserSession() (preCleanBrowserPartition + setupBrowserSession) is
called ONLY lazily: from will-attach-webview (before the guest exists) and
from the browser:* IPC handlers that touch the partition. App.whenReady()
never opens persist:encre-browser.

Reason: opening the persistent partition posts native storage/network-context
init onto the browser-process UI thread. Measured on the reference machine
(i5-13420H, Electron 42.1.0): the eager call in whenReady blocked the loop
for 20-35s ([watchdog] main event loop blocked ~…), one core spinning at 100%
in native code -- the window could not be dragged and the renderer's first
sync sessionStorage IPC stalled the same 20s+. session.fromPartition()
itself returns in 2-3ms; the stall reproduced with a trimmed 26MB partition
and with a brand-new profile, so pre-cleaning cache dirs does not prevent it.
With the eager call removed, startup reaches initial data at ~6.5-8.5s
with zero watchdog blocks (renderer long tasks stay under ~150ms; the
remaining wait is the Python backend cold boot, which varies ~5-8s); the
one-time partition open is paid at the first in-app browser use instead.

## In-app browser: Device Permissions bridge

`browser-options` also carries `devicePermissions`, a
`Record<string, boolean>` snapshot derived by the renderer from
`device_context_enabled` + `device_permissions`. `_browserOpts.devicePermissions`
is consulted by both `setPermissionRequestHandler` and
`setPermissionCheckHandler` through `browserDeviceDenied`: `geolocation` maps to
`location`, `display-capture` to `display`, `media` / clipboard / pointer-lock /
MIDI to `input`, and `notifications` to `system`. A category set to `false`
refuses the permission even when the general browser deny switch is off.

## Tray popup: one reused window

The tray right-click popup is a single BrowserWindow created once
(ensureTrayPopup) and kept alive for the app's lifetime; closing only hides
it (closeTrayPopup). Every right-click shows it immediately via
anchorAndShowTrayPopup -- the window background paints at once and the page
lands a moment later -- so no click can ever land in the old
"loading but invisible" dead zone where it appeared to do nothing, and
toggling never pays renderer-process startup. A failed load
(did-fail-load, main frame only) or a dead renderer (render-process-gone)
destroys the window (destroyTrayPopup) so the next toggle recreates it; a
hidden window can never wedge the tray. The popup page re-renders wholly on
each tray-data push, which is what makes window reuse safe. The 350ms
same-click guard, 300ms deferred blur-close, and cursor-on-tray-icon check
keep the right-click/blur race from eating clicks; anchorAndShowTrayPopup
also invalidates the compositor surface (hidden windows can hold stale
frames) and refocuses before the popup can blur-close itself.

`killServiceByPid()` is async (execFile taskkill, fire-and-forget callers use
`void`): its old synchronous execSync ran on the browser main thread during
the whenReady backend boot when a stale-but-alive backend PID existed, and
blocked the loop up to 3s while the welcome window was visible -- the
probabilistic "welcome screen frozen" case. restartService and the boot IIFE
await it; cleanupOnQuit fires it with `void` (the spawned taskkill survives
parent exit).


## Native window backing material (Fluent)

`BrowserWindow` options are built via `nativeBackdropWindowOptions(kind, role)` in
`main.ts`. Main, ESD AND tray windows all set `"none"` (`MAIN_BACKDROP = "none"`,
`TRAY_BACKDROP = "none"`) with opaque `backgroundColor` (`#0c0c0c` dark / `#ffffff`
light): native `backgroundMaterial` or `#00000000` breaks page CSS `backdrop-filter`
blur (electron#30077 / #39959) and DWM Acrylic adds a ~0.45s show-time swing.
Tray and main share ONE rendering & UI system: `tray-popup.html` loads
`themes/tokens.css` + `styles/000-foundation.css` + `_components.css` (canonical
radius/glass/seg tokens, `.seg` component and `[data-glass]` rule; `#tp-tip` tooltip
carries `data-glass="chrome"`), maps `--tp-*` to canonical tokens, and uses the same
`.ws-tree-session-item` metrics and state colours as the main sidebar. `appearance:get-sync` returns `windowMaterial` and
`trayWindowMaterial`, and `tray-theme` keeps native-material window backgrounds
transparent when the app light/dark theme changes.

- Tray popup first-frame contract: `appearance:get-sync` also returns resolved `theme` and `trayMode`; `tray-popup.html` seeds `data-theme`, `data-skin`, `data-window-material` and the initial mode/session lists synchronously in `<head>` via `tray:get-initial-data` (same `buildTrayPayload()` as `sendTrayDataToPopup`). `anchorAndShowTrayPopup` positions the hidden window and pushes `tray-data` before showing, then reveals only after the renderer's double-rAF `tray-popup-frame-ready` ack (160ms safety timeout; `backgroundThrottling: false` on the popup; no `invalidate()` after `show()`). With native window materials enabled, initial `nativeTheme.themeSource` uses `resolveStartupTheme()` and renderer `initTheme()` sends `trayThemeUpdate` immediately at boot so DWM/vibrancy never paint light and flip dark ~1s later.

Tray popup `body` keeps a 96%-opaque light / 95%-opaque dark veil over native Acrylic (`data-window-material`): measured screen captures showed DWM Acrylic swings background brightness 220→231 over ~0.45s on every `hide()`→`show()`, which the veil reduces below 0.5/255 so the popup background is stable on its first visible frame.

## Diagnostics and crash reporting

`getDiagnostics` returns `versions`, `dataDir`, `logFile`, `recentLogs`, `crashFile`, `crashCount`, `crashes` (last 5 bounded records), and `checks`. The canonical product health checks (`python`, `data_dir`, `logs`, `native`, `config_store`, `plugins`) come from the backend's read-only `GET /doctor` endpoint via `localFetch`; desktop only appends its local `crash_log` check and records a `backend` check when `/doctor` cannot be reached. `recordCrashReport` appends structured records to `<dataDir>/crashes.jsonl` from `app` `render-process-gone`/`child-process-gone` events and `process` `uncaughtExceptionMonitor`; reporting is best-effort and never throws. The developer settings panel exposes this report through the `dev-run-diagnostics` action.
