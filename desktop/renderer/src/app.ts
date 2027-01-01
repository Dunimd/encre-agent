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

console.log("[perf] app.js eval start epoch=" + Date.now());

import { connect, send, sendRetry, sendSwitchBranch, sendRollback, abortConnect } from "./core/ws.js";
import { removeChipWithSeparator, wireChipClose, isChipSeparator, buildChip, ensureChipSeparator, chipLeadingSentinel, ensureChipSentinels, rememberComposerCaret, rememberedComposerRange, insertChip, pruneChipSeparators, MODE_CHIP_SELECTOR, resourceChipSelectorForCommand, pruneResourceChips, pruneExclusiveChips, chipCaretNeighbors, restoreComposerCaretAfterClose } from "./ui/chip.js";
import { COMPOSER_CLIPBOARD_MIME, COMPOSER_CHIP_SELECTOR, serializeComposerSelection, parseComposerClipboard, type ComposerClipboardSegment, type ClipboardChipRecord } from "./ui/composer-clipboard.js";
import { CONNECTOR_ICON, lucideIcon, modelFormRow, subagentGlyph, isCustomIcon, emptyState, emptyCenter, emptyTitle, loadingCenter } from "./ui/primitives.js";
import { handleEvent, init as streamInit, onAutomationShowResult, setRequestedSessionId, onAutomationStreamEvent, refreshAllData, pullBootData, holdNonCriticalPlanes, releaseNonCriticalPlanes, sessionsArrived, getSessionLoadPhase, onSessionLoadChange } from "./core/stream.js";
import { installUiErrorBoundaries, reportUiFault } from "./core/ui_boundary.js";
import { initMotionPolicy, noteMotionLoad, playEnterAnim } from "./core/motion.js";
import { initCompactMode, isCompactMode } from "./core/compact.js";
import { scheduleRender, runScheduledRenderNow, RENDER_PRIORITY } from "./core/render_scheduler.js";
import {
  addUserMessage,
  addMessage,
  startAssistantMessage,
  setSessionState,
  setTheme,
  setThemePreference,
  setThemeSkin,
  THEME_SKINS,
  setActiveToolId,
  setSettings,
  getState,
  subscribe,
  isEnabled,
  resetChat,
  initNotificationPersistence,
  showToast,
  clearAttachments,
  setInputMode,
  clearMessages,
  setSessionId,
  setActiveWorkspace,
  addAttachments,
  clearQueuedPrompts,
  removeLastMessage,
  setSubAgentView,
  clearSubAgentBreadcrumb,
  restoreMessages,
  removeBranchMessages,
  realUserMessages,
  clearAllNotifications,
  getUnreadCount,
  openRoutedLink,
  removeAttachment,
  attachmentPathKey,
  addSystemMessage,
} from "./core/state.js";
import { Chat, formatAgentLabel, getAgentName } from "./chat/chat.js";
import { registerQueueSource } from "./chat/queue-panel.js";
import { registerBackgroundTerminalSource } from "./chat/background-terminals.js";
import { isFirmianaSession, isFirmianaMode, setFirmianaMode, getFirmianaDisplayName, FIRMIANA_SESSION_ID } from "./chat/firmiana_profile.js";
import { loadFirmianaStatus } from "./features/firmiana/firmiana.js";
import { initTooltip } from "./ui/tooltip.js";
import { initScrollbarReveal } from "./ui/scrollbar-reveal.js";
import { initDynamicGlass } from "./ui/glass.js";
import { installSelectionActionBar, getComposerQuote, setComposerQuote } from "./ui/selection-action-bar.js";
import { renderCrumbs, type CrumbLevel } from "./ui/crumbs.js";
import { SplashScreen } from "./ui/splash.js";
import { Tools } from "./features/tools.js";
import { dispatchBrowserShortcut } from "./features/browser.js";
import { Settings, type PanelId } from "./settings/settings.js";
import { resolveLocalAccount } from "./settings/account.js";
import { Files, getFileIcon, getFolderIcon, sortDirectoryEntries, fetchDirectoryEntries, attachPlaceholder, buildAttachChip } from "./features/files.js";
import { terminalIconDataUri } from "./ui/icons.js";
import { Session, showRenameDialogForSession } from "./session/session.js";
import { ViewManager } from "./ui/viewmanager.js";
import { Search, commandActions } from "./features/search.js";
import { Agents } from "./features/agents.js";
import { Market } from "./features/market.js";
import { Notifications } from "./ui/notifications.js";
import { Workspace, WorkspaceManager } from "./session/workspace.js";
import { Permissions } from "./ui/permissions.js";
import { AutomationPanel } from "./session/automation_panel.js";
import { Automation } from "./session/automation.js";
import { ModeTransitionManager, type AppMode } from "./chat/mode-transition.js";
import { SessionInner, TabDef } from "./session/session_inner.js";
import { t, getLocale, onLocaleChange, applyI18n, setLocale, initLocale, LOCALES, getIntlLocale, ensureLocale } from "./features/i18n.js";
import { ensureComputerControlOverlay } from "./features/computer-control.js";
import { Dialog } from "./ui/dialog.js";
import { closeEphemeralSurfaces, isChatContentVisible, registerSurface, unregisterSurface } from "./core/scope.js";
import { applyTabTooltip } from "./ui/tab-tooltip.js";
import { lookupShortcut, augmentTitle, formatShortcut, platformLabel } from "./ui/shortcut-display.js";
import { scopeAllows } from "./ui/keybind-scope.js";
import type { Message } from "./core/types.js";
import { SLASH_COMMANDS, matchingSlashCommands, parseSlashInput, commandChipLabel, isSlashCommandAvailable, type SlashCommand, type SlashCommandRuntime } from "./ui/slash-commands.js";
import { SESSION_MODES, findSessionMode, parseSessionModeInput, modeChipLabel } from "./ui/session-modes.js";
import { pluginContributionReady, pluginAgentsCatalog, pluginSkillsCatalog, PLUGIN_STATES_CHANGED } from "./core/plugin_info.js";
import { FLOAT_MARGIN, showAnchoredDropdown, showContextMenu, renderContextMenuItems, clearContextTargets } from "./ui/context-menu.js";
import { pluginMenuSpecs } from "./features/plugin_contributions.js";
import { initDocks, registerDock, registerDockSource, resetDocks, refreshDocks, setDockOpen, getActiveDockMode, startModeTicker, setConfirmedMode, type ModeRunState } from "./features/pending-dock.js";
import type { SlashDriveConfig } from "./core/types.js";
import { escapeHtml } from "./core/text.js";
import { animateWidthPanelState, readPanelExpandedWidth, hideAnimated, showAnimated, hideViewAnimated, removeAnimated } from "./ui/animate.js";
import { mountPanelEditor, type PanelEditorHandle } from "./ui/panel_editor.js";
import { resetDemoLabels, isDemoMode, demoTaskName } from "./features/demo_mode.js";
import { parseJsonArray } from "./core/json.js";
import { EALoader } from "./features/ealoader.js";
import { runFold, newFoldState, settleFold, type FoldSurface } from "./ui/input-fold.js";
import { bindSummaryPanelImpl, isSummaryPanelOpenImpl, showSummaryPanelImpl, openSummaryPanelImpl, closeSummaryPanelImpl, renderSummaryPanelImpl, spFmtTokensImpl, spCtxSegmentsImpl, spCtxBarHtmlImpl, renderContextRingImpl, renderSummaryContextImpl, renderSummaryContextDetailImpl, renderSummaryProgressImpl, renderSummaryArtifactsImpl, renderSummaryReferencesImpl } from "./app-summary-panel.js";
import { initKeybindActionsImpl, applyShortcutHintsImpl, toggleShortcutsCardImpl, bindKeyboardShortcutsImpl } from "./app-keybinds.js";
import { modelProviderDisplayNameImpl, modelProviderTooltipTextImpl, bindInputModelSelectorImpl } from "./app-model-selector.js";

(window as any).__state_setActiveToolId = setActiveToolId;
(window as any).sendRetry = sendRetry;
(window as any).sendSwitchBranch = sendSwitchBranch;
(window as any).sendRollback = sendRollback;

/** Payload of the "Continue" button on an interrupted turn. It has to read like a
 *  user message: a bare word, capital C, no trailing punctuation. */
const CONTINUE_PROMPT = "Continue";

class App {
  private chat: Chat;
  private splash: SplashScreen;
  private tools: Tools;
  private settings: Settings;
  private files!: Files;
  private session!: Session;
  private viewManager!: ViewManager;
  private notifications!: Notifications;
  private permissions: Permissions;
  private workspace!: Workspace;
  private workspaceManager!: WorkspaceManager;
  private automationPanel!: AutomationPanel;
  private automation!: Automation;
  private market!: Market;
  private modeTransition!: ModeTransitionManager;
  private _contentLoading = false;
  private _contentLoadingSid: string | null = null;
  private sessionInner!: SessionInner;
  private search!: Search;
  private agents!: Agents;
  private input: HTMLTextAreaElement;
  private btnSend: HTMLButtonElement;
  private btnStop: HTMLButtonElement;
  private tokenCountEl: HTMLElement;
  private welcomeScreen: HTMLElement;
  private messageList: HTMLElement;
  /** Resolved from the DOM on every access rather than cached in the
   *  constructor: the summary panel is toggled from several places and a
   *  captured node silently goes stale if it is ever re-created, which leaves
   *  the toggle reading the visibility of a detached element. */
  private get summaryPanel(): HTMLElement {
    return document.getElementById("summary-panel") as HTMLElement;
  }
  private userToggledSidebar = false;
  private _slashActive = false;
  private _currentModeCommand = "";
  private _persistentMode = "";
  private _summaryDoneCollapsed: boolean | null = null;
  /** Session id the summary panel content currently belongs to. */
  private _summarySessionId = "";
  /** Whether the summary panel is showing the context-usage detail page
   *  instead of the stacked sections (model-picker style subpage). */
  private _summaryCtxDetail = false;
  /** Per-group collapsed state for summary reference groups. */
  private _refCollapsedState: Map<string, boolean> = new Map();
  /** Workspace attachment browser state (workspace-mode "+" → Add attachment):
   *  root = active workspace path, dir = directory currently listed. */
  private _attachRoot = "";
  private _attachDir = "";
  private _attachSeq = 0;
  /** Active progressive directory stream id (see listDirectoryStream). */
  private _attachStreamId = "";
  /** Active slash *command* (distinct from a mode).  Mirrors the backend
   *  ``session.metadata["active_command"]`` slot: a sticky prompt injection
   *  that stays across turns until cleared.  ``null`` = no command active. */
  private _activeCommand: { name: string; prompt?: string; icon?: string; title?: string } | null = null;
  private _welcomeTitleAnimating = false;
  /** True once the <-> workspace content-entrance listener is attached. */
  private _modeEnterBound = false;
  /** True once the sidebar mode-entrance listener is attached. */
  private _sidebarEnterBound = false;
  /** ?child= view this ESD window was created with, mounted once tabs exist. */
  private _initialChildView = "";
  private _initialChildLabel = "";
  /** Origin →permissions the page asked for, refreshed on a short TTL. */
  private _permCache = new Map<string, { list: Array<{ name: string; granted: boolean }>; at: number }>();
  private _activeAutomationJobId = "";
  private _keybindActions: Record<string, () => void> = {};
  private _inputHistory: string[] = [];
  private _inputHistoryIdx: number = -1;
  /** Debounce timer for localStorage draft persistence (one write per typing burst). */
  private _draftPersistTimer: number | null = null;
  /** Per-session unsent input drafts, keyed by session id.  Saved while the
   *  user types and restored when the session becomes active again so that
   *  switching away and back does not lose what was being composed. */
  private _drafts = new Map<string, string>();
  private _shortcutsApplied: boolean = false;
  private _shortcutSub: (() => void) | undefined;
  /** Pending auto-resize animation frame for the composer */
  private _inputResizeRaf = 0;
  /** True while the composer is in its expanded (taller) mode. Mirrors the
   *  `.expanded` class; kept for callers that need the state synchronously. */
  private _inputExpanded = false;
  /** Cached flow height of `#input-area`, used as the overlay placeholder. */
  private _inputNaturalHeight = 0;
  /** ResizeObserver that keeps `_inputNaturalHeight` fresh. */
  private _inputAreaResizeObs: ResizeObserver | null = null;
  /**
   * Pending rAF that lands the expanded editor's viewport on the last line.
   * Deferred on purpose —see `scheduleInputScrollToEnd()`.
   */
  private _inputScrollEndRaf = 0;
  /** The home composer's fold, driven by the SAME `runFold` as dialog editors.
   *  It is the floating variant: `onBeforeExpand` writes the placeholder,
   *  `onSettled` hands the overlay back to the flow. */
  private _inputFold!: FoldSurface;
  private inputExpandBtn: HTMLButtonElement;
  private inputArea: HTMLElement;

  constructor() {
    this.input = document.getElementById("prompt-input") as HTMLTextAreaElement;
    this.inputExpandBtn = document.getElementById("btn-input-expand") as HTMLButtonElement;
    this.inputArea = document.getElementById("input-area")!;
    // Mirror `#input-area`'s natural height so we can preserve the chat
    // container's geometry when the composer floats (setInputExpanded).
    // Updating `padding-bottom` is gated by the expanded state and lives
    // in syncInputAreaHeight() —this observer only refreshes the cache.
    this._inputAreaResizeObs = new ResizeObserver(() => this.refreshInputNaturalHeight());
    this._inputAreaResizeObs.observe(this.inputArea);
    // The floating variant of the one shared fold driver. All motion/timing
    // is in runFold + design-system.css; this only supplies the composer's
    // differences: which class marks expansion, and the overlay/placeholder
    // hooks that keep the transcript geometrically still.
    this._inputFold = {
      el: this.input,
      expandedClass: "expanded",
      restHeight: 0,
      state: newFoldState(),
      measureRest: () => this.collapsedInputHeight(),
      onBeforeExpand: () => {
        const h = this.inputArea.offsetHeight;
        if (h > 0) this._inputNaturalHeight = h;
        this._inputExpanded = true;
        this.syncInputAreaHeight(); // placeholder BEFORE leaving the flow
        this.inputArea.classList.add("input-expanded");
      },
      onSettled: (expanded) => {
        if (expanded) return;
        // Folder just finished: give the slot back in one synchronous block.
        this.finishCollapseHandoff();
        this.updateInputExpandButton();
      },
    };
    this.refreshInputNaturalHeight();
    // Re-apply the overlay padding after viewport changes (the composer
    // itself is observed, so this is mostly belt-and-braces).
    window.addEventListener("resize", () => this.refreshInputNaturalHeight());
    this.btnSend = document.getElementById("btn-send") as HTMLButtonElement;
    this.btnStop = document.getElementById("btn-stop") as HTMLButtonElement;
    this.tokenCountEl = document.getElementById("token-count")!;
    this.welcomeScreen = document.getElementById("welcome-screen")!;
    this.messageList = document.getElementById("message-list")!;

    // Expose the cleanup function on window so other modules (settings,
    // search, etc.) can request a content-area reset without needing a
    // direct import.  Use a getter that re-binds to ``this`` so callers
    // always invoke the bound method even after hot-reloads.
    (window as any).__appCleanupContentArea = (opts?: { keepAutomationFlag?: boolean }) =>
      this.cleanupContentArea(opts);
    // Single navigation gate: any view switch that leaves settings closes
    // settings first (awaiting the dirty-discard prompt when needed) and only
    // runs the action once the close is confirmed. Every module that navigates
    // outside settings funnels through this or the guarded hooks below.
    (window as any).__appLeaveSettings = (action: () => void) => this.leaveSettings(action);
    // Single entry for other modules (search results, sidebar rows, etc.) to
    // open a session through the ordinary sidebar-switch contract (close
    // sibling sidebar views, reset the transcript, resume the target).
    (window as any).__appResumeSession = (sid: string, opts?: { workspace?: string }) =>
      this.resumeSession(sid, opts);
    // Single entry for other modules to switch to a workspace (search results,
    // workspace manager). Same leave-settings gate as session switches.
    (window as any).__appOpenWorkspace = (path: string) => {
      if (!path) return;
      this.leaveSettings(() => {
        const requestId = crypto.randomUUID();
        setRequestedSessionId("", requestId);
        send({ type: "open_workspace", path, request_id: requestId });
      });
    };
    // Re-clicking the already-active task row must still close a sidebar
    // overlay (automation page / plugin market) covering that conversation.
    (window as any).__appRevealChatView = () => {
      this.leaveSettings(() => {
        this.closeAutomationPage(true);
        this.market?.close(true);
        this.syncContentLoading();
      });
    };
    // Session-content loading has one owner: stream's pending-resume phase
    // drives App.syncContentLoading; Chat only decides whether to blank its
    // tape behind the overlay. No renderer→app callback bridge is needed.
    subscribe(() => this.syncContentLoading(), ["sessionId", "messages"]);
    onSessionLoadChange(() => this.syncContentLoading());
    // The backend deletes a conversation on its own when its last remaining
    // turn is removed (`session_deleted`). stream.ts only owns state, so it
    // routes the chrome teardown through this hook —leaving the dead session
    // has to look exactly like a user-driven session switch.
    (window as any).__appLeaveRemovedSession = (sid: string) => this.leaveRemovedSession(sid);
    // Expose the app instance on window so stream.ts can update the mode chip
    (window as any).__app = this;
    // Composer width animations switch on after the first frame: the initial
    // welcome layout must not play a shrink on launch.  See `composer-ready`
    // in styles.css.
    requestAnimationFrame(() => document.body.classList.add("composer-ready"));
    // The window boots into a conversation view; automation drops this class
    // while it owns the content area (see AutomationPanel.show/hide).
    document.body.classList.add("session-view");
    // Restore drafts and sent-input history persisted by a previous run so
    // an app restart does not wipe what the user was composing.
    this.loadPersistedInputState();

    this.splash = new SplashScreen();
    this.chat = new Chat();
    // Expose chat render so settings can refresh the message list after
    // the settings overlay tears down the chat DOM.
    (window as any).__chatRender = () => this.chat.render();
    // Force a full re-render (resets the render-key cache) -- needed after
    // cleanupContentArea() empties #message-list, because a plain render()
    // would see the unchanged render key and skip fullRender, leaving the
    // chat blank when returning from settings.
    (window as any).__chatForceRender = () => this.chat.renderForce();
    // Replay the content-area entrance. Exposed for the same reason as the
    // two hooks above: returning from settings rebuilds the chat DOM, and
    // without this the content simply snaps back into place.
    (window as any).__appContentEnter = () => this.replayContentEnter();
    // Re-expand the app-level sidebar after the session inner sidebar is
    // hidden. Guards on userToggledSidebar so a manual collapse is respected,
    // and on viewport width so a genuinely narrow window stays collapsed
    // (the sidebar would only overlay content there anyway).
    (window as any).__appRestoreSidebar = () => this.restoreAppSidebar();
    (window as any).__appSetSidebarCollapsed = (collapsed: boolean) =>
      this.setAppSidebarCollapsed(collapsed);
    (window as any).__appCloseContentViews = (immediate = false) => {
      this.closeContentViews(immediate);
    };
    // The market's "Installed" button hands over to settings' "Plugins" panel: installed
    // management lives there (one list, one set of rules), so the market does
    // not grow a second copy of it.  Exposed as a window hook because the
    // market view has no reference to the Settings instance.
    (window as any).__encreOpenSettings = (panel?: string) => {
      this.settings.open();
      if (panel) this.settings.switchPanel(panel as Parameters<Settings["switchPanel"]>[0]);
    };
    // Plugin detail pages hand off to one MCP server's configuration editor.
    (window as any).__encreOpenMcpServer = (name: string) => {
      this.settings.open();
      this.settings.openMcpServerConfig(name);
    };
    this.tools = new Tools();
this.settings = new Settings();
    this.permissions = new Permissions();
    streamInit(this.chat, this.tools, this.permissions, this.settings);
    this.bindGlobalLinkInterceptor();
    this.bindInput();
    this.updatePlaceholder();
    this.bindSummaryPanel();
    this.bindSearchOverlay();
    this.initKeybindActions();
    this.bindKeyboardShortcuts();
    this.applyShortcutHints();
    this.initTheme();
    initTooltip();
    initScrollbarReveal();
    installSelectionActionBar();
    this.bindResponsiveSidebar();

    // Forward workspace mode to tray + refresh dual session list on mode change
    let lastTrayMode = "";
    ;
    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });

    subscribe(() => {
      const mode = getState().workspaceMode;
      if (mode && mode !== lastTrayMode) {
        lastTrayMode = mode;
        if (window.electronAPI) {
          window.electronAPI.trayModeUpdate(mode);
        }
        // Tray sessions (normal+workspace) come from the unified sessions_all
        // push —nothing new to fetch on a tray view switch.
      }
    }, ["workspaceMode"]);

    // Update stats display when telemetry changes. "messages" changes on
    // every streamed token, but the token counts it feeds only change at turn
    // boundaries, so coalesce the O(history) rescan behind a short timer.
    let statsTimer = 0;
    subscribe(() => {
      if (statsTimer) return;
      statsTimer = window.setTimeout(() => {
        statsTimer = 0;
        this.updateStats();
      }, 250);
    }, ["messages", "telemetry"]);

    // Auto-update send/stop button: show send when input has text,
    // show stop only when running AND input is empty.
    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });

    subscribe(() => {
      // One authority for the send↔stop swap (it also keeps Firmiana free of the
      // run-state control); this subscription only resets its transient state.
      this.updateSendButton();
      this.btnStop.classList.remove("cancelling");
      this.btnStop.style.pointerEvents = "";
    }, ["running", "attachments", "inputMode"]);

    // Sync inputMode state changes to the input border / chip via the
    // single updateChipState() path.  Writing data-input-mode directly from
    // state.inputMode while updateChipState() writes it from
    // _persistentMode would give two sources fighting over one attribute.
    // Both funnel through effectiveMode() (chip OR persistent), so the border
    // always reflects the mode that will actually be sent.
    let prevInputMode = "";

    subscribe(() => {
      const s = getState();
      if (s.inputMode !== prevInputMode) {
        prevInputMode = s.inputMode;
        this.updateChipState();
      }
    }, ["inputMode"]);

    // Update session bar name when session changes. `messages` itself mutates
    // on every token but the bar only uses its count (empty vs non-empty), so
    // a token that does not change the count must not re-run the O(sessions)
    // lookup behind updateSessionBarName().
    let barMsgCount = getState().messages.length;
    subscribe((changed) => {
      const count = getState().messages.length;
      if (changed && changed.size === 1 && changed.has("messages") && count === barMsgCount) return;
      barMsgCount = count;
      this.updateSessionBarName();
    }, ["messages", "subAgentView", "subAgentBreadcrumb", "sessionsList", "sessionId"]);
    subscribe(() => this.updatePlaceholder(), ["workspaceMode", "inputMode"]);
    // Firmiana presentation follows the selected session immediately. Waiting
    // for session_ready left `firmiana-mode` on while a history/workspace row
    // loaded, so the ordinary transcript inherited Firmiana's bubble skin.
    subscribe(() => {
      if (!isFirmianaSession(getState().sessionId)) setFirmianaMode(false);
    }, ["sessionId"]);
    // The dock row (squares above the composer) registers the execution dock
    // (submit queue + terminal-tool background shells) and the mode dock
    // (persistent display + run-state machine for goal / spec / model-pool).
    // Sources register through registerDockSource() and never touch the dock
    // internals.
    this.setupDocks();
    registerQueueSource({
      loadForEdit: (text, mode) => this.loadQueuedPromptForEdit(text, mode),
    });
    registerBackgroundTerminalSource();

    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });

    // Child window mode —detect ?child=VIEW_NAME from URL
    const params = new URLSearchParams(window.location.search);
    const childView = params.get("child");
    if (childView) {
      // Stored, not mounted here: the tab area (sessionInner) does not exist
      // yet during construction; mountInitialChildView opens it once, later.
      this._initialChildView = childView;
      this._initialChildLabel = params.get("label") || childView;
      this.enterChildMode();
    }

    // Defer non-critical module initialization (Files, Session, Workspace,
    // Automation, etc.) so the constructor returns quickly and the splash
    // can hide earlier.  Use a double-rAF (NOT a microtask) so the heavy
    // init runs AFTER the first paint —the splash is visible immediately
    // and the deferred work happens in the gap while the renderer waits for
    // the backend WS handshake.
    App.onFrames(() => this.initDeferred(), 2, 1000);
  }

  /**
   * Run `fn` after `frames` animation frames, but never later than `boundMs`.
   *
   * Chromium does not schedule requestAnimationFrame while it considers the
   * page hidden, and the window is revealed by the main process on
   * `ready-to-show` —a point at which its occlusion/visibility state has not
   * necessarily caught up. Anything gated on a bare rAF therefore waits for
   * the next activation change rather than the next frame, which is how boot
   * ends up half-initialised with an unresponsive-looking window.
   */
  private static onFrames(fn: () => void, frames: number, boundMs: number): void {
    let fired = false;
    const run = () => {
      if (fired) return;
      fired = true;
      clearTimeout(bound);
      fn();
    };
    const bound = setTimeout(run, boundMs);
    let left = frames;
    const step = () => {
      if (--left <= 0) run();
      else requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /**
   * Run a navigation action only after settings is closed. Synchronous when
   * there is no dirty draft; when the discard prompt is needed the action runs
   * only after the user confirms. Cancelling keeps settings open and aborts
   * the navigation.
   */
  public leaveSettings(action: () => void): void {
    if (!this.settings?.isOpen()) {
      action();
      return;
    }
    const result = this.settings.close();
    if (result === true) {
      action();
    } else if (result === false) {
      return;
    } else {
      void result.then((closed) => { if (closed) action(); });
    }
  }

  /** Open Settings at a given destination. Most callers pass a plain
   *  `PanelId`; the `"<panel>-<surface>"` form (currently `assist-browser`)
   *  drills into one auxiliary-surface card inside the Assist panel, where the
   *  standalone Browser settings page now lives. Connector destinations may
   *  also pass the initial IM/MCP sub-view. */
  private openSettingsPanel(panel?: string, connectorMode?: "im" | "mcp"): void {
    // The ESD must never render the full settings UI itself: its child-mode
    // shell hides #main-content, so the panels open in a broken surface.  Any
    // request arriving here from a child window is routed to the MAIN window
    // via IPC instead (the handler above opens settings there and raises it).
    if (document.body.classList.contains("child-mode")) {
      void window.electronAPI?.openSettings?.(panel || "");
      return;
    }
    this.settings.open();
    if (!panel) return;
    const assistPrefix = "assist-";
    if (panel.startsWith(assistPrefix)) {
      this.settings.openAssistSurface(panel.slice(assistPrefix.length) as "terminal" | "editor" | "review" | "browser");
      return;
    }
    if (panel === "gateway" && (connectorMode === "im" || connectorMode === "mcp")) {
      this.settings.setConnectorMode(connectorMode);
    }
    this.settings.switchPanel(panel as PanelId);
  }

  private initDeferred(): void {
    // Module initialization (deferred to reduce constructor time)
    window.addEventListener("open-settings-panel", ((e: CustomEvent) => {
      this.openSettingsPanel(e.detail?.panel, e.detail?.connectorMode);
    }) as EventListener);
    if (window.electronAPI) {
      window.electronAPI.onChildEvent("open-settings-panel", (panel: string) => {
        this.openSettingsPanel(panel);
      });
    }
    this.files = new Files(this.input);

    this.session = new Session();
    this.viewManager = new ViewManager();
    this.search = new Search();
    this.registerCommandActions();
    this.agents = new Agents();
    this.market = new Market();
    this.notifications = new Notifications();
    // Keep the Encre menu's unread counter in sync (viewing/dismissing changes it).
    this.notifications.onUnreadCountChange = () => this.refreshEncreMenu();
    initNotificationPersistence(() => this.notifications.syncSeenIds());
    this.initEncreMenu();
    this.workspace = new Workspace();
    this.workspaceManager = new WorkspaceManager(this.workspace);
    this.automationPanel = new AutomationPanel();
    this.automation = new Automation();
    this.automation.setChatRenderer(this.chat);

    this.automationPanel.onShow = () => {
      // The view is already on screen when this fires, so the configured list
      // and the run history are painted on the next frame instead of inside
      // the click's frame — the page appears immediately and the tables fill
      // in right after. Same scheduler key as the panel's own data updates,
      // so a burst of automation frames still coalesces into one paint.
      scheduleRender("automation", () => this.automation.render(), RENDER_PRIORITY.automation);
    };
    onAutomationShowResult((result: any) => {
      this.automation.updateExecutionResult(result);
    });
    onAutomationStreamEvent((event) => {
      const { job_id, event_type, event_data } = event;
      if (event_type === "start") {
        this._activeAutomationJobId = job_id;
        const data = event_data as any;
        const autoOpen = isEnabled(getState().settings?.automation_auto_open_view);
        if (!autoOpen) return;
        // Automation is exclusive with every other sidebar content view: open
        // it through the same entry as the sidebar button so a live session /
        // Firmiana / plugin market is left first.
        this.openAutomationPage();
        this.automation.openExecution({
          id: job_id, job_id, name: data.name || t("app.automationDefaultName"),
          prompt: data.prompt || "", result: "", tag: "", state: "RUNNING",
          session_id: data.session_id, messages: [],
        });
        return;
      }
      this.automation.updateExecution(job_id, event_type, event_data as Record<string, unknown>);
      if (event_type === "finish") this._activeAutomationJobId = "";
    });

    const onAnyModeChange = (): void => {
      // A normal ⇄ workspace switch is a departure from Firmiana. Clear the
      // presentation before the content is rebuilt, never after session_ready.
      setFirmianaMode(false);
      // Was this switch already carried by the automation panel's own
      // slide? If so the area-level move is the transition, and stacking a
      // second entrance on the content underneath it would just fight the
      // slide. Only the chat-side switch (normal ⇒workspace) needs one.
      const viaAutomation = this.automationPanel.isActive;
      this.automationPanel.hide();
      this.closeSessionInnerSidebar();
      this.cleanupContentArea({ keepAutomationFlag: false });
      // Mode switches (normal →workspace →automation) never trigger session_ready,
      // so restore the active session's draft here after cleanup saved it.
      this.restoreDraft();
      this.chat.render();
      this._welcomeTitleAnimating = true;
      this.updatePlaceholder();
      this.animateWelcomeTitle(getState().workspaceMode);
      if (!viaAutomation) this.replayContentEnter();
    };
    this.workspace.onModeChange = onAnyModeChange;
    this.modeTransition = new ModeTransitionManager({
      workspace: this.workspace,
      automationPanel: this.automationPanel,
      onModeChange: onAnyModeChange,
      onLeaveAutomation: () => {
        if (this.automation.isDetailVisible()) this.automation.hideDetail();
      },
    });

    // Button bindings reference automation/automationPanel/modeTransition/
    // files, so they must run after those deferred modules exist.
    this.bindToolbarButtons();

    let _lastWsMode = "";
    subscribe(() => {
      const mode = getState().workspaceMode;
      if (mode === _lastWsMode) return;
      _lastWsMode = mode;
      const appEl = document.getElementById("app");
      if (mode === "workspace") {
        appEl?.classList.add("workspace-mode");
      } else {
        appEl?.classList.remove("workspace-mode");
      }
    }, ["workspaceMode"]);
    this.sessionInner = new SessionInner();
    this.chat.onViewChanges = (path: string) => {
      const st = getState();
      const artifact = st.artifacts.find(a => a.path === path);
      this.sessionInner.showReviewTab(path, artifact || undefined);
    };
    // Files/images the model mentioned open in the in-app file viewer
    // (content-area tabs) —never the Encre Agent Desktop Subwindow (ESD) sub-app or the system browser.
    this.chat.onOpenFile = (path: string, line?: number) => {
      void this.sessionInner.openFileInEditor(path, line);
    };
    // "Continue" on an interrupted turn: send the resume prompt as the user would.
    this.chat.onResume = () => this.resumeInterrupted();
    (window as any).__sessionInner = this.sessionInner;
    // Sidebar panels (Team member detail) reuse the chat timeline renderer so
    // sub-agent transcripts look identical to the normal conversation view.
    (window as any).__renderSubAgentInto = (container: HTMLElement, messages: any[], isRunning: boolean) => {
      this.chat.renderSubAgentInto(container, messages, isRunning);
    };
    (window as any).__openOrchestrationSidebar = (toolCallId?: string) => {
      this.sessionInner.openOrchestrationTab(toolCallId);
    };
    (window as any).__workspaceMgr = this.workspaceManager;

    // ESD boot: the tab strip belongs on the title row (ESD · tabs · window
    // buttons), so the hosted page starts directly below it.
    this.hostTabStripInHeader();
    this.mountInitialChildView();

    // Forward locale to tray
    let lastTrayLocale = "";
    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });
    subscribe(() => {
      const locale = getState().settings.language as string;
      if (locale && locale !== lastTrayLocale) {
        lastTrayLocale = locale;
        // Demo mode runs a transient English look-alike; never let it reach
        // the main-process locale cache (it persists across restarts).
        if (isEnabled(getState().settings.demo_mode)) return;
        if (window.electronAPI) {
          window.electronAPI.trayLocaleUpdate(locale);
          window.electronAPI.browserLanguageUpdate(locale);
        }
      }
    }, ["settings"]);

    // Demo mode: while enabled, force the English locale and the light theme
    // and lock them in-memory only. The user's real preferences are snapshotted
    // before the override and restored when demo mode is turned off —backend
    // config and persisted settings are never rewritten.
    //
    // Demo mode is SESSION-SCOPED: the flag lives in memory + sessionStorage
    // (never persisted to the backend), so a fresh app start always begins
    // with demo mode off and the persisted language/theme untouched.
    let lastDemoMode: boolean | null = null;
    subscribe(() => {
      const st = getState().settings;
      let on = isEnabled(st.demo_mode);
      if (lastDemoMode === null) {
        // First settings arrival in this window session.
        if (!on && sessionStorage.getItem("encre-demo-mode") === "1") {
          // Same window, page reloaded: re-activate demo mode from the
          // session marker (memory settings were reset by the reload).
          setSettings({ ...st, demo_mode: "true" });
          return; // re-enter this handler on the settings change
        }
        if (on) {
          // Stale persisted flag from an older build (demo mode was once
          // saved to the backend): clear it so a restart never boots in demo.
          send({ type: "configure", config: { demo_mode: "false" } });
        } else {
          // Fresh start, demo was never on: this is NOT an on->off
          // transition, so the restore branch below must not run. At this
          // point settings.language is typically unpopulated (config_data
          // has not arrived yet, so the backend ui_settings bag has not been
          // merged), so restoring would setLocale("en") — pinning the locale to
          // explicit and permanently blocking backend language adoption
          // (adoptBackendLocale) — and would overwrite the user's real pick.
          // Record the baseline and refresh the tray only.
          lastDemoMode = false;
          resetDemoLabels();
          if (!on) window.electronAPI?.trayLocaleUpdate?.(getLocale());
          window.electronAPI?.trayThemeUpdate?.(getState().themePreference);
          return;
        }
      }
      if (on === lastDemoMode) return;
      lastDemoMode = on;
      if (on) {
        setLocale("en");
        // setLocale persists the locale to localStorage —put the real value
        // straight back so an app kill mid-demo never loses the user's choice.
        const realLang = getState().settings.language;
        if (typeof realLang === "string" && (LOCALES as readonly string[]).includes(realLang)) {
          localStorage.setItem("encre-locale", realLang);
        }
        setThemePreference("light");
        setTheme("light");
        // NOTE: no setSettings here. `settings.language`/`theme` stay mirroring
        // the backend (demo never sends configure), so "what the user picked"
        // remains readable below on disable —an in-memory snapshot would
        // go stale when the user changed language mid-demo and then clobber
        // the newer choice (and the locale cache) on restore.
      } else {
        // Restore from the live state, which still mirrors the backend's
        // persisted values (demo never rewrote them).
        const st = getState().settings;
        const lang = typeof st.language === "string" && (LOCALES as readonly string[]).includes(st.language) ? st.language : "en";
        const theme = st.theme === "dark" || st.theme === "light" || st.theme === "system" ? st.theme : "system";
        if ((LOCALES as readonly string[]).includes(lang)) setLocale(lang as any);
        setThemePreference(theme as "system" | "dark" | "light");
        setTheme(theme === "dark" ? "dark" : "light");
        // Write both persisted markers back: covers a stale "light"/"en"
        // left in localStorage by older builds that persisted demo mode.
        localStorage.setItem("encre-locale", lang);
        localStorage.setItem("encre-theme", theme);
      }
      resetDemoLabels();
      // Refresh the tray + main-process locale cache. Only when demo turned
      // OFF: while it is on, getLocale() is the transient "en" appearance and
      // must never reach the persistent cache (a hard kill mid-demo would
      // otherwise boot the next session in English).
      if (!on) {
        window.electronAPI?.trayLocaleUpdate?.(getLocale());
      }
      window.electronAPI?.trayThemeUpdate?.(getState().themePreference);
    }, ["settings"]);

    // Forward the browser credential auto-save flag to the main process so
    // the encrypted store accepts (or ignores) captured entries. Only a
    // literal "false" disables it —unset defaults to enabled.
    let lastAutosave: boolean | null = null;
    subscribe(() => {
      const v = getState().settings.browser_autosave_credentials;
      const on = !(v === "false" || v === false);
      if (on !== lastAutosave) {
        lastAutosave = on;
        window.electronAPI?.browserAutosaveUpdate?.(on);
      }
    }, ["settings"]);

    // Forward every browser switch to the main process.  Most are read there
    // per request / per prompt, so this only has to keep the two copies in
    // sync; the few Chromium caches per-guest are re-applied by the handler.
    const browserInt = (v: unknown, d: number): number => {
      const n = typeof v === "number" ? v : parseInt(String(v ?? ""), 10);
      return Number.isFinite(n) ? n : d;
    };
    // Mirror the app-wide Device Permissions switches to the in-app browser:
    // location -> geolocation, display -> display-capture, input -> media /
    // clipboard / pointer lock, system -> notifications.
    const devicePermissionCategories = [
      "system", "hardware", "gpu", "display", "network", "location", "sensors", "battery", "input",
    ] as const;
    const resolveDevicePermissions = (s: Record<string, any>): Record<string, boolean> => {
      let raw: any = s.device_permissions;
      if (typeof raw === "string") {
        try { raw = JSON.parse(raw); } catch { raw = {}; }
      }
      const master = s.device_context_enabled === undefined ? true : isEnabled(s.device_context_enabled);
      const out: Record<string, boolean> = {};
      for (const cat of devicePermissionCategories) {
        const v = raw && typeof raw === "object" ? raw[cat] : undefined;
        const allowed = v === undefined ? true : typeof v === "string" ? isEnabled(v) : Boolean(v);
        out[cat] = master && allowed;
      }
      return out;
    };
    let lastBrowserOpts = "";
    subscribe(() => {
      const s = getState().settings;
      const opts = {
        doNotTrack: isEnabled(s.browser_do_not_track),
        denyPermissions: isEnabled(s.browser_deny_site_permissions),
        ...(s.device_context_enabled === undefined && s.device_permissions === undefined
          ? {}
          : { devicePermissions: resolveDevicePermissions(s) }),
        blockThirdPartyCookies: isEnabled(s.browser_block_third_party_cookies),
        downloadDir: typeof s.browser_download_dir === "string" && s.browser_download_dir !== "default"
          ? s.browser_download_dir : "",
        forceLightPage: s.browser_force_light_page === undefined ? true : isEnabled(s.browser_force_light_page),
        mobileIdentity: s.browser_identity === "mobile",
        historyLimit: browserInt(s.browser_history_limit, 5000),
        // Omit zoomFactor while the setting has not arrived yet: a freshly
        // spawned window (the ESD sub-app) starts with an empty local
        // snapshot, and pushing the fallback here would clobber the global
        // factor main already applied —resetting every open guest.
        ...(s.browser_zoom_percent === undefined
          ? {}
          : { zoomFactor: browserInt(s.browser_zoom_percent, 75) / 100 }),
        blockPopups: isEnabled(s.browser_block_popups),
      };
      const sig = JSON.stringify(opts);
      if (sig !== lastBrowserOpts) {
        lastBrowserOpts = sig;
        window.electronAPI?.browserOptionsUpdate?.(opts);
      }
    }, ["settings"]);

    // "Don't keep me signed in" is a per-launch wipe: the flag is only knowable
    // once the config snapshot lands, so it runs exactly once and before any
    // tab the user opens could be cleared out from under it.  Bookmarks and
    // history are deliberately left alone.
    let freshSessionChecked = false;
    subscribe(() => {
      if (freshSessionChecked) return;
      const v = getState().settings.browser_fresh_session;
      if (v === undefined) return;
      freshSessionChecked = true;
      if (isEnabled(v)) void window.electronAPI?.browserClearSessionData?.();
    }, ["settings"]);

    // Forward resolved theme to tray popup
    let lastTrayThemePref = "";
    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });
    subscribe(() => {
      const pref = getState().themePreference;
      if (pref && pref !== lastTrayThemePref) {
        lastTrayThemePref = pref;
        if (window.electronAPI) {
          window.electronAPI.trayThemeUpdate(pref);
        }
      }
    }, ["themePreference"]);

    // Re-fetch models when backend or base_url changes
    let lastBackend = getState().settings.backend;
    let lastBaseUrl = getState().settings.base_url;
    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });
    subscribe(() => {
      const s = getState();
      if (s.settings.backend !== lastBackend || s.settings.base_url !== lastBaseUrl) {
        lastBackend = s.settings.backend;
        lastBaseUrl = s.settings.base_url;
        if (s.connected) {
          this.fetchModels();
        }
      }
    }, ["settings", "connected"]);

    // Listen for session switch from tray popup
    if (window.electronAPI) {
      window.electronAPI.onSwitchWorkspace((path: string) => {
        this.leaveSettings(() => { void this.workspace.open(path); });
      });
      // Quit confirmation: main only sends `quit-request` after the BACKEND
      // confirmed running tasks, so the renderer must always raise the
      // app-scope dialog here (never re-check locally —the renderer's view
      // may be stale when the websocket is disconnected).
      const electronAPI = window.electronAPI;
      window.electronAPI.onQuitRequest(() => {
        void Dialog.confirm(
          t("dialog.quitTitle"),
          t("dialog.quitBody"),
          {
            scope: "app",
            priority: "critical",
            primary: t("dialog.quitConfirm"),
            secondary: t("dialog.cancel"),
          },
        ).then((allowed) => {
          electronAPI.respondQuitConfirm(allowed);
        });
      });
      window.electronAPI.onSwitchSession((sessionId: string) => {
        this.leaveSettings(() => {
          const st = getState();
          if (!sessionId || sessionId === st.sessionId) return;
          const entry =
            st.allSessions.find((s) => s.session_id === sessionId) ||
            st.sessionsList.find((s) => s.session_id === sessionId);
          const isWorkspaceSession = entry?.channel === "workspace";
          const wsPath: string =
            (entry && ((entry.metadata?.workspace || (entry.metadata as any)?.workspace_path) as string)) || "";
          const requestId = crypto.randomUUID();
          if (isWorkspaceSession && wsPath) {
            (window as any).__pendingTrayResume = { sessionId, requestId };
          }
          if (isWorkspaceSession && st.workspaceMode !== "workspace") {
            const orig = this.workspace.onModeChange;
            this.workspace.onModeChange = () => {
              this.closeSessionInnerSidebar();
              this.cleanupContentArea({ keepAutomationFlag: false });
              this.chat.renderForce();
              this.workspace.onModeChange = orig;
            };
            this.workspace.enter();
          } else if (!isWorkspaceSession && st.workspaceMode === "workspace") {
            this.workspace.forceExit();
          } else {
            this.cleanupContentArea({ keepAutomationFlag: false });
          }
          setRequestedSessionId(sessionId, requestId);
          const _norm = (p: string) => p.replace(/\\/g, "/").toLowerCase();
          const _trayPath = wsPath ? _norm(wsPath) : "";
          const _activePath = st.activeWorkspace ? _norm(st.activeWorkspace) : "";
          if (_trayPath && _trayPath !== _activePath) {
            setSessionId("");
            send({ type: "open_workspace", path: wsPath, request_id: requestId });
          } else {
            setSessionId(sessionId);
            send({ type: "resume", session_id: sessionId, request_id: requestId });
            delete (window as any).__pendingTrayResume;
            this.chat.render();
          }
        });
      });
    }

    // Re-render everything when locale changes
    onLocaleChange(() => {
      applyI18n();
      this.chat.render();
      this.session?.render();
      this.tools.render();
      this.notifications?.render();
      this.sessionInner?.renderForce();
      this.settings.renderAll();
      this.automation?.render();
      this.updateStats();
      this.bindInputModelSelector();
    });

    // Apply startup mode
    let _startupModeApplied = false;
    onLocaleChange(() => {
      if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
    });
    const _maybeApplyStartupMode = (): void => {
      const st = getState();
      if (!st.connected) return;
      if (_startupModeApplied) return;
      if (!("startup_session_mode" in st.settings)) return;
      _startupModeApplied = true;
      const mode = st.settings.startup_session_mode as string;
      // No data pull here: the backend's connect push (`_push_all_data`) has
      // already delivered every plane for this mode —`sessions_list` is
      // channel-filtered and `sessions_all` carries both channels, and the push
      // repeats on every mode change. The old refreshAllData() call here was a
      // second full 12-plane sweep during boot (measured: config_data ×3,
      // sessions_list ×3, models_list ×2). A push that never materialises is
      // covered by pullBootData()'s fallback instead.
      if (mode === "automation") {
        this.modeTransition.toggleAutomation();
      }
    };
    // Fire once on registration in case config_data already arrived before
    // initDeferred() ran; subsequent changes are covered by the subscription.
    _maybeApplyStartupMode();
    subscribe(_maybeApplyStartupMode, ["connected", "settings"]);

    // Session menu toggle
    document.getElementById("btn-session-menu")?.addEventListener("click", () => {
      if (this.sessionInner.isSidebarHidden()) {
        this.sessionInner.restoreWidth();
        this.sessionInner.openSidebar({ render: true });
        // Manual restore clears the browser-tool auto-open suppression.
        this.sessionInner.markUserSidebarCollapsed(false);
      } else {
        // Closing exits fullscreen, saves width/visibility and re-expands the
        // app sidebar when appropriate via the single close path.
        this.sessionInner.closeSidebar({ saveWidth: true, saveVisibility: true, restoreAppSidebar: true });
        // Manual collapse suppresses browser-tool auto-open until the user
        // restores the sidebar by hand.
        this.sessionInner.markUserSidebarCollapsed(true);
      }
    });

    this.renderSlashDropdown();
    applyI18n();
    window.addEventListener("slash-commands-updated", () => {
      this.renderSlashDropdown();
      const chipMode = this._currentModeCommand;
      if (chipMode) {
        const cmd = findSessionMode(chipMode);
        const chip = this.input.querySelector('.command-chip[data-session-mode]') as HTMLElement | null;
        if (chip) {
          const iconEl = chip.querySelector('.chip-icon') as HTMLElement | null;
          const labelEl = chip.querySelector('span:not(.chip-icon)') as HTMLElement | null;
          const iconName = this.resolveIcon(cmd ? cmd.icon : chipMode);
          if (iconEl && cmd) {
            if (isCustomIcon(iconName)) {
              iconEl.outerHTML = lucideIcon(iconName, "chip-icon", "width:12px;height:12px;");
            } else {
              iconEl.setAttribute('data-lucide', cmd.icon);
            }
          }
          if (labelEl) labelEl.textContent = cmd ? commandChipLabel(cmd) : chipMode;
          if ((window as any).lucide) (window as any).lucide.createIcons({ root: chip });
        }
      }
      this.chat.render();
      this.updateChipState();
    });
  }

  /** Turn this window into the Encre Agent Desktop Subwindow (ESD): the
   *  child-mode class is what hands the window to the subwindow CSS, which
   *  drops the nav sidebar, the chat column and the composer, and lets the tab
   *  layer fill it. Without the class the sub-app paints a second copy of the
   *  main window with its page shoved into a side panel.
   *
   *  `#app` carries the class too: the rules that must yield while Settings is
   *  open (the nav sidebar has to come back) are scoped to
   *  `#app.child-mode:not(.settings-mode)`, and `settings-mode` lives on `#app`. */
  private enterChildMode(): void {
    document.title = "ESD";
    document.body.classList.add("child-mode");
    document.getElementById("app")?.classList.add("child-mode");
    // Views opened into an already-running subwindow arrive over IPC.
    window.electronAPI?.onChildAddTab?.((view: string, label: string) => {
      this.openChildViewAsTab(view, label);
    });
  }

  /** The subwindow's tab strip is its own header slot (#child-header-tabs),
   *  not the content area's bar: the tab layer renders its list into the title
   *  row while the panels stay below. One tab engine, one visible strip. */
  private hostTabStripInHeader(): void {
    if (!document.body.classList.contains("child-mode")) return;
    const slot = document.getElementById("child-header-tabs");
    if (slot) this.sessionInner.mountTabList(slot);
  }

  /** Route a child-window view request (main-window routed link, legal doc,
   *  data center, easter egg) into this window's full-UI tab area. */
  private openChildViewAsTab(view: string, label: string): void {
    const inner = this.sessionInner;
    if (!inner) return;
    if (/^(https?|file):/i.test(view) || view === "about:blank") {
      void inner.createTab("browser", { startUrl: view === "about:blank" ? "" : view, label });
    } else if (view.startsWith("mailto:")) {
      window.location.href = view;
    } else {
      void inner.createTab(view, { label });
    }
  }

  /** Open the ?child= view this window was created with (ESD boot), once. */
  private mountInitialChildView(): void {
    const view = this._initialChildView;
    if (!view) return;
    this._initialChildView = "";
    this.openChildViewAsTab(view, this._initialChildLabel);
  }

  private updateStats(): void {
    if (!this.tokenCountEl) return;
    const s = getState();
    let totalIn = 0;
    let totalOut = 0;
    for (const msg of s.messages) {
      if (msg.role === "assistant" && msg.tokenUsage) {
        totalIn += msg.tokenUsage.input_tokens;
        totalOut += msg.tokenUsage.output_tokens;
      }
    }
    const totalAll = totalIn + totalOut;
    if (s.telemetry) {
      this.tokenCountEl.textContent = t("app.toolsTokens", { count: s.telemetry.total_tool_calls, tokens: this.fmtTokens(totalAll) });
      this.tokenCountEl.dataset.tooltip = t("app.inputOutput", { input: this.fmtTokens(totalIn), output: this.fmtTokens(totalOut) }) + ` | ${t("app.turns")}: ${s.telemetry.total_turns} | ` + `${t("app.duration")}: ${s.telemetry.session_duration_s.toFixed(0)}s`;
    } else if (totalAll > 0) {
      this.tokenCountEl.textContent = `${this.fmtTokens(totalAll)} ${t("app.tokens")}`;
      this.tokenCountEl.dataset.tooltip = t("app.inputOutput", { input: this.fmtTokens(totalIn), output: this.fmtTokens(totalOut) });
    } else {
      this.tokenCountEl.textContent = "";
    }
  }

  private fmtTokens(n: number): string {
    if (n >= 1000) return (n / 1000).toFixed(1) + "k";
    return String(n);
  }

  private updateSessionBarName(): void {
    const s = getState();
    const bar = document.getElementById("session-bar");
    const nameEl = document.getElementById("session-bar-name") as HTMLElement | null;

    if (!bar) return;

    const hasMessages = s.messages.length > 0;
    const isSubAgentActive = !!(s.subAgentView || s.subAgentBreadcrumb.length > 0);
    // The Firmiana conversation keeps its bar visible from the first turn so the
    // fixed label is always where the session name lives.
    const isFirmiana = isFirmianaSession(s.sessionId);
    bar.style.display = (hasMessages || isSubAgentActive || isFirmiana) ? "" : "none";

    if (!nameEl) return;
    const isAutomationView = !!(window as any).__isAutomationView;
    const rootLabel = isFirmiana
      ? getFirmianaDisplayName()
      : isAutomationView
      ? t("automation.title")
      : (() => {
          const entry = s.sessionsList.find((x) => x.session_id === s.sessionId);
          if (s.sessionId && isDemoMode()) return demoTaskName(s.sessionId);
          return s.sessionId
            ? (entry?.name || entry?.preview || s.sessionId.slice(0, 8))
            : t("session.newSession");
        })();
    const inputArea = document.getElementById("input-area");
    const sessionMenu = document.getElementById("btn-session-menu");
    const mainContent = document.getElementById("main-content");
    const breadcrumb = s.subAgentBreadcrumb;
    const isSubAgentView = !!(s.subAgentView || breadcrumb.length > 0);
    // Show/hide the automation back button in the header bar
    const autoBackBtn = document.getElementById("btn-automation-back");
    const toggleBtn = document.getElementById("btn-toggle-sidebar");
    const searchBtn = document.getElementById("btn-sidebar-search");
    // isDetailVisible(): we're inside an automation execution's sub-agent
    // detail view. The header shows the Back button + the sidebar Search
    // button (so search is reachable). The sidebar-toggle stays visible but
    // disabled (greyed out) since the sidebar is force-collapsed in automation
    // (disabled state is managed by AutomationPanel).
    const isAutomationDetail = this.automation?.isDetailVisible?.() ?? false;
    const isAutomationSubAgent = (isAutomationView && isSubAgentView) || isAutomationDetail;
    if (autoBackBtn && toggleBtn && searchBtn) {
      if (isAutomationDetail) {
        autoBackBtn.classList.remove("hidden");
        toggleBtn.style.display = "none";
        searchBtn.style.display = "";
      } else if (isAutomationSubAgent) {
        autoBackBtn.classList.remove("hidden");
        toggleBtn.style.display = "none";
        searchBtn.style.display = "none";
      } else {
        autoBackBtn.classList.add("hidden");
        toggleBtn.style.display = "";
        searchBtn.style.display = "";
      }
    }

    if (isSubAgentView) {
      // Build breadcrumb HTML: root / sub1 / sub2 / ... / current
      // The root crumb represents the session that spawned the first sub-agent.
      // For a session-backed sub-agent the active session IS the sub-agent's
      // own session, so `rootLabel` (derived from the current session) would
      // mislabel the root —resolve the real parent label from the first
      // breadcrumb entry's stored sessionId instead.
      let rootCrumbLabel = rootLabel;
      const rootCrumbSessionId = breadcrumb.length > 0 ? breadcrumb[0].sessionId : s.sessionId;
      if (rootCrumbSessionId && rootCrumbSessionId !== s.sessionId) {
        const rootEntry = s.sessionsList.find((x) => x.session_id === rootCrumbSessionId);
        rootCrumbLabel = rootEntry?.name || rootEntry?.preview || rootCrumbSessionId.slice(0, 8);
      }
      const goToRootView = () => (window as any).__goToRootView?.();
      const navigateToCrumb = (i: number) => (window as any).__navigateToBreadcrumb?.(i);
      const levels: CrumbLevel[] = [{ label: rootCrumbLabel, onActivate: goToRootView }];
      // Track whether the last breadcrumb entry IS the current sub-agent view
      // to avoid visual duplicates (breadcrumb button + current span for same level).
      let lastBreadcrumbIsCurrent = false;
      breadcrumb.forEach((entry, i) => {
        const isLast = i === breadcrumb.length - 1;
        const label = formatAgentLabel(entry.name);
        if (isLast && (!s.subAgentView || entry.toolCallId === s.subAgentView.id)) {
          // Last crumb either has no active sub-agent view (currently at this level),
          // or it IS the active sub-agent view —render as current, not a button.
          levels.push({ label });
          if (entry.toolCallId === s.subAgentView?.id) {
            lastBreadcrumbIsCurrent = true;
          }
        } else {
          levels.push({ label, onActivate: () => navigateToCrumb(i) });
        }
      });
      // If a sub-agent view is active and NOT already shown as the last breadcrumb,
      // show the current agent name.
      if (s.subAgentView && !lastBreadcrumbIsCurrent) {
        levels.push({ label: formatAgentLabel(getAgentName(s.subAgentView)) });
      }
      renderCrumbs(nameEl, levels);
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: nameEl });
      }
      // Hide input area and session menu in sub-agent view
      if (inputArea) inputArea.style.display = "none";
      if (sessionMenu) sessionMenu.style.display = "none";
      if (mainContent) mainContent.classList.add("sub-agent-active");
      return;
    }
    // Restore input area and session menu when leaving sub-agent view
    // Skip in child mode (ESD): child window has its own tabs and no chat input.
    const isChildMode = document.body.classList.contains("child-mode");
    if (!isChildMode) {
      if (inputArea) inputArea.style.display = "";
      if (sessionMenu) sessionMenu.style.display = "";
    }
    if (mainContent) mainContent.classList.remove("sub-agent-active");
    this.setSessionBarName(nameEl, rootLabel);
  }

  /**
   * Write the session-bar label, replaying the shared content enter when —
   * and only when —the text actually changes.
   *
   * Opening or switching a session swaps this label in the same breath as
   * the transcript, but a direct swap snaps: the new name simply replaces the
   * old one with no motion anywhere in the header. Going through here means a
   * session switch reads as one move —tape and title arrive together —while
   * the many calls that re-assert an unchanged name (every render during a
   * stream) stay free.
   *
   * The class is dropped, the layout re-measured and the class re-added so
   * the keyframes restart; `encre-content-enter` carries no fill mode, so
   * nothing survives the 180ms.
   */
  private setSessionBarName(el: HTMLElement | null, text: string): void {
    if (!el || el.textContent === text) return;
    el.textContent = text;
    playEnterAnim(el);
  }

  async start(): Promise<void> {
    (window as any).__perfStart = performance.now();
    // One process-wide safety net: uncaught component/async errors are
    // recorded by the shared boundary instead of aborting the app.
    installUiErrorBoundaries();
    // One animation policy for the whole renderer (device tier + runtime
    // saturation); must land before the first paint so no surface ever
    // animates under a level the user's machine cannot afford.
    initMotionPolicy();
    // Resolve the compact (phone-style) layout from the setting + window
    // width before the first paint; pages read the root `compact-mode` class.
    initCompactMode();

    // Surface main-thread stalls during startup. A "longtask" entry is any
    // synchronous block over 50 ms; logging the heavy ones makes the exact
    // boot regression visible next time instead of being reported as
    // "everything feels stuck". The same samples drive the motion policy's
    // saturation downgrade.
    if (typeof PerformanceObserver !== "undefined") {
      try {
        const obs = new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (entry.duration >= 80) {
              console.warn(`[perf] long task ${Math.round(entry.duration)}ms at ${Math.round(entry.startTime)}ms`);
            }
            noteMotionLoad(entry.duration);
          }
        });
        obs.observe({ entryTypes: ["longtask"] });
        (window as any).__perfLongTaskObserver = obs;
      } catch {
        /* longtask not supported */
      }
    }

    // The main window is shown immediately by the main process; the in-app
    // splash screen covers boot while the startup mode's data is filled, then
    // fades out on reveal. Remaining slices (other modes' data) keep loading
    // in the background via stream events after reveal.
    this.splash.show();

    // Lazy locale tables: make sure the selected language's chunk is installed
    // before anything is painted, so a non-zh/en session never flashes the
    // English fallback first. zh/en resolve synchronously (no await cost).
    // Kick the import off BEFORE the splash's first-frame wait and only join
    // it afterwards: the dynamic import overlaps the frame wait instead of
    // serializing ahead of it.
    const localeReady = ensureLocale(getLocale());

    await new Promise<void>((r) => App.onFrames(r, 1, 250));
    await localeReady;

    // Bind the window-wide overlay the `computer` tool drives. Idempotent, and
    // it only activates for agent-control states with no webview owner, so the
    // browser feature keeps exclusive ownership of its own views. Bound after
    // the locale resolves so the banner/pill render translated immediately.
    ensureComputerControlOverlay();

    const _connStart = performance.now();
    // Hold back side-panel planes from the moment we connect: the backend
    // pushes the whole snapshot on connect, and applying the non-critical
    // planes during boot only steals main-thread time from the reveal.
    holdNonCriticalPlanes();
    // Historical transcript blocks render as escaped text until the app is
    // visible, then upgrade to markdown during idle slices. Session replies
    // re-assert this for large histories (see the session_ready handler).
    this.chat.deferMarkdown = true;
    // While the WS connect retries, watch the service status: once the main
    // process reports the backend process actually died (a start attempt
    // failed), stop the retry loop immediately —hammering a dead port just
    // delays the error screen by many loader cycles.
    const _statusPoll = setInterval(async () => {
      if (getState().connected) return;
      try {
        const st = await window.electronAPI?.getServiceStatus?.();
        if (st && st.running === false && st.error) abortConnect();
      } catch {}
    }, 1000);
    await connect(handleEvent);
    clearInterval(_statusPoll);
    if (getState().connected) {
      console.log("[perf] ws open after %dms", Math.round(performance.now() - _connStart));
      // The backend pushes the full snapshot on connect (`_push_all_data`), so
      // boot pulls only the plane that push does not cover (archived sessions)
      // instead of re-requesting —and re-rendering —the same 12 planes.
      pullBootData();
    }

    // Wait for the startup mode's priority data so the window opens already
    // populated for the mode the user chose. Hard-capped so a zero-session
    // user (or a slow model provider blocking list_models) cannot hold the
    // reveal forever.
    const _fillDeadline = performance.now() + 3000;
    while (performance.now() < _fillDeadline) {
      if (this._priorityDataReady()) break;
      await new Promise((r) => setTimeout(r, 80));
    }
    console.log("[perf] initial data present at %dms", Math.round(performance.now() - (window as any).__perfStart));

    if (getState().connected) {
      // Reveal the (now data-filled) main UI, then let the held-back
      // side-panel planes land in one batch —they no longer compete with the
      // boot-critical planes for the main thread while the splash is covering.
      await this.splash.hide();
      releaseNonCriticalPlanes();
      // The shell is interactive now; upgrade restored answers to markdown
      // in small idle slices instead of one blocking pass.
      this.chat.beginMarkdownUpgrade(120);
    } else {
      // Backend never came up: keep the splash showing the error + retry.
      await this.handleSplashError("app.splashNoConnect");
      return;
    }
  }

  /**
   * True once the data the *selected startup mode* needs is present, so the
   * window opens in that mode already populated. Other modes' data (workspace
   * lists, automation jobs, — keeps filling in the background afterwards.
   */
  private _priorityDataReady(): boolean {
    const st = getState();
    if (!st.connected) return false;
    // config_data has been processed (settings populated from backend).
    if (!("startup_session_mode" in st.settings)) return false;
    const mode = st.settings.startup_session_mode as string;
    if (mode === "automation") {
      return this.automationPanel.isActive;
    }
    if (mode === "workspace") {
      // "Arrived", not "non-empty": a zero-session user's (empty) session
      // snapshot is a complete answer, and requiring length > 0 made every
      // fresh install sit on the splash for the full deadline.
      return sessionsArrived();
    }
    // normal (general): general-mode chat needs the session lists.
    return sessionsArrived();
  }

  private async handleSplashError(titleKey: string): Promise<void> {
    // Ensure the splash (with the error/retry UI) is actually visible —it is
    // not shown at boot anymore since the main window reveals the real UI.
    this.splash.show();
    let detail = "";
    try {
      const status = await window.electronAPI?.getServiceStatus?.();
      if (status?.error) {
        detail = status.error;
      }
    } catch {}
    // Pass the i18n KEY (not a pre-translated string): the splash locks the
    // document into English before resolving it.
    this.splash.showError(titleKey, detail, async () => {
      // Fade the error out and bring the animated loader back first, then
      // wait for the current loader loop to finish before judging the result
      // so the transition never cuts the animation short.
      this.splash.beginRestart();
      try {
        const result = await window.electronAPI?.restartService?.();
        await this.splash.awaitLoaderCycle();
        if (result?.success) {
          location.reload();
        } else {
          // Slide the error back in but keep the same title so the user
          // can keep hitting the button to retry continuously.
          this.splash.showError(titleKey, result?.error || "");
        }
      } catch (err) {
        await this.splash.awaitLoaderCycle();
        this.splash.showError(titleKey, String(err));
      }
    });
    // Block until the user resolves the error (page reloads on success; on
    // failure the caller keeps the splash open and the restart button stays
    // clickable so the user can hammer it as often as they want).
    await new Promise<void>(() => {});
  }

  private bindInput(): void {
    this.btnSend.addEventListener("click", () => this.submit());
    this.btnStop.addEventListener("click", () => this.cancel());

    this.input.addEventListener("keydown", (e) => {
      // ArrowUp/ArrowDown move the single highlighted row in the open More
      // panel before anything else (history recall only runs when no panel
      // is open).
      if (!e.isComposing && (e.key === "ArrowUp" || e.key === "ArrowDown") && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
        if (this.moveMentionActive(e.key === "ArrowDown" ? 1 : -1)) {
          e.preventDefault();
          return;
        }
      }
      // ArrowUp/ArrowDown recall sent-message history when the composer is
      // empty (no text, no chips). With content present the arrows keep
      // their native multiline caret-navigation role.
      if (!e.isComposing && (e.key === "ArrowUp" || e.key === "ArrowDown") && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const composerEmpty = !this.getPlainText().trim() && !this.hasModeCommandChip() && !this.hasCommandChip();
        if (composerEmpty) {
          const action = e.key === "ArrowUp" ? this._keybindActions["history_prev"] : this._keybindActions["history_next"];
          if (action) {
            e.preventDefault();
            action();
            return;
          }
        }
      }
      const sendMode = (getState().settings.shortcut_send_mode as string) || "enter";
      const isCtrlEnter = sendMode === "ctrl_enter";
      const isSendKey = isCtrlEnter
        ? e.key === "Enter" && (e.ctrlKey || e.metaKey)
        : e.key === "Enter" && !e.shiftKey;

      if (isSendKey) {
        e.preventDefault();
        const text = this.getPlainText();
        // Slash triggers are parsed from the editable text only — an existing
        // skill/file/mode chip serializes as <command>/<attach> in
        // getPlainText() and would prepend tokens to the typed `/goal`.
        const triggerText = this.composerTriggerText();

        // Session-mode slash triggers are parsed by the mode layer first; the
        // command registry never contains Goal/Spec.
        const parsedMode = parseSessionModeInput(triggerText);
        if (parsedMode) {
          this.activateSessionMode(parsedMode.mode.id, parsedMode.rest);
          return;
        }
        // Resource triggers (skills:, subagents:, rules:, /skill, /skills ...)
        // take precedence over built-in slash commands: they open the matching
        // More sub-page instead of turning into a command chip.
        const resTrigger = this.parseResourceTrigger(triggerText);
        if (resTrigger) {
          if (resTrigger.kind === "attach") {
            const rst = getState();
            if (rst.workspaceMode === "workspace") {
              this.openResourceTriggerPage("attach", resTrigger.query);
              return;
            }
            this.clearTypedMentionDraft();
            void this.files.promptForAttachments();
            return;
          }
          // Exact resource name (or the only filtered match) becomes a chip;
          // otherwise keep the filtered More page open instead of sending.
          this.selectTypedResource(resTrigger.kind, resTrigger.query);
          return;
        }
        // An exact typed slash command (including trailing arguments) always
        // wins; internal spaces in the command token make it invalid.
        const parsed = parseSlashInput(triggerText);
        if (parsed) {
          this.activateSlashCommand(parsed.command, parsed.rest);
          return;
        }

        // Any highlighted row in the open More panel is the current selection:
        // Enter commits it whether the panel was opened by typing `/`, by the
        // "+" button, or by a resource / slash sub-page.
        const activeRow = this.activeMentionRow();
        if (activeRow && this.commitMentionRow(activeRow, triggerText)) return;

        // A resource sub-page reached by clicking More: live-filter it with
        // what the user types and let Enter commit the highlighted row.
        const openResPage = this.currentMoreResourcePage();
        if (openResPage && openResPage.kind !== "attach") {
          if (this.selectTypedResource(openResPage.kind, triggerText)) return;
        }

        // If slash menu is active but nothing could be committed, close it
        // instead of silently activating an unrelated highlighted row.
        if (this._slashActive) {
          this.setMorePanelOpen(false);
          this._slashActive = false;
          this.updatePlaceholder();
          this.resizeInput();
          this.updateSendButton();
          return;
        }

        // A typed `/...` token that matched no mode, resource or command is an
        // invalid slash invocation (e.g. `/go al` with a space inside the
        // command name): never fall through and submit it as plain text.
        if (/^\s*\//.test(triggerText)) return;

        this.submit();
      }
      if (e.key === "Escape") {
        if (this.hasCommandChip()) {
          this.deactivateCommandChip();
          return;
        }
        if (this._slashActive) {
          this._slashActive = false;
          this.input.innerHTML = "";
          this.setMorePanelOpen(false);
          this.updatePlaceholder();
          this.resizeInput();
          this.updateSendButton();
          return;
        }
        this.cancel();
      }
    });

    const FAKE_SELECTOR = '[contenteditable="false"]';

    // A click inside a non-editable chip can leave a collapsed caret parked
    // inside the chip label; only a click that really lands in a text cell
    // around chips is allowed to keep its native caret.
    let pointerDownInComposer = false;

    const settleCollapsedCaret = (sel: Selection | null): void => {
      if (document.activeElement !== this.input) return;
      if (!sel || !sel.rangeCount || !sel.isCollapsed) return;
      const range = sel.getRangeAt(0);
      const sc = range.startContainer;
      const inInput = sc === this.input || this.input.contains(sc);
      if (!inInput) return;
      const off = range.startOffset;
      let fixed: Range | null = null;
      if (sc === this.input) {
        // Element offset: no text cell under the caret, Chromium would paint
        // it flush on the chip border.  Park it in the nearest text cell.
        const kids = this.input.childNodes;
        const next = kids[off] ?? null;
        const prev = kids[off - 1] ?? null;
        const isChip = (n: Node | null | undefined) =>
          !!n && n.nodeType === Node.ELEMENT_NODE &&
          !!(n as Element).matches?.(FAKE_SELECTOR);
        if (isChip(next)) {
          const sep = chipLeadingSentinel(next as Element);
          fixed = document.createRange();
          fixed.setStart(sep, 0);
        } else if (isChip(prev)) {
          ensureChipSeparator(prev as Element);
          const sep = (prev as Element).nextSibling as Text;
          fixed = document.createRange();
          fixed.setStart(sep, Math.min(1, (sep.textContent || "").length));
        }
      } else if (sc.nodeType === Node.TEXT_NODE) {
        const parent = sc.parentElement;
        if (parent && parent.matches?.(FAKE_SELECTOR)) {
          // Caret parked INSIDE a chip (atomic selection): move past it.
          ensureChipSeparator(parent);
          const sep = parent.nextSibling as Text;
          fixed = document.createRange();
          fixed.setStart(sep, Math.min(1, (sep.textContent || "").length));
        } else if (isChipSeparator(sc) && off === 0) {
          let prev = sc.previousSibling;
          while (prev && prev.nodeType === Node.TEXT_NODE && (prev.textContent || "").replace(/\u200B/g, "") === "") {
            prev = prev.previousSibling;
          }
          if (prev && prev.nodeType === Node.ELEMENT_NODE && (prev as Element).matches?.(FAKE_SELECTOR)) {
            // Caret at the very start of the separator sits flush on the chip's
            // right border; enforce the chip's right exclusivity by moving it
            // after the separator character.
            fixed = document.createRange();
            fixed.setStart(sc, (sc.textContent || "").length);
          }
        }
      }
      if (fixed) {
        fixed.collapse(true);
        sel.removeAllRanges();
        sel.addRange(fixed);
      }
    };

    this.input.addEventListener("focus", () => {
      const sel = window.getSelection();
      if (!sel || !sel.rangeCount) return;
      const range = sel.getRangeAt(0);
      // Only rescue a caret Chromium parked INSIDE a non-editable chip (an
      // atomic selection has no meaningful caret).  Legitimate placements
      // in the cells directly before/after a chip must stay untouched --
      // forcing every focus-caret past the last chip is what made the gaps
      // around a chip impossible to click into.
      const sc = range.startContainer;
      const insideFake = sc.nodeType === Node.ELEMENT_NODE
        ? !!(sc as Element).matches?.(FAKE_SELECTOR)
        : !!sc.parentElement?.closest?.(FAKE_SELECTOR);
      if (!insideFake) return;
      const fakeEls = this.input.querySelectorAll(FAKE_SELECTOR);
      const lastFake = fakeEls[fakeEls.length - 1];
      if (!lastFake) return;
      const afterLast = new Range();
      afterLast.setStartAfter(lastFake);
      afterLast.collapse(true);
      sel.removeAllRanges();
      sel.addRange(afterLast);
    });

    // Clicking the visual cell immediately before/after a non-editable chip
    // must place the caret exactly there.  Chromium resolves those clicks to
    // an element offset of the composer (no text node under the point), so
    // the caret lands somewhere else and the gap feels dead under the mouse.
    // Normalise the resolved position into the adjacent text offset.
    this.input.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      pointerDownInComposer = true;
      const doc = document as Document & {
        caretRangeFromPoint?: (x: number, y: number) => Range | null;
      };
      const pos = doc.caretRangeFromPoint?.(e.clientX, e.clientY);
      if (!pos || pos.startContainer !== this.input) return;
      const kids = Array.from(this.input.childNodes);
      const isFake = (n: Node | null | undefined) =>
        !!n && n.nodeType === Node.ELEMENT_NODE &&
        !!(n as Element).matches?.(FAKE_SELECTOR);
      const prev = kids[pos.startOffset - 1] ?? null;
      const next = kids[pos.startOffset] ?? null;
      let range: Range | null = null;
      if (isFake(prev)) {
        // Gap after a chip: guarantee the trailing separator space, then
        // park the caret AFTER the space — offset 0 would paint flush on
        // the chip's right border, the same overlap as the left side.
        const prevChip = prev as Element;
        ensureChipSeparator(prevChip);
        const sep = prevChip.nextSibling as Text;
        range = document.createRange();
        range.setStart(sep, Math.min(1, (sep.textContent || "").length));
      } else if (isFake(next)) {
        // Gap before a chip: park the caret in the chip's zero-width
        // leading sentinel — a real text cell in front of the chip, so the
        // caret never paints flush on the border and no visible space is
        // ever injected into the content.
        const leading = chipLeadingSentinel(next as Element);
        range = document.createRange();
        range.setStart(leading, 0);
      } else {
        return;
      }
      range.collapse(true);
      const sel = window.getSelection();
      if (sel) {
        sel.removeAllRanges();
        sel.addRange(range);
      }
      // Keep Chromium from re-resolving the click elsewhere, but only while
      // the composer already has focus -- a first click must still focus it.
      if (document.activeElement === this.input) e.preventDefault();
    });

    window.addEventListener("mouseup", () => {
      if (!pointerDownInComposer) return;
      pointerDownInComposer = false;
      settleCollapsedCaret(window.getSelection());
    });

    // Caret guard: only the two DEGENERATE caret positions are forbidden —
    // an element offset directly on a chip boundary (no text cell there) and
    // a caret parked inside a chip.  Text-node cells around chips are freely
    // navigable (arrows/clicks must cross them); the VISUAL separation there
    // is guaranteed by the chips' symmetric CSS margin, not by moving the
    // caret.  Relocating text-offset carets (the previous approach) bounced
    // arrow navigation and made the cell in front of a chip unreachable.
    let composing = false;
    this.input.addEventListener("compositionstart", () => { composing = true; });
    this.input.addEventListener("compositionend", () => { composing = false; });
    document.addEventListener("selectionchange", () => {
      if (composing) return;
      const selNow = window.getSelection();
      rememberComposerCaret(this.input);
      settleCollapsedCaret(selNow);
    });

    this.input.addEventListener("input", () => {
      this.detectResourceTrigger();
      this.repairChips();
      this.updateChipState();
      this.resizeInput();
      this.updateInputExpandButton();
      this.updatePlaceholder();
      this.updateSendButton();
      this.saveCurrentDraft();
    });

    // Any deletion that would touch a chip is taken over: native deletion
    // mangles the contenteditable=false element (splits it / strips its
    // icon or label children) and orphans the chip state behind it.  The
    // covered cases, all resolved through the chip's own close path:
    //   1. caret directly before/after a chip (Backspace / Delete);
    //   2. caret right after the chip's separator space →the chip AND the
    //      separator go together in one keystroke (no flush-caret middle
    //      state);
    //   3. word/line delete variants (Ctrl+Backspace, Ctrl+Delete, — whose
    //      boundary hits a chip;
    //   4. range deletions (mouse selection + Backspace, Ctrl+X, drag-out)
    //      whose range covers a chip —chips go through their close paths,
    //      the remaining plain text is deleted natively in one step.
    // Everything else (normal characters, prose spaces, word deletions that
    // stop inside text) stays a native deletion.
    const CHIP_SELECTOR = ".command-chip, .mode-chip, [data-attach]";
    this.input.addEventListener("beforeinput", (e) => {
      const inputType = (e as InputEvent).inputType;
      if ((e as InputEvent).isComposing) return;
      const BACKWARD = ["deleteContentBackward", "deleteWordBackward", "deleteSoftLineBackward", "deleteHardLineBackward"];
      const FORWARD = ["deleteContentForward", "deleteWordForward", "deleteSoftLineForward", "deleteHardLineForward"];
      const RANGE_DELETIONS = ["deleteByDrag", "deleteByCut"];
      const isBackward = BACKWARD.includes(inputType);
      const isForward = FORWARD.includes(inputType);
      const isRange = RANGE_DELETIONS.includes(inputType);
      if (!isBackward && !isForward && !isRange) return;
      const sel = window.getSelection();
      if (!sel || sel.rangeCount === 0) return;
      const chipFor = (node: Node | null): Element | null => {
        const chip = (node as Element | null)?.closest?.(CHIP_SELECTOR);
        return chip && this.input.contains(chip) ? chip : null;
      };

      // Range deletion covering at least one chip: delete the plain text
      // natively (one step), remove every covered chip through its close
      // path, then resync the composer.  Mode/command chips are globally
      // unique in the composer, so the close paths delete exactly the
      // covered chips.
      if (!sel.isCollapsed || isRange) {
        const range = sel.getRangeAt(0);
        if (!this.input.contains(range.commonAncestorContainer)) return;
        const covered = Array.from((range.cloneContents() as DocumentFragment).querySelectorAll(CHIP_SELECTOR));
        if (covered.length === 0) return;
        e.preventDefault();
        range.deleteContents();
        sel.removeAllRanges();
        for (const chip of covered) this.removeChipThroughClosePath(chip);
        this.repairChips();
        // deleteContents can leave empty block shells behind; drop them while
        // the composer is now text-empty so height probes stay honest.
        this.normalizeEmptyComposer();
        this.updateChipState();
        this.resizeInput();
        this.updateSendButton();
        this.saveCurrentDraft();
        return;
      }

      const { startContainer, startOffset } = sel.getRangeAt(0);
      // Zero-width sentinels bracket every chip.  They are caret cells, not
      // user content, so boundary resolution must skip them; otherwise
      // Backspace on the sentinel only deletes the invisible sentinel and the
      // chip itself can never be removed with the keyboard.
      const ZW_RE = /\u200B/g;
      const stripSentinel = (v: string | null | undefined): string => (v || "").replace(ZW_RE, "");
      const skipSentinel = (node: Node | null, dir: "prev" | "next"): Node | null => {
        let cur = node;
        while (cur && cur.nodeType === Node.TEXT_NODE && stripSentinel(cur.textContent) === "") {
          cur = dir === "prev" ? cur.previousSibling : cur.nextSibling;
        }
        return cur;
      };
      const siblingAcross = (node: Node, dir: "prev" | "next"): Node | null =>
        skipSentinel(dir === "prev" ? node.previousSibling : node.nextSibling, dir);
      const separatorChip = (node: Node | null): Element | null =>
        node && isChipSeparator(node) ? chipFor(siblingAcross(node, "prev")) : null;

      if (isBackward) {
        // Resolve what Backspace consumes before the caret.  Only a chip
        // itself, its zero-width sentinel, or its single-space separator take
        // the chip-removal path; ordinary text stays native.
        let target: Element | null = null;
        if (startContainer.nodeType === Node.TEXT_NODE) {
          const beforePlain = stripSentinel((startContainer.textContent || "").slice(0, startOffset));
          if (beforePlain.length > 0) {
            // Caret sits after the chip separator space (possibly preceded by
            // its sentinel): remove chip + separator together.
            if (beforePlain === " ") target = separatorChip(startContainer);
          } else {
            target = chipFor(siblingAcross(startContainer, "prev"));
          }
        } else {
          let prev: Node | null = startContainer.childNodes[startOffset - 1] ?? null;
          prev = skipSentinel(prev, "prev");
          target = chipFor(prev) ?? separatorChip(prev);
        }
        if (!target) return;
        e.preventDefault();
        this.removeChipThroughClosePath(target);
      } else {
        // Delete with the caret directly before a chip: remove the chip and
        // its trailing separator atomically.
        let target: Element | null = null;
        if (startContainer.nodeType === Node.TEXT_NODE) {
          const afterPlain = stripSentinel((startContainer.textContent || "").slice(startOffset));
          if (afterPlain.length === 0) {
            target = chipFor(siblingAcross(startContainer, "next"));
          }
        } else {
          let next: Node | null = startContainer.childNodes[startOffset] ?? null;
          next = skipSentinel(next, "next");
          target = chipFor(next);
        }
        if (!target) return;
        e.preventDefault();
        this.removeChipThroughClosePath(target);
      }
    });

    // Composer expand/shrink toggle (top-right inside the input box).
    this.inputExpandBtn.addEventListener("click", () => this.toggleInputExpand());

    // Strip all formatting on paste so the composer always contains plain text.
    // An in-app copied selection carries the structured chip payload and is
    // rebuilt through the same chip pipeline instead.
    this.input.addEventListener("paste", (e) => {
      e.preventDefault();
      const rawChips = e.clipboardData?.getData(COMPOSER_CLIPBOARD_MIME) ?? "";
      const segments = parseComposerClipboard(rawChips);
      if (segments) {
        this.pasteComposerSegments(segments);
        return;
      }
      const text = e.clipboardData?.getData("text/plain") ?? "";
      if (!text) return;
      document.execCommand("insertText", false, text);
      // Explicit resize: execCommand may dispatch "input" before the new
      // text is fully committed to layout; resizeInput re-measures on rAF.
      this.resizeInput();
    });
    this.input.addEventListener("copy", (e) => this.handleComposerCopy(e, false));
    this.input.addEventListener("cut", (e) => this.handleComposerCopy(e, true));

    // Watch for session-mode command-chip removal so we can clean up state when
    // the user deletes the goal/spec command chip.
    const chipObserver = new MutationObserver(() => {
      const mode = this.getSessionMode();
      if (this._currentModeCommand && !mode) {
        this._currentModeCommand = "";
        this.updateChipState();
        this.updatePlaceholder();
        this.updateSendButton();
      } else if (mode) {
        this._currentModeCommand = mode;
      }
    });
    chipObserver.observe(this.input, { childList: true, subtree: true });

    // Re-measure whenever the composer content changes without a native
    // "input" event (e.g. textContent/innerHTML writes from chat/search/
    // stream restore the last user message into the box). Resize coalesces
    // to a single rAF per frame, so this is cheap even on every keystroke.
    const inputContentObserver = new MutationObserver(() => {
      this.resizeInput();
      this.updateInputExpandButton();
    });
    inputContentObserver.observe(this.input, { childList: true, characterData: true, subtree: true });

    // Full re-raster hammer on viewport settle: after a drag/resize/DPI
    // switch the compositor can keep showing tiles rastersed for the old
    // viewport (stale fragments at the window edges). Toggling a
    // will-change layer on the root forces every tile to be re-rastered
    // into the current viewport on the next frame. Debounced: resize fires
    // continuously in an interactive drag.
    let rasterHammerTimer: ReturnType<typeof setTimeout> | null = null;
    window.addEventListener(
      "resize",
      () => {
        if (rasterHammerTimer) clearTimeout(rasterHammerTimer);
        rasterHammerTimer = setTimeout(() => {
          rasterHammerTimer = null;
          const rootStyle = document.documentElement.style;
          rootStyle.willChange = "transform";
          requestAnimationFrame(() => {
            if (rootStyle.willChange === "transform") rootStyle.willChange = "";
          });
        }, 150);
      },
      { passive: true },
    );

    // (The persistent MODE display lives in the pending dock's mode row —
    // there is no toolbar chip.)
  }

  private _resourceTriggerActive = false;
  /** True only while More was opened by clicking the "+" button (not by a
   *  typed slash trigger).  Typing ordinary text with no slash must close a
   *  slash-triggered panel, while the manually opened More stays put. */
  private _moreManualOpen = false;

  /** Resource name -> More main-page row aliases. The canonical keys are
   *  plural (`skills`, `subagents`, `connectors`, `rules`, `library`,
   *  `attach`); singular `skill` is intentionally not an alias. */
  private static readonly MORE_RESOURCE_KEYS: Record<string, string[]> = {
    skills: ["skills"],
    agents: ["agents", "subagents"],
    connectors: ["connectors"],
    rules: ["rules"],
    library: ["library", "lib", "docs"],
    attach: ["attach", "files"],
  };

  /** Maps a resource kind to the canonical typed trigger prefix shown in the
   *  composer once its More sub-page is opened. */
  private resourceTriggerName(kind: string): string {
    const page = this.resourcePageName(kind);
    return page === "agents" ? "subagents" : page;
  }

  /** The resource sub-page currently visible in the open More panel. */
  private currentMoreResourcePage(): { page: HTMLElement; kind: string } | null {
    const panel = document.getElementById("mention-dropdown");
    if (!panel || panel.classList.contains("hidden")) return null;
    const page = panel.querySelector<HTMLElement>(".mention-page:not(.hidden)");
    const dp = page?.getAttribute("data-page") || "";
    if (!page || !dp.startsWith("res-")) return null;
    const name = dp.slice(4);
    const kind =
      name === "skills" ? "skill"
      : name === "agents" ? "subagent"
      : name === "connectors" ? "connector"
      : name === "rules" ? "rule"
      : name === "library" ? "doc"
      : name === "attach" ? "attach"
      : "";
    return kind ? { page, kind } : null;
  }

  /** Replaces the leading typed `/token` with the resource prefix while
   *  preserving any chips and leaving the caret right after the colon. */
  private rewriteLeadingSlashTrigger(replacement: string): void {
    const walker = document.createTreeWalker(this.input, NodeFilter.SHOW_TEXT, {
      acceptNode: (node) => {
        const parent = (node as Text).parentElement;
        return parent?.closest?.('[contenteditable="false"]')
          ? NodeFilter.FILTER_REJECT
          : NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes: Text[] = [];
    let full = "";
    let n: Node | null;
    while ((n = walker.nextNode())) {
      nodes.push(n as Text);
      full += (n as Text).textContent || "";
    }
    const m = /^\s*\/[^\s]*/.exec(full);
    if (!m) return;
    const end = m[0].length;
    let pos = 0;
    let inserted = false;
    for (const node of nodes) {
      const text = node.textContent || "";
      const next = pos + text.length;
      if (pos >= end) break;
      if (next <= end) {
        if (inserted) node.textContent = "";
        else { node.textContent = replacement; inserted = true; }
      } else {
        const tail = text.slice(end - pos);
        node.textContent = (inserted ? "" : (inserted = true, replacement)) + tail;
      }
      pos = next;
    }
    const caretNode = nodes.find((node) => (node.textContent || "").includes(replacement));
    if (!caretNode) return;
    const offset = (caretNode.textContent || "").indexOf(replacement) + replacement.length;
    const sel = window.getSelection();
    if (!sel) return;
    const range = document.createRange();
    range.setStart(caretNode, offset);
    range.collapse(true);
    sel.removeAllRanges();
    sel.addRange(range);
    rememberComposerCaret(this.input);
  }

  /** Typed resource trigger: `<name>:` (or `/<name>:`) enters the matching
   *  More sub-page with a live query. A bare `/query` never enters a page —
   *  it only opens the More main page and highlights the matching entry. */
  private parseResourceTrigger(text: string): { kind: string; query: string } | null {
    const m = /^\s*\/(skills|subagents|agents|connectors|rules|library|lib|docs|files|attach):([^\n]*)$/i.exec(text);
    if (!m) return null;
    const raw = m[1].toLowerCase();
    const kind =
      raw === "skills" ? "skill"
      : raw === "subagents" || raw === "agents" ? "subagent"
      : raw === "connectors" ? "connector"
      : raw === "rules" ? "rule"
      : raw === "files" || raw === "attach" ? "attach"
      : "doc";
    return { kind, query: (m[2] || "").trim() };
  }

  /** Searchable keys for one More row: canonical English resource names first,
   *  then its visible label / action id so typing `s` matches every entry whose
   *  English name contains `s`. */
  private mentionRowSearchKeys(row: HTMLElement): string[] {
    const kind = row.getAttribute("data-res-kind") || "";
    const keys = kind ? [...(App.MORE_RESOURCE_KEYS[kind] || [kind])] : [];
    const action = row.getAttribute("data-action") || "";
    if (action === "sub-slash") keys.push("slash", "slash commands", "commands");
    if (action) keys.push(action);
    keys.push((row.textContent || "").trim().toLowerCase());
    return keys.join(" ").toLowerCase().split(/\s+/).filter(Boolean);
  }

  /** Rows currently visible in the active More page. */
  private visibleMentionRows(): HTMLElement[] {
    const page = document.querySelector<HTMLElement>("#mention-dropdown .mention-page:not(.hidden)");
    if (!page) return [];
    // Only selectable list rows count: the fixed page head (back button) must
    // never become the keyboard/mouse active row.
    return Array.from(page.querySelectorAll<HTMLElement>(".mention-list .mention-dropdown-item"))
      .filter((row) => row.style.display !== "none" && !row.hasAttribute("disabled") && !row.classList.contains("hidden"));
  }

  /** Shows/hides the standard empty state inside a More page list when a
   *  typed query matches nothing. */
  private syncMentionFilterEmpty(page: HTMLElement, show: boolean): void {
    const list = page.querySelector<HTMLElement>(".mention-list");
    if (!list) return;
    let emptyEl = list.querySelector<HTMLElement>(":scope > .mention-filter-empty");
    if (!show) {
      emptyEl?.remove();
      return;
    }
    if (!emptyEl) {
      const holder = document.createElement("div");
      holder.innerHTML = emptyState("search-x", t("search.noResults"));
      emptyEl = holder.firstElementChild as HTMLElement | null;
      if (!emptyEl) return;
      emptyEl.classList.add("mention-filter-empty");
      list.appendChild(emptyEl);
      this.refreshIcons(emptyEl);
    }
  }

  /** Moves the single active highlight; keyboard nav and hover both go here. */
  private setActiveMentionRow(row: HTMLElement | null, scroll = true): void {
    document.querySelectorAll("#mention-dropdown .mention-dropdown-item.mention-active")
      .forEach((el) => el.classList.remove("mention-active"));
    if (!row) return;
    row.classList.add("mention-active");
    if (scroll) row.scrollIntoView({ block: "nearest" });
  }

  private activeMentionRow(): HTMLElement | null {
    const panel = document.getElementById("mention-dropdown");
    if (!panel || panel.classList.contains("hidden")) return null;
    const active = panel.querySelector<HTMLElement>(".mention-page:not(.hidden) .mention-dropdown-item.mention-active");
    return active && active.style.display !== "none" && !active.hasAttribute("disabled") ? active : null;
  }

  /** ArrowUp/ArrowDown palette navigation; returns true when handled. */
  private moveMentionActive(delta: number): boolean {
    const panel = document.getElementById("mention-dropdown");
    if (!panel || panel.classList.contains("hidden")) return false;
    const rows = this.visibleMentionRows();
    if (rows.length === 0) return false;
    const current = rows.findIndex((r) => r.classList.contains("mention-active"));
    const next = current < 0
      ? (delta > 0 ? 0 : rows.length - 1)
      : (current + delta + rows.length) % rows.length;
    this.setActiveMentionRow(rows[next]);
    return true;
  }

  /** Returns the More panel to its unfiltered main page with no highlighted
   *  row until the user types a query or navigates with the arrow keys. */
  private returnMoreHomeWhenWithoutSlash(consumedFromSlash: boolean): void {
    const panel = document.getElementById("mention-dropdown");
    if (!panel || panel.classList.contains("hidden")) return;
    if (/^\s*\//.test(this.getPlainText())) return;
    this._resourceTriggerActive = false;
    // A chip that replaced a typed slash trigger leaves no slash behind: hide
    // More instead of keeping it on the sub-page; a plain More pick keeps the
    // panel open on its home page.
    if (consumedFromSlash) {
      this.setMorePanelOpen(false);
      return;
    }
    const visible = panel.querySelector<HTMLElement>(".mention-page:not(.hidden)");
    if (visible?.getAttribute("data-page") !== "main") this.showMoreMainPage();
  }

  private showMoreMainPage(): void {
    const panel = document.getElementById("mention-dropdown");
    if (!panel) return;
    this._slashActive = false;
    this._resourceTriggerActive = false;
    const main = panel.querySelector('[data-page="main"]') as HTMLElement | null;
    if (!main) return;
    panel.querySelectorAll(".mention-page").forEach((p) => {
      p.classList.toggle("hidden", p !== main);
      if (p !== main) (p as HTMLElement).style.minHeight = "";
    });
    main.querySelectorAll<HTMLElement>(".mention-dropdown-item").forEach((row) => {
      row.style.display = "";
      this.markMentionRowText(row, "");
    });
    main.querySelectorAll<HTMLElement>(".mention-dropdown-divider").forEach((d) => {
      d.style.display = "";
    });
    const modes = main.querySelector<HTMLElement>("#mention-modes");
    if (modes) modes.style.display = "";
    this.syncMentionFilterEmpty(main, false);
    // Default main page has no typed query: no row is highlighted until the
    // user types a filter or presses an arrow key.
    this.setActiveMentionRow(null);
    this.syncMoreHomeHeightCap();
  }

  /** The fully populated More home page is the single height ceiling for
   *  every page.  Measure its natural height (including the 2px panel border)
   *  instead of hard-coding a value that can sit above the real home height
   *  and make sub-pages look taller than home. */
  private syncMoreHomeHeightCap(): void {
    const panel = document.getElementById("mention-dropdown");
    const main = panel?.querySelector<HTMLElement>('.mention-page[data-page="main"]');
    if (!panel || !main) return;
    const visible = panel.querySelector<HTMLElement>(".mention-page:not(.hidden)");
    if (visible && visible !== main) return;
    // Drop the previous cap before measuring: an earlier collapsed cap makes
    // the flex page/list shrink to zero, so reading scrollHeight under it
    // would lock the panel at a 2px bar forever.  With the CSS default (360)
    // in force, a shorter home page reports its true natural height.
    panel.style.removeProperty("--mention-dd-h");
    const natural = Math.ceil(main.scrollHeight) + 2;
    if (natural <= 0) return;
    panel.style.setProperty("--mention-dd-h", `${Math.min(360, natural)}px`);
  }

  /** Opens the More main page and filters its entries by the typed `/query`
   *  (empty for bare `/`).  Only a non-empty query highlights its first match;
   *  a bare `/` leaves the default page unhighlighted. */
  private openMoreMainPalette(query: string): void {
    const panel = document.getElementById("mention-dropdown");
    if (!panel) return;
    const main = panel.querySelector('[data-page="main"]') as HTMLElement | null;
    if (!main) return;
    this._slashActive = false;
    panel.querySelectorAll(".mention-page").forEach((p) => {
      p.classList.toggle("hidden", p !== main);
      if (p !== main) (p as HTMLElement).style.minHeight = "";
    });
    const q = query.trim().toLowerCase();
    // Slash command names never contain whitespace: a query such as
    // `go al` (space inside GOAL) matches nothing.
    const spacedQuery = /\s/.test(q);
    let visibleCount = 0;
    main.querySelectorAll<HTMLElement>(".mention-list .mention-dropdown-item").forEach((row) => {
      const keys = this.mentionRowSearchKeys(row);
      const matched = !q || (!spacedQuery && keys.some((k) => k.includes(q)));
      if (matched) visibleCount += 1;
      row.style.display = matched ? "" : "none";
      this.markMentionRowText(row, matched ? q : "");
    });
    // While filtering, group dividers and an emptied modes block are noise:
    // hide them with the rows they separated, and restore them when `/` is
    // cleared.
    main.querySelectorAll<HTMLElement>(".mention-dropdown-divider").forEach((d) => {
      d.style.display = q ? "none" : "";
    });
    const modes = main.querySelector<HTMLElement>("#mention-modes");
    if (modes) {
      const hasVisibleMode = Array.from(modes.querySelectorAll<HTMLElement>(".mention-dropdown-item"))
        .some((r) => r.style.display !== "none");
      modes.style.display = hasVisibleMode ? "" : "none";
    }
    this.syncMentionFilterEmpty(main, !!q && visibleCount === 0);
    if (!q) this.syncMoreHomeHeightCap();
    if (panel.classList.contains("hidden")) {
      this.setMorePanelOpen(true);
      this.ownEphemeral(panel, () => this.setMorePanelOpen(false));
    }
    // A bare `/` keeps the default main page without any highlight; only a
    // concrete query highlights its first match.
    const first = q ? (this.visibleMentionRows()[0] || null) : null;
    this.setActiveMentionRow(first);
    if (first) {
      requestAnimationFrame(() => {
        if (first.isConnected && this.visibleMentionRows().includes(first)) {
          this.setActiveMentionRow(first);
        }
      });
    }
  }

  /** Maps any resource kind/alias (singular or plural) to its More sub-page. */
  private resourcePageName(kind: string): string {
    const k = kind.toLowerCase();
    if (k === "skill" || k === "skills") return "skills";
    if (k === "subagent" || k === "subagents" || k === "agent" || k === "agents") return "agents";
    if (k === "connector" || k === "connectors") return "connectors";
    if (k === "rule" || k === "rules") return "rules";
    if (k === "attach" || k === "file" || k === "files") return "attach";
    return "library";
  }

  /** Highlights the matched query substring inside a row's visible label. */
  private markMentionRowText(row: HTMLElement, query: string): void {
    const q = query.trim().toLowerCase();
    row.querySelectorAll<HTMLElement>(".settings-dropdown-item-label, .mention-attach-name").forEach((el) => {
      if (!el.dataset.rawLabel) el.dataset.rawLabel = el.textContent || "";
      const raw = el.dataset.rawLabel;
      const idx = q ? raw.toLowerCase().indexOf(q) : -1;
      if (idx < 0) {
        el.textContent = raw;
        return;
      }
      el.innerHTML = `${this.esc(raw.slice(0, idx))}<mark class="mention-hit">${this.esc(raw.slice(idx, idx + q.length))}</mark>${this.esc(raw.slice(idx + q.length))}`;
    });
  }

  private openResourceTriggerPage(kind: string, query: string): void {
    const pageName = this.resourcePageName(kind);
    const st = getState();
    if (pageName === "attach" && st.workspaceMode !== "workspace") return;
    const page = document.getElementById("mention-dropdown")?.querySelector(`[data-page="res-${pageName}"]`) as HTMLElement | null;
    this.openMorePanelPage(`res-${pageName}`, (p) => {
      this.renderResPage(p, pageName);
      this.filterResourceRows(p, query);
    });
    if (page) this.filterResourceRows(page, query);
  }

  private filterResourceRows(page: HTMLElement, query: string): void {
    const q = query.trim().toLowerCase();
    const rows = Array.from(page.querySelectorAll<HTMLElement>(".mention-list .mention-dropdown-item[data-resource-kind]"));
    let visibleCount = 0;
    rows.forEach((row) => {
      const name = (row.getAttribute("data-resource-name") || "").toLowerCase();
      const matched = !q || name.includes(q);
      if (matched) visibleCount += 1;
      row.style.display = matched ? "" : "none";
      this.markMentionRowText(row, q);
    });
    // Keep the standard empty state instead of collapsing to a blank card.
    this.syncMentionFilterEmpty(page, !!q && rows.length > 0 && visibleCount === 0);
    // Only actual resource rows can be active; header/back row is excluded by
    // visibleMentionRows and no highlight is shown when nothing matched.
    this.setActiveMentionRow(visibleCount > 0 ? (this.visibleMentionRows()[0] || null) : null);
  }

  private selectTypedResource(kind: string, query: string): boolean {
    const pageName = this.resourcePageName(kind);
    const page = document.getElementById("mention-dropdown")?.querySelector(`[data-page="res-${pageName}"]`) as HTMLElement | null;
    if (!page) return false;
    const rows = Array.from(page.querySelectorAll<HTMLElement>(".mention-dropdown-item[data-resource-kind]"))
      .filter((row) => row.style.display !== "none");
    const q = query.trim().toLowerCase();
    if (rows.length === 0) return false;
    // Enter commits the highlighted row (moved by ArrowUp/ArrowDown or hover).
    const active = this.activeMentionRow();
    const pick = active && rows.includes(active) ? active : rows[0];
    if (!pick) return false;
    const name = pick.getAttribute("data-resource-name") || "";
    this.activateResourceChip(kind, name, true);
    return true;
  }

  /** Removes every editable text fragment that came from a typed mention or
   *  slash trigger while preserving existing chips.  A chip replaces the
   *  trigger input outright: no residual `/skills:a`, `/a` or filter text is
   *  left behind for the user to delete by hand. */
  private clearTypedMentionDraft(): void {
    const walker = document.createTreeWalker(this.input, NodeFilter.SHOW_TEXT, {
      acceptNode: (node) => {
        const parent = (node as Text).parentElement;
        return parent?.closest?.('[contenteditable="false"]')
          ? NodeFilter.FILTER_REJECT
          : NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes: Text[] = [];
    let n: Node | null;
    while ((n = walker.nextNode())) nodes.push(n as Text);
    for (const node of nodes) node.textContent = "";
    this.normalizeEmptyComposer();
  }

  /** Whether the current command/mode/resource activation originated from
   *  typed composer input (slash invocation or resource-page filter) and
   *  therefore must consume that draft text.  A plain More click with an
   *  unrelated message already in the composer keeps the message. */
  private shouldConsumeTypedDraft(restText?: string): boolean {
    const plain = this.getPlainText();
    if (!plain.trim()) return false;
    if (restText !== undefined) return true;
    if (/^\s*\//.test(plain)) return true;
    return this._resourceTriggerActive && !!this.currentMoreResourcePage();
  }

  /** Commits one highlighted More row for Enter, reusing the exact click
   *  semantics where clicking already owns the behavior. */
  private commitMentionRow(row: HTMLElement, text: string): boolean {
    if (row.hasAttribute("disabled")) return false;
    const action = row.getAttribute("data-action") || "";
    if (action === "back-main") {
      this.showMoreMainPage();
      return true;
    }
    const pickSid = row.getAttribute("data-pick-session");
    if (pickSid) {
      this._slashActive = false;
      this.setMorePanelOpen(false);
      if (pickSid !== getState().sessionId) this.resumeSession(pickSid);
      this.input.focus();
      return true;
    }
    const resourceKind = row.getAttribute("data-resource-kind") || "";
    const resourceName = row.getAttribute("data-resource-name") || "";
    if (resourceKind && resourceName) {
      this.activateResourceChip(resourceKind, resourceName, true);
      return true;
    }
    const resKind = row.getAttribute("data-res-kind") || "";
    if (resKind) {
      // Main-page resource/category row: the click handler owns typed-prefix
      // conversion, attach picker routing and sub-page rendering.
      row.click();
      return true;
    }
    const pickedMode = action ? findSessionMode(action) : undefined;
    if (pickedMode) {
      // Already the active mode: no-op must not swallow Enter — otherwise a
      // More row still highlighted under the pointer blocks sending the
      // prompt with the goal/spec mode chip.
      if (pickedMode.id === this.getSessionMode()) return false;
      this.activateSessionMode(pickedMode.id, undefined, true);
      return true;
    }
    const cmd = action ? SLASH_COMMANDS.find(c => c.id === action || c.name === action) : undefined;
    if (cmd) {
      // Slash commands never contain spaces; a typed `/...` token that failed
      // exact parsing (including `/go al`) must not activate a highlighted
      // command just because it happens to be first in the list.
      if (/^\s*\//.test(text) && !parseSlashInput(text)) return false;
      this.activateSlashCommand(cmd, undefined, true);
      return true;
    }
    if (action === "sub-slash" || action === "sub-res" || action.startsWith("attach-")) {
      row.click();
      return true;
    }
    return false;
  }

  private detectResourceTrigger(): void {
    const mentionDropdown = document.getElementById("mention-dropdown");
    if (!mentionDropdown) return;
    // Keep raw trailing spaces so `/ ` is distinguishable from a bare `/`:
    // whitespace after the slash makes the trigger undecidable and closes More.
    const raw = this.composerRawTriggerText().trimStart();
    const text = raw.trim();

    // Input without a leading slash can no longer drive More: close a
    // slash-triggered panel instead of leaving it open on a stale page.  A
    // panel the user opened manually with "+" is exempt and stays open.
    if (!text.startsWith("/")) {
      this._resourceTriggerActive = false;
      if (this._moreManualOpen) return;
      if (!mentionDropdown.classList.contains("hidden")) this.setMorePanelOpen(false);
      return;
    }
    // Any leading-slash input makes More slash-driven from now on; deleting
    // the slash later must close it even if "+" opened it originally.
    this._moreManualOpen = false;
    // `/` immediately followed by whitespace cannot be resolved to any entry.
    const afterSlash = raw.slice(1);
    // Resource-prefixed triggers (`/skills:a`, ...) enter their sub-page.
    const resTrigger = this.parseResourceTrigger(text);
    if (resTrigger) {
      this._resourceTriggerActive = true;
      this.openResourceTriggerPage(resTrigger.kind, resTrigger.query);
      return;
    }
    if (afterSlash.length === 0) {
      this._resourceTriggerActive = true;
      this.openMoreMainPalette("");
      return;
    }
    if (/^\s/.test(afterSlash) || /\s/.test(afterSlash)) {
      this._resourceTriggerActive = false;
      if (!mentionDropdown.classList.contains("hidden")) this.setMorePanelOpen(false);
      return;
    }
    // Any other leading `/query` filters the main palette; spaces inside the
    // token make it undecidable above.
    const slashQuery = /^\s*\/([^\n]*)$/.exec(text);
    if (slashQuery) {
      this._resourceTriggerActive = true;
      this.openMoreMainPalette(slashQuery[1] || "");
      return;
    }
  }

  private registerCommandActions(): void {
    commandActions["settings"] = () => { this.openSettingsPanel(); };
    commandActions["model-management"] = () => { this.openSettingsPanel("model"); };
    commandActions["skills-management"] = () => { this.openSettingsPanel("skills"); };
    commandActions["agent-config"] = () => { this.openSettingsPanel("agent"); };
    commandActions["about"] = () => { this.openSettingsPanel("about"); };
    commandActions["theme-dark"] = () => {
      setThemePreference("dark");
      setTheme("dark");
      localStorage.setItem("encre-theme", "dark");
    };
    commandActions["theme-light"] = () => {
      setThemePreference("light");
      setTheme("light");
      localStorage.setItem("encre-theme", "light");
    };
    commandActions["theme-system"] = () => {
      setThemePreference("system");
      const isDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      setTheme(isDark ? "dark" : "light");
      localStorage.setItem("encre-theme", "system");
    };
    for (const code of LOCALES) {
      commandActions[`language-${code}`] = () => {
        const current = { ...getState().settings, language: code };
        setSettings(current);
        setLocale(code);
        send({ type: "configure", config: { language: code } });
      };
    }
    commandActions["keyboard-shortcuts"] = () => {
    };
    commandActions["automation"] = () => { this.openAutomationPage(); };
    commandActions["workflow"] = () => { this.openAutomationPage(); };
  }

  private bindGlobalLinkInterceptor(): void {
    document.addEventListener("click", (e) => {
      const target = e.target as HTMLElement;
      if (!target || !target.closest) return;
      const link = target.closest("a") as HTMLAnchorElement | null;
      if (!link || !link.href) return;
      const url = link.href;
      // file:// links are handled by their own dedicated flows —never routed.
      if (!url || /^file:/i.test(url)) return;
      // Only intercept web/mailto URLs; everything else keeps native behavior.
      if (!/^(https?:\/\/|www\.|mailto:)/i.test(url)) return;
      e.preventDefault();
      e.stopPropagation();
      openRoutedLink(url);
    }, true);
    // Defense in depth: the main process bounces any in-page navigation to a
    // web URL back here (will-navigate guard) so it goes through the same
    // routing instead of replacing the app document.
    (window as any).electronAPI?.onOpenRoutedUrl?.((url: string) => {
      openRoutedLink(url);
    });
  }

  private bindToolbarButtons(): void {
    const toggleSidebar = document.getElementById("btn-toggle-sidebar");
    toggleSidebar?.addEventListener("click", () => {
      this.toggleAppSidebar();
    });

    // Automation back button: returns to the automation panel
    document.getElementById("btn-automation-back")?.addEventListener("click", () => {
      if (this.automation.isDetailVisible()) {
        this.automation.hideDetail();
      } else {
        (window as any).__closeSubAgentView?.();
      }
    });

    // ── Header mode switch (shared .seg component with the tray popup) ──
    // Unified through ModeTransitionManager so all transitions are properly
    // sequenced (no racing between automation hide and workspace enter/exit).
    const modeSeg = document.getElementById("mode-seg");
    if (modeSeg) {
      const items = modeSeg.querySelectorAll<HTMLElement>(".seg-item");
      items.forEach((item) => {
        item.addEventListener("click", () => {
          const mode = item.getAttribute("data-mode");
          // Every seg tab switches straight to its own mode —clicking the
          // already-active automation tab is a no-op, never a hop back to a
          // previously-visited mode. (Keyboard/tray keep the toggle.)
          this.leaveSettings(() => this.modeTransition.switchMode(mode as AppMode));
        });
      });
      const syncSegFromState = () => {
        // Automation is a page, not a mode: the seg keeps highlighting the
        // underlying mode (normal / workspace) even while the page is open.
        const active = getState().workspaceMode === "workspace" ? "workspace" : "normal";
        items.forEach((el) => {
          const isActive = el.getAttribute("data-mode") === active;
          el.classList.toggle("active", isActive);
          el.setAttribute("aria-selected", isActive ? "true" : "false");
        });
      };
      syncSegFromState();
      subscribe(syncSegFromState, ["workspaceMode"]);
      this.automationPanel.onHide = syncSegFromState;
    }

    // ── Sidebar entries (automation / plugin market) ──
    // Automation keeps its original behaviour (mode toggle) —only the entry
    // point moved here from the header seg switch. The plugin market entry
    // opens the dedicated content-area market view (features/market.ts).
    const sidebarAutomationBtn = document.getElementById("btn-sidebar-automation");
    sidebarAutomationBtn?.addEventListener("click", () => {
      this.toggleAutomationPage();
    });
    const sidebarAgentsBtn = document.getElementById("btn-sidebar-agents");
    sidebarAgentsBtn?.addEventListener("click", () => {
      this.leaveSettings(() => {
        if (!this.agents?.isOpen()) {
          this.closeContentViews();
          this.syncContentLoading();
        }
        this.agents?.toggle();
      });
    });
    const sidebarMarketBtn = document.getElementById("btn-sidebar-market");
    sidebarMarketBtn?.addEventListener("click", () => {
      this.toggleMarketPage();
    });

    // ── Sidebar ESD quick launcher ──────────────────────────────────────
    // Visible only when Settings —General —"esd_sidebar_launcher" is ON.
    // Clicking raises/creates the ESD subwindow with a browser tab. The
    // button sits between the plugin market and All tasks and is fully
    // removed from the layout when disabled (hidden class, not disabled).
    const esdSection = document.getElementById("sidebar-esd-section");
    const esdDivider = document.getElementById("sidebar-esd-divider");
    const esdBtn = document.getElementById("btn-sidebar-esd");
    esdBtn?.addEventListener("click", () => {
      // Reuse the standard child-window bridge: opens the ESD subwindow (or
      // focuses it if already open) and opens a browser tab in it.
      void window.electronAPI?.openChildWindow("browser", t("sidebar.esdLauncher") || "ESD");
    });
    const syncEsdLauncher = () => {
      // Default ON: the setting has never been touched (`undefined`) —show
      // the launcher. Only an explicit `"false"` hides it. Using the raw
      // value (not `isEnabled`) lets `undefined` fall through to "show".
      const raw = getState().settings.esd_sidebar_launcher;
      const enabled = raw === undefined || raw === null || raw === "" || isEnabled(raw);
      esdSection?.classList.toggle("hidden", !enabled);
      esdDivider?.classList.toggle("hidden", !enabled);
    };
    syncEsdLauncher();
    subscribe(syncEsdLauncher, ["settings"]);

    // ── Sidebar Firmiana overlay entry ───────────────────────────────────────
    // Firmiana is a local direct-send surface. Opening it resets the content area
    // without creating or resuming a backend task session.
    // Visible only when Settings —General —"firmiana_sidebar_launcher" is ON
    // (default ON when untouched), fully removed from the flow when OFF.
    const firmianaSection = document.getElementById("sidebar-firmiana-section");
    window.addEventListener("open-firmiana-overlay", () => {
      this.toggleFirmianaOverlay();
    });
    window.addEventListener("firmiana-display-name", () => {
      if (isFirmianaSession(getState().sessionId)) this.updateSessionBarName();
    });
    document.getElementById("btn-sidebar-firmiana")?.addEventListener("click", () => {
      this.toggleFirmianaOverlay();
    });
    const syncFirmianaLauncher = () => {
      // Mirror syncEsdLauncher: raw `undefined` (never touched) → show.
      const raw = getState().settings.firmiana_sidebar_launcher;
      const enabled = raw === undefined || raw === null || raw === "" || isEnabled(raw);
      firmianaSection?.classList.toggle("hidden", !enabled);
    };
    syncFirmianaLauncher();
    subscribe(syncFirmianaLauncher, ["settings", "sessionId"]);

    // ── Prevent computer sleep ──────────────────────────────────────────
    // Forwards Settings · Flow · "prevent_sleep" to the main process, which
    // holds the OS wake lock (powerSaveBlocker). Subscribing to `settings`
    // covers both paths with one mechanism: flipping the toggle in the panel
    // and the cold-start `config_data` restore (both land as a settings
    // update). `prev` guards the IPC so an unrelated settings write doesn't
    // re-issue an identical start/stop — the main-process handler is also
    // idempotent, but skipping the round-trip keeps this cheap.
    let prevPreventSleep: boolean | null = null;
    const syncPreventSleep = () => {
      const enabled = isEnabled(getState().settings.prevent_sleep);
      if (enabled === prevPreventSleep) return;
      prevPreventSleep = enabled;
      void window.electronAPI?.setPreventSleep?.(enabled);
    };
    syncPreventSleep();
    subscribe(syncPreventSleep, ["settings"]);


    const newTaskBtn = document.querySelector('.nav-item[data-view="chat"]');
    newTaskBtn?.addEventListener("click", () => {
      this.leaveSettings(() => {
        // Closing Firmiana already resets to a fresh backend-backed task view
        // (and closes the other sidebar views through cleanupContentArea).
        if (isFirmianaSession(getState().sessionId)) {
          this.closeFirmianaOverlay();
          return;
        }
        setFirmianaMode(false);
        this.cleanupContentArea({ keepAutomationFlag: false });
        resetChat();
        const requestId = crypto.randomUUID();
        setRequestedSessionId("", requestId);
        send({ type: "new_session", request_id: requestId });
      });
    });

    const btnSettingsTrigger = document.getElementById("btn-settings-trigger");
    btnSettingsTrigger?.addEventListener("click", () => {
      this.openSettingsPanel();
    });

    // + button: toggles the More panel (a panel-only dock in #dock-root)
    const btnMention = document.getElementById("btn-mention");
    const mentionDropdown = document.getElementById("mention-dropdown");
    btnMention?.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!mentionDropdown) return;
      const opening = mentionDropdown.classList.contains("hidden");
      if (opening) {
        // Re-render so mode entries reflect the current workspace mode
        // and any commands that arrived after the last render.
        this.renderSlashDropdown();
        // Fresh pulls so every sub-page matches reality on open: the
        // snapshot (skills), plugin-provided rules / sub-agents, the library
        // tree and the gateway connector status are re-requested; late
        // replies repaint the open page through the subscriber below.
        send({ type: "get_config", session_id: getState().sessionId });
        send({ type: "list_global_rules" });
        send({ type: "get_gateway_status" });
        send({ type: "library_list" } as any);
      }
      this._slashActive = false;
      if (opening) {
        // Reopening always lands on the unfiltered main page with no active
        // row: the slash page, every resource sub-page and any stale typed
        // filter are folded back in before opening so the panel measures the
        // main page height and unfolds straight to it in one glide.
        this.showMoreMainPage();
        this._moreManualOpen = true;
      }
      this.setMorePanelOpen(opening);
      if (opening) {
        this.ownEphemeral(mentionDropdown, () => this.setMorePanelOpen(false));
      }
    });

    // Close the More panel on outside click (dock selection owns visibility)
    document.addEventListener("click", (e) => {
      const target = e.target as HTMLElement;
      if (!target || typeof target.closest !== "function") return;
      // Clicks inside the More panel, its "+" button, or the composer itself
      // keep the current palette/filter interaction alive; every other click
      // closes the panel and resets the typed-trigger state.
      if (
        target.closest("#btn-mention") ||
        target.closest("#mention-dropdown") ||
        target.closest("#prompt-input")
      ) return;
      this._slashActive = false;
      this._resourceTriggerActive = false;
      this.setMorePanelOpen(false);
    });

    // Live repaint: while the menu is open, freshly landed data (config
    // snapshot, skills push, plugin lifecycle) re-renders the visible
    // sub-page in place, so a list the user is looking at can never sit on
    // an empty or stale frame.
    const repaintOpenResPage = (): void => {
      if (!mentionDropdown || mentionDropdown.classList.contains("hidden")) return;
      const visible = mentionDropdown.querySelector(".mention-page:not(.hidden)") as HTMLElement | null;
      if (!visible) return;
      const dp = visible.getAttribute("data-page") || "";
      // The attachment browser is backed by live filesystem listings, not by
      // the plugin/config snapshot. Generic state repaints must not reset it
      // to "loading" (which used to re-issue a listing on every WS reply).
      // Only a root/mode change re-enters the page.
      if (dp === "res-attach") {
        const st = getState();
        const root = (st.activeWorkspace || "").trim();
        if (st.workspaceMode !== "workspace" || root !== this._attachRoot) {
          this._attachRoot = root;
          this._attachDir = root;
          this._attachSeq++;
          this.cancelAttachStream();
          this.renderResPage(visible, "attach");
        }
        return;
      }
      if (dp.startsWith("res-")) this.renderResPage(visible, dp.slice(4));
    };
    subscribe(repaintOpenResPage, ["skillsList", "subAgents", "globalRules", "libraryTree", "gatewayStatus", "mcpServers", "settings"]);
    // Availability of runtime slash commands (stop / steer / approve / deny /
    // compact) follows live turn, permission and transcript state while the
    // slash page is visible. Skip streaming message deltas that cannot flip it.
    let lastSlashStateKey = "";
    const repaintOpenSlashPage = (): void => {
      if (!mentionDropdown || mentionDropdown.classList.contains("hidden")) return;
      const slashPage = mentionDropdown.querySelector('[data-page="slash"]');
      if (!slashPage || slashPage.classList.contains("hidden")) return;
      const runtime = this.slashRuntime();
      const key = `${getState().sessionId}|${runtime.workspaceMode}|${runtime.running}|${runtime.pendingPermission}|${runtime.hasMessages}`;
      if (key === lastSlashStateKey) return;
      lastSlashStateKey = key;
      this.renderSlashDropdown();
    };
    subscribe(repaintOpenSlashPage, ["running", "pendingPermission", "messages", "sessionId", "workspaceMode"]);
    // Plugin enable/disable/uninstall changes which plugin-provided entries
    // are eligible — repaint the open sub-page as soon as the snapshot lands.
    window.addEventListener(PLUGIN_STATES_CHANGED, repaintOpenResPage);

    // Dropdown item actions
    // Hover moves the same single active highlight keyboard arrows use, so
    // Enter always commits whatever the pointer is resting on.
    mentionDropdown?.addEventListener("mouseover", (e) => {
      const row = (e.target as HTMLElement)?.closest?.(".mention-dropdown-item") as HTMLElement | null;
      if (!row || !mentionDropdown.contains(row)) return;
      if (row.closest(".mention-page.hidden") || row.style.display === "none" || row.hasAttribute("disabled")) return;
      if (!row.classList.contains("mention-active")) this.setActiveMentionRow(row, false);
    });
    mentionDropdown?.addEventListener("mouseleave", () => {
      // The hover highlight is stateful (`.mention-active`), so it must be
      // cleared explicitly when the pointer exits the whole More surface —
      // otherwise the last hovered row stays lit after leaving the panel.
      this.setActiveMentionRow(null);
    });
    mentionDropdown?.addEventListener("click", async (e) => {
      // Inner controls (directory navigation button, the hover "+" add
      // button) carry their own data-action and must win over their row.
      const item = (e.target as HTMLElement).closest(
        ".mention-dropdown-item, [data-action], [data-resource-kind]",
      ) as HTMLElement | null;
      if (!item || item.hasAttribute("disabled")) return;
      const action = item.getAttribute("data-action");

      // User-defined resource pick (sub-agent / skill / rule / library
      // document / plugin): resolved from state and run through the shared
      // chip pipeline.  Handled before data-action so a name collision with
      // a slash command id can never hijack the pick.
      const rKind = item.getAttribute("data-resource-kind");
      const rName = item.getAttribute("data-resource-name");
      // Session rows inside the More panel switch through the ordinary resume
      // path, exactly like clicking a row in the sidebar.
      const pickSid = item.getAttribute("data-pick-session");
      if (pickSid) {
        e.stopPropagation();
        this._slashActive = false;
        this.setMorePanelOpen(false);
        if (pickSid !== getState().sessionId) this.resumeSession(pickSid);
        this.input.focus();
        return;
      }
      if (rKind && rName) {
        this.activateResourceChip(rKind, rName, true);
        return;
      }

      // Sub-navigation: Slash Commands (enter sub-page)
      if (action === "sub-slash") {
        if (isFirmianaSession(getState().sessionId)) return;
        // Always repaint before revealing: the catalogue may have changed
        // while the page was hidden, and an unrendered page reads as empty.
        this._slashActive = true;
        this.renderSlashDropdown();
        const mainPage = mentionDropdown.querySelector('[data-page="main"]');
        const slashPage = mentionDropdown.querySelector('[data-page="slash"]');
        mainPage?.classList.add("hidden");
        slashPage?.classList.remove("hidden");
        this.setActiveMentionRow(this.visibleMentionRows()[0] || null);
        return;
      }

      // Sub-navigation: resource sub-page (agents / skills / connectors /
      // tools / rules / library).  Same one-page-at-a-time pattern the model
      // and reasoning pickers use; the target page is filled in on entry so
      // its list always reflects the latest state.
      if (action === "sub-res") {
        const kind = item.getAttribute("data-res-kind") || "";
        const st = getState();
        // General mode and Firmiana (plain chat, no workspace) open the OS
        // picker immediately; workspace mode keeps the in-menu browser below.
        if (kind === "attach" && (st.workspaceMode !== "workspace" || isFirmianaSession(st.sessionId))) {
          e.stopPropagation();
          this._slashActive = false;
          this.setMorePanelOpen(false);
          await this.files.promptForAttachments();
          return;
        }
        // Entering a resource page from a typed slash match converts the
        // composer token to the page prefix (`skills:`) so subsequent typing
        // filters this page instead of returning to the main palette.
        const typedSlash = /^\s*\/[A-Za-z]+\s*$/.exec(this.getPlainText());
        if (typedSlash) {
          this.rewriteLeadingSlashTrigger(`/${this.resourceTriggerName(kind)}:`);
          this.saveCurrentDraft();
        }
        const page = mentionDropdown.querySelector(`[data-page="res-${kind}"]`) as HTMLElement | null;
        if (page) {
          mentionDropdown.querySelectorAll(".mention-page").forEach((p) => {
            if (p.getAttribute("data-page") !== `res-${kind}`) p.classList.add("hidden");
          });
          if (kind === "attach") {
            // Entering always lands on the active workspace root (the
            // workspace shown by the model indicator in workspace mode).
            this._attachRoot = st.activeWorkspace || "";
            this._attachDir = st.activeWorkspace || "";
            this._attachSeq++;
            this.cancelAttachStream();
          }
          this.renderResPage(page, kind);
          page.classList.remove("hidden");
          this.setActiveMentionRow(this.visibleMentionRows()[0] || null);
        }
        return;
      }

      // Workspace attachment browser: directory rows navigate deeper, files
      // attach as chips, and the hover "+" on a directory attaches that
      // directory. Stop the bubble before the list is replaced: the clicked
      // node has left the DOM, so the document outside-click listener would
      // otherwise treat it as an outside click and close the menu.
      if (action === "attach-dir") {
        e.stopPropagation();
        const target = item.getAttribute("data-path") || "";
        const st = getState();
        if (!st.activeWorkspace || !this._isPathWithinWorkspace(st.activeWorkspace, target)) return;
        const page = mentionDropdown.querySelector('[data-page="res-attach"]') as HTMLElement | null;
        if (!page) return;
        this._attachRoot = st.activeWorkspace;
        this._attachDir = target;
        this.renderResPage(page, "attach");
        return;
      }
      if (action === "attach-file" || action === "attach-folder") {
        e.stopPropagation();
        const target = item.getAttribute("data-path") || "";
        const st = getState();
        if (!st.activeWorkspace || !this._isPathWithinWorkspace(st.activeWorkspace, target)) return;
        const result = await this.files.attachWorkspacePath(target);
        if (result === "too_large") {
          // Keep the menu open so another file can be picked; the shared
          // single-attachment size limit still applies in workspace mode.
          showToast(t("mention.fileTooLarge"), "", "error");
          return;
        }
        if (result !== "attached") return;
        this._attachSeq++;
        this.cancelAttachStream();
        // Keep More open so several workspace attachments can be added in a row.
        return;
      }

      // Sub-navigation: back to main (from the slash page or any res page)
      if (action === "back-main") {
        this._attachSeq++;
        this.cancelAttachStream();
        this.showMoreMainPage();
        return;
      }

      // Modes and commands picked from More keep the panel open so several
      // chips can be added in one pass; typed slash commands still close it.
      const existingMode = this.getSessionMode();
      const pickedMode = action ? findSessionMode(action) : undefined;
      if (pickedMode) {
        if (pickedMode.id === existingMode) return;
        this.activateSessionMode(pickedMode.id, undefined, true);
        return;
      }

      const cmd = SLASH_COMMANDS.find(c => c.id === action || c.name === action);
      if (cmd) {
        this.activateSlashCommand(cmd, undefined, true);
        return;
      }

      });

    this.bindInputModelSelector();
  }

  private bindSummaryPanel(): void { bindSummaryPanelImpl.call(this); }

  private isSummaryPanelOpen(): boolean { return isSummaryPanelOpenImpl.call(this); }

  private showSummaryPanel(): void { showSummaryPanelImpl.call(this); }

  public openSummaryPanel(): void { openSummaryPanelImpl.call(this); }

  closeSummaryPanel(): void { closeSummaryPanelImpl.call(this); }

  private renderSummaryPanel(): void { renderSummaryPanelImpl.call(this); }

  private spFmtTokens(n: number): string { return spFmtTokensImpl.call(this, n); }

  private spCtxSegments(st: ReturnType<typeof getState>): Array<{ tokens: number; cls: string }> { return spCtxSegmentsImpl.call(this, st); }

  private spCtxBarHtml(st: ReturnType<typeof getState>): string { return spCtxBarHtmlImpl.call(this, st); }

  private renderContextRing(st: ReturnType<typeof getState>): void { renderContextRingImpl.call(this, st); }

  private renderSummaryContext(st: ReturnType<typeof getState>): void { renderSummaryContextImpl.call(this, st); }

  private renderSummaryContextDetail(st: ReturnType<typeof getState>, used: number, win: number): string { return renderSummaryContextDetailImpl.call(this, st, used, win); }

  private renderSummaryProgress(st: ReturnType<typeof getState>): void { renderSummaryProgressImpl.call(this, st); }

  private renderSummaryArtifacts(st: ReturnType<typeof getState>): void { renderSummaryArtifactsImpl.call(this, st); }

  private renderSummaryReferences(st: ReturnType<typeof getState>): void { renderSummaryReferencesImpl.call(this, st); }

  private esc(s: string): string {
    const el = document.createElement("span");
    el.textContent = s;
    return el.innerHTML;
  }

  private modelProviderDisplayName(flatIdx: number): string { return modelProviderDisplayNameImpl.call(this, flatIdx); }

  private modelProviderTooltipText(flatIdx: number): string { return modelProviderTooltipTextImpl.call(this, flatIdx); }

  private bindInputModelSelector(): void { bindInputModelSelectorImpl.call(this); }

  private slashRuntime(): SlashCommandRuntime {
    const st = getState();
    return {
      running: !!st.running,
      pendingPermission: !!(st.pendingPermission && st.pendingPermission.trim()),
      hasMessages: st.messages.some((m) => m.role === "user" || m.role === "assistant"),
      workspaceMode: st.workspaceMode || "normal",
    };
  }

  private isSlashCommandActionable(cmd: SlashCommand): boolean {
    return isSlashCommandAvailable(cmd, this.slashRuntime());
  }

  /**
   * Workspace selection lives inside the model selector as a sub-page
   * (renderWorkspacePage) -- the standalone workspace indicator was merged
   * into it and is gone.
   */
  private activateSlashCommand(cmd: SlashCommand, restText?: string, fromMore = false): void {
    if (!this.isSlashCommandActionable(cmd)) return;
    if (!fromMore) this.setMorePanelOpen(false);
    this._slashActive = false;

    // The inserted chip replaces the whole typed slash invocation (including
    // any filter/argument text); existing chips stay untouched.
    if (this.shouldConsumeTypedDraft(restText)) {
      this.clearTypedMentionDraft();
      this.returnMoreHomeWhenWithoutSlash(true);
    } else {
      this.returnMoreHomeWhenWithoutSlash(false);
    }

    // Every slash command goes through the same command-chip path.  A command
    // carrying `sessionMode` (goal/spec) additionally replaces the previous
    // session-mode command; no command is typed as a "mode".
    this.executeSlashAction(cmd, restText);
    this.updateChipState();
    this.updatePlaceholder();
    this.resizeInput();
    this.updateSendButton();
    this.input.focus();
  }

  /** Activate a session mode from its slash trigger (/goal, /spec). */
  private activateSessionMode(modeId: string, restText?: string, fromMore = false): void {
    if (isFirmianaSession(getState().sessionId)) return;
    const mode = findSessionMode(modeId);
    if (!mode) return;
    if (!fromMore) this.setMorePanelOpen(false);
    this._slashActive = false;
    if (this.shouldConsumeTypedDraft(restText)) {
      this.clearTypedMentionDraft();
      this.returnMoreHomeWhenWithoutSlash(true);
    } else {
      this.returnMoreHomeWhenWithoutSlash(false);
    }
    this.insertModeCommandChip(mode.id, restText);
    this.updateChipState();
    this.updatePlaceholder();
    this.resizeInput();
    this.updateSendButton();
    this.input.focus();
  }

  /** Resource chips insert at the caret; actual slash commands insert in the
   *  dedicated head group right after the mode chip. */
  private isResourceCommand(cmd: SlashCommand): boolean {
    return /^(skill|subagent|rule|doc|connector):/.test(cmd.id);
  }

  /** Send a built-in slash command to the backend.  Every endpoint shares
   *  the same catalogue and server-side executor, so the desktop never fakes
   *  or blocks a command with a UI hint. */
  private runSlashCommand(cmd: SlashCommand, restText?: string): void {
    const requestId = crypto.randomUUID();
    if (cmd.id === "new" || cmd.id === "clear" || cmd.id === "resume") {
      setRequestedSessionId("", requestId);
    }
    send({
      type: "slash_command",
      command: cmd.name || cmd.id,
      args: restText || "",
      session_id: getState().sessionId || undefined,
      request_id: requestId,
    } as any);
  }

  private slashNotice(text: string, kind = "info"): void {
    const st = getState();
    addSystemMessage({ content: text, kind, sessionId: st.sessionId || "" });
  }

  /** Open the shared More panel on one of its sub-pages, instead of dumping
   *  IM/CLI-style text output into the chat transcript. */
  private openMorePanelPage(pageName: string, fill: (page: HTMLElement) => void): void {
    const panel = document.getElementById("mention-dropdown");
    if (!panel) return;
    const page = panel.querySelector(`[data-page="${pageName}"]`) as HTMLElement | null;
    if (!page) return;
    this._slashActive = false;
    panel.querySelectorAll(".mention-page").forEach((p) => {
      if (p !== page) p.classList.add("hidden");
    });
    fill(page);
    page.classList.remove("hidden");
    if (panel.classList.contains("hidden")) {
      this.setMorePanelOpen(true);
      this.ownEphemeral(panel, () => this.setMorePanelOpen(false));
    }
  }

  private openMoreSessionsPage(): void {
    this.openMorePanelPage("sessions", (page) => this.renderSessionsPage(page));
  }

  private renderSessionsPage(page: HTMLElement): void {
    const st = getState();
    const rows = this.slashSessionRows();
    const head = `<div class="mention-page-head">
      <button class="mention-dropdown-item" data-action="back-main">
        ${lucideIcon("arrow-left")}
        <span>${this.esc(t("sidebar.sessions"))}</span>
      </button>
      <div class="si-divider mention-dropdown-divider"></div>
    </div>`;
    const items = rows.length
      ? rows.slice(0, 80).map((row: any) => {
          const sid = String(row.session_id || "");
          const label = String(row.name || row.preview || "untitled").replace(/\s+/g, " ").trim() || "untitled";
          const active = sid === st.sessionId;
          return `<button class="mention-dropdown-item${active ? " active" : ""}" data-pick-session="${this.esc(sid)}">
            ${lucideIcon(active ? "check" : "message-square")}
            <span class="settings-dropdown-item-label">${this.esc(label)}</span>
            <span class="settings-dropdown-item-hint" title="${this.esc(sid)}">${this.esc(sid.slice(0, 8))}</span>
          </button>`;
        }).join("")
      : emptyState("inbox", t("session.noHistory"));
    const html = `${head}<div class="mention-list">${items}</div>`;
    if ((page as any).__lastHtml !== html) {
      page.innerHTML = html;
      (page as any).__lastHtml = html;
      this.refreshIcons(page);
    }
  }

  private slashModels(): { index: number; id: string; name: string; enabled: boolean }[] {
    return (getState().modelConfigs || []).map((m: any, index: number) => ({
      index,
      id: String(m.model_id || m.id || ""),
      name: String(m.name || m.model_id || m.id || ""),
      enabled: m.enabled !== false,
    }));
  }

  private slashSessionRows(): any[] {
    return (getState().sessionsList || []) as any[];
  }

  private slashSessionLines(): string[] {
    const st = getState();
    const rows = this.slashSessionRows();
    if (!rows.length) {
      return ["This conversation has no sessions yet; send a message first."];
    }
    const lines = ["Your sessions (newest first):"];
    for (const row of rows.slice(0, 30)) {
      const sid = String(row.session_id || "");
      const label = String(row.name || row.preview || "untitled").replace(/\s+/g, " ").slice(0, 48);
      lines.push(`- ${sid.slice(0, 8)}  ${label}${sid === st.sessionId ? "  <- current" : ""}`);
    }
    if (rows.length > 30) lines.push(`... and ${rows.length - 30} more. Use /resume <id>.`);
    lines.push("Switch with /resume <id>.");
    return lines;
  }

  private executeSlashModel(arg: string): void {
    const models = this.slashModels();
    if (!arg) {
      const selector = document.getElementById("input-model-selector") as HTMLElement | null;
      if (selector) {
        // Open on the next frame.  When `/model` is picked from the More
        // list, the originating click is still bubbling; opening the selector
        // synchronously lets the same click reach the selector's document
        // outside-click handler and hide the menu immediately after it
        // appeared.
        requestAnimationFrame(() => {
          if (selector.isConnected) selector.click();
        });
        return;
      }
      const lines = ["Available models:"];
      for (const m of models) {
        lines.push(`/model ${m.id}${m.index === getState().activeModelIndex ? " (current)" : ""}${m.enabled ? "" : " (disabled)"}  ${m.name}`);
      }
      this.slashNotice(lines.join("\n"));
      return;
    }
    const needle = arg.toLowerCase();
    const hit = models.find(m => m.id.toLowerCase() === needle || m.name.toLowerCase() === needle);
    if (!hit) {
      this.slashNotice(`Unknown model '${arg}'. Send /model to open the model selector.`, "error");
      return;
    }
    if (!hit.enabled) {
      this.slashNotice(`Model '${arg}' is disabled.`, "error");
      return;
    }
    send({ type: "set_active_model", model_index: hit.index });
    this.slashNotice(`Model set to ${hit.id || hit.name}.`);
  }

  private executeSlashResume(arg: string): void {
    const needle = arg.trim().toLowerCase();
    if (!needle) {
      this.openMoreSessionsPage();
      return;
    }
    const rows = this.slashSessionRows();
    const hits = rows.filter((r: any) => String(r.session_id || "").toLowerCase().startsWith(needle));
    if (!hits.length) {
      this.slashNotice(`Session '${needle}' was not found. /sessions lists the available ids.`, "error");
      return;
    }
    if (hits.length > 1) {
      this.slashNotice(`'${needle}' matches ${hits.length} sessions; use a longer id from /sessions.`, "error");
      return;
    }
    const target = String(hits[0].session_id || "");
    if (target === getState().sessionId) {
      this.slashNotice(`Already on session ${target.slice(0, 8)}.`);
      return;
    }
    this.resumeSession(target);
  }

  private executeSlashStatus(): void {
    // Status is a GUI surface, not a text blob: reuse the existing summary
    // panel (plan/context/artifacts/references) that the context ring opens.
    this.openSummaryPanel();
  }

  private executeSlashPermission(approve: boolean, arg: string): void {
    const st = getState();
    const toolName = st.pendingPermission;
    if (!toolName) {
      this.slashNotice("Nothing is pending approval right now.");
      return;
    }
    const remember = approve && ["always", "remember"].includes(arg.trim().toLowerCase());
    send({
      type: "respond_permission",
      tool_name: toolName,
      decision: approve,
      remember,
    } as any);
    this.permissions.hide();
    setSessionState("running", st.sessionId);
    this.slashNotice(
      approve
        ? (remember ? "Approved and remembered for this session." : "Approved. Continuing.")
        : "Denied. The agent will take another route.",
    );
  }

  private executeSlashAction(cmd: SlashCommand, restText?: string): void {
    // Firmiana is plain chat: built-in slash commands stay disabled, but the
    // plugin/library resources (skill:/subagent:/rule:/connector:/doc:) share
    // this chip pipeline and MUST stay addable from the More panel.
    const isResourceCommand = /^(skill|subagent|rule|connector|doc):/.test(cmd.id);
    if (isFirmianaSession(getState().sessionId) && !isResourceCommand) return;
    const args = (restText || "").trim();
    switch (cmd.id) {
      case "new":
      case "clear":
        this.setMorePanelOpen(false);
        this._slashActive = false;
        (document.querySelector('.nav-item[data-view="chat"]') as HTMLElement | null)?.click();
        this.input.focus();
        return;
      case "stop":
        this.setMorePanelOpen(false);
        this._slashActive = false;
        this.cancel();
        this.input.focus();
        return;
      case "model":
        this.setMorePanelOpen(false);
        this._slashActive = false;
        this.executeSlashModel(args);
        this.input.focus();
        return;
      case "sessions":
        this._slashActive = false;
        this.openMoreSessionsPage();
        this.input.focus();
        return;
      case "resume":
        if (args) this.setMorePanelOpen(false);
        this._slashActive = false;
        this.executeSlashResume(args);
        this.input.focus();
        return;
      case "status":
        this._slashActive = false;
        this.setMorePanelOpen(false);
        // Open on the next frame: when picked by click in the More list, the
        // originating click is still bubbling and the summary panel's
        // document-level outside-click handler would close it immediately.
        requestAnimationFrame(() => this.executeSlashStatus());
        this.input.focus();
        return;
      case "approve":
      case "deny":
        this.setMorePanelOpen(false);
        this._slashActive = false;
        this.executeSlashPermission(cmd.id === "approve", args);
        this.input.focus();
        return;
      case "compact":
        // Compaction runs on the backend session.  The backend enters its
        // real COMPACTING state first and then emits compact_starting, which
        // renders the in-progress divider; compact / compact_failed flips or
        // clears that same line.  No optimistic local line here.
        this.setMorePanelOpen(false);
        this._slashActive = false;
        this.runSlashCommand(cmd, restText);
        this.input.focus();
        return;
      case "steer":
        // steer is a regular slash command chip; it coexists with every
        // command and never replaces the session-mode command (goal/spec).
        this.insertCommandChip(cmd, restText);
        this.updateChipState();
        this.input.focus();
        return;
      default:
        break;
    }
    // Any other command with a prompt body -> command chip backed by
    // the backend sticky command store. Multiple chips can coexist; the
    // shared sync combines their prompt bodies into one backend command so
    // every selected skill/sub-agent reaches the model. Commands with a
    // `sessionMode` (goal/spec) are inserted through the same chip path and
    // only replace the previous session-mode command.
    if (cmd.prompt && cmd.prompt.trim()) {
      this.sendSetCommand(cmd, restText);
    } else {
      this.insertCommandChip(cmd, restText);
      this.updateChipState();
      this.input.focus();
    }
  }

  /** Activate a command/resource chip: render it and resync the combined
   *  sticky command prompt on the backend. */
  private sendSetCommand(cmd: SlashCommand, restText?: string): void {
    this.insertCommandChip(cmd, restText);
    this.updateChipState();
    this.input.focus();
  }

  /** Substitute {{args}} into the command prompt body (mirrors backend render_prompt). */
  private renderCommandPrompt(cmd: SlashCommand, args?: string): string {
    const body = cmd.prompt || "";
    if (!body) return "";
    const token = args || "";
    return body
      .replace(/\{\{args\}\}/g, token)
      .replace(/\{\{arguments\}\}/g, token)
      .replace(/\{\{user_input\}\}/g, token);
  }

  /* ── Dock row (squares above the composer) ──────────────────────── */

  private setupDocks(): void {
    const root = document.getElementById("dock-root");
    if (!root) return;
    initDocks(root);
    startModeTicker();

    // Right square —the execution dock: submit queue today, terminal tabs
    // and scheduled jobs attach through their own modules.
    registerDock({
      id: "exec",
      icon: "clock",
      name: () => t("chat.queueTitle"),
      emptyText: () => t("dock.empty"),
    });

    // Left square —the MODE dock: goal / spec, the two modes that actually
    // exist today.  No upward panel and no selection strip: entering a mode
    // belongs to the input-box flow (unchanged); the dock renders the
    // persistent bar and runs the state machine (running ⇒paused, exit).
    // Source ids match the slash-command mode ids, since `mode_changed`
    // carries those.  Future modes (model-pool cycle etc.) plug in with ONE
    // registerDockSource("mode", — call once they ship —nothing here moves.
    // The MODE branch of the same dock SYSTEM: a persistent bar (no square,
    // no panel), NOT the queue's list container.  Its leading glyph carries
    // the active mode; edit / pause-start / exit ride the far right.
    registerDock({
      id: "mode",
      icon: "sliders-horizontal",
      name: () => t("dock.modes"),
      modeDock: true,
      modeLabels: () => ({
        edit: t("dock.modeEdit"),
        pause: t("dock.modePause"),
        resume: t("dock.modeResume"),
        exit: t("dock.modeExit"),
      }),
      onModeChange: (modeId, runState) => this.onDockModeChange(modeId, runState),
      onModeExit: (modeId) => this.onDockModeExit(modeId),
      onModeRunState: (modeId, paused) => this.onDockModeRunState(modeId, paused),
    });
    const modeSource = (id: string, icon: string) =>
      registerDockSource("mode", {
        id,
        icon,
        name: () => t(`dock.mode${id.charAt(0).toUpperCase()}${id.slice(1)}`),
        status: () => t(`dock.mode${id.charAt(0).toUpperCase()}${id.slice(1)}`),
        rows: () => [],
      });
    modeSource("goal", "mode-goal");
    modeSource("spec", "mode-plan");

    // "+" More panel — panel-only dock in the same layer/surface as the queue
    // panel.  The static #mention-dropdown markup is adopted here, so it leaves
    // the old trigger-anchored popup path entirely; toggling still goes through
    // the shared dock selection (mutual exclusion with the queue panel).
    const morePanel = document.getElementById("mention-dropdown");
    if (morePanel) {
      registerDock({
        id: "more",
        icon: "plus",
        name: () => t("input.more"),
        panelOnly: true,
        panelElement: morePanel,
        onPanelToggle: (open) => this.onMorePanelToggle(open),
      });
    }
  }

  /** Open/close the "+" More panel through the shared dock selection. */
  private setMorePanelOpen(open: boolean): void {
    setDockOpen("more", open);
  }

  /** Selection callback for the panel-only More dock: keeps the + button and
   *  transient stream state in sync even when another dock takes over. */
  private onMorePanelToggle(open: boolean): void {
    const btnMention = document.getElementById("btn-mention");
    btnMention?.classList.toggle("active", open);
    if (open) return;
    this._slashActive = false;
    this._resourceTriggerActive = false;
    this._moreManualOpen = false;
    this._attachSeq++;
    this.cancelAttachStream();
  }

  /**
   * The mode state machine's PROJECTION side: the composer really follows.
   * Activation/paused only restyle the composer (the accent border rides the
   * existing `data-input-mode` mechanism driven by `mode_changed`), so the
   * only thing to mirror here is the paused state and the placeholder.
   * State-driven exits (the backend's `mode_changed ""`) land here too —the
   * backend already knows, so this path must NEVER notify it.
   */
  private onDockModeChange(_modeId: string | null, _runState?: ModeRunState): void {
    // The mode bar itself projects the run state (start/pause glyph); the
    // composer only needs its placeholder to follow the active mode.
    this.updatePlaceholder();
  }

  /**
   * The mode row's × — the only USER-initiated exit.  Full composer cleanup,
   * then `set_mode ""` so the backend's mode and write gate are released.
   * Forced: the dock machine is keyed by session and can hold an active mode
   * with no chip and no `_persistentMode` (e.g. right after a session
   * switch), where a naive guard would skip the notification
   * and leave the backend blocking tools.
   */
  private onDockModeExit(_modeId: string): void {
    this.deactivateModeChip(true);
  }

  /** The mode row's pause/start control — the ONLY writer of the persisted
   *  run state.  Pause stops only the MSM: the SSM keeps running and finishes
   *  its round.  Start from idle formally re-enters the drive and starts the
   *  SSM: file drive asks the agent to finish its checklist, one-sentence
   *  drive sends that sentence verbatim as a synthetic user message. */
  private onDockModeRunState(modeId: string, paused: boolean, prompt?: string): void {
    const st = getState();
    // Resume is an explicit "drive again": project running immediately so a
    // stale heartbeat cannot leave the bar showing paused while the model
    // answers.  Pause stays projected by the server (current round finishes).
    if (!paused && st.sessionId) setConfirmedMode(modeId, st.sessionId, false);
    send({
      type: "mode_run_state",
      session_id: st.sessionId || undefined,
      paused,
    } as import("./core/types.js").ClientMessage);
    // No transcript notice: the mode bar's own paused state (dashed border +
    // start glyph) is the single source of truth for run-state changes.
    if (paused || st.running) return;
    const drive = this._sessionDrive;
    // Goal resumes with the sentence the caller supplied (the goal editor
    // passes the one it just saved), falling back to the mirrored drive.
    const text = (prompt || "").trim();
    const resume = drive?.kind === "auto"
      ? (text || (drive.prompt || "").trim() || "Continue")
      : "Please continue completing the corresponding tasks.";
    this.sendModeResumeRun(resume, modeId);
  }

  /** Send one `run` exactly as if the user had typed the resume sentence and
   *  pressed send —the composer, chips and drafts are left untouched.  This
   *  turn is what puts the drive formally back into its running state. */
  private sendModeResumeRun(prompt: string, modeId: string): void {
    const st = getState();
    const payload: Record<string, any> = {
      type: "run",
      prompt,
      session_id: st.sessionId || undefined,
      mode: modeId,
      // The state machine continuing is the SAME user turn: the backend
      // records this prompt as synthetic and the renderer draws no user
      // bubble.  Sending it as real user input opened a new turn and made
      // the continuation look broken.
      synthetic: true,
    };
    startAssistantMessage();
    setSessionState("running");
    this.updateUIState(true);
    send(payload as import("./core/types.js").ClientMessage);
  }

  /** The current session's drive configuration, mirrored from `mode_changed`. */
  private _sessionDrive: SlashDriveConfig | null = null;

  /** Single entry for mirroring the server-owned drive into the view.
   *  Drives are fixed by the mode (goal: one-sentence auto, spec: file), so
   *  there is nothing to ask —only the dock display follows. */
  public applySessionDrive(drive: SlashDriveConfig | null): void {
    this._sessionDrive = drive || null;
    refreshDocks();
  }

  /** Per-mode composer placeholder; falls back to the generic mode copy. */
  private modePlaceholderText(mode: string): string {
    const key = `input.placeholder${mode.charAt(0).toUpperCase()}${mode.slice(1)}`;
    const value = t(key);
    return value === key ? t("input.placeholderMode") : value;
  }

  private deactivateModeChip(force = false): void {
    // A mode can be active without an inline chip: after a restart the
    // backend-confirmed persistent mode only shows the toolbar chip (the
    // inline chip is intentionally not auto-restored).  Close must work in
    // one click in both cases, so guard on effective mode —not the chip.
    // `force` bypasses the guard for the pending dock's ✓ the dock machine
    // is keyed by session and can hold the mode with no chip and no
    // _persistentMode at all, and its exit must always reach the backend.
    if (!force && !this.hasModeCommandChip() && !this._persistentMode && !getState().inputMode) return;
    const mode = this._currentModeCommand || this.getSessionMode() || this._persistentMode;
    this.removeModeCommandChip();
    this._currentModeCommand = "";
    this._persistentMode = "";
    this.updateChipState();
    this.updatePlaceholder();
    this.resizeInput();
    this.updateSendButton();
    // Notify backend that the persistent mode is cleared
    if (mode || force) {
      const st = getState();
      send({ type: "set_mode", mode: "", session_id: st.sessionId || undefined } as any);
    }
  }

  /* ── Contenteditable helpers ─────────────────────────────────── */

  /** Copies/cuts the composer selection with both plain-text tokens and the
   *  structured payload needed to rebuild mode/command/attachment chips. */
  private handleComposerCopy(e: ClipboardEvent, cut: boolean): void {
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return;
    const live = sel.getRangeAt(0);
    if (!this.input.contains(live.startContainer) || !this.input.contains(live.endContainer)) return;
    const data = serializeComposerSelection(this.input, live, (path) => {
      const att = getState().attachments.find((a) => a.path === path);
      if (!att) return undefined;
      return {
        mime_type: att.mime_type || "",
        size: String(att.size ?? 0),
        is_binary: att.is_binary ? "1" : "0",
        content: att.content || "",
      };
    });
    if (!data) return;
    e.preventDefault();
    e.clipboardData?.setData(COMPOSER_CLIPBOARD_MIME, JSON.stringify(data.segments));
    e.clipboardData?.setData("text/plain", data.plain);
    if (cut) this.deleteComposerSelection(data.range);
  }

  /** Deletes a composer selection and every covered chip through its close
   *  path, leaving a valid collapsed caret at the deletion point. */
  private deleteComposerSelection(range: Range): void {
    const covered = Array.from(this.input.querySelectorAll(COMPOSER_CHIP_SELECTOR))
      .filter((chip) => range.intersectsNode(chip));
    range.deleteContents();
    range.collapse(true);
    const sel = window.getSelection();
    if (sel) {
      sel.removeAllRanges();
      sel.addRange(range);
    }
    for (const chip of covered) this.removeChipThroughClosePath(chip);
    this.repairChips();
    this.normalizeEmptyComposer();
    this.updateChipState();
    this.resizeInput();
    this.updateSendButton();
    this.saveCurrentDraft();
  }

  /** In-app paste: selection is replaced, then each segment is inserted through
   *  the unified chip placement policy (mode / command / caret). */
  private pasteComposerSegments(segments: ComposerClipboardSegment[]): void {
    const sel = window.getSelection();
    if (sel && sel.rangeCount > 0 && !sel.isCollapsed) {
      const live = sel.getRangeAt(0);
      if (this.input.contains(live.commonAncestorContainer) && this.input.contains(live.startContainer)) {
        this.deleteComposerSelection(live);
      }
    }
    this.input.focus();
    for (const seg of segments) {
      if (seg.type === "text") this.insertPlainTextAtCaret(seg.text);
      else this.pasteClipboardChip(seg.chip);
    }
    this.repairChips();
    this.refreshIcons(this.input);
    this.syncActiveCommands();
    this.updateChipState();
    this.updatePlaceholder();
    this.resizeInput();
    this.updateInputExpandButton();
    this.updateSendButton();
    this.saveCurrentDraft();
  }

  private appendPlainTextToFragment(frag: DocumentFragment, text: string): void {
    const lines = text.replace(/\r\n?/g, "\n").split("\n");
    for (let i = 0; i < lines.length; i++) {
      if (i > 0) frag.appendChild(document.createElement("br"));
      if (lines[i]) frag.appendChild(document.createTextNode(lines[i]));
    }
  }

  private insertPlainTextAtCaret(text: string): void {
    if (!text) return;
    const sel = window.getSelection();
    let range: Range | null = null;
    if (sel && sel.rangeCount > 0) {
      const live = sel.getRangeAt(0);
      if (this.input.contains(live.startContainer) && this.input.contains(live.endContainer)) {
        range = live.cloneRange();
      }
    }
    if (!range) {
      const remembered = rememberedComposerRange(this.input);
      if (remembered) {
        range = remembered.cloneRange();
      } else {
        range = document.createRange();
        range.selectNodeContents(this.input);
        range.collapse(false);
      }
    }
    if (!range.collapsed) range.deleteContents();
    const frag = document.createDocumentFragment();
    this.appendPlainTextToFragment(frag, text);
    const last = frag.lastChild;
    if (!last) return;
    range.insertNode(frag);
    const after = document.createRange();
    after.setStartAfter(last);
    after.collapse(true);
    if (sel) {
      sel.removeAllRanges();
      sel.addRange(after);
    }
    rememberComposerCaret(this.input);
  }

  /** Builds a wired composer chip from a clipboard/draft record.  Attachment
   *  records are registered in state; unknown commands return null. */
  private buildChipFromClipboard(rec: ClipboardChipRecord): HTMLElement | null {
    if (rec.kind === "mode") {
      const mode = rec.attrs.mode || "";
      const meta = findSessionMode(mode);
      if (!meta) return null;
      return this.buildChipElement(
        "command-chip",
        meta.id,
        modeChipLabel(meta.id),
        this.resolveIcon(meta.icon),
        () => this.removeInlineModeCommand(),
        { "data-session-mode": meta.id },
      );
    }
    if (rec.kind === "command") {
      const id = rec.attrs.id || "";
      const meta = this.resolveCommandChipMeta(id);
      if (!meta) return null;
      const rest = rec.attrs.rest;
      return this.buildChipElement(
        "command-chip",
        meta.id,
        commandChipLabel(meta),
        this.resolveIcon(meta.icon),
        (target) => this.deactivateCommandChip(target),
        rest ? { "data-command-rest": rest } : undefined,
      );
    }
    const att = {
      name: rec.attrs.name || "",
      path: rec.attrs.path || "",
      content: rec.attrs.content || "",
      mime_type: rec.attrs.mime_type || "",
      size: Number(rec.attrs.size || 0),
      is_binary: rec.attrs.is_binary === "1" || rec.attrs.is_binary === "true",
    };
    // Skip an attachment whose path is already attached (paste/draft restore
    // must not create a second chip for the same file/folder).
    if (addAttachments([att]).length === 0) return null;
    return buildAttachChip(att);
  }

  private pasteClipboardChip(rec: ClipboardChipRecord): void {
    const chip = this.buildChipFromClipboard(rec);
    if (!chip) {
      if (rec.kind === "command") this.insertPlainTextAtCaret(`<command>${rec.attrs.id || ""}</command>`);
      return;
    }
    if (rec.kind === "mode") {
      insertChip(this.input, chip, {
        placement: "mode",
        replaceSelector: MODE_CHIP_SELECTOR,
      });
      this._currentModeCommand = rec.attrs.mode || "";
      setInputMode(this._currentModeCommand);
      this.updateChipState();
      this.updatePlaceholder();
      this.resizeInput();
      this.updateSendButton();
      this.saveCurrentDraft();
      return;
    }
    if (rec.kind === "command") {
      const id = rec.attrs.id || "";
      if (/^(skill|subagent|rule|doc|connector):/.test(id)) {
        insertChip(this.input, chip, { placement: "caret", replaceSelector: resourceChipSelectorForCommand(id) });
      } else {
        insertChip(this.input, chip, {
          placement: "command",
          isLeadingChip: (el) =>
            el.matches(".command-chip[data-session-mode]") ||
            (el.matches(".command-chip[data-command]") &&
              !this.isResourceCommand({ id: el.getAttribute("data-command") || "" } as SlashCommand)),
        });
      }
      return;
    }
    insertChip(this.input, chip, { placement: "caret" });
  }

  /** Editable composer text with chip placeholders stripped (zero-width
   *  sentinels and `<command>` / `<attach>` serializations removed), preserving
   *  trailing whitespace for trigger detection. */
  private composerRawTriggerText(): string {
    const parts: string[] = [];
    this._collectText(this.input, parts);
    return parts
      .join("")
      .replace(/\u200B/g, "")
      .replace(/<command>[^<]*<\/command>/g, "")
      .replace(/<attach\b[^>]*\/>/g, "");
  }

  /** Trimmed editable text used to parse typed slash/mode/resource triggers. */
  private composerTriggerText(): string {
    return this.composerRawTriggerText().trim();
  }

  private getPlainText(): string {
    const parts: string[] = [];
    this._collectText(this.input, parts);
    return parts.join('').replace(/\u200B/g, '').trim();
  }

  /** Walk DOM nodes recursively, inserting newlines for block-level elements
   *  and `<br>` so that Enter-key and paste line breaks are both preserved
   *  in the serialized text.  Attachment chips serialize to an inline
   *  `<attach n="name" />` placeholder at their exact position, so a chip
   *  added mid-sentence renders mid-sentence in the bubble and comes back
   *  to the same spot on rollback edit.  Other non-editable chips are
   *  skipped. */
  private _collectText(node: Node, out: string[]): void {
    for (const child of node.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        out.push(child.textContent || '');
      } else if (child.nodeType === Node.ELEMENT_NODE) {
        const el = child as Element;
        if (el.hasAttribute('data-attach')) {
          out.push(attachPlaceholder(el.getAttribute('data-name') || ''));
          continue;
        }
        // Command/resource chips serialize inline at their exact DOM position
        // (same contract as attachments) so the sent bubble and rollback edit
        // keep every chip where the user placed it.  Mode chips are omitted:
        // they travel as the run's mode badge at the bubble head.
        if (el.classList.contains('command-chip') && el.hasAttribute('data-command')) {
          // Session-mode commands (goal/spec) travel as the run's mode badge
          // at the bubble head, not as an inline command token.
          if (el.hasAttribute('data-session-mode')) continue;
          out.push(`<command>${el.getAttribute('data-command') || ''}</command>`);
          continue;
        }
        if (el.getAttribute('contenteditable') === 'false') continue;
        const tag = el.tagName.toLowerCase();
        if (tag === 'br') {
          out.push('\n');
        } else if (tag === 'div' || tag === 'p') {
          if (out.length > 0) out.push('\n');
          this._collectText(child, out);
        } else {
          this._collectText(child, out);
        }
      }
    }
  }

  private hasModeCommandChip(): boolean {
    return !!this.input.querySelector('.command-chip[data-session-mode]');
  }

  /** Session mode selected by a session-mode slash command chip (goal/spec). */
  private getSessionMode(): string {
    const chip = this.input.querySelector('.command-chip[data-session-mode]');
    if (!chip) return "";
    return chip.getAttribute("data-session-mode") || "";
  }

  /**
   * Persist the current composer content (text, line breaks and inline
   * chips) under the active session id so it survives a session switch.
   * Called on every input event and right before the input is cleared on
   * session/mode switches.  Empty drafts are discarded.
   */
  /** Serializes the entire composer into ordered clipboard segments so drafts
   *  preserve chip kind, attributes and attachment metadata, not just HTML. */
  private captureComposerSegments(): ComposerClipboardSegment[] {
    const range = document.createRange();
    range.selectNodeContents(this.input);
    return serializeComposerSelection(this.input, range, (path) => {
      const att = getState().attachments.find((a) => a.path === path);
      if (!att) return undefined;
      return {
        mime_type: att.mime_type || "",
        size: String(att.size ?? 0),
        is_binary: att.is_binary ? "1" : "0",
        content: att.content || "",
      };
    })?.segments ?? [];
  }

  private saveCurrentDraft(): void {
    const sid = getState().sessionId;
    if (!sid) return;
    const segments = this.captureComposerSegments();
    const hasContent = segments.some((seg) => seg.type === "chip" || (seg.text && seg.text.trim() !== ""));
    if (hasContent) {
      this._drafts.set(sid, JSON.stringify(segments));
      this.persistDraftsSoon();
    } else {
      // Removals are written through immediately: a debounced write could
      // be skipped by an app close, resurrecting an already-sent draft on
      // the next start.
      this._drafts.delete(sid);
      this.persistDrafts();
    }
  }

  /** Public hook so Files can persist a draft after attachments change. */
  public persistComposerDraft(): void {
    this.saveCurrentDraft();
  }

  /** Restores drafts and sent-input history persisted by a previous run
   *  (localStorage). Corrupted or missing entries are silently ignored. */
  private loadPersistedInputState(): void {
    try {
      const rawDrafts = localStorage.getItem("encre.drafts.v1");
      if (rawDrafts) {
        const entries = parseJsonArray(rawDrafts);
        if (Array.isArray(entries)) {
          for (const entry of entries) {
            if (Array.isArray(entry) && typeof entry[0] === "string" && typeof entry[1] === "string") {
              this._drafts.set(entry[0], entry[1]);
            }
          }
        }
      }
      const rawHistory = localStorage.getItem("encre.inputHistory.v1");
      if (rawHistory) {
        const history = parseJsonArray(rawHistory);
        if (Array.isArray(history)) {
          this._inputHistory = history.filter((t) => typeof t === "string").slice(-100);
          this._inputHistoryIdx = this._inputHistory.length;
        }
      }
    } catch { /* corrupted storage must not break startup */ }
  }

  /** Debounced localStorage write for the draft map. */
  private persistDraftsSoon(): void {
    if (this._draftPersistTimer !== null) return;
    this._draftPersistTimer = window.setTimeout(() => {
      this._draftPersistTimer = null;
      this.persistDrafts();
    }, 300);
  }

  /** Immediately writes the draft map to localStorage. */
  private persistDrafts(): void {
    try { localStorage.setItem("encre.drafts.v1", JSON.stringify([...this._drafts])); } catch { /* quota or unavailable */ }
  }

  /** Persists the sent-input history (capped at 100 entries). */
  private persistInputHistory(): void {
    try { localStorage.setItem("encre.inputHistory.v1", JSON.stringify(this._inputHistory.slice(-100))); } catch { /* quota or unavailable */ }
  }

  /** Removes a session's draft from the map and the persisted store
   *  (immediate write: removals must never be lost to a pending debounce). */
  private deleteDraft(sid: string): void {
    this._drafts.delete(sid);
    this.persistDrafts();
  }

  /**
   * Restore the saved draft for the given session (falls back to the active
   * session id) into the composer.  Used after a session_ready lands so the
   * text the user was composing before switching away comes back.  Also
   * restores the inline mode-chip so chip + border stay in sync.
   */
  public restoreDraft(sid?: string): void {
    const target = sid || getState().sessionId;
    if (!target) return;
    const raw = this._drafts.get(target);
    if (!raw) return;
    const segments = raw.trim().startsWith("[") ? parseComposerClipboard(raw) : null;
    if (segments) {
      this.restoreComposerSegments(segments);
      return;
    }
    // Legacy HTML draft from an older build: keep the existing fallback.
    const input = this.input;
    input.innerHTML = raw;
    // Drafts saved by an older build may still contain `.mode-chip[data-mode]`;
    // migrate every legacy mode chip into the unified command-chip
    // representation, then enforce the single-session-mode invariant.
    const legacyChips = Array.from(input.querySelectorAll('.mode-chip[data-mode]')) as HTMLElement[];
    const legacyMode = legacyChips.length ? (legacyChips[legacyChips.length - 1].getAttribute("data-mode") || "") : "";
    legacyChips.forEach((old) => removeChipWithSeparator(old));
    if (legacyMode) {
      this.insertModeCommandChip(legacyMode);
    } else {
      pruneExclusiveChips(input);
    }
    pruneResourceChips(input);
    const chip = input.querySelector('.command-chip[data-session-mode]') as HTMLElement | null;
    this._currentModeCommand = chip ? (chip.getAttribute("data-session-mode") || "") : "";
    setInputMode(this._currentModeCommand);
    this.repairChips();
    this.refreshIcons(input);
    this.updateChipState();
    this.updatePlaceholder();
    this.updateSendButton();
    this.resizeInput();
    this.updateInputExpandButton();
  }

  /** Rebuilds a saved structured draft in exact DOM order, restoring chip
   *  builders, attachment state and event wiring instead of raw HTML. */
  private restoreComposerSegments(segments: ComposerClipboardSegment[]): void {
    this.input.innerHTML = "";
    clearAttachments();
    let mode = "";
    const frag = document.createDocumentFragment();
    for (const seg of segments) {
      if (seg.type === "text") {
        this.appendPlainTextToFragment(frag, seg.text);
        continue;
      }
      const chip = this.buildChipFromClipboard(seg.chip);
      if (!chip) continue;
      if (seg.chip.kind === "mode") mode = seg.chip.attrs.mode || "";
      frag.appendChild(chip);
    }
    this.input.appendChild(frag);
    pruneExclusiveChips(this.input);
    pruneResourceChips(this.input);
    // Re-read the surviving mode (a malformed draft may contain both chips;
    // prune keeps the last one in DOM order).
    const survivingMode = this.input.querySelector('.command-chip[data-session-mode]');
    mode = survivingMode ? (survivingMode.getAttribute("data-session-mode") || "") : "";
    this.repairChips();
    this.refreshIcons(this.input);
    this._currentModeCommand = mode;
    setInputMode(mode);
    this.syncActiveCommands();
    this.updateChipState();
    this.updatePlaceholder();
    this.updateSendButton();
    this.resizeInput();
    this.updateInputExpandButton();
  }

  /**
   * Put a queued prompt back into the composer for another pass.  The queue
   * entry itself is dropped by the caller (server-side), and whatever was
   * already typed is saved as this session's draft first —editing must never
   * eat text that was there before the click.
   */
  private loadQueuedPromptForEdit(text: string, mode?: string): void {
    this.saveCurrentDraft();
    this.input.innerHTML = "";
    if (mode) {
      this.insertModeCommandChip(mode, text);
      this._currentModeCommand = mode;
    } else {
      this.input.textContent = text;
    }
    this.updateChipState();
    this.updatePlaceholder();
    this.updateSendButton();
    this.resizeInput();
    this.updateInputExpandButton();
    this.input.focus();
    this.placeCursorAtEnd();
  }

  private insertModeCommandChip(mode: string, restText?: string): void {
    const cmd = findSessionMode(mode);
    // Localized short label (never carries a "Mode" suffix).
    const label = cmd ? modeChipLabel(cmd.id) : mode;
    // Session-mode chip carries `data-session-mode` only so submit can send
    // the mode payload and goal/spec mutual exclusion can find the previous one.
    const chip = this.buildChipElement(
      "command-chip",
      cmd?.id || mode,
      label,
      this.resolveIcon(cmd ? cmd.icon : "mode-goal"),
      () => this.removeInlineModeCommand(),
      { "data-session-mode": mode },
    );
    insertChip(this.input, chip, {
      placement: "mode",
      replaceSelector: MODE_CHIP_SELECTOR,
      trailingText: restText,
    });
    this._currentModeCommand = mode;
    setInputMode(mode);
    this.refreshIcons(this.input);
    this.saveCurrentDraft();
  }

  private removeModeCommandChip(): void {
    const chip = this.input.querySelector('.command-chip[data-session-mode]');
    if (!chip) return;
    removeChipWithSeparator(chip);
  }

  /* ── Command chip (additive slash command / resource, NOT a mode) ── */

  private hasCommandChip(): boolean {
    // Session-mode chips also carry `data-command` for the shared chip builder,
    // but they are NOT additive commands: `hasCommandChip` gates command-only
    // behavior (Escape, safe-guard parsing, placeholder/border mode), so it
    // must never match goal/spec chips.
    return !!this.input.querySelector('.command-chip[data-command]:not([data-session-mode])');
  }

  /** Every command/resource chip currently in the composer, in DOM order. */
  private getCommandChipIds(): string[] {
    return Array.from(this.input.querySelectorAll('.command-chip[data-command]'))
      .filter((chip) => !chip.hasAttribute("data-session-mode"))
      .map((chip) => chip.getAttribute("data-command") || "")
      .filter(Boolean);
  }

  /** Remove drafted text while keeping every chip (mode, command, resource,
   *  attachment) so a one-shot action such as /steer never clears the user's
   *  mode selection or other attached context. */
  private clearComposerTextKeepingChips(): void {
    for (const node of Array.from(this.input.childNodes)) {
      if (node.nodeType === Node.ELEMENT_NODE) {
        const el = node as HTMLElement;
        if (el.matches('.command-chip[data-command], [data-attach]')) continue;
      }
      this.input.removeChild(node);
    }
  }

  /** Add a command/resource chip at its semantic position without disturbing
   *  existing chips. Session-mode commands (goal/spec) are mutually exclusive
   *  and replace only each other at composer chip #1; all other slash commands
   *  form the next group; resources (sub-agent / skill / connector / rule /
   *  library) insert at the remembered caret. */
  private insertCommandChip(cmd: SlashCommand, restText?: string): void {
    const rest = restText && restText.length ? { "data-command-rest": restText } : undefined;
    const chip = this.buildChipElement(
      "command-chip",
      cmd.id,
      commandChipLabel(cmd),
      this.resolveIcon(cmd.icon),
      (target) => this.deactivateCommandChip(target),
      rest,
    );
    if (this.isResourceCommand(cmd)) {
      insertChip(this.input, chip, { placement: "caret", replaceSelector: resourceChipSelectorForCommand(cmd.id) });
    } else {
      insertChip(this.input, chip, {
        placement: "command",
        isLeadingChip: (el) =>
          el.matches(".command-chip[data-session-mode]") ||
          (el.matches(".command-chip[data-command]") &&
            !this.isResourceCommand({ id: el.getAttribute("data-command") || "" } as SlashCommand)),
      });
    }
    this.refreshIcons(this.input);
    this.syncActiveCommands();
    this.saveCurrentDraft();
  }

  /** Resolve a Lucide icon name to something the bundled icon set actually
   *  has, or to the empty string.  lucide's registry is keyed by PascalCase
   *  (e.g. ``ListChecks``), while commands store kebab-case names —normalize
   *  before checking.  ``command`` (macOS ⌘ is a legacy stored value and is
   *  normalized to the skills glyph.  A command that declares no icon —or one
   *  we cannot resolve —gets no glyph: the app does not pick an identity for
   *  somebody else's command.  Callers skip the icon element when this is empty. */
  private resolveIcon(name: string): string {
    const candidateRaw = (name && name.trim()) || "";
    // ``command`` is the macOS ⌘glyph —legacy default stored in old
    // configs.  Normalize it to the app-wide skills glyph.
    const candidate = candidateRaw === "command" ? "wand-2" : candidateRaw;
    // In-house mode glyphs (Plan checklist / Goal crosshair) are not part of
    // the Lucide registry but are rendered by lucideIcon() as final SVGs.
    if (isCustomIcon(candidate)) return candidate;
    if ((window as any).lucide && (window as any).lucide.icons) {
      const known = (window as any).lucide.icons as Record<string, unknown>;
      const pascal = candidate
        .split("-")
        .map(p => p.charAt(0).toUpperCase() + p.slice(1))
        .join("");
      if (!(candidate in known) && !(pascal in known)) return "";
    }
    return candidate;
  }

  /**
   * Re-run Lucide inside `root` only.
   *
   * `root` is required on purpose —an unscoped `createIcons()` walks the whole
   * document and replaces every `[data-lucide]` node, which during streaming
   * swallows clicks (the node under the cursor changes between mousedown and
   * mouseup), resets open UI back to its default state and thrashes layout.
   */
  private refreshIcons(root: HTMLElement | null | undefined): void {
    if (!root) return;
    if (!(window as any).lucide) return;
    (window as any).lucide.createIcons({ root });
  }

  /** Resolve a command-chip id to its command/resource definition.  Slash
   *  commands live in SLASH_COMMANDS; resource chips (`skill:`, `subagent:`,
   *  `rule:`, `doc:`, `connector:`) resolve from the same live state and
   *  eligibility checks the picker uses, so rebuilt chips survive repair. */
  private resolveCommandChipMeta(id: string): SlashCommand | undefined {
    const direct = SLASH_COMMANDS.find(c => c.id === id || c.name === id);
    if (direct) return direct;
    const sep = id.indexOf(":");
    if (sep <= 0) return undefined;
    return this.resolveResourceCommand(id.slice(0, sep), id.slice(sep + 1));
  }

  /** Combine every prompt-bearing command chip into the backend's single
   *  active-command slot.  Local-only chips (rules, library docs, connectors,
   *  promptless actions) stay purely in the composer, and removing one never
   *  disturbs the others. */
  private syncActiveCommands(): void {
    const st = getState();
    const parts: Array<{ id: string; title: string; icon: string; prompt: string }> = [];
    this.input.querySelectorAll<HTMLElement>(".command-chip[data-command]").forEach((chip) => {
      const id = chip.getAttribute("data-command") || "";
      const meta = this.resolveCommandChipMeta(id);
      if (!meta?.prompt || !meta.prompt.trim()) return;
      const prompt = this.renderCommandPrompt(meta, chip.getAttribute("data-command-rest") || "");
      if (prompt.trim()) {
        parts.push({ id, title: meta.title, icon: meta.icon, prompt });
      }
    });
    if (parts.length === 0) {
      if (this._activeCommand) {
        this._activeCommand = null;
        send({ type: "set_command", session_id: st.sessionId || undefined, name: "" } as any);
      }
      return;
    }
    const name = parts.map(p => p.id).join(",");
    const title = parts.map(p => p.title).join(", ");
    const prompt = parts.map(p => `## ${p.id}\n\n${p.prompt}`).join("\n\n");
    const icon = this.resolveIcon(parts[0].icon);
    this._activeCommand = { name, prompt, icon, title };
    send({
      type: "set_command",
      session_id: st.sessionId || undefined,
      name,
      prompt,
      icon,
      title,
    } as any);
  }

  /** Remove one command/resource chip (the exact chip whose ×/Backspace hit
   *  this path, or the first one for legacy callers).  Other chips stay. */
  private deactivateCommandChip(target?: Element): void {
    // Explicit target may already be detached (range deletion removes the
    // selected DOM first, then routes every covered chip through this close
    // path) — never fall back to a different chip in that case.
    const chip = target ?? this.input.querySelector('.command-chip[data-command]');
    if (!chip) return;
    const name = chip.getAttribute("data-command") || "";
    const wasSessionMode = chip.hasAttribute("data-session-mode");
    if (this.input.contains(chip)) removeChipWithSeparator(chip);
    this.syncActiveCommands();
    if (wasSessionMode || (this._currentModeCommand && this._currentModeCommand === name)) {
      this._currentModeCommand = this.getSessionMode();
      if (!this._currentModeCommand && !this._persistentMode) setInputMode("");
    }
    this.updateChipState();
    this.updatePlaceholder();
    this.resizeInput();
    this.updateSendButton();
    this.saveCurrentDraft();
  }

  /** Render the toolbar command chip from the backend-confirmed active command. */
  private handleModeEnd(): void {
    this.removeModeCommandChip();
    this._currentModeCommand = "";
    setInputMode("");
    this.updateChipState();
    this.updatePlaceholder();
  }

  /** Draft-level close for the inline chip ×: removes the chip only.
   *
   *  The persistent mode (mode dock + border) is intentionally left
   *  alone —ending the mode globally (clear _persistentMode + notify the
   *  backend) is the pending dock's mode-bar ✓job (onDockModeExit →
   *  deactivateModeChip).  When no persistent mode exists the border simply
   *  drops back to neutral, which is visually identical to a full close. */
  public removeInlineModeCommand(): void {
    this.removeModeCommandChip();
    // The chipObserver clears _currentModeCommand on removal; updateChipState is
    // idempotent so run it here too for the case the observer skips.
    this._currentModeCommand = this.getSessionMode() || "";
    if (!this._currentModeCommand && !this._persistentMode) setInputMode("");
    this.updateChipState();
    this.updatePlaceholder();
    this.resizeInput();
    this.updateSendButton();
    this.saveCurrentDraft();
  }

  /** Rebuild chips mangled by native editing.
   *
   *  Chromium can split or strip contenteditable=false elements when the
   *  user backspaces at (or inside) their boundary —the chip loses its icon
   *  or label children and renders broken (see the mode-chip corruption
   *  report).  The beforeinput guard prevents the common case; this pass is
   *  the safety net: any chip whose icon or label is missing is rebuilt from
   *  its data attributes (mode/command id, attachment path). */
  private repairChips(): void {
    const chips = this.input.querySelectorAll<HTMLElement>(".mode-chip, .command-chip, [data-attach]");
    chips.forEach((chip) => {
      // Atomic-node sentinels (Lexical/ProseMirror pattern): bracket every
      // chip with zero-width text cells so the caret always has a real text
      // position on both sides — element-boundary carets become unreachable.
      ensureChipSentinels(chip);
      if (chip.querySelector(".chip-icon") && chip.querySelector("span")) return; // intact

      // ── Attachment chip: rebuild from state, or drop if unresolvable.
      if (chip.getAttribute("data-attach") === "true") {
        const path = chip.getAttribute("data-path");
        const att = path ? getState().attachments.find((a) => a.path === path) : undefined;
        if (!att) { removeChipWithSeparator(chip); return; }
        const fresh = buildAttachChip(att);
        chip.replaceWith(fresh);
        this.refreshIcons(this.input);
        return;
      }

      // ── Command/resource chip: rebuild from the catalog or live resource state.
      if (chip.classList.contains("command-chip")) {
        const rest = chip.getAttribute("data-command-rest") || "";
        if (chip.hasAttribute("data-session-mode")) {
          const mode = chip.getAttribute("data-session-mode") || chip.getAttribute("data-command") || "";
          const cmd = findSessionMode(mode);
          const fresh = this.buildChipElement(
            "command-chip",
            cmd?.id || mode,
            cmd ? modeChipLabel(cmd.id) : mode,
            this.resolveIcon(cmd ? cmd.icon : "mode-goal"),
            () => this.removeInlineModeCommand(),
            { "data-session-mode": cmd?.id || mode },
          );
          chip.replaceWith(fresh);
          ensureChipSentinels(fresh);
          ensureChipSeparator(fresh);
          this.refreshIcons(this.input);
          return;
        }
        const id = chip.getAttribute("data-command") || "";
        const cmd = this.resolveCommandChipMeta(id);
        if (!cmd) { removeChipWithSeparator(chip); return; }
        const fresh = this.buildChipElement(
          "command-chip",
          cmd.id,
          cmd.title,
          this.resolveIcon(cmd.icon),
          (target) => this.deactivateCommandChip(target),
          rest ? { "data-command-rest": rest } : undefined,
        );
        chip.replaceWith(fresh);
        ensureChipSentinels(fresh);
        ensureChipSeparator(fresh);
        this.refreshIcons(this.input);
        return;
      }

      // ── Legacy `.mode-chip` in composer (migrate to command chip) ──
      const mode = chip.getAttribute("data-mode") ?? "";
      const cmd = findSessionMode(mode);
      const fresh = this.buildChipElement(
        "command-chip",
        cmd?.id || mode,
        cmd ? commandChipLabel(cmd) : mode,
        this.resolveIcon(cmd ? cmd.icon : "mode-goal"),
        () => this.removeInlineModeCommand(),
        { "data-session-mode": mode },
      );
      chip.replaceWith(fresh);
      ensureChipSentinels(fresh);
      ensureChipSeparator(fresh);
      this.refreshIcons(this.input);
    });
    pruneExclusiveChips(this.input);
    pruneResourceChips(this.input);
    // Same-path attachments are one chip: keep the latest occurrence and drop
    // earlier duplicates left by legacy drafts or repaired paste paths.
    const seenAttachPaths = new Set<string>();
    const attachChips = Array.from(this.input.querySelectorAll<HTMLElement>('[data-attach="true"]'));
    for (let i = attachChips.length - 1; i >= 0; i -= 1) {
      const key = attachmentPathKey(attachChips[i].getAttribute("data-path") || "");
      if (!key) continue;
      if (seenAttachPaths.has(key)) removeChipWithSeparator(attachChips[i]);
      else seenAttachPaths.add(key);
    }
    pruneChipSeparators(this.input);
  }

  /** Shared DOM builder for chip rebuilds: creates the span and wires the
   *  close affordance.  Insertion, separators and caret preservation belong
   *  to ui/chip.ts's unified `insertChips(..., { placement })` pipeline; the
   *  replaceWith path repairs separators itself.  Element skeleton comes from
   *  ui/chip.ts's buildChip.  `onClose` receives the exact chip that was
   *  clicked so additive command chips remove only themselves. */
  private buildChipElement(
    cls: string,
    key: string,
    label: string,
    icon: string,
    onClose: (chip: Element) => void,
    extraAttrs?: Record<string, string>,
  ): HTMLElement {
    const chip = buildChip({
      className: cls,
      attrs: { "data-command": key, ...(extraAttrs || {}) },
      icon,
      label,
    });
    wireChipClose(chip, () => onClose(chip));
    return chip;
  }

  /** Removes a chip through the same close path its × affordance uses, so
   *  keyboard deletion (Backspace / Delete at a chip boundary) and click
   *  deletion stay one behavior: state cleanup + chip + separator removal.
   *  Belt-and-braces: if the close path left the element in the DOM (state
   *  subscriber hasn't rebuilt the composer, or the path resolved to a
   *  different chip than the one being deleted), the element and its
   *  separator are force-removed so a keyboard deletion can never leave a
   *  mangled chip behind. */
  private removeChipThroughClosePath(chip: Element): void {
    const inComposer = this.input.contains(chip);
    const neighbors = inComposer ? chipCaretNeighbors(chip) : null;
    if (chip.classList.contains("command-chip")) {
      this.deactivateCommandChip(chip);
    } else if (chip.getAttribute("data-attach") === "true") {
      const path = chip.getAttribute("data-path");
      if (path) removeAttachment(path);
      removeChipWithSeparator(chip);
    } else {
      this.removeInlineModeCommand();
    }
    // The mode/command close paths target the currently active chip; if the
    // deleted element is still in the DOM after them, drop it directly.
    if (chip.isConnected && this.input.contains(chip)) {
      removeChipWithSeparator(chip);
    }
    // Keyboard deletion must park the caret on the same side of a real
    // separator space as clicking the chip's × does — never on a chip edge.
    if (inComposer && neighbors) {
      restoreComposerCaretAfterClose(this.input, neighbors.prevChip, neighbors.nextVisible);
    }
    // Deleting the last chip must bring the placeholder back; every chip kind
    // resolves visibility through this one call.
    this.updatePlaceholder();
    this.saveCurrentDraft();
  }

  /** Resolve the currently effective mode (single source of truth).

  The effective mode is what the backend should be told and what the input
  border / toolbar chip must reflect.  It is the chip mode (an active /spec
  or /goal chip the user just inserted) falling back to the backend-confirmed
  persistent mode (so the border survives across turns after the first run).

  Keeping this aligned with submit()'s sendMode resolution guarantees that
  whenever the border shows a mode colour, the very same value is sent on the
  run message -- so "border visible == mode takes effect" always holds.
  */
  private effectiveMode(): string {
    return this.getSessionMode() || this._persistentMode || "";
  }

  public updateChipState(): void {
    const el = document.getElementById("input-area");
    if (!el) return;
    const mode = this.effectiveMode();
    if (mode) {
      el.setAttribute("data-input-mode", mode);
      // The inline mode-chip is created only by explicit user action
      // (activateSlashCommand / insertModeCommandChip / restoreInputModeChip).
      // It never auto-reappears here: once the backend confirms the mode
      // the input shows ONLY the toolbar mode-chip, not the inline one.
    } else if (this.hasCommandChip()) {
      el.setAttribute("data-input-mode", "command");
    } else {
      el.removeAttribute("data-input-mode");
      // No mode active —remove any stale chip from the input
      if (this.input && this.hasModeCommandChip()) {
        this.removeModeCommandChip();
        this._currentModeCommand = "";
      }
    }
  }

  public updatePlaceholder(): void {
    const ph = document.getElementById("prompt-placeholder");
    if (!ph) return;
    const mode = this.getSessionMode();
    const wsMode = getState().workspaceMode;

    if (isFirmianaSession(getState().sessionId)) {
      // Firmiana speaks in its own voice instead of the generic agent prompt.
      ph.textContent = t("input.firmianaPlaceholder");
    } else if (mode) {
      ph.textContent = this.modePlaceholderText(mode);
    } else {
      // Backend-confirmed mode (mode_changed →state.inputMode →the dock's
      // state machine) keeps its own placeholder even without a chip.
      const dockMode = getActiveDockMode();
      if (dockMode) {
        ph.textContent = this.modePlaceholderText(dockMode.modeId);
      } else if (wsMode === "workspace") {
        ph.textContent = t("input.placeholderWorkspace");
      } else {
        ph.textContent = t("input.placeholder");
      }
    }

    // Hide overlay when user typed text, or when any chip present (chip is the visual indicator)
    const hasText = this.getPlainText().length > 0;
    const hasChip = this.hasModeCommandChip() || this.hasCommandChip();
    const hasAttach = !!this.input.querySelector('[data-attach]');
    ph.classList.toggle("hidden", hasText || hasChip || hasAttach);

    // Update welcome screen title based on current mode
    this.updateWelcomeTitle(wsMode);
  }

  /** Paint the welcome title, or hide it entirely on the Firmiana thread.
   *
   *  "What can I help you with?" is a fresh-conversation affordance; the
   *  resident Firmiana conversation opens without it.
   */
  private paintWelcomeTitle(text: string): void {
    const title = document.querySelector(".welcome-title") as HTMLElement | null;
    if (!title) return;
    const firmiana = isFirmianaSession(getState().sessionId);
    title.textContent = firmiana ? "" : text;
    title.classList.toggle("hidden", firmiana);
  }

  private updateWelcomeTitle(mode: string): void {
    const newText = mode === "workspace" ? t("welcome.workspace") : t("welcome.title");

    // If an animation is in progress, skip setting text here
    if (this._welcomeTitleAnimating) return;
    this.paintWelcomeTitle(newText);
  }

  /**
   * Replay the content entrance after an workspace ⇒normal switch.
   *
   * The move lives entirely in CSS (`#chat-container.mode-in-forward/back`
   * and `#session-list.mode-in-forward/back`); this only picks the class.
   * Only the changing content moves —the nav row, "All tasks" heading,
   * batch button, input area and disclaimer stay static. The direction is a
   * small vertical settle rather than a horizontal push: entering Workspace
   * drops in from above, returning to normal rises from below —the same
   * language every other surface uses when it appears, so a mode switch
   * reads as content arriving instead of a page sliding past. The two
   * class names carry distinct animation-names because re-adding the one
   * already running would be a no-op —the browser sees no change and never
   * restarts. The class is dropped on animationend, so an interrupted or
   * rapid second switch cannot strand it, and nothing inline is ever written.
   */
  private replayContentEnter(): void {
    const content = document.getElementById("chat-container");
    if (content) {
      if (!this._modeEnterBound) {
        content.addEventListener("animationend", (e) => {
          if (e.animationName.startsWith("mode-in-")) {
            content.classList.remove("mode-in-forward", "mode-in-back");
          }
        });
        this._modeEnterBound = true;
      }
      const next = getState().workspaceMode === "workspace" ? "mode-in-forward" : "mode-in-back";
      content.classList.remove("mode-in-forward", "mode-in-back");
      content.classList.add(next);
    }

    // Only the history rows travel —the nav row (New task /
    // workspace), the "All tasks" heading and the batch button stay put, so
    // the chrome never appears to shift while the list content changes.
    const list = document.getElementById("session-list");
    if (list) {
      if (!this._sidebarEnterBound) {
        list.addEventListener("animationend", (e) => {
          if (e.animationName.startsWith("mode-in-")) {
            list.classList.remove("mode-in-forward", "mode-in-back");
          }
        });
        this._sidebarEnterBound = true;
      }
      const next = getState().workspaceMode === "workspace" ? "mode-in-forward" : "mode-in-back";
      list.classList.remove("mode-in-forward", "mode-in-back");
      list.classList.add(next);
    }
  }

  /** Set the welcome title text for the current mode.
   *
   *  The motion is already carried by the chat-container entrance
   *  (`#chat-container.mode-in-forward/back`), so no separate title animation
   *  runs here —stacking a second animation on the title made it look like it
   *  moved twice. */
  private animateWelcomeTitle(mode: string): void {
    this._welcomeTitleAnimating = false;
    this.paintWelcomeTitle(mode === "workspace" ? t("welcome.workspace") : t("welcome.title"));
  }

  /** Programmatically close the session inner sidebar if it's open */
  private closeSessionInnerSidebar(): void {
    this.sessionInner.closeSidebar({ saveWidth: true, restoreAppSidebar: true, preserveFullscreen: true });
  }

  /**
   * Leave a conversation the backend has just deleted: its last remaining
   * turn was removed, or the user deleted it from the session list.
   *
   * Runs the same content-area teardown as an explicit session switch and
   * then undoes the layout the inner sidebar left behind. Without this the
   * empty state kept the right-hand panel open (in workspace mode that panel
   * is keyed per workspace, so a session going away never folded it) and the
   * app sidebar stayed collapsed.
   *
   * Must be called BEFORE the session id is cleared: cleanupContentArea()
   * saves the composer draft against the outgoing id, and the inner sidebar
   * stores its tab set and visibility under that same id.
   */
  private leaveRemovedSession(sid: string): void {
    if (!sid) return;
    this.cleanupContentArea({ keepAutomationFlag: false });
    // cleanupContentArea only hides the panel; the app-level sidebar has to be
    // re-expanded explicitly, otherwise the empty chat renders next to a
    // collapsed sidebar with no way to tell it apart from a broken layout.
    this.restoreAppSidebar();
    // The conversation no longer exists server-side, so a draft for it can
    // never be restored —drop the orphan instead of persisting it.
    this.deleteDraft(sid);
    // The pending state flush still writes the outgoing tab set under the old
    // session key; forget it one task later so the deleted conversation does
    // not leave tabs behind. Workspace-keyed tabs are untouched on purpose.
    window.setTimeout(() => this.sessionInner?.forgetSession?.(sid), 0);
  }

  /** Re-expand the app-level sidebar unless the user collapsed it by hand or
   *  the viewport is too narrow to show it inline. */
  private restoreAppSidebar(): void {
    if (this.userToggledSidebar) return;
    if (window.innerWidth <= 920) return;
    this.setAppSidebarCollapsed(false);
  }

  /** Single writer for `#app.sidebar-collapsed`: flips the class and lets the
   *  shared width-panel motion controller keep `#sidebar` content opacity
   *  locked to its live rendered width. */
  public setAppSidebarCollapsed(collapsed: boolean): void {
    const appEl = document.getElementById("app");
    if (!appEl) return;
    const sidebar = document.getElementById("sidebar");
    if (!sidebar) {
      appEl.classList.toggle("sidebar-collapsed", collapsed);
      return;
    }
    if (isCompactMode()) {
      appEl.classList.toggle("sidebar-collapsed", collapsed);
      return;
    }
    animateWidthPanelState(sidebar, () => {
      appEl.classList.toggle("sidebar-collapsed", collapsed);
    }, {
      targetWidth: () =>
        appEl.classList.contains("sidebar-collapsed")
          ? 0
          : readPanelExpandedWidth(sidebar),
      channels: [
        {
          el: sidebar,
          property: "--panel-content-opacity",
          target: () => appEl.classList.contains("sidebar-collapsed") ? 0 : 1,
        },
        {
          el: sidebar,
          property: "--panel-content-shift",
          unit: "px",
          target: () =>
            appEl.classList.contains("sidebar-collapsed")
              ? -readPanelExpandedWidth(sidebar)
              : 0,
        },
      ],
    });
  }

  /** Toolbar / keybind toggle entry for the app sidebar. */
  public toggleAppSidebar(): void {
    if (isCompactMode()) return;
    this.userToggledSidebar = true;
    const appEl = document.getElementById("app");
    if (!appEl) return;
    this.setAppSidebarCollapsed(!appEl.classList.contains("sidebar-collapsed"));
  }

  /**
   * Re-initialize the main content area to its default "fresh chat" state.
   * Called AFTER cleanupContentArea() on session/mode switches so the user
   * sees a clean welcome screen with empty input, no sub-agent header, no
   * pending panel, no status bar, and no leftover dropdowns —exactly like
   * the app's first launch.
   */
  private enterChatMode(): void {
    // Show welcome screen, hide message list (chat.render() will
    // override this once state.messages lands).
    if (this.welcomeScreen) {
      showAnimated(this.welcomeScreen);
    }
    if (this.messageList) {
      this.messageList.classList.remove("closing");
      this.messageList.classList.add("hidden");
      this.messageList.innerHTML = "";
    }
    // Reset welcome title to default.  animateWelcomeTitle() will replace
    // this with the right "Workspace" / "default" text in a moment.
    this.paintWelcomeTitle(t("welcome.title"));
    // Show placeholder, hide mode chip.
    const placeholder = document.getElementById("prompt-placeholder");
    if (placeholder) placeholder.classList.remove("hidden");
    // Force chat.render() to redraw the message list with the new state.
    // It will set welcome vs message-list visibility based on state.messages
    // and re-bind handlers on the freshly-built DOM.
    this.chat.renderForce?.();
    this.chat.render();
    // Re-bind the input model selector in case the model selector's
    // event listener was lost during a heavy innerHTML replacement.
    this.bindInputModelSelector();
    // Re-apply shortcut hints (e.g. when the input area was just rebuilt).
    this.applyShortcutHints();
    // Update placeholder text + welcome title for the new mode.
    this.updatePlaceholder();
    this.updateSessionBarName();
  }

  /**
   * Declare a transient popup to the scope host so any view switch dismisses
   * it. Registration happens on show; the host's dismiss path just hides the
   * node, which is what the click-away handlers do anyway.
   */
  private ownEphemeral(el: HTMLElement, onClose?: () => void): void {
    registerSurface(el, {
      scope: "ephemeral",
      onClose: onClose ?? (() => hideAnimated(el)),
    });
  }

  /**
   * Tear down all transient UI artifacts from the content area so the next
   * render starts from a clean slate.  Called BEFORE enterChatMode() on
   * session/mode switches.
   * @param opts - Optional flags controlling cleanup behaviour.
   */
  private cleanupContentArea(opts?: { keepAutomationFlag?: boolean }): void {
    // ── 0. Sidebar overlay views + automation in-panel detail ───────
    // Automation and the plugin market both own the content slot. Close them
    // synchronously (no exit fade) before anything else renders, so neither
    // can stay painted above the incoming view. closeAutomationPage tears down
    // an open execution detail through ModeTransition's onLeaveAutomation; the
    // explicit check below is the safety net for an orphaned detail.
    this.closeAutomationPage(true);
    this.market?.close(true);
    this.agents?.close(true);
    if (this.automation.isDetailVisible()) this.automation.hideDetail();

    // ── 1. Sub-agent view + breadcrumb ──────────────────────────────
    // These gate the inline "sub-agent" overlay in #message-list and the
    // breadcrumb chips in the session bar.  Without clearing them, switching
    // sessions leaves a phantom sub-agent header and a stale "X / Y / Z" trail
    // pointing at the previous session's nested agent.
    //
    // NOTE: only the *state* is reset here.  The window navigation handlers
    // (__openSubAgentView / __closeSubAgentView / __goToRootView /
    // __navigateToBreadcrumb) live on the persistent ChatView singleton and
    // read fresh state via getState() at call-time.  They are bound once in
    // the ChatView constructor and must NOT be nulled here: opening a
    // session-backed sub-agent performs a session switch which runs this
    // cleanup, and nulling them would leave the breadcrumb clicks dead (they
    // no-op through `?.`), making it impossible to navigate back to the main
    // agent.
    setSubAgentView(null);
    clearSubAgentBreadcrumb();
    (window as any).__pendingSubAgentView = undefined;
    (window as any).__pendingSubAgentBreadcrumb = undefined;
    (window as any).__activeSubAgentSessionId = undefined;

    // ── 2. Automation panel state ──────────────────────────────────
    if (!opts?.keepAutomationFlag) {
      (window as any).__isAutomationView = false;
      (window as any).__activeAutomationJobId = "";
    }

    // ── 3. Tool detail panel (right-side aside) ─────────────────────
    // The aside is a sibling of #main-content; it is hidden when no active
    // tool id is set, but the id itself sticks around.  Wipe both.
    setActiveToolId(null);
    this.tools.hidePanel(true);

    // ── 4. Mention / @ dropdown (More dock panel; above the prompt input) ──
    const mentionDropdown = document.getElementById("mention-dropdown");
    if (mentionDropdown) {
      this.setMorePanelOpen(false);
      // Also reset to the main page so the next open shows the main menu,
      // not a stale "back" state from the slash-commands sub-page.
      const mainPage = mentionDropdown.querySelector('[data-page="main"]');
      const slashPage = mentionDropdown.querySelector('[data-page="slash"]');
      if (mainPage) mainPage.classList.remove("hidden");
      if (slashPage) slashPage.classList.add("hidden");
    }
    this._slashActive = false;

    // ── 5. Model selector dropdown (in input toolbar) ──────────────
    const modelDropdown = document.getElementById("input-model-dropdown");
    if (modelDropdown) hideAnimated(modelDropdown);

    // ── 6. Chat status bar + pending panel ─────────────────────────
    const statusBar = document.getElementById("chat-status-bar");
    if (statusBar) {
      statusBar.classList.add("hidden");
      statusBar.innerHTML = "";
      statusBar.style.maxWidth = "";
    }
    resetDocks();
    // The new session's drive arrives with its own `mode_changed`.
    this._sessionDrive = null;

    // ── 7. Input area — clear leftover text/chip/attachments ───────
    // Capture the current composer content against the *outgoing* session
    // before it is wiped, so restoreDraft() can bring it back when the user
    // returns to this session.
    this.saveCurrentDraft();
    // Snap the composer back out of its expanded overlay before the next
    // session's draft is restored: the flag survived every switch, so a
    // conversation entered after an expand kept the vacated-slot placeholder
    // and the floating input box of the previous one.
    this.setInputExpanded(false);
    if (this.input) {
      this.input.innerHTML = "";
      this.input.style.height = "56px";
    }
    this._currentModeCommand = "";
    this._persistentMode = "";  // Clear —the new session's mode_changed will set the correct value
    setInputMode("");
    clearAttachments();
    // Clear the local queue mirror; the freshly selected session's
    // authoritative snapshot is pushed by the backend right after `resume`.
    clearQueuedPrompts();

    // ── 8. Restore mode chip + border via the single updateChipState() path ──
    // updateChipState() checks effectiveMode() (chip OR _persistentMode)
    // and ensures: border colour, toolbar chip, AND prompt-input chip are
    // all in sync.  The new session's mode_changed will arrive shortly and
    // trigger updateChipState() again with the correct mode.
    // mode_changed for the new session —the chip reappears automatically.
    this.updateChipState();
    const inputAreaEl = document.getElementById("input-area");
    if (inputAreaEl) inputAreaEl.style.display = "";
    const sessionMenuBtn = document.getElementById("btn-session-menu");
    if (sessionMenuBtn) sessionMenuBtn.style.display = "";
    const mainContent = document.getElementById("main-content");
    if (mainContent) mainContent.classList.remove("sub-agent-active");

    // ── 9. Search overlay (Ctrl/Cmd+K) ─────────────────────────────
    if (this.search) this.search.close();

    // ── 10. Floating popups ─────────────────────────────────────────
    // Every click-away surface declared itself to the scope host when it
    // opened (context menus, dropdowns, the tab-add popups), so one call
    // dismisses them all —including any popup added later that nobody
    // remembered to list here. Tooltips are a hover artefact of the view that
    // is being repainted, so they are simply un-marked.
    closeEphemeralSurfaces();
    document.querySelectorAll(".tooltip:not(.hidden), [data-tooltip-visible]").forEach((t) => {
      t.classList.add("hidden");
      t.removeAttribute("data-tooltip-visible");
    });

    // ── 12. Session inner sidebar — hide the container AND drop tabs ─
    // The user might have opened the right-side #session-inner-sidebar
    // in the previous view (e.g. opened a terminal tab in normal mode and
    // then switched to Workspace).  If we only tear down the dynamic tabs and
    // leave the container visible, the user sees an empty blank panel
    // sitting on top of the workspace tree —which is wrong.  Force-hide
    // the container here so the content area is fully reset, regardless
    // of whatever state the previous view left it in.
    // Keep tabs alive across session switches (like browser tabs). Fullscreen
    // is global persistent chrome state, so programmatic cleanup must preserve
    // it instead of collapsing the panel; an explicit user close exits it.
    this.sessionInner?.closeSidebar({ saveWidth: true, preserveFullscreen: true });

    // ── 13. Welcome screen transition guard ────────────────────────
    // Force-reset the animation latch so the next mode switch re-animates
    // the title.  Without this the second switch can land on a stale
    // ``_welcomeTitleAnimating=true`` and the title text never updates.
    this._welcomeTitleAnimating = false;

    // ── 14. Clear the rendered transcript ──────────────────────────
    // chat.render() is scheduled asynchronously and the next session may be
    // empty or still loading; leaving the previous conversation's DOM in
    // #message-list lets it be painted under the next view/session (e.g. an
    // ordinary chat shown with Firmiana's messenger skin).
    this.chat.clearTranscript();

    // ── 15. Force-reset #placeholder visibility ────────────────────
    // The placeholder is hidden while the user types or has a chip; the
    // chat render pipeline restores it.  Show it eagerly so the next
    // frame does not flash a blank input.
    const placeholder = document.getElementById("prompt-placeholder");
    if (placeholder) placeholder.classList.remove("hidden");

    // ── 16. Restore chrome owned by the automation page ────────────
    // The view itself was closed synchronously in step 0; its header controls
    // only need the chat-mode visibility restored.
    const sidebarToggle = document.getElementById("btn-toggle-sidebar");
    const searchBtn = document.getElementById("btn-sidebar-search");
    const autoBackBtn = document.getElementById("btn-automation-back");
    if (sidebarToggle) {
      sidebarToggle.classList.remove("hidden");
      sidebarToggle.style.display = "";
      (sidebarToggle as HTMLButtonElement).disabled = false;
    }
    if (searchBtn) {
      // The search button's display is still toggled inline on tab changes;
      // its opacity/transform are no longer touched by anything.
      searchBtn.style.display = "";
    }
    if (autoBackBtn) autoBackBtn.classList.add("hidden");

    // ── 17. Clear #child-view content ──────────────────────────────
    // The child view hosts sub-windows (license, easter-egg, logs, etc.).
    // Switching modes or sessions must not leave those webviews/canvases
    // running in the background —that wastes GPU and is a security smell.
    const childView = document.getElementById("child-view");
    if (childView) {
      hideViewAnimated(childView, { immediate: true, force: true });
      childView.innerHTML = "";
    }

    // ── 18. Reset session-bar text + btn-session-menu state ───────
    // When sub-agent view is active the session-bar shows a breadcrumb
    // trail; after cleanup we want the plain "New Session" label back.
    // In the Firmiana conversation the bar keeps its fixed label, so leave it
    // alone — updateSessionBarName() re-asserts "Firmiana" on the next render.
    const sessionBarName = document.getElementById("session-bar-name");
    if (sessionBarName && !isFirmianaSession(getState().sessionId)) {
      this.setSessionBarName(sessionBarName, t("session.newSession"));
      sessionBarName.removeAttribute("title");
    }

    // ── 19. Reset #session-bar visibility ─────────────────────────
    // Automation hides #session-bar; if the user was in automation and
    // switched modes, the bar must come back.
    const sessionBar = document.getElementById("session-bar");
    if (sessionBar) {
      sessionBar.classList.remove("hidden");
      sessionBar.style.display = "";
    }

    // ── 20. Main-area inline-style reset ───────────────────────────
    // Mode switching never writes inline positioning onto #main-body,
    // #main-content or #automation-view —the slide is pure CSS. There is
    // consequently no residue to clear when a switch is interrupted.

    // ── 21. Scroll position reset for chat-container ───────────────
    // The chat container keeps its scrollTop across renders.  If the user
    // was scrolled deep in a long previous session, switching to a new
    // short session keeps the scroll position at a "blank" area.  Reset
    // to the bottom so the welcome screen / first message is visible.
    const chatContainer = document.getElementById("chat-container");
    if (chatContainer) chatContainer.scrollTop = chatContainer.scrollHeight;

    // ── 22. Scroll progress indicator reset ────────────────────────
    // The right-edge turn ruler is owned by ChatScrollIndicator. Mutating
    // `.chat-scroll-track` and `.hidden` on the progress thumb from outside
    // would leave the indicator's own bookkeeping stale: the next update()
    // would see an unchanged turn signature, skip the rebuild, and leave the
    // ruler blank and the thumb (`display:none !important`) invisible until a
    // new user turn arrived. Hand the reset to the component instead.
    this.chat.resetScrollIndicator();
    this.chat.resetScrollButton();

    // ── 23. Mark the new-task button active ───────────────────────
    const btnNewTask = document.querySelector('.nav-item[data-view="chat"]');
    if (btnNewTask) btnNewTask.classList.add("active");

    // ── 24. Clear pending rollout animation classes on #app ────────
    // #app carries one transient view-scoped marker; sidebar-collapsed is
    // owned by setAppSidebarCollapsed() and never cleared here.
    const appEl = document.getElementById("app");
    if (appEl) {
      appEl.classList.remove("sub-agent-active");
    }
  }

  /**
   * Auto-height the composer. Height is measured in a requestAnimationFrame
   * callback so the browser has committed the latest DOM mutation and layout
   * first —contenteditable scrollHeight can otherwise lag one frame, which
   * made the box fail to grow (or shrink) right after a big paste or a
   * programmatic textContent/innerHTML write. Calls within a frame coalesce.
   */
  private resizeInput(): void {
    if (this._inputResizeRaf) return;
    this._inputResizeRaf = requestAnimationFrame(() => {
      this._inputResizeRaf = 0;
      if (this._inputExpanded) {
        // Expanded mode: let CSS handle the height via the .expanded class.
        this.input.style.height = "";
        this.updateInputExpandButton();
        return;
      }
      // Auto-grow is a MEASUREMENT, not a user fold. Mute the shared fold
      // transition for this frame so the auto → target write lands instantly;
      // otherwise it stacks a second glide on top of an in-flight expand/
      // collapse (the "shrinks a bit mid-way then slides back" artifact).
      this.input.classList.add("ea-fold-no-anim");
      this.input.style.height = "auto";
      this.input.style.maxHeight = "none";
      const contentH = this.input.scrollHeight;
      this.input.style.maxHeight = "";
      // 6-line cap —must match the CSS `max-height: 142px` on .prompt-input
      // (5 × 14.5px × 1.55 line-height + 8px vertical padding).
      const h = Math.min(Math.max(contentH, 64), 142);
      this.input.style.height = `${h}px`;
      // Restore the shared motion on the next frame, once the instant height
      // is committed — never in the same frame (that re-arms the transition).
      requestAnimationFrame(() => this.input.classList.remove("ea-fold-no-anim"));
      this.updateInputExpandButton();
      // Second frame: pin the caret line AFTER the browser's own caret
      // scroll-into-view pass has run against the committed height. Doing it
      // in the same frame lost the race —Chrome's selection scrolling fires
      // after this rAF's layout and reset the offset back, which is why line
      // 6 stayed hidden while typing. By the next frame the height is real,
      // the browser has done whatever it wanted to scrollTop, and this final
      // correction is the last word before paint.
      requestAnimationFrame(() => this.scrollCaretIntoView());
    });
  }

  /**
   * Keeps the line the caret is on visible inside the composer once the box
   * is height-capped and internally scrollable.  Only corrects the offset by
   * the actual overshoot, so a user scrolling around a long draft with the
   * mouse is left alone until they type again.
   */
  private scrollCaretIntoView(): void {
    if (this._inputExpanded) return; // expanded mode pins to the end instead
    const box = this.input;
    if (box.scrollHeight <= box.clientHeight) return; // nothing overflows yet
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || !sel.isCollapsed) return;
    const range = sel.getRangeAt(0).cloneRange();
    if (!box.contains(range.startContainer)) return;
    // The collapsed range's own rect IS the caret position —regardless of
    // how the line was produced (typed <div> vs soft-wrapped bare text).  The
    // previous parentElement approach returned the whole input box for bare
    // text nodes, whose rect equals the viewport box, so the overshoot was
    // always 0 and the caret line never scrolled into view.
    let caret = range.getBoundingClientRect();
    if (!caret || (caret.top === 0 && caret.bottom === 0)) {
      // Some engines return a zero rect for collapsed ranges at line starts;
      // fall back to the caret's containing element.
      const node = range.startContainer;
      const el = node.nodeType === Node.TEXT_NODE
        ? node.parentElement
        : (node as Element);
      if (!el || !box.contains(el)) return;
      caret = el.getBoundingClientRect();
    }
    const view = box.getBoundingClientRect();
    // Half a visual line of headroom (14.5px × 1.55) so the caret line sits
    // fully inside the box instead of hugging its very edge.
    const headroom = 11;
    if (caret.bottom > view.bottom) {
      box.scrollTop += caret.bottom - view.bottom + headroom;
    } else if (caret.top < view.top) {
      box.scrollTop -= view.top - caret.top + headroom;
    }
  }

  private countLines(): number {
    const text = this.input.innerText || '';
    if (!text.trim()) return 0;
    // innerText already normalises block-level elements to \n in Chromium
    return text.split('\n').length;
  }

  /** Shows/hides the expand toggle based on plain-text line count. */
  private updateInputExpandButton(): void {
    const maxLines = 5;
    const lines = this.countLines();
    const overflowing = lines > maxLines;
    const show = this._inputExpanded || overflowing;
    this.inputExpandBtn.classList.toggle("btn-hidden", !show);
    this.renderExpandIcon();
    const titleKey = this._inputExpanded ? "input.collapse" : "input.expand";
    this.inputExpandBtn.setAttribute("data-i18n-title", titleKey);
    this.inputExpandBtn.title = t(titleKey as any);
  }

  private renderExpandIcon(): void {
    const expanded = this._inputExpanded;
    const expandIcon = this.inputExpandBtn.querySelector(".expand-icon") as HTMLElement;
    const collapseIcon = this.inputExpandBtn.querySelector(".collapse-icon") as HTMLElement;
    if (expandIcon) expandIcon.style.display = expanded ? "none" : "";
    if (collapseIcon) collapseIcon.style.display = expanded ? "" : "none";
  }

  /**
   * @param animate Play the height transition.  Only the user-facing toggle
   *   animates; the programmatic collapses after send / queue / steer must
   *   snap back instantly (the draft is already cleared there, so animating
   *   would just hold the reserved slot open for another frame or two).
   */
  private setInputExpanded(v: boolean, animate = false): void {
    // Collapsing is not a no-op while an animated fold is still pending: the
    // send paths need the slot handed back right away, not after the glide.
    if (this._inputExpanded === v && this._inputFold.state.fallback === 0) return;

    // Only an EXPAND settles a mid-flight collapse first: it must measure the
    // real flex slot, not the floating overlay. A collapse must do the exact
    // opposite — the overlay and its placeholder stay up for the WHOLE glide
    // (so the transcript above never moves a pixel), and the slot is handed
    // back by onSettled once the height has actually settled. Pulling the
    // composer back into the flow before the fold would run the animation in
    // the flow and drag the transcript with every frame.
    if (v && this._inputExpanded !== v) {
      settleFold(this._inputFold);
      this._inputExpanded = false;
      this.finishCollapseHandoff();
    }
    // The editor leaves invisible leftovers behind once chips or text are
    // removed; they occupy line boxes and would pin the fold target too tall.
    this.normalizeEmptyComposer();

    // The ONE shared fold driver does the whole animation: capture rest height,
    // pin start, flip `.expanded`, write target, settle on `transitionend`.
    // Floating is supplied through `_inputFold`'s hooks —the dialog editors
    // call the same function with no hooks. `animate=false` lands instantly.
    if (!v) this._inputExpanded = false; // flag only; overlay stays until settle
    // Expands always glide; collapses only when the caller asked for it.
    runFold(this._inputFold, v, v ? true : animate);

    if (v) {
      this.updateInputExpandButton();
      this.resizeInput();
      this.placeCursorAtEnd();
      this.input.focus();
      this.scheduleInputScrollToEnd();
    } else if (!animate) {
      // Programmatic collapse (send / queue / steer): ensure the slot is back
      // in flow synchronously — runFold's animated settle is intentionally
      // deferred, but these paths need the geometry now.
      this.finishCollapseHandoff();
      this.updateInputExpandButton();
      this.resizeInput();
      this.placeCursorAtEnd();
      this.input.focus();
    } else {
      this.updateInputExpandButton();
      this.placeCursorAtEnd();
      this.input.focus();
    }
  }

  /**
   * Final step of a collapse: hand the composer slot back to the flex flow.
   * Clearing the placeholder and removing the overlay class MUST happen in ONE
   * synchronous block — split across tasks, the browser would lay out the
   * in-between state (doubled height) and the welcome/transcript would jump.
   * Idempotent: safe to call when the composer is not floating.
   */
  private finishCollapseHandoff(): void {
    if (!this.inputArea.classList.contains("input-expanded")) return;
    // Clear the placeholder BEFORE the overlay re-enters the flow. The old
    // order (remove `input-expanded` first) left one layout pass where the
    // composer was in-flow AND the padding was still reserving its slot —
    // the clip doubled in height and the welcome/transcript jumped UP, then
    // snapped back down when the padding cleared. `_inputExpanded` is already
    // false here, so syncInputAreaHeight() writes 0; it is a pure style write
    // (no layout read), so no reflow happens between these two lines.
    this.syncInputAreaHeight();
    this.inputArea.classList.remove("input-expanded");
    this.refreshInputNaturalHeight();
  }

  /**
   * Refresh the cached height of `#input-area` while it sits in the normal
   * flex flow.  When the composer switches to its expanded overlay state
   * this is the value pushed into `#main-content-clip`'s `padding-bottom`
   * to keep the chat container's geometry stable.
   */
  private refreshInputNaturalHeight(): void {
    // Skip while the composer is floating —its `offsetHeight` then
    // reflects the tall overlay (up to ~700px), which is NOT the slot
    // size we want to preserve.  The last cache written before the
    // expand is good enough until the user collapses it again.
    // NB: check the CLASS, not `_inputExpanded` —during an animated
    // collapse the flag is already false while the overlay is still up.
    if (this._inputExpanded) return;
    if (this.inputArea.classList.contains("input-expanded")) return;
    const h = this.inputArea.offsetHeight;
    if (h > 0) this._inputNaturalHeight = h;
  }

  /**
   * Apply or clear the `padding-bottom` placeholder on the chat-content
   * clip column, mirroring the composer's natural height while the
   * overlay is open.  Called on every expand/collapse toggle.
   */
  private syncInputAreaHeight(): void {
    const clip = document.getElementById("main-content-clip");
    if (!clip) return;
    if (this._inputExpanded) {
      clip.style.paddingBottom = `${this._inputNaturalHeight}px`;
    } else {
      clip.style.paddingBottom = "0px";
    }
  }

  /**
   * The expanded editor has a FIXED height, so a draft longer than that
   * overflows inside the box. Land its viewport on the last line instead of
   * the first —otherwise expanding looks like the tail of the text vanished.
   *
   * MUST be deferred past the current frame. Doing it synchronously inside
   * `setInputExpanded()` reads `scrollHeight` (i.e. forces a layout) at the
   * exact moment `#input-area` has just gone absolute but the compensating
   * `padding-bottom` has not been written yet. The browser then lays out that
   * intermediate state: `#chat-container` grows into the vacated slot, its
   * scrollable range shrinks, and `scrollTop` gets clamped —the timeline
   * visibly jumps up a couple of lines and never comes back.
   */
  private scheduleInputScrollToEnd(): void {
    if (this._inputScrollEndRaf) return;
    this._inputScrollEndRaf = requestAnimationFrame(() => {
      this._inputScrollEndRaf = 0;
      if (!this._inputExpanded) return;
      this.input.scrollTop = this.input.scrollHeight;
    });
  }

  private toggleInputExpand(): void {
    // The user-facing toggle animates both ways; programmatic collapses snap.
    this.setInputExpanded(!this._inputExpanded, true);
  }

  /**
   * Drops invisible leftovers (empty block nodes / stray newlines the editor
   * leaves behind after chips or text are removed).  They render no text —
   * getPlainText() stays empty and the placeholder shows —but they DO
   * occupy line boxes under `white-space: pre-wrap`, so height probes read
   * them and the composer folds back taller than it started.  Only runs when
   * there is truly nothing visible to lose.
   */
  private normalizeEmptyComposer(): void {
    if (this.hasModeCommandChip() || this.hasCommandChip()) return;
    if (this.input.querySelector("[data-attach]")) return;
    if (this.getPlainText() !== "") return;
    if (this.input.innerHTML === "") return;
    this.input.innerHTML = "";
    this.updatePlaceholder();
  }

  /**
   * Height the composer collapses back to —the content height clamped to
   * the same `[64, 142]` window `resizeInput()` uses for the non-expanded
   * state (5-line cap, see the CSS on .prompt-input).  Measured with the
   * transition OFF so the probe height never animates.
   */
  private collapsedInputHeight(): number {
    // Mute the shared fold transition for this measurement — writing `auto`
    // then back must not glide. `runFold` mutes its own writes too; this is a
    // second measurement site (the fallback when no rest height was captured).
    this.input.classList.add("ea-fold-no-anim");
    const prevH = this.input.style.height;
    const prevMax = this.input.style.maxHeight;
    this.input.style.height = "auto";
    this.input.style.maxHeight = "none";
    const contentH = this.input.scrollHeight;
    this.input.style.height = prevH;
    this.input.style.maxHeight = prevMax;
    this.input.classList.remove("ea-fold-no-anim");
    return Math.min(Math.max(contentH, 64), 142);
  }


  private updateSendButton(): void {
    const hasText = this.getPlainText().length > 0;
    const running = getState().running;
    // Firmiana is a chat, not a run monitor: its composer always keeps the send
    // button and never morphs into the run-state stop control (the machine
    // state that a messenger window does not show).
    const showStop = running && !isFirmianaMode();
    if (hasText) {
      this.btnSend.style.display = "flex";
      this.btnStop.style.display = "none";
    } else if (showStop) {
      this.btnSend.style.display = "none";
      this.btnStop.style.display = "flex";
    } else {
      this.btnSend.style.display = "flex";
      this.btnStop.style.display = "none";
    }
    this.btnSend.disabled = !hasText && !this.effectiveMode() && !this.hasCommandChip() && getState().attachments.length === 0;
  }

  private placeCursorAtEnd(): void {
    const sel = window.getSelection();
    if (!sel) return;
    const range = document.createRange();
    range.selectNodeContents(this.input);
    range.collapse(false);
    sel.removeAllRanges();
    sel.addRange(range);
  }

  private renderSlashDropdown(): void {
    const slashPage = document.querySelector('[data-page="slash"]');
    if (!slashPage) return;

    const backBtn = `<button class="mention-dropdown-item" data-action="back-main">
      ${lucideIcon("arrow-left")}
      <span>${t("general.slashCommands")}</span>
    </button>`;

    const mode = getState().workspaceMode;
    const runtime = this.slashRuntime();
    const visible = matchingSlashCommands("", mode);

    // Goal / Spec are session modes, not slash commands: they live only in
    // the modes strip and never in the slash-command list.
    const modesPage = document.getElementById("mention-modes");
    if (modesPage) {
      const modesHtml = isFirmianaSession(getState().sessionId) ? "" : SESSION_MODES.map(cmd => {
        const icon = this.resolveIcon(cmd.icon);
        return `
        <button class="mention-dropdown-item" data-action="${cmd.id}">
          ${icon ? lucideIcon(icon, `lucide mention-icon-${cmd.id}`) : ""}
          <span class="settings-dropdown-item-label">${this.esc(modeChipLabel(cmd.id))}</span>
          ${cmd.description ? `<span class="settings-dropdown-item-hint" title="${this.esc(cmd.description)}">${this.esc(cmd.description)}</span>` : ""}
        </button>`;
      }).join("");
      if ((modesPage as any).__lastHtml !== modesHtml) {
        modesPage.innerHTML = modesHtml;
        (modesPage as any).__lastHtml = modesHtml;
        if (modesHtml) this.refreshIcons(modesPage);
      }
    }

    const items = visible.map(cmd => {
      const icon = this.resolveIcon(cmd.icon);
      const disabled = !isSlashCommandAvailable(cmd, runtime);
      return `
      <button class="mention-dropdown-item" data-action="${cmd.id}" data-slash="${cmd.name}" data-kind="command"${disabled ? ' disabled aria-disabled="true"' : ""}>
        ${icon ? lucideIcon(icon, `lucide mention-icon-${cmd.id}`) : ""}
        <span class="settings-dropdown-item-label">${this.esc(commandChipLabel(cmd))}</span>
        <span class="settings-dropdown-item-hint">/${this.esc(cmd.name)}</span>
      </button>`;
    }).join("");

    // The back button is a fixed header OUTSIDE the scroll container: only
    // `.mention-list` scrolls, so the back row never scrolls out of view.
    const slashHtml = `<div class="mention-page-head">${backBtn}</div><div class="mention-list">${items}</div>`;
    if ((slashPage as any).__lastHtml !== slashHtml) {
      slashPage.innerHTML = slashHtml;
      (slashPage as any).__lastHtml = slashHtml;
      this.refreshIcons(slashPage as HTMLElement);
    }
    this.syncMoreHomeHeightCap();
  }

  /** Fills one resource sub-page of the "+" dropdown.  Pages mirror the
   *  plugin-market naming (agents / skills / connectors / tools) plus rules and
   *  library documents, and are always rendered —an empty group shows a
   *  muted empty row instead of hiding the page.  Connector rows list the
   *  enabled MCP servers (the same data the settings Connectors → MCP panel
   *  owns); IM adapters stay in Settings and never appear in this picker. */
  private renderResPage(page: HTMLElement, kind: string): void {
    const st = getState();

    const hint = (s: string | undefined): string => (s || "").replace(/\s+/g, " ").trim();
    const lucide = (name: string) => `${lucideIcon(name)}`;
    // One row grammar for every More list, shared with the app's dropdown
    // rows: primary label on the left, muted descriptor/provider on the right.
    const entry = (resKind: string, name: string, title: string, iconHtml: string, h = "") => `
      <button class="mention-dropdown-item" data-resource-kind="${resKind}" data-resource-name="${this.esc(name)}">
        ${iconHtml}
        <span class="settings-dropdown-item-label">${this.esc(title)}</span>
        ${h ? `<span class="settings-dropdown-item-hint" title="${this.esc(h)}">${this.esc(h)}</span>` : ""}
      </button>`;
    const empty = (icon: string) => emptyState(icon, t("mention.emptyGroup"));

    // The app-wide sub-agent glyph is the broken square (settings sidebar,
    // agent panel, chat strip) —mirrored here, not a second icon.
    const saAgentGlyph = subagentGlyph();
    // Library leaf glyphs: typed leaves keep their type glyph, everything
    // else uses the unified library icon.
    const libIcon = (type: string): string =>
      type === "md" ? "file-code"
      : type === "sheet" ? "table"
      : type === "clip" ? "globe"
      : type === "attachment" ? "paperclip"
      : "library-big";
    let items = "";
    if (kind === "agents") {
      // Real, non-hidden plugin sub-agents only, read through the shared
      // plugin catalogue so Settings / Search / More always show one list.
      const list = pluginAgentsCatalog(st.subAgents);
      items = list.length
        ? list.map(a => entry("subagent", a.name, a.name, saAgentGlyph, hint(a.description))).join("")
        : emptyCenter(saAgentGlyph + emptyTitle(t("mention.emptyGroup")));
    } else if (kind === "skills") {
      // Skills are plugin contributions; the shared catalogue applies the
      // installed + enabled + activated provider gate once for every surface.
      const list = pluginSkillsCatalog(st.skillsList);
      items = list.length
        ? list.map(s => entry("skill", s.name, s.name, lucide("wand-2"), hint(s.description))).join("")
        : empty("wand-2");
    } else if (kind === "connectors") {
      // More's Connectors page lists MCP connectors only — IM gateway
      // adapters live in Settings → Connectors → IM.  A server is offered
      // when it is currently enabled and, if a plugin package claims it, that
      // provider is installed + enabled + activated; disabled servers and
      // inactive plugin contributions never surface here.
      const list = (st.mcpServers || []).filter(srv =>
        srv.name &&
        srv.disabled !== true &&
        pluginContributionReady("connectors", srv.name, "mcp")
      ).sort((a, b) =>
        a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true }));
      items = list.length
        ? list.map(srv => {
            const transport = srv.type === "http" ? "HTTP" : "stdio";
            return entry("connector", srv.name, srv.name, lucide(CONNECTOR_ICON), hint(transport));
          }).join("")
        : empty(CONNECTOR_ICON);
    } else if (kind === "rules") {
      // Real rule documents contributed by activated plugins only: each rule
      // must be declared under `provides.rules` of an installed, enabled and
      // activated plugin. Legacy workspace / global markdown rule files are
      // no longer read.
      const seen = new Set<string>();
      const list = (st.globalRules || []).filter(r => {
        const name = (r.name || "").trim();
        if (!name || seen.has(name)) return false;
        if (!pluginContributionReady("rules", name)) return false;
        seen.add(name);
        return true;
      });
      items = list.length
        ? list.map(r => entry("rule", r.name, r.name, lucide("list-checks"), hint(r.description || r.plugin))).join("")
        : empty("list-checks");
    } else if (kind === "library") {
      // Only ready knowledge-library leaves: structural spaces/folders are not
      // pickable, and a leaf that is still loading has no content yet.
      const docTypes = new Set(["doc", "sheet", "clip", "md", "attachment"]);
      const list = (st.libraryTree || []).filter(n =>
        docTypes.has(n.type) && !!n.name && (n.status || "ready") === "ready" &&
        !(n.deleted_at && n.deleted_at > 0)
      );
      items = list.length
        ? list.map(n => entry("doc", n.name, n.name, lucide(libIcon(n.type)), hint(n.file_type || n.original_url || n.original_path || n.type))).join("")
        : empty("library-big");
    } else if (kind === "attach") {
      // Workspace mode: browse the active workspace's real directory tree
      // (same location shown by the model indicator) directly inside the
      // fixed-size dropdown instead of opening a native picker. General mode
      // never reaches this page — its main-menu click opens the OS picker.
      if (st.workspaceMode === "workspace") {
        this.renderWorkspaceAttachPage(page);
      }
      return;
    } else {
      return;
    }

    // Sub-page titles reuse the app's own terminology keys —sidebar and
    // market already name these surfaces, so this menu never coins a second
    // word for the same thing.
    const title: Record<string, string> = {
      agents: t("sidebar.agent"),
      skills: t("market.surfaceSkills"),
      connectors: t("market.surfaceMcp"),
      rules: t("sidebar.rules"),
      library: t("sidebar.library"),
      attach: t("mention.addFilesFolders"),
    };
    // The back button and its divider are a fixed header OUTSIDE the scroll
    // container: only the concrete `.mention-list` scrolls, so the back row
    // stays pinned to the top no matter how long the list is.
    const html = `
      <div class="mention-page-head">
        <button class="mention-dropdown-item" data-action="back-main">
          ${lucide("arrow-left")}
          <span>${this.esc(title[kind] || "")}</span>
        </button>
        <div class="si-divider mention-dropdown-divider"></div>
      </div>
      <div class="mention-list">${items}</div>`;
    if ((page as any).__lastHtml !== html) {
      page.innerHTML = html;
      (page as any).__lastHtml = html;
      this.refreshIcons(page);
    }
  }

  /** True when *target* is *root* itself or lies underneath it (Windows-safe). */
  private _isPathWithinWorkspace(root: string, target: string): boolean {
    const norm = (p: string) => p.replace(/\\/g, "/").replace(/\/+$/, "");
    const r = norm(root);
    const t = norm(target);
    if (!r || !t) return false;
    const lowerR = r.toLowerCase();
    const lowerT = t.toLowerCase();
    return lowerT === lowerR || lowerT.startsWith(`${lowerR}/`);
  }

  /** Joins a directory and child name using the directory's own separator. */
  private _joinWorkspacePath(base: string, name: string): string {
    const sep = base.includes("\\") ? "\\" : "/";
    return `${base.replace(/[/\\]+$/, "")}${sep}${name}`;
  }

  /** Parent directory of *dir* clamped to the workspace *root* ("" at root). */
  private _attachParentPath(root: string, dir: string): string {
    if (!this._isPathWithinWorkspace(root, dir)) return "";
    const norm = (p: string) => p.replace(/\\/g, "/").replace(/\/+$/, "");
    if (norm(dir).toLowerCase() === norm(root).toLowerCase()) return "";
    const trimmed = dir.replace(/[/\\]+$/, "");
    const sepIdx = Math.max(trimmed.lastIndexOf("/"), trimmed.lastIndexOf("\\"));
    if (sepIdx <= 0) return "";
    let parent = trimmed.slice(0, sepIdx);
    if (/^[A-Za-z]:$/.test(parent)) parent += dir.includes("\\") ? "\\" : "/";
    if (!this._isPathWithinWorkspace(root, parent)) return root;
    return parent;
  }

  /** Workspace-relative directory path in CLI form (`encre/desktop/renderer`). */
  private _workspacePathLabel(root: string, dir: string): string {
    const norm = (p: string) => p.replace(/\\/g, "/").replace(/\/+$/, "");
    const r = norm(root);
    const d = norm(dir);
    const sepIdx = r.lastIndexOf("/");
    const rootName = sepIdx >= 0 ? r.slice(sepIdx + 1) : r;
    if (!rootName) return d || r;
    if (d.toLowerCase() === r.toLowerCase()) return rootName;
    const rel = d.toLowerCase().startsWith(`${r.toLowerCase()}/`) ? d.slice(r.length + 1) : "";
    return rel ? `${rootName}/${rel}` : rootName;
  }

  /**
   * Workspace attachment sub-page (workspace mode): directly lists the active
   * workspace's directory tree inside the fixed-height dropdown. Directories
   * navigate deeper, files attach as chips (with the shared size limit), and
   * the current directory itself can be attached as a folder.
   */
  private renderWorkspaceAttachPage(page: HTMLElement): void {
    const st = getState();
    const root = (st.activeWorkspace || "").trim();
    const title = t("mention.addFilesFolders");
    const host = page.closest(".dock-panel") as HTMLElement | null;
    // Hold the current card height while the directory loads so swapping into
    // this sub-page (or navigating folders) never collapses the panel and
    // pulls it back up as the rows stream in.  The hold is released when the
    // listing finishes, so a short directory can still settle to its natural
    // height afterwards.
    const holdHeight = host && !host.classList.contains("hidden") ? Math.round(host.clientHeight) : 0;
    const backRow = `<button class="mention-dropdown-item" data-action="back-main">
          ${lucideIcon("arrow-left")}
          <span>${this.esc(title)}</span>
        </button>`;
    if (!root) {
      this._attachSeq++;
      this.cancelAttachStream();
      this._attachRoot = "";
      this._attachDir = "";
      page.style.minHeight = "";
      page.innerHTML = `
      <div class="mention-page-head">
        ${backRow}
        <div class="si-divider mention-dropdown-divider"></div>
      </div>
      <div class="mention-list">
        ${emptyState("folder-open", t("mention.noWorkspace"))}
      </div>`;
      this.refreshIcons(page);
      return;
    }
    if (this._attachRoot !== root || !this._isPathWithinWorkspace(root, this._attachDir)) {
      this._attachRoot = root;
      this._attachDir = root;
    }
    const dir = this._attachDir || root;
    this.cancelAttachStream();
    const seq = ++this._attachSeq;
    // No path bar here on purpose: the list starts directly with the active
    // workspace's real entries and only the back row stays pinned above it.
    page.innerHTML = `
      <div class="mention-page-head">
        ${backRow}
        <div class="si-divider mention-dropdown-divider"></div>
      </div>
      <div class="mention-list">
        ${loadingCenter('data-mention-loading="true"')}
      </div>`;
    if (holdHeight > 0) page.style.minHeight = `${holdHeight}px`;
    this.refreshIcons(page);
    this.loadWorkspaceAttachDirectory(page, root, dir, seq);
  }

  /** Stops the active attachment directory stream (navigation/close). */
  private cancelAttachStream(): void {
    if (!this._attachStreamId) return;
    window.electronAPI?.cancelDirectoryStream?.(this._attachStreamId);
    this._attachStreamId = "";
  }

  private loadWorkspaceAttachDirectory(
    page: HTMLElement,
    root: string,
    dir: string,
    seq: number,
  ): void {
    if (seq !== this._attachSeq || !page.isConnected) return;
    if (!this._isPathWithinWorkspace(root, dir)) return;
    const list = page.querySelector(".mention-list") as HTMLElement | null;
    if (!list) return;

    const parent = this._attachParentPath(root, dir);
    const parentLabel = parent ? this._workspacePathLabel(root, parent) : "";
    // Parent navigation mirrors a file manager's "../" row: same folder glyph
    // as the directory rows, no trailing chevron or quick-attach "+" button.
    const parentHtml = parent
      ? `<button class="mention-dropdown-item mention-attach-back" data-action="attach-dir" data-path="${this.esc(parent)}" title="${this.esc(parentLabel)}" aria-label="../">
          <img class="mention-file-icon" src="${this.esc(getFolderIcon(parent))}" alt="" draggable="false">
          <span class="mention-attach-name">../</span>
        </button>`
      : "";
    const loadingHtml = loadingCenter('data-mention-loading="true"');
    // Paint the pinned parent row and loading hint right away; the directory
    // itself is streamed below in small batches from the main process.
    list.innerHTML = parentHtml + loadingHtml;
    this.refreshIcons(page);

    // Memoise icon markup within one listing: large folders (node_modules)
    // repeat the same file names/extensions hundreds of times.
    const iconMemo = new Map<string, string>();
    const iconHtml = (name: string, isDirectory: boolean): string => {
      const key = `${isDirectory ? "d" : "f"}:${name}`;
      const hit = iconMemo.get(key);
      if (hit !== undefined) return hit;
      const src = isDirectory ? getFolderIcon(name) : getFileIcon(name);
      const html = src
        ? `<img class="mention-file-icon" src="${this.esc(src)}" alt="" draggable="false">`
        : lucideIcon(isDirectory ? "folder" : "file");
      iconMemo.set(key, html);
      return html;
    };
    const openFolderLabel = this.esc(t("workspace.openFolder"));
    const addFolderLabel = this.esc(t("mention.selectFolder"));
    const rowHtml = (entry: DirEntry): string => {
      // Hidden dotfiles are listed too, so a workspace's .env / .gitignore
      // and similar files stay attachable.
      const fullPath = this._joinWorkspacePath(dir, entry.name);
      if (!this._isPathWithinWorkspace(root, fullPath)) return "";
      const safePath = this.esc(fullPath);
      const safeName = this.esc(entry.name);
      if (entry.isDirectory) {
        // The row navigates into the directory; the "+" slides out beside
        // the trailing chevron on hover and attaches the directory itself
        // without entering it. Both are real buttons with their own
        // data-action so the shared delegation can tell them apart.
        return `<div class="mention-dropdown-item mention-dir-row">
              <button type="button" class="mention-dir-nav" data-action="attach-dir" data-path="${safePath}">
                ${iconHtml(entry.name, true)}
                <span class="mention-attach-name">${safeName}</span>
              </button>
              <span class="mention-dir-actions">
                <button type="button" class="mention-dir-add" data-action="attach-folder" data-path="${safePath}" title="${addFolderLabel}" aria-label="${addFolderLabel}">
                  ${lucideIcon("plus")}
                </button>
                <button type="button" class="mention-dir-open" data-action="attach-dir" data-path="${safePath}" title="${openFolderLabel}" aria-label="${openFolderLabel}">
                  ${lucideIcon("chevron-right")}
                </button>
              </span>
            </div>`;
      }
      if (entry.isFile) {
        return `<button class="mention-dropdown-item" data-action="attach-file" data-path="${safePath}">
              ${iconHtml(entry.name, false)}
              <span class="mention-attach-name">${safeName}</span>
            </button>`;
      }
      return "";
    };

    // Convert lucide icons inside this batch's detached wrapper only.
    // `createIcons` accepts `{ root }` (NOT `{ nodes }`); passing an unknown
    // option falls back to `document`, re-scanning the whole app per batch.
    const appendEntries = (entries: DirEntry[]): void => {
      const parts: string[] = [];
      for (const entry of entries) {
        const html = rowHtml(entry);
        if (html) parts.push(html);
      }
      if (parts.length === 0) return;
      const temp = document.createElement("div");
      temp.innerHTML = parts.join("");
      const lucide = (window as any).lucide;
      if (lucide) lucide.createIcons({ root: temp });
      const frag = document.createDocumentFragment();
      while (temp.firstChild) frag.appendChild(temp.firstChild);
      list.appendChild(frag);
    };

    const host = page.closest(".dock-panel");
    const alive = (): boolean =>
      seq === this._attachSeq &&
      page.isConnected &&
      list.isConnected &&
      !!host &&
      !host.classList.contains("hidden");
    let painted = 0;
    let streamId = "";
    const finish = (): void => {
      if (!alive()) return;
      page.style.minHeight = "";
      list.querySelector("[data-mention-loading]")?.remove();
      if (painted === 0) {
        list.insertAdjacentHTML("beforeend", emptyState("folder-open", t("mention.emptyGroup")));
      }
    };

    const api = window.electronAPI;
    if (!api || typeof api.listDirectoryStream !== "function") {
      // Non-Electron preview / stale preload: reuse the shared one-shot layer.
      void fetchDirectoryEntries(dir).then((entries) => {
        if (!alive()) return;
        list.querySelector("[data-mention-loading]")?.remove();
        appendEntries(entries);
        painted += entries.length;
        finish();
      });
      return;
    }

    // Progressive listing from the main process: each IPC event paints one
    // small batch immediately (no waiting for the full directory, no global
    // sort, no synchronous full render), and the event loop can paint between
    // batches, so huge folders never freeze the renderer.
    streamId = api.listDirectoryStream(dir, (ev) => {
      if (ev.id !== streamId) return;
      if (!alive()) {
        api.cancelDirectoryStream(ev.id);
        if (this._attachStreamId === ev.id) this._attachStreamId = "";
        return;
      }
      if (ev.entries.length > 0) {
        list.querySelector("[data-mention-loading]")?.remove();
        appendEntries(sortDirectoryEntries(ev.entries));
        painted += ev.entries.length;
      }
      if (ev.done) {
        finish();
        if (this._attachStreamId === streamId) this._attachStreamId = "";
      }
    });
    this._attachStreamId = streamId;
    // The menu may have closed or navigated while the stream was starting.
    if (!alive()) this.cancelAttachStream();
  }

  /** Resolve one user-facing resource pick into its command chip definition.
   *  Skills, sub-agents, rules, connectors and library docs are addable chips
   *  (multiple may coexist); every plugin-backed kind keeps the installed +
   *  enabled + activated provider gate.  Library documents are the one
   *  non-plugin kind, so they resolve from the ready library tree alone. */
  private resolveResourceCommand(kind: string, name: string): SlashCommand | undefined {
    const st = getState();
    const libIcon = (type: string): string =>
      type === "md" ? "file-code"
      : type === "sheet" ? "table"
      : type === "clip" ? "globe"
      : type === "attachment" ? "paperclip"
      : "library-big";
    if (kind === "skill") {
      const skill = pluginSkillsCatalog(st.skillsList).find(s => s.name === name);
      if (!skill) return undefined;
      return { id: `skill:${skill.name}`, name: skill.name, title: skill.name, description: skill.description, icon: "wand-2", prompt: skill.body || undefined };
    }
    if (kind === "subagent") {
      const agent = pluginAgentsCatalog(st.subAgents).find(a => a.name === name);
      if (!agent) return undefined;
      return { id: `subagent:${agent.name}`, name: agent.name, title: agent.name, description: agent.description, icon: "bot", prompt: agent.description || agent.system_prompt || undefined };
    }
    if (kind === "rule") {
      const rule = (st.globalRules || []).find(r => r.name === name);
      if (!rule || !pluginContributionReady("rules", name)) return undefined;
      return { id: `rule:${name}`, name, title: name, description: "", icon: "list-checks" };
    }
    if (kind === "connector") {
      const srv = (st.mcpServers || []).find(s => s.name === name);
      if (!srv || srv.disabled === true) return undefined;
      if (!pluginContributionReady("connectors", name, "mcp")) return undefined;
      return { id: `connector:${name}`, name, title: name, description: "", icon: CONNECTOR_ICON };
    }
    if (kind === "doc") {
      const docTypes = new Set(["doc", "sheet", "clip", "md", "attachment"]);
      const node = (st.libraryTree || []).find(n =>
        n.name === name && docTypes.has(n.type) && (n.status || "ready") === "ready" &&
        !(n.deleted_at && n.deleted_at > 0)
      );
      if (!node) return undefined;
      return { id: `doc:${name}`, name, title: name, description: "", icon: libIcon(node.type) };
    }
    return undefined;
  }

  /** Activates a resource through the shared additive command-chip pipeline. */
  private activateResourceChip(kind: string, name: string, fromMore = false): void {
    const cmd = this.resolveResourceCommand(kind, name);
    if (cmd) this.activateSlashCommand(cmd, undefined, fromMore);
  }

  private fetchModels(): void {
    send({ type: "list_models" });
  }

  private bindSearchOverlay(): void {
    const btn = document.getElementById("btn-sidebar-search");
    btn?.addEventListener("click", () => {
      this.leaveSettings(() => this.search.open());
    });

    const overlay = document.getElementById("search-overlay");
    overlay?.addEventListener("click", (e) => {
      if (e.target === overlay) this.search.close();
    });
  }

  private bindResponsiveSidebar(): void {
    const app = document.getElementById("app");
    if (!app) return;
    // Hysteresis: collapse below COLLAPSE_BP, expand above EXPAND_BP.
    // Inside the dead band, keep current state to avoid flicker.
    // COLLAPSE_BP matches the CSS `@media (max-width: 920px)` breakpoint so
    // the sidebar auto-collapses at the EXACT width where it would otherwise
    // flip into absolute/overlay mode —no gray zone where the sidebar covers
    // the main area but refuses to hide.
    const COLLAPSE_BP = 920;
    const EXPAND_BP = 1280;

    const collapsed = () => app.classList.contains("sidebar-collapsed");

    const check = () => {
      // Compact layout replaces the sidebar/main split with a single-column
      // page stack; the desktop auto-collapse breakpoints do not apply.
      if (isCompactMode()) return;
      // When the window grows well past EXPAND_BP, clear the user-toggle
      // latch so future shrinks can auto-collapse again. Without this, a
      // single explicit click could permanently freeze the sidebar state.
      if (this.userToggledSidebar && window.innerWidth >= EXPAND_BP) {
        this.userToggledSidebar = false;
      }
      if (this.userToggledSidebar) return; // respect explicit user choice
      const w = window.innerWidth;
      // Use <= so the auto-collapse fires at the exact pixel where the CSS
      // overlay breakpoint kicks in (max-width: 920px). w < COLLAPSE_BP would
      // leave a 1px gray zone where the sidebar flips to absolute but is
      // still considered "expanded".
      if (w <= COLLAPSE_BP && !collapsed()) {
        this.setAppSidebarCollapsed(true);
      } else if (w >= EXPAND_BP && collapsed()) {
        this.setAppSidebarCollapsed(false);
      }
      // Inside the dead band (COLLAPSE_BP, EXPAND_BP), keep current state.
    };

    // Triple-redundant trigger so the auto-collapse / auto-expand can never
    // silently miss a viewport change:
    //   1. matchMedia change listeners —fire EXACTLY when the viewport
    //      crosses the breakpoint; this is the most reliable signal.
    //   2. window resize event —fires on every viewport tick during drag.
    //   3. ResizeObserver on the documentElement —kept as belt-and-braces;
    //      known to be flaky for the root element but costs nothing.
    const collapseMql = window.matchMedia(`(max-width: ${COLLAPSE_BP}px)`);
    const expandMql = window.matchMedia(`(min-width: ${EXPAND_BP}px)`);
    const onCollapseMq = (ev: MediaQueryListEvent) => { if (ev.matches) check(); };
    const onExpandMq = (ev: MediaQueryListEvent) => { if (ev.matches) check(); };
    if (typeof collapseMql.addEventListener === "function") {
      collapseMql.addEventListener("change", onCollapseMq);
      expandMql.addEventListener("change", onExpandMq);
    } else {
      // Safari < 14 fallback (Electron's Chromium supports the new API).
      collapseMql.addListener(onCollapseMq);
      expandMql.addListener(onExpandMq);
    }
    window.addEventListener("resize", check, { passive: true });
    new ResizeObserver(check).observe(document.documentElement);

    // Initial state: align with viewport size, override persisted state.
    if (!isCompactMode()) {
      if (window.innerWidth <= COLLAPSE_BP) {
        this.setAppSidebarCollapsed(true);
      } else if (window.innerWidth >= EXPAND_BP) {
        this.setAppSidebarCollapsed(false);
      }
    }
    check();
    // Intentionally NO click handler on main-area: clicking the content
    // must not collapse the sidebar. Users can dismiss it via the toggle
    // button or by resizing past EXPAND_BP.
  }

  private submit(): void {
    let text = this.getPlainText();
    const triggerText = this.composerTriggerText();
    const st = getState();
    const hasAttachments = st.attachments.length > 0;

    if (!text.trim() && !this.getSessionMode() && !this._persistentMode && !this.hasCommandChip() && !hasAttachments) return;

    // Typed resource trigger submitted via the send button: behave the same as
    // Enter on the filtered More page.
    const submitResTrigger = this.parseResourceTrigger(triggerText);
    if (submitResTrigger) {
      if (submitResTrigger.kind === "attach") {
        if (st.workspaceMode === "workspace") {
          this.openResourceTriggerPage("attach", submitResTrigger.query);
          return;
        }
        this.clearTypedMentionDraft();
        void this.files.promptForAttachments();
        return;
      }
      this.selectTypedResource(submitResTrigger.kind, submitResTrigger.query);
      return;
    }

    // Bare `/query` on the More main page never submits as a built-in slash
    // command; clicking send commits the highlighted entry instead.
    if (this._resourceTriggerActive && /^\s*\//.test(triggerText)) {
      const active = this.activeMentionRow();
      if (active) this.commitMentionRow(active, triggerText);
      return;
    }
    const submitResPage = this.currentMoreResourcePage();
    if (submitResPage && submitResPage.kind !== "attach") {
      if (this.selectTypedResource(submitResPage.kind, triggerText)) return;
    }

    // Safety net: typed slashes are parsed from the editable text alone, so a
    // `/goal` or `/spec` typed after existing skill/file chips still enters the
    // mode (and still replaces an already-active goal/spec chip).
    const parsedMode = parseSessionModeInput(triggerText);
    if (parsedMode) {
      this.activateSessionMode(parsedMode.mode.id, parsedMode.rest);
      return;
    }
    const parsed = parseSlashInput(triggerText);
    if (parsed) {
      this.activateSlashCommand(parsed.command, parsed.rest);
      return;
    }

    const isQueued = st.running;

    // Send mode: ONLY a chip the user just inserted is a mode decision.
    // The persistent mode lives in the backend metadata and survives every
    // run without an echo; echoing `_persistentMode` here let a stale value
    // resurrect itself — run.py treats a differing echo as a real transition
    // (_apply_mode) and re-applies it, which is how a goal session flipped
    // back to spec.  The border still reflects the persistent mode via
    // updateChipState(); the payload simply never re-states it.
    // Firmiana is an ordinary conversation: the payload re-states mode exactly like
    // any other session, so the run follows the same flow.
    const sendMode = this.getSessionMode() || undefined;
    console.log("[submit] sendMode:", JSON.stringify(sendMode), "hasChip:", this.hasModeCommandChip(), "modeCommand:", this._currentModeCommand, "persistent:", this._persistentMode);

    // If user submitted with no text, generate default text
    if (!text.trim()) {
      const commandIds = this.getCommandChipIds();
      if (commandIds.length > 0) {
        text = commandIds.map(id => `<command>${id}</command>`).join(" ");
      } else if (hasAttachments) {
        const first = st.attachments[0];
        if (first.mime_type === "text/x-terminal") {
          text = `<terminal>\n${first.content}\n</terminal>`;
        } else {
          text = `<attach n="${first.name}"${st.attachments.length > 1 ? ` c="${st.attachments.length}"` : ""} />`;
        }
      }
    }

    const fileRefs = st.attachments.length > 0 ? st.attachments.map(a => ({ name: a.name, size: a.size, icon: a.mime_type === "text/x-terminal" ? terminalIconDataUri() : a.mime_type === "text/x-directory" ? getFolderIcon(a.name) : getFileIcon(a.name), path: a.path, mime_type: a.mime_type })) : undefined;

    // The composer quote preview is a separate slot from the contenteditable.
    // Fold it into the outgoing prompt at send time, using the same textual
    // form the old insert-into-draft path used, so the persisted user message
    // and the local bubble stay identical after a resume.  The draft itself is
    // never modified by quoting.
    const quote = getComposerQuote();
    let outgoingText = text;
    if (quote) {
      // A quoted passage travels as a markdown blockquote.  The composer
      // preview, the sent bubble and the replayed history all read this one
      // form, so a quote keeps its card look instead of degrading to a string.
      const author = quote.author || t("chat.quoteYou");
      const lines = quote.text.split("\n");
      const block = lines.map((l, i) => (i === 0 ? `> ${author}：${l}` : `> ${l}`)).join("\n");
      outgoingText = block + "\n\n" + text;
    }

    // /steer: mid-run injection - don't add a user message or start a new turn.
    // It is an additive slash chip: consume only the prompt text and the steer
    // chip itself, leaving Goal/Spec and any other chips in place.
    const steerChips = Array.from(
      this.input.querySelectorAll<HTMLElement>('.command-chip[data-command="steer"]'),
    );
    if (steerChips.length > 0) {
      const steerText = outgoingText.replace(/<command>steer<\/command>/g, "").trim();
      if (!steerText) return;
      send({ type: "steer", session_id: st.sessionId || undefined, prompt: steerText } as any);
      if (quote) setComposerQuote(null);
      this.deleteDraft(st.sessionId || "");
      for (const chip of steerChips) {
        if (this.input.contains(chip)) removeChipWithSeparator(chip);
      }
      this.syncActiveCommands();
      this.clearComposerTextKeepingChips();
      this.input.style.height = "56px";
      this.setInputExpanded(false);
      this._currentModeCommand = this.getSessionMode() || "";
      this.updateChipState();
      this.updatePlaceholder();
      this.resizeInput();
      this.updateSendButton();
      return;
    }

    // Busy sessions send immediately: the backend queues the prompt behind
    // the running turn (persisted, auto-drained FIFO) and mirrors it back
    // via the queued_submits broadcast.  No local bubble here —the
    // queued_run_started event renders it when the queued turn starts.
    if (!isQueued) {
      addUserMessage(outgoingText, sendMode, fileRefs);
      startAssistantMessage();
      setSessionState("running");
      this.updateUIState(true);
    } else if (isFirmianaSession(st.sessionId)) {
      // Firmiana is a conversation: a sent message is delivered and painted at once,
      // even while the previous reply is still being written.  The flag lets
      // `queued_run_started` adopt this bubble when its turn comes.
      const echo = addUserMessage(outgoingText, sendMode, fileRefs);
      echo.pendingEcho = true;
    }

    // Attachments are staged before they reach the composer: files and images
    // copied in from outside live under the session's files/tmp/ and travel by
    // path only (binary content is never inlined). Text attachments keep their
    // body; terminal captures are wrapped in the terminal block the backend
    // parses. The backend resolves each entry at its single normalizer, so the
    // renderer never strips media based on the model's multimodal toggle.
    const attachments = st.attachments.length > 0 ? st.attachments.map((a) => {
      if (a.mime_type === "text/x-terminal") {
        return { ...a, content: `<terminal>\n${a.content}\n</terminal>` };
      }
      return { ...a, content: a.is_binary ? "" : a.content };
    }) : undefined;
    const payload: Record<string, any> = {
      type: "run",
      prompt: outgoingText,
      session_id: st.sessionId || undefined,
      attachments: attachments as any,
    };
    if (sendMode) {
      payload.mode = sendMode;
    }
    send(payload as import("./core/types.js").ClientMessage);
    if (quote) setComposerQuote(null);
    clearAttachments();
    // Record the sent prompt in the recall history (dedup consecutive
    // duplicates, cap at 100) and persist it so it survives app restarts.
    if (text.trim() && text !== this._inputHistory[this._inputHistory.length - 1]) {
      this._inputHistory.push(text);
      if (this._inputHistory.length > 100) this._inputHistory.splice(0, this._inputHistory.length - 100);
    }
    this._inputHistoryIdx = this._inputHistory.length;
    this.persistInputHistory();
    // Force scroll to bottom so the user immediately sees the message they sent
    const _chatContainer = document.getElementById("chat-container");
    if (_chatContainer) _chatContainer.scrollTop = _chatContainer.scrollHeight;

    // Clear input —mode chip is hidden during agent execution.
    // A sticky *command* (active_command) is one-shot: it fires on submit
    // and then is cleared.  Unlike goal/spec it does NOT persist across
    // turns in the input chip (the backend re-injects its instructions
    // every turn until the next message).
    this.deleteDraft(st.sessionId || "");
    this.input.innerHTML = "";
    this.input.style.height = "56px";
    this.setInputExpanded(false);
    this._currentModeCommand = "";
    setInputMode("");
    // Only persist session-mode commands (goal/spec); all other commands are
    // one-shot and must not keep a toolbar chip visible after send.
    // The inline command chip is intentionally NOT re-inserted here: after
    // sending, the input shows only the toolbar mode indicator + persistent
    // border (the backend confirms via mode_changed); the inline chip is one-shot.
    if (sendMode) {
      const _mode = findSessionMode(sendMode);
      if (_mode) {
        this._persistentMode = sendMode;
        // The mode leaves the composer now: the draft chip becomes the
        // session's persistent mode, and the dock bar appears.  The backend
        // confirms via mode_changed; this is the optimistic first paint.
        setConfirmedMode(sendMode, st.sessionId || undefined, false);
        refreshDocks();
      }
    }
    // Command chips are one-shot: clear the in-memory slot.
    // The backend clears the active_command in _run_agent's finally
    // block, so we don't send a set_command clear message here
    // (doing so would race with the async system prompt build).
    if (this._activeCommand) {
      this._activeCommand = null;
    }
    this.updateChipState();
    this.updatePlaceholder();
    this.updateSendButton();
    this.chat.render();
  }

  /** "Continue" on an interrupted turn: sends the resume prompt exactly as if the
   *  user had typed it and pressed send —same mode/chip resolution and the
   *  same run payload as submit(), but without touching whatever the composer
   *  holds. The timeline stops rendering the button as soon as this lands. */
  private resumeInterrupted(): void {
    const st = getState();
    if (st.running) return;
    // Chip-only, same contract as submit(): the persistent mode is already
    // in the backend metadata — echoing it here would re-apply a stale value.
    const sendMode = this.getSessionMode() || undefined;
    const payload: Record<string, any> = {
      type: "run",
      prompt: CONTINUE_PROMPT,
      session_id: st.sessionId || undefined,
    };
    if (sendMode) payload.mode = sendMode;
    addUserMessage(CONTINUE_PROMPT, sendMode);
    startAssistantMessage();
    setSessionState("running");
    this.updateUIState(true);
    send(payload as import("./core/types.js").ClientMessage);
  }

  private cancel(): void {
    // Close @ dropdown if open
    const dd = document.getElementById("mention-dropdown");
    if (dd && !dd.classList.contains("hidden")) {
      this.setMorePanelOpen(false);
      this._slashActive = false;
    }

    const s = getState();
    if (s.running) {
      // Firmiana is a person, not a machine: a reply that is already being written
      // is never interrupted — no stop button, no Escape cancel. The message
      // the user just sent waits its turn behind it.
      if (isFirmianaMode()) return;
      this.btnStop.classList.add("cancelling");
      this.btnStop.style.pointerEvents = "none";
      send({ type: "cancel", session_id: s.sessionId });
    }
    // Stopping a turn is NOT leaving the mode.  The old chip-deactivation
    // call cleared the persistent mode and told the backend set_mode("") --
    // the mode dock vanished mid-run.  Exiting is the dock's own ×.
  }

  private updateUIState(running: boolean): void {
    if (running) {
      hideAnimated(this.welcomeScreen);
      showAnimated(this.messageList);
    }
  }

  /** Whether the content slot currently belongs to the chat view (so the
   *  whole-content loading overlay may cover it). */
  private contentSlotIsChat(): boolean {
    return isChatContentVisible();
  }

  /** Show the whole content-area loading overlay for the active session. */
  private showContentLoading(sid: string): void {
    this._contentLoadingSid = sid;
    if (this._contentLoading) return;
    const el = document.getElementById("content-loading");
    if (!el) return;
    this._contentLoading = true;
    el.classList.remove("hidden");
    EALoader.mountCentered(el);
  }

  private hideContentLoading(): void {
    this._contentLoadingSid = null;
    if (!this._contentLoading) return;
    this._contentLoading = false;
    const el = document.getElementById("content-loading");
    if (!el) return;
    EALoader.destroyMounted(el);
    el.classList.add("hidden");
  }

  /**
   * The single session-content loading coordinator.
   *
   * Phase `loading` (pending resume, no cached transcript) shows the one
   * whole-content EALoader ring. A cached revisit (`refreshing` with no
   * overlay yet) stays overlay-free and paints immediately. A load whose
   * transcript just arrived (`refreshing` while the overlay still belongs to
   * this sid) keeps the ring until stream clears the pending marker after the
   * transcript render has been committed to the DOM. Any non-chat content slot
   * always hides it.
   */
  private syncContentLoading(): void {
    const st = getState();
    if (!st.sessionId || !this.contentSlotIsChat()) {
      this.hideContentLoading();
      return;
    }
    const phase = getSessionLoadPhase(st.sessionId);
    if (phase === "loading") {
      this.showContentLoading(st.sessionId);
      return;
    }
    if (phase === "ready") {
      this.hideContentLoading();
      return;
    }
    // refreshing: keep the ring only for the sid whose load is being painted;
    // a different cached sid takes over without a spinner flash.
    if (this._contentLoading && this._contentLoadingSid !== st.sessionId) {
      this.hideContentLoading();
    }
  }

  /**
   * Resume a session into the regular chat view.
   *
   * This is the single "open a conversation" contract: unless the caller has
   * already prepared the slot (`prepared`, used by openFirmianaOverlay), it
   * closes every other sidebar view immediately, tears down the outgoing
   * content area (including its rendered transcript), and switches the active
   * session id up front so the incoming session can never inherit the previous
   * view's DOM or skin.
   */
  private resumeSession(sid: string, opts?: { prepared?: boolean; workspace?: string }): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.resumeSession(sid, opts));
      return;
    }
    if (!opts?.prepared) {
      this.cleanupContentArea({ keepAutomationFlag: false });
      if (opts?.workspace && getState().workspaceMode === "workspace" && opts.workspace !== getState().activeWorkspace) {
        setActiveWorkspace(opts.workspace);
      }
      setSessionId(sid);
    }
    setFirmianaMode(sid === FIRMIANA_SESSION_ID);
    const requestId = crypto.randomUUID();
    // Opening any session — including a sub-agent chat opened from the
    // automation page — restores the conversation layout.
    document.body.classList.add("session-view");
    setRequestedSessionId(sid, requestId);
    // The backend pushes the queue snapshot right after this resume, so no
    // separate queue_list round-trip is needed here.
    send({ type: "resume", session_id: sid, request_id: requestId });
  }

  /** Close every full-page content overlay through the shared sequential
   *  transition. `immediate` is only for mode/session resets that wipe the
   *  slot synchronously. */
  private closeContentViews(immediate = false): void {
    this.closeAutomationPage(immediate);
    this.market?.close(immediate);
    this.agents?.close(immediate);
    const searchView = document.getElementById("search-view");
    if (searchView && !searchView.classList.contains("hidden")) {
      hideViewAnimated(searchView, { immediate });
    }
  }

  /** Closes the automation page synchronously (`immediate`) or with its fade.
   *  Also snaps away a lingering exit animation so sibling views never paint
   *  on top of each other. */
  private closeAutomationPage(immediate = false): void {
    if (this.modeTransition) {
      this.modeTransition.closeAutomation({ immediate });
    } else {
      this.automationPanel?.hide({ immediate });
    }
    this.syncContentLoading();
  }

  /** Opens the automation page as the sole content view: plugin market off,
   *  live / Firmiana conversation left for a fresh new-task view. */
  private openAutomationPage(): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.openAutomationPage());
      return;
    }
    if (this.automationPanel.isActive) return;
    this.closeContentViews();
    this.exitSessionForOverlay();
    this.modeTransition.openAutomation();
    this.syncContentLoading();
  }

  /** Opens/closes the plugin market as the sole content view. */
  private toggleMarketPage(): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.toggleMarketPage());
      return;
    }
    if (this.market?.active) {
      this.market.close();
      this.syncContentLoading();
      return;
    }
    this.closeContentViews();
    this.exitSessionForOverlay();
    this.market?.open();
    this.syncContentLoading();
  }

  /**
   * Exits the currently open session (if any) exactly like the "New task"
   * button does, so the automation page / plugin market never opens on top
   * of a live session and closing them later lands on the fresh new-task
   * state. A fresh ordinary new-task view is left alone (no redundant
   * new_session round-trip); Firmiana is always a real conversation even
   * when its transcript is empty, so it is always left.
   */
  private exitSessionForOverlay(): void {
    // Automation / plugin market replace the conversation. Leave Firmiana at the
    // click, not when the replacement session's session_ready lands.
    const firmiana = isFirmianaSession(getState().sessionId);
    setFirmianaMode(false);
    const welcome = document.getElementById("welcome-screen");
    const welcomeVisible = !!welcome && !welcome.classList.contains("hidden");
    if (welcomeVisible && !firmiana) return;
    this.cleanupContentArea({ keepAutomationFlag: false });
    resetChat();
    const requestId = crypto.randomUUID();
    setRequestedSessionId("", requestId);
    send({ type: "new_session", request_id: requestId });
  }

  /**
   * Opens the persistent Firmiana conversation through the ordinary session path.
   *
   * Firmiana is not a separate view: it is a normal conversation whose id is
   * `firmiana-main`, so opening it resumes the transcript exactly like clicking any
   * session in the sidebar. The backend tags it `channel="firmiana"`, which keeps it
   * out of the task list while still letting it be loaded and streamed.
   */
  private openFirmianaOverlay(): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.openFirmianaOverlay());
      return;
    }
    // Closes the automation page / plugin market synchronously and clears the
    // outgoing transcript, so the previous conversation can never remain
    // painted under Firmiana's messenger skin while firmiana-main loads.
    this.cleanupContentArea({ keepAutomationFlag: false });
    resetChat();
    setSessionId(FIRMIANA_SESSION_ID);
    setSessionState("idle", FIRMIANA_SESSION_ID);
    setFirmianaMode(true);
    this.updateSessionBarName();
    this.updatePlaceholder();
    this.updateSendButton();
    // Ordinary session open: the backend replays the persisted transcript and
    // answers with session_ready, so the conversation survives a restart and
    // proactive messages that arrived while Firmiana was closed are visible.
    // Request it before the synchronous render so the renderer sees the
    // inbound-resume state (blank tape) instead of flashing the welcome screen
    // over the outgoing conversation's slot.
    this.resumeSession(FIRMIANA_SESSION_ID, { prepared: true });
    void loadFirmianaStatus();
    this.chat.render();
  }

  /** Closes Firmiana and leaves a fresh backend-backed normal task view. */
  private closeFirmianaOverlay(): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.closeFirmianaOverlay());
      return;
    }
    if (getState().sessionId !== FIRMIANA_SESSION_ID) return;
    setFirmianaMode(false);
    this.cleanupContentArea({ keepAutomationFlag: false });
    resetChat();
    this.enterChatMode();
    const requestId = crypto.randomUUID();
    setRequestedSessionId("", requestId);
    send({ type: "new_session", request_id: requestId });
  }

  /**
   * Opens Firmiana from a launcher (sidebar entry / shortcut / tray). Opening is
   * idempotent: Firmiana no longer closes on a second activation.
   */
  private toggleFirmianaOverlay(): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.toggleFirmianaOverlay());
      return;
    }
    if (isFirmianaSession(getState().sessionId)) {
      if (!isFirmianaMode()) {
        setFirmianaMode(true);
        this.chat.renderForce();
      }
      this.input.focus();
      return;
    }
    this.openFirmianaOverlay();
  }

  /**
   * Single entry for opening/closing the automation PAGE (sidebar entry,
   * keyboard shortcuts, tray, command palette, auto-open). Opening exits any
   * other sidebar view first so the page always owns the content slot and
   * closing it reveals the new-task state. NOT used by the startup-session
   * restore path, which must not kill an existing session.
   */
  private toggleAutomationPage(): void {
    if (this.settings.isOpen()) {
      this.leaveSettings(() => this.toggleAutomationPage());
      return;
    }
    if (this.automationPanel.isActive) {
      this.modeTransition.closeAutomation();
      return;
    }
    this.openAutomationPage();
  }

  private initKeybindActions(): void { initKeybindActionsImpl.call(this); }

  private applyShortcutHints(): void { applyShortcutHintsImpl.call(this); }

  private toggleShortcutsCard(): void { toggleShortcutsCardImpl.call(this); }

  private bindKeyboardShortcuts(): void { bindKeyboardShortcutsImpl.call(this); }

  // ── Encre menu (language / theme / notifications / settings) ──────────
  private initEncreMenu(): void {
    const btn = document.getElementById("btn-encre-menu");
    if (!btn) return;

    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      this.toggleEncreMenu();
    });

    document.addEventListener("click", () => this.closeEncreMenu());

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this.closeEncreMenu();
    });
  }

  private toggleEncreMenu(): void {
    if (document.getElementById("encre-menu-dropdown")) {
      this.closeEncreMenu();
      return;
    }
    this.openEncreMenu();
  }

  private openEncreMenu(): void {
    const btn = document.getElementById("btn-encre-menu");
    if (!btn) return;

    const menu = document.createElement("div");
    menu.id = "encre-menu-dropdown";
    menu.className = "encre-menu-dropdown";
    document.body.appendChild(menu);
    menu.innerHTML = this.buildMainMenuHtml();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: menu });
    }

    showAnchoredDropdown(menu, btn);
    // Body-level portal: it belongs to no conversation, so a view switch has
    // to dismiss it through the scope host rather than be remembered here.
    registerSurface(menu, { scope: "ephemeral", onClose: () => this.closeEncreMenu() });

    const backdrop = document.createElement("div");
    backdrop.id = "encre-menu-backdrop";
    document.body.appendChild(backdrop);
    backdrop.addEventListener("click", () => this.closeEncreMenu());

    menu.addEventListener("click", (e) => {
      e.stopPropagation();
      const row = (e.target as HTMLElement).closest<HTMLElement>("[data-action]");
      if (!row) return;
      const action = row.getAttribute("data-action");
      if (action === "notifications") {
        this.showEncreNotifications();
      } else if (action === "account") {
        this.closeEncreMenu();
        this.openSettingsPanel("account");
      } else if (action === "settings") {
        this.closeEncreMenu();
        this.openSettingsPanel();
      }
    });
  }

  private refreshEncreMenu(): void {
    const menu = document.getElementById("encre-menu-dropdown");
    if (!menu) return;
    const main = menu.querySelector(".encre-menu-main") as HTMLElement | null;
    if (!main) return;
    main.innerHTML = this.buildMainMenuInnerHtml();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: main });
    }
  }

  private closeEncreMenu(): void {
    const menu = document.getElementById("encre-menu-dropdown");
    if (!menu || menu.classList.contains("closing")) return;
    const backdrop = document.getElementById("encre-menu-backdrop");
    removeAnimated(menu, () => {
      this.notifications.detach();
      backdrop?.remove();
    }, "closing");
    backdrop?.classList.add("closing");
  }

  /** Switches the menu to the notifications sub-view inside the dropdown. */
  private showEncreNotifications(): void {
    const menu = document.getElementById("encre-menu-dropdown");
    if (!menu) return;
    const main = menu.querySelector(".encre-menu-main") as HTMLElement | null;
    const sub = menu.querySelector(".encre-menu-sub") as HTMLElement | null;
    const content = menu.querySelector(".encre-notif-content") as HTMLElement | null;
    if (!main || !sub || !content) return;
    menu.classList.add("encre-menu-view-switch");
    hideAnimated(main);
    showAnimated(sub);
    sub.scrollTop = 0;
    menu.style.width = "480px";
    this.notifications.attach(content, () => {
      this.notifications.resetDetail();
      this.refreshEncreMenu();
      showAnimated(main);
      hideAnimated(sub);
      menu.style.width = "";
    });
  }

  private buildMainMenuHtml(): string {
    return `<div class="encre-menu-main">${this.buildMainMenuInnerHtml()}</div>
      <div class="encre-menu-sub hidden"><div class="encre-notif-content"></div></div>`;
  }

  private buildMainMenuInnerHtml(): string {
    const unread = getUnreadCount();
    const account = resolveLocalAccount(getState().settings);
    const esc = (value: string): string => this.esc(value);
    return `
      <button type="button" class="encre-menu-item-row encre-menu-account-row" data-action="account" title="${esc(`${account.displayName} · ${account.subline}`)}">
        <span class="encre-account-avatar" style="--account-hue:${account.hue}" aria-hidden="true">${esc(account.initials)}</span>
        <div class="encre-menu-account-info">
          <div class="encre-menu-account-name">${esc(account.displayName)}</div>
          <div class="encre-menu-account-sub">${esc(account.subline)}</div>
        </div>
        <div class="encre-menu-item-control encre-menu-account-chevron">
          ${lucideIcon("chevron-right")}
        </div>
      </button>
      <div class="encre-menu-item-divider"></div>
      <button type="button" class="encre-menu-item-row encre-menu-action-row" data-action="notifications">
        <div class="encre-menu-item-info">
          <div class="encre-menu-item-title">
            ${lucideIcon("bell")}
            ${t("header.notifications")}
          </div>
        </div>
        <div class="encre-menu-item-control">
          ${unread > 0 ? `<span class="encre-menu-unread">${unread}</span>` : ""}
        </div>
      </button>
      <div class="encre-menu-item-divider"></div>
      <button type="button" class="encre-menu-item-row encre-menu-action-row" data-action="settings">
        <div class="encre-menu-item-info">
          <div class="encre-menu-item-title">
            ${lucideIcon("settings")}
            ${t("header.settings")}
          </div>
        </div>
      </button>`;
  }

  private async initTheme(): Promise<void> {
    const stored = localStorage.getItem("encre-theme");
    if (stored === "dark" || stored === "light" || stored === "system") {
      setThemePreference(stored);
      setSettings({ ...getState().settings, theme: stored });
    }
    // Colour skin: the pre-paint script in index.html already put the
    // stored skin on <html>; sync the state field so the settings panel
    // shows the active one. Unknown/missing values keep the ink default.
    const storedSkin = localStorage.getItem("encre-theme-skin");
    if (storedSkin && (THEME_SKINS as readonly string[]).includes(storedSkin)) {
      setThemeSkin(storedSkin);
    }
    const pref = getState().themePreference;
    const applySystemTheme = () => {
      const isDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      setTheme(isDark ? "dark" : "light");
    };

    if (pref === "dark") {
      setTheme("dark");
    } else if (pref === "light") {
      setTheme("light");
    } else {
      applySystemTheme();
    }

    window
      .matchMedia("(prefers-color-scheme: dark)")
      .addEventListener("change", (e) => {
        if (getState().themePreference === "system") {
          setTheme(e.matches ? "dark" : "light");
        }
      });

    // Sync nativeTheme (which drives Win11 Mica / macOS vibrancy) immediately at
    // boot — waiting for the later backend settings push made native window
    // materials render light for ~1s and then flip dark in place.
    window.electronAPI?.trayThemeUpdate?.(getState().themePreference);

    // Glass surfaces sample their real backdrop at runtime; start the engine
    // once the initial theme/skin is on <html>.
    initDynamicGlass();
  }

}

/** Last-resort screen: boot failed before the UI existed. */
function showFatalBootError(error: unknown): void {
  try {
    const target = document.getElementById("splash-screen") || document.body;
    target.innerHTML = `
      <div style="display:flex;height:100vh;align-items:center;justify-content:center;
                  font-family:system-ui,sans-serif;color:var(--text-primary,#222);padding:24px;text-align:center">
        <div>
          <div style="font-size:16px;font-weight:600;margin-bottom:8px">Encre Agent failed to start</div>
          <div style="font-size:12px;opacity:.7">${String((error as Error)?.message || error).slice(0, 300)}</div>
        </div>
      </div>`;
  } catch {
    /* nothing else we can do */
  }
}

installUiErrorBoundaries();
try {
  const app = new App();
  void app.start().catch((e) => {
    reportUiFault("app", "start", e);
    showFatalBootError(e);
  });
} catch (e) {
  reportUiFault("app", "construct", e);
  showFatalBootError(e);
}

/** Normalized dedupe key for a summary-panel reference.  Web-fetch URLs are
 *  normalized (protocol/www/trailing-slash stripped) so the same page fetched
 *  via slightly different URLs still collapses.  Web-search queries are
 *  whitespace-normalized so repeated identical queries dedupe.  MCP calls
 *  collapse onto the tool name so the same MCP tool invoked repeatedly renders
 *  as a single row. */
export function refDedupeKey(r: { tool: string; summary: string }): string {
  const t = (r.tool || "").toLowerCase();
  if (t === "web_fetch") {
    const url = extractRefUrl(r.summary);
    if (url) return "url:" + normalizeUrlForDedup(url);
  }
  if (t === "web_search") {
    const q = stripRefTypePrefix(r.tool, r.summary).trim().toLowerCase().replace(/\s+/g, " ");
    if (q) return "search:" + q;
  }
  if (t.startsWith("mcp__")) return "mcp:" + t;
  return `${r.tool}\u0000${r.summary}`;
}

/** Normalize a URL for deduplication: strip protocol, leading www, and
 *  trailing slash so near-identical URLs collapse onto the same key. */
function normalizeUrlForDedup(url: string): string {
  try {
    const u = new URL(url);
    return (
      u.hostname.toLowerCase().replace(/^www\./, "") +
      u.pathname.replace(/\/+$/, "") +
      u.search
    );
  } catch {
    return url
      .toLowerCase()
      .replace(/^https?:\/\/(www\.)?/, "")
      .replace(/\/+$/, "");
  }
}

/** Truncate reference display text for single-line display.  The full text
 *  stays available via the element's title attribute. */
export function truncateRefText(text: string, max = 64): string {
  if (text.length <= max) return text;
  return text.slice(0, max - 1) + "\u2026";
}

/** Extract the first http(s) URL from a reference summary (e.g. a
 *  "Fetched: https://..." web-fetch reference).  Returns "" when the summary
 *  carries no URL (e.g. a web-search query), in which case the row stays
 *  non-interactive text. */
export function extractRefUrl(summary: string): string {
  const m = (summary || "").match(/https?:\/\/[^\s"'<>]+/);
  if (!m) return "";
  // Strip trailing punctuation that likely belongs to the sentence.
  return m[0].replace(/[.,;:!)\]}\u3002\uff0c\uff09\uff1b\uff1a]+$/, "");
}

/** Strip the type prefix that backend `_extract_ref_summary` prepends to a
 *  reference summary (e.g. "Web search:", "Fetched:").  The summary panel
 *  already groups references under a typed header, so repeating the type on
 *  every row is redundant. */
export function stripRefTypePrefix(tool: string, summary: string): string {
  const t = (tool || "").toLowerCase();
  let s = (summary || "").trim();
  if (t.startsWith("mcp__")) {
    return s.replace(/^mcp\s*:\s*/i, "").replace(/^mcp\s+/i, "");
  }
  if (t.startsWith("web_")) {
    s = s.replace(/^web\s+search:\s*/i, "");
    s = s.replace(/^web\s+fetch:\s*/i, "");
    s = s.replace(/^fetched\s*:\s*/i, "");
    return s;
  }
  return s;
}

export function updateRunningUI(running: boolean): void {
  const btnSend = document.getElementById("btn-send") as HTMLButtonElement;
  const btnStop = document.getElementById("btn-stop") as HTMLButtonElement;
  const welcomeScreen = document.getElementById("welcome-screen");
  const messageList = document.getElementById("message-list");

  // Firmiana keeps its plain send button: the run-state stop control is machine
  // UI and never replaces it in that conversation.
  const showStop = running && !isFirmianaMode();
  if (btnSend) btnSend.style.display = showStop ? "none" : "flex";
  if (btnStop) btnStop.style.display = showStop ? "flex" : "none";
  if (running && welcomeScreen) hideAnimated(welcomeScreen);
  if (running && messageList) showAnimated(messageList);
}
