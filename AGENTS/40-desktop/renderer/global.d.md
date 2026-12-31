# `desktop/renderer/src/global.d.ts`

| Field | Value |
|---|---|
| Size | 288 lines |
| Source | [global.d.ts](../../../desktop/renderer/src/global.d.ts) |

## Exports

_No exported top-level declarations._

## Window augmentation

`Window` includes the preload bridge `electronAPI` (`gitStatus` carries
`in_repo?: boolean`; `gitInit` returns `{ output?, branch?, error? }`;
`gitSwitchBranch(repoPath, name, create?)` and `gitCommit(repoPath, message, amend?)`
carry the extended flags; `gitStage` / `gitUnstage` / `gitDiscard` take
`paths?: string[]`; `gitFetch`, `gitUndoCommit`, `gitRemotes`, `gitAddRemote`,
`gitTags`, `gitCreateTag`, `gitStash(repoPath, action, opts?)` and
`gitClone(url, dest)` back the VS Code-style source-control menu), the boot-time
`encreInitialAppearance` and `encreLocalAccountInfo` ({ username, hostname,
platform }) handshakes used by the local account settings panel and menu card,
plus the media-card/lucide globals. `windowSetCompactMode(enabled)` mirrors the
main-process compact-window sizing IPC.
