# `desktop/preload.ts`

| Field | Value |
|---|---|
| Size | 525 lines |
| Source | [preload.ts](../../../desktop/preload.ts) |

## Exports

_No exported top-level declarations._

## Boot-time handshakes

In addition to the `electronAPI` bridge, the preload exposes two read-only
`contextBridge` objects before any page script runs:

- `window.encreInitialAppearance` from the synchronous `appearance:get-sync`
  channel (locale/skin/interface size).
- `window.encreLocalAccountInfo` from the synchronous
  `local-account:get-sync` channel: `{ username, hostname, platform }` for the
  on-device account settings panel and the `encre-menu` quick card. It is local
  identity data only and is never sent to a remote service.

## EXPOSED — preload invoke targets (102)

| IPC channel |
|---|
| `adminFetch` |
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
| `gitBehind` |
| `gitCommit` |
| `gitCreatePr` |
| `gitDiff` |
| `gitDiffEx` |
| `gitPull` |
| `gitPush` |
| `gitStatus` |
| `gitWorktreeAdd` |
| `gitWorktreeList` |
| `gitWorktreeRemove` |
| `listDirectory` |
| `open-external` |
| `open-settings` |
| `openChildWindow` |
| `openFolder` |
| `openInfoHtml` |
| `openLogs` |
| `pickAttachments` |
| `pickDirectory` |
| `pickFiles` |
| `pickFolder` |
| `readDirectory` |
| `readFile` |
| `readFileBase64` |
| `readKeyWrapMaterial` |
| `readKeyfile` |
| `restartService` |
| `session-files-dir` |
| `setAutoStart` |
| `setDocRegion` |
| `setWinKeyCapture` |
| `statFile` |
| `terminal:kill` |
| `terminal:listShells` |
| `terminal:resize` |
| `terminal:spawn` |
| `terminal:write` |
| `toggle-devtools` |
| `window-close` |
| `window-is-maximized` |
| `window-maximize` |
| `window-minimize` |
| `writeFile` |
| `writeFileBase64` |

## Directory streaming bridge

`listDirectoryStream(dirPath, onEvent)` allocates a stream id, registers an
`ipcRenderer.on("listDirectory:stream")` listener in `directoryStreamHandlers`,
sends `listDirectory:stream` to main, and returns the id. Each payload
`{ id, entries, done }` is filtered by id and forwarded to `onEvent`; the
listener removes itself on `done`. `cancelDirectoryStream(id)` removes the
listener and sends `listDirectory:cancel`, so renderer navigation/close never
leaves a listener or worker scan behind.
