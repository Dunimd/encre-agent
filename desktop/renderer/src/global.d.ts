/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Ambient type declarations for the renderer.
 *
 * Declares the `window` surface the Electron preload bridge exposes
 * (`electronAPI`), the boot-time appearance payload, the `lucide` icon runtime,
 * shared renderer interfaces, and a module shim for `markdown-it`.
 */

/** A single git worktree as reported by `git worktree list --porcelain`.
 *  `path` is the worktree's absolute directory; `branch` is the checked-out
 *  branch with the `refs/heads/` prefix stripped (absent when detached);
 *  `head` is the commit SHA; `detached`/`bare` are the porcelain flags. */
interface WorktreeEntry {
  path: string;
  head?: string;
  branch?: string;
  detached?: boolean;
  bare?: boolean;
}

interface DirEntry {
  name: string;
  isDirectory: boolean;
  isFile: boolean;
}

/** Result of reading a single file through the Electron bridge. */
interface FileReadResult {
  content: string;
  mime_type: string;
  size: number;
  is_binary: boolean;
}

/** Result of staging one attachment into the session's tmp dir. */
interface StagedAttachmentResult {
  ok: boolean;
  reason?: string;
  path?: string;
  name?: string;
  content?: string;
  mime_type?: string;
  size?: number;
  is_binary?: boolean;
}

/** The surface of the Electron preload bridge exposed as `window.electronAPI`. */
interface ElectronAPI {
  getServerPort(): Promise<number>;
  pickFiles(): Promise<string[]>;
  pickAttachments(): Promise<string[]>;
  pickDirectory(): Promise<string | null>;
  getDownloadsPath(): Promise<string>;
  getPathForFile(file: File): string;
  readFile(filePath: string): Promise<FileReadResult>;
  stageAttachment(options: { dir: string; sourcePath?: string; dataBase64?: string; textContent?: string; name?: string }): Promise<StagedAttachmentResult>;
  statFile(filePath: string): Promise<{ size: number; mtime: number; isDirectory: boolean } | null>;
  readFileBase64(filePath: string): Promise<{ data: string; mime_type: string } | null>;
  readDirectory(dirPath: string): Promise<{ path: string; name: string } | null>;
  writeFile(filePath: string, data: string): Promise<boolean>;
  copyFilesToClipboard(filePaths: string[]): Promise<boolean>;
  readFilesFromClipboard(): Promise<string[]>;
  pasteFiles(sourcePaths: string[], targetDir: string): Promise<{ success: boolean; error?: string }>;
  createFile(parentDir: string, name: string): Promise<{ success: boolean; error?: string; path?: string; name?: string }>;
  createFolder(parentDir: string, name: string): Promise<{ success: boolean; error?: string; path?: string; name?: string }>;
  deletePath(targetPath: string): Promise<{ success: boolean; error?: string }>;
  renamePath(targetPath: string, newName: string): Promise<{ success: boolean; error?: string; path?: string; name?: string }>;
  movePath(sourcePath: string, targetDir: string): Promise<{ success: boolean; error?: string; path?: string }>;
  revealPath(targetPath: string): Promise<{ success: boolean; error?: string }>;
  readKeyfile(): Promise<ArrayBuffer>;
  readKeyWrapMaterial(): Promise<{ fingerprint: string; appSecret: string }>;
  adminFetch(urlPath: string): Promise<{ ok: boolean; status: number; body?: string; error?: string }>;
  getAppPath(): Promise<string>;
  windowMinimize(): Promise<void>;
  windowMaximize(): Promise<void>;
  windowClose(): Promise<void>;
  windowIsMaximized(): Promise<boolean>;
  windowSetCompactMode(enabled: boolean): Promise<boolean>;
  onWindowMaximizeChange(cb: (maximized: boolean) => void): void;
  toggleDevTools(): Promise<void>;
  terminalSpawn(shell?: string, shellArgs?: string[], cwd?: string): Promise<{ id?: number; error?: string }>;
  terminalWrite(id: number, data: string): Promise<void>;
  terminalResize(id: number, cols: number, rows: number): Promise<void>;
  terminalKill(id: number): Promise<void>;
  terminalListShells(): Promise<Array<{ name: string; path: string; args?: string[] }>>;
  onTerminalData(callback: (data: { id: number; data: string }) => void): () => void;
  onTerminalExit(callback: (data: { id: number }) => void): () => void;
  listDirectory(dirPath: string): Promise<DirEntry[]>;
  listDirectoryStream(
    dirPath: string,
    onEvent: (event: { id: string; entries: DirEntry[]; done: boolean }) => void,
  ): string;
  cancelDirectoryStream(id: string): void;
  getDrives(): Promise<string[]>;
  gitStatus(repoPath: string): Promise<{ output?: string; in_repo?: boolean; error?: string }>;
  gitInit(repoPath: string): Promise<{ output?: string; branch?: string; error?: string }>;
  gitDiff(repoPath: string, filter: string, filePath?: string, oldPath?: string): Promise<{ output?: string; error?: string }>;
  gitBranches(repoPath: string): Promise<{ current?: string; base?: string; branches?: Array<{ name: string; current: boolean; upstream?: string }>; error?: string }>;
  gitSwitchBranch(repoPath: string, name: string, create?: boolean): Promise<{ output?: string; error?: string }>;
  gitStage(repoPath: string, paths?: string[]): Promise<{ output?: string; error?: string }>;
  gitUnstage(repoPath: string, paths?: string[]): Promise<{ output?: string; error?: string }>;
  gitDiscard(repoPath: string, paths?: string[]): Promise<{ output?: string; error?: string }>;
  gitFetch(repoPath: string): Promise<{ output?: string; error?: string }>;
  gitUndoCommit(repoPath: string): Promise<{ output?: string; error?: string }>;
  gitRemotes(repoPath: string): Promise<{ remotes?: Array<{ name: string; url: string }>; error?: string }>;
  gitAddRemote(repoPath: string, name: string, url: string): Promise<{ output?: string; error?: string }>;
  gitTags(repoPath: string): Promise<{ tags?: string[]; error?: string }>;
  gitCreateTag(repoPath: string, name: string, message?: string): Promise<{ output?: string; error?: string }>;
  gitStash(repoPath: string, action: string, opts?: { message?: string; includeUntracked?: boolean; index?: number }): Promise<{ output?: string; stashes?: Array<{ index: number; ref: string; message: string }>; error?: string }>;
  gitClone(url: string, dest: string): Promise<{ output?: string; error?: string }>;
  gitCommit(repoPath: string, message: string, amend?: boolean): Promise<{ output?: string; error?: string }>;
  gitPush(repoPath: string): Promise<{ output?: string; error?: string }>;
  gitCreatePr(repoPath: string): Promise<{ output?: string; error?: string; compare_url?: string }>;
  gitPull(repoPath: string): Promise<{ output?: string; error?: string }>;
  gitBehind(repoPath: string): Promise<{ behind: number; error?: string }>;
  gitWorktreeList(repoPath: string): Promise<{ worktrees?: WorktreeEntry[]; error?: string }>;
  gitWorktreeAdd(repoPath: string, wtPath: string, branch?: string): Promise<{ output?: string; error?: string }>;
  gitWorktreeRemove(repoPath: string, wtPath: string, force?: boolean): Promise<{ output?: string; error?: string }>;
  getServiceStatus(): Promise<{ running: boolean; pid: number | null; port: number; scheme: string; error: string | null }>;
  getAutoStart(): Promise<boolean>;
  setAutoStart(enabled: boolean): Promise<{ success: boolean; error?: string }>;
  trayLocaleUpdate(locale: string): void;
  browserLanguageUpdate(locale: string): void;
  browserAutosaveUpdate(enabled: boolean): void;
  browserOptionsUpdate(opts: Record<string, unknown>): void;
  browserClearSessionData(): Promise<{ success: boolean; error?: string }>;
  browserSaveCredential(entry: { origin: string; username: string; password: string; kind: string; url?: string; created_at?: number }): Promise<{ success: boolean; error?: string }>;
  trayThemeUpdate(themePreference: string): void;
  getInitialTrayData(): Record<string, any>;
  notifyTrayPopupFrameReady(): void;
  traySkinUpdate(skin: string): void;
  /** Switch the host interface size: "medium" (0.85) or "large" (0.95). */
  appearanceInterfaceSize(size: "medium" | "large"): void;
  trayPopupAction(action: string | null, sessionId: string | null): void;
  traySessionsPublish(payload: { normal: any[]; workspace: any[]; workspaces?: any[] }): void;
  trayModeUpdate(mode: string): void;
  onTrayData(callback: (data: {
    sessionsNormal?: any[];
    sessionsWorkspace?: any[];
    workspaces?: Array<{ path: string; name: string; icon_data?: string }>;
    activeMode?: string;
    locale: string;
    theme: string;
  }) => void): () => void;
  onSwitchSession(callback: (sessionId: string) => void): () => void;
  onSwitchWorkspace(callback: (path: string) => void): () => void;
  onQuitRequest(callback: () => void): () => void;
  respondQuitConfirm(allowed: boolean): void;
  browserClearData(): Promise<{ success: boolean; error?: string }>;
  getBookmarks(): Promise<any>;
  setBookmarks(data: any): Promise<{ success: boolean }>;
  addBookmark(entry: { url: string; title: string; faviconUrl?: string }): Promise<{ success: boolean }>;
  removeBookmark(url: string): Promise<{ success: boolean }>;
  getHistory(): Promise<any[]>;
  addHistoryEntry(entry: { url: string; title: string }): Promise<{ success: boolean }>;
  clearHistory(): Promise<{ success: boolean }>;
  getBrowserDownloads(): Promise<any[]>;
  browserDownloadOpen(id: string): Promise<{ success: boolean; error?: string }>;
  browserDownloadShow(id: string): Promise<{ success: boolean }>;
  browserDownloadRemove(id: string): Promise<{ success: boolean }>;
  browserDownloadPause(id: string): Promise<{ success: boolean; error?: string }>;
  browserDownloadResume(id: string): Promise<{ success: boolean; error?: string }>;
  browserDownloadRetry(id: string): Promise<{ success: boolean; error?: string }>;
  backfillBookmarkIcon(url: string): Promise<string | null>;
  onBrowserDownloadProgress(callback: (rec: any) => void): () => void;
  exportFile(options: { content: string; defaultName: string; filters: Array<{ name: string; extensions: string[] }> }): Promise<{ success: boolean; canceled?: boolean; filePath?: string; error?: string }>;
  exportBinary(options: { base64: string; defaultName: string; filters: Array<{ name: string; extensions: string[] }> }): Promise<{ success: boolean; canceled?: boolean; filePath?: string; error?: string }>;
  copyFileTo(options: { sourcePath: string; defaultName: string; filters: Array<{ name: string; extensions: string[] }> }): Promise<{ success: boolean; canceled?: boolean; filePath?: string; error?: string }>;

  // Browser import/export
  detectBrowsers(): Promise<Array<{ id: string; name: string; profilePath: string; hasBookmarks: boolean; hasCookies: boolean; hasHistory: boolean; hasPasswords: boolean }>>;
  importBrowserData(browserId: string, profilePath: string): Promise<{ success: boolean; data?: any; error?: string }>;
  saveImportedBrowserData(data: { bookmarks?: any; history?: any[]; cookies?: any[]; passwords?: any[] }): Promise<{ success: boolean; error?: string }>;
  exportAllBrowserData(): Promise<{ success: boolean; error?: string }>;
  openExternal(url: string): Promise<boolean>;
  getAppVersions(): Promise<{ desktop: string; agent: string }>;
  getLicenseContent(): Promise<string>;
  getDocumentContent(docId: string, region?: string): Promise<string>;
  getDocRegion(): Promise<string>;
  setDocRegion(region: string): Promise<void>;
  onDocRegionChanged(callback: (region: string) => void): () => void;
  openChildWindow(view: string, label: string): Promise<void>;
  openInfoHtml(html: string): Promise<string | null>;
  onChildAddTab(callback: (view: string, label: string) => void): () => void;
  forwardToChild(channel: string, ...args: any[]): void;
  onChildEvent(channel: string, callback: (data: any) => void): () => void;
  openSettings(panel: string): Promise<void>;
  onNewWindow(callback: (url: string, wcId: number) => void): () => void;
  onOpenRoutedUrl(callback: (url: string) => void): () => void;
  openLogs(): Promise<void>;
  getDiagnostics(): Promise<{
    versions: { desktop: string; agent: string };
    dataDir: string;
    logFile: string;
    recentLogs: string[];
    crashFile: string;
    crashCount: number;
    crashes: Array<Record<string, unknown>>;
    checks: Array<{ id: string; status: "ok" | "warn" | "fail"; detail: string }>;
  }>;
  getLogs(filters: {
    fromDate?: string;
    toDate?: string;
    offset?: number;
    limit?: number;
  }): Promise<{
    entries: { timestamp: string; level: string; source: string; message: string; module?: string; extra?: string }[];
    total: number;
    fileExists: boolean;
    rawLines: number;
  }>;
  getLogFileInfo(): Promise<{ exists: boolean; size: number; mtimeMs: number }>;
  clearLogs(): Promise<{ success: boolean }>;
  setWinKeyCapture(enabled: boolean): Promise<void>;
  setPreventSleep(enabled: boolean): Promise<{ success: boolean; error?: string }>;
  onRestartProgress(callback: (data: { progress: number }) => void): () => void;
  restartService(): Promise<{ success: boolean; error?: string }>;
  openFolder(folderPath: string): Promise<boolean>;

  // Browser CDP
  getCdpPort(webContentsId: number): Promise<number>;
  registerCdpWebview(webContentsId: number): Promise<number>;
  unregisterCdpWebview(webContentsId: number): Promise<void>;

  // Agent control overlay broadcast (shared by browser / computer tools)
  agentControlUpdate(active: boolean): void;
  setAgentTakeover(taken: boolean): void;
  /** Task-completion OS notification with the platform default sound. */
  taskCompleteNotify(title: string, body: string): void;
  respondAgentControlRequest(granted: boolean): void;
  onAgentControl(callback: (state: { active: boolean; webContentsId: number | null; takenOver?: boolean; request?: string | null }) => void): () => void;

  // Site info & permissions
  getSiteInfo(url: string): Promise<{ origin: string; isSecure: boolean; cookieCount: number; permissions: Array<{ name: string; granted: boolean }> }>;
  setPermission(origin: string, permission: string, granted: boolean): Promise<{ success: boolean }>;
  /** Every origin/permission decision held in the main process this session. */
  listPermissionGrants(): Promise<Array<{ origin: string; permission: string; granted: boolean }>>;
  getCookiesForOrigin(url: string): Promise<{ cookies: Array<{ name: string; value: string; domain: string; path: string; secure: boolean; httpOnly: boolean; sameSite: string; expirationDate?: number }> }>;
}

/** Global `Window` augmentation exposing the Electron bridge and icon runtime. */
interface Window {
  electronAPI?: ElectronAPI;
  /** Appearance the preload script injects before any page script runs: the
   *  locale and skin the main process has on record. `localeKnown` is false when
   *  no session has reported a locale yet, so the value is a default rather than
   *  observed user data. */
  encreInitialAppearance?: { locale: string; skin: string; localeKnown?: boolean; interfaceSize?: "medium" | "large"; windowMaterial?: "mica" | "acrylic" | "vibrancy" | "none"; trayWindowMaterial?: "mica" | "acrylic" | "vibrancy" | "none"; theme?: "dark" | "light" };
  /** Operating-system identity injected by the preload handshake for the
   *  local account surfaces (settings Account panel + encre-menu quick card). */
  encreLocalAccountInfo?: { username: string; hostname: string; platform: string };
  lucide?: any;
  __initMediaCards?: (scope?: HTMLElement) => void;
  __initInfoCardMedia?: (elOrId: HTMLElement | string) => void;
  __openInfoHtmlCards?: (scope?: HTMLElement) => void;
  __stopAllMedia?: () => void;
}

declare var monaco: any;
declare class EditorView {}

/** Ambient module shim so `import markdown-it` type-checks without bundled types. */
declare module "markdown-it" {
  const MarkdownIt: any;
  export default MarkdownIt;
}
