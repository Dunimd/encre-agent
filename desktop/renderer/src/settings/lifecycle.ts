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

// @ts-nocheck
import { getState, setSettings, setCustomCommands, setTheme, setThemePreference, setPermissionPolicies, subscribe, showToast, isEnabled } from "../core/state.js";
import { send } from "../core/ws.js";
import { waitForModelValidation, onWechatScanResult } from "../core/stream.js";
import { setModelConfigs, setMcpServers, setSkillsList, setSubAgents } from "../core/state.js";
import type { ModelConfigMeta, MCPServerConfig, SkillInfo, ModelCatalog, McpCatalog, McpProviderEntry, ProviderEntry, ProfileData, CustomCommand, UsageStatsSessionEntry } from "../core/types.js";
import { defaultSearchFilter } from "../core/types.js";
import { guardAsync } from "../core/ui_boundary.js";
import { scheduleRender, runRenderPhase } from "../core/render_scheduler.js";
import { Dialog } from "../ui/dialog.js";
import { setSurfacePanel, swapPanel as swapSurfacePanel } from "../core/scope.js";
import {
  bindTargetModelSelection,
  parseTargetModelSelection,
  readTargetModelSelection,
  renderTargetModelSelection,
  serializeTargetModelSelection,
} from "./model-selection.js";
import { renderHooksPanelImpl } from "./hooks-panel.js";
import { t, initLocale, setLocale, getLocale, getIntlLocale, clearLocaleCache, onLocaleChange, LOCALES, type Locale } from "../features/i18n.js";
import { hideViewAnimated, showViewAnimated } from "../ui/animate.js";
import { platformIconHtml, searchEngineIconSrc } from "../ui/icons.js";
import { formatShortcut } from "../ui/shortcut-display.js";
import { smoothScrollBehavior } from "../core/motion.js";
import { TransitionHelper } from "../ui/transition-helper.js";
// Chart.js is lazy-loaded on first render of the usage panel (see
// _renderUsageSection), which keeps it out of startup parsing.
import { showTooltipAt, hideTooltip } from "../ui/tooltip.js";
import { SEARCH_ENGINES, getDefaultSearchEngine } from "../features/browser.js";
import { searchSettingsNavItems, SEARCH_FILTER_META, SETTINGS_NAV_ITEMS } from "../features/search.js";
import { setSearchFilter } from "../core/state.js";
import { showCompactRoot } from "../core/compact.js";
import type { PanelId } from "./settings.js";

const DEV_MODE_STORAGE_KEY = "encre-dev-mode";
const DEV_TAP_THRESHOLD = 7;
const DEV_TAP_RESET_MS = 2500;
let _devTapCount = 0;
let _devTapTimer: number = 0;

const EE_TAP_THRESHOLD = 5;
const EE_TAP_RESET_MS = 3000;
let _eeTapCount = 0;
let _eeTapTimer: number = 0;

// Settings panel switch transition: the outgoing panel's fade-out end signal
// releases the incoming `.panel-enter-pending` hold, so old and new never
// overlap. One cancel handle owns listener + fallback timer for cleanup.
let _panelExitTimer = 0;
let _panelExitCleanup: (() => void) | null = null;

function clearPanelTransition(): void {
  if (_panelExitTimer) {
    window.clearTimeout(_panelExitTimer);
    _panelExitTimer = 0;
  }
  _panelExitCleanup?.();
  _panelExitCleanup = null;
  // A leaving panel keeps its `.active` class so its own layout rules
  // (flex column, padding, height, scroll) stay in force for the whole fade.
  // Cancelling the transition must therefore retire that class as well.
  document.querySelectorAll<HTMLElement>("#settings-view .settings-panel.leaving")
    .forEach((panel) => panel.classList.remove("leaving", "active"));
  document.querySelectorAll<HTMLElement>("#settings-view .settings-panel.panel-enter-pending")
    .forEach((panel) => panel.classList.remove("panel-enter-pending"));
}

function isDevModeEnabled(): boolean {
  try {
    return localStorage.getItem(DEV_MODE_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function setDevModeEnabled(enabled: boolean): void {
  try {
    if (enabled) localStorage.setItem(DEV_MODE_STORAGE_KEY, "1");
    else localStorage.removeItem(DEV_MODE_STORAGE_KEY);
  } catch {
    // localStorage unavailable — fail silently
  }
}

export function bindVersionTapUnlockImpl(this: any): void {
  this.panels.about.addEventListener("click", (e) => {
    const target = e.target as HTMLElement;
    const row = target.closest('.about-info-row[data-key="version"]') as HTMLElement | null;
    if (!row) return;
    const ver = row.getAttribute("data-version");
    if (ver === "agent") {
      this.handleAgentTap();
    } else if (ver === "desktop") {
      this.handleDesktopTap();
    }
  });
}

export async function loadVersionsImpl(this: any): Promise<void> {
  const api = (window as any).electronAPI;
  if (api?.getAppVersions) {
    try {
      this._versions = await api.getAppVersions();
    } catch {}
  }
}

export function handleAgentTapImpl(this: any): void {
  if (isDevModeEnabled()) return;

  _devTapCount += 1;
  if (_devTapTimer) {
    clearTimeout(_devTapTimer);
  }
  _devTapTimer = window.setTimeout(() => {
    _devTapCount = 0;
  }, DEV_TAP_RESET_MS);

  if (_devTapCount >= DEV_TAP_THRESHOLD) {
    _devTapCount = 0;
    if (_devTapTimer) {
      clearTimeout(_devTapTimer);
      _devTapTimer = 0;
    }
    setDevModeEnabled(true);
    const devNav = document.getElementById("settings-nav-developer");
    if (devNav) devNav.classList.remove("hidden");
    this.updateSidebarNav();
    if (devNav && typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: devNav });
    }
  }
}

export function handleDesktopTapImpl(this: any): void {
  _eeTapCount += 1;
  if (_eeTapTimer) {
    clearTimeout(_eeTapTimer);
  }
  _eeTapTimer = window.setTimeout(() => {
    _eeTapCount = 0;
  }, EE_TAP_RESET_MS);

  if (_eeTapCount >= EE_TAP_THRESHOLD) {
    _eeTapCount = 0;
    if (_eeTapTimer) {
      clearTimeout(_eeTapTimer);
      _eeTapTimer = 0;
    }
    window.electronAPI?.openChildWindow("easter-egg", "✦ For You");
  }
}

export function openImpl(this: any): void {
  // Floating session overlays must not outlive the chat view: close the
  // summary panel so it never renders above settings or leaks stale content.
  document.getElementById("summary-panel")?.classList.add("hidden");
  document.getElementById("btn-summary-panel")?.classList.remove("active");
  this.modelCreateActive = false;
  if (this.searchInput) this.searchInput.value = "";
  this.filterNavItems("");
  // No refreshAllData() here: every settings plane is filled by the unified
  // backend snapshot (boot push + pushes on config/mode/workspace changes +
  // per-mutation broadcasts), and each panel renders from the state store —
  // opening settings must never fire a 15-request refill sweep.
  this.renderAll();
  this.updateSidebarNav();
  // switchPanel owns the nav highlight and marks the active panel (default
  // "general" on first open) so the selected item always matches what is
  // actually shown on screen.
  this.switchPanel(this.currentPanel);
  const appEl = document.getElementById("app");
  const settingsView = document.getElementById("settings-view");
  const wasOpen = !!appEl?.classList.contains("settings-mode")
    && !!settingsView
    && !settingsView.classList.contains("view-leaving")
    && !settingsView.classList.contains("view-enter-pending");
  if (!wasOpen) {
    // Settings is exclusive with the other full-page views; let their shared
    // sequential transition finish before the settings page fades in.
    (window as any).__appCloseContentViews?.();
  }
  appEl?.classList.add("settings-mode");
  // In compact layout the settings nav is the sidebar root page; land there
  // instead of leaving a content subpage stacked on top of it.
  showCompactRoot();
  // `.hidden` stays: settings is shown purely by `#app.settings-mode`.
  // showViewAnimated handles the clean staged opacity entrance.
  if (!wasOpen) showViewAnimated(settingsView, false);
  // Entering settings should reveal the app-level sidebar (which carries
  // the settings nav). If it was auto-collapsed by the inner sidebar or a
  // narrow viewport snap, undo that so the settings nav is immediately
  // visible — unless the user collapsed it by hand.
  (window as any).__appRestoreSidebar?.();
  const sidebarNav = document.querySelector(".sidebar-settings-nav");
  if (sidebarNav && typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: sidebarNav });
  }
}

export function openModelCreateImpl(this: any): void {
  this.open();
  this.switchPanel("model");
  this.showProviderCreate();
}

export function updateSidebarNavImpl(this: any): void {
  const labelMap: Record<string, string> = {
    account: t("sidebar.account"),
    general: t("sidebar.general"),
    personalization: t("sidebar.personalization"),
    flow: t("sidebar.flow"),
    usage: t("sidebar.usage"),
    shortcuts: t("sidebar.shortcuts"),
    storage: t("sidebar.storage"),
    model: t("sidebar.models"),
    gateway: t("sidebar.gateway"),
    assist: t("sidebar.assist"),
    agent: t("sidebar.agent"),
    library: t("sidebar.library"),
    skills: t("sidebar.skills"),
    firmiana: t("sidebar.firmiana"),
    developer: t("sidebar.developer"),
    about: t("sidebar.about"),
  };
  this.nav.querySelectorAll<HTMLElement>(".settings-nav-item").forEach((item) => {
    const panel = item.getAttribute("data-panel");
    if (panel && labelMap[panel]) {
      // Several nav items lead with a glyph span (`.sa-agent-mark`) instead of
      // a `<i data-lucide>`. Target the label by its `data-i18n` key — a
      // positional `span:not(...)` selector lands on the glyph slot and
      // replaces the mark with text.
      const span = item.querySelector("span[data-i18n]");
      if (span) span.textContent = labelMap[panel];
    }
  });
  const devBtn = document.getElementById("settings-nav-developer");
  if (devBtn) {
    devBtn.style.display = isDevModeEnabled() ? "" : "none";
  }
}

function finishClose(this: any): void {
  // Drop any in-flight panel swap classes/timer before the whole view leaves.
  clearPanelTransition();
  // Leaving settings must hand the content slot back immediately: the
  // settings-mode class is what hides the chat and gives settings the slot, so
  // keeping it alive across a close animation made the next view wait behind
  // the leaving settings page (and could race a navigation started while the
  // dirty prompt was open). Remove the class and snap the page hidden first.
  const appEl = document.getElementById("app");
  const settingsView = document.getElementById("settings-view");
  hideViewAnimated(settingsView, { immediate: true, force: true });
  appEl?.classList.remove("settings-mode");
  // Leaving settings closes every panel surface and drops every panel shelf:
  // an inline editor, a full-screen form, a pending confirm/picker or a
  // shelved draft from an earlier panel hop must never reappear over the next
  // view. Cancel queued panel dialogs before closing the panel surfaces so no
  // queued entry is promoted while the switch is in flight.
  const prevPanel = (this.currentPanel as string) || "";
  setSurfacePanel(null);
  Dialog.cancelScope("panel");
  swapSurfacePanel(prevPanel, "");
  delete document.documentElement.dataset.shortcutPanelActive;
  delete document.documentElement.dataset.shortcutRecording;
  (window as any).electronAPI?.setWinKeyCapture?.(false);
  this._recordingShortcutId = null;
  this._cleanupTransientOverlays();
  if (typeof (window as any).__appCleanupContentArea === "function") {
    (window as any).__appCleanupContentArea();
  }
  // Force a full chat re-render after cleanup emptied the DOM.  A plain
  // render() would hit the render-key cache, see "messages unchanged", and
  // skip fullRender -- leaving the chat blank. renderForce() resets the
  // key so the message list is repainted from current state.
  if (typeof (window as any).__chatForceRender === "function") {
    (window as any).__chatForceRender();
  } else if (typeof (window as any).__chatRender === "function") {
    (window as any).__chatRender();
  }
  // Bring back the unsent draft of the active session: cleanupContentArea()
  // wiped the composer (after saving it into the draft map), and unlike
  // mode switches the settings-return path has no session_ready event that
  // would trigger restoreDraft() on its own.
  (window as any).__app?.restoreDraft?.();
  // Returning from settings is a reveal, not a mode switch: the content
  // surface (with its own background) is a permanent fixture, so it must
  // appear in place immediately. Replaying the mode-switch entrance here
  // would slide the whole content area in, which reads as the container
  // itself moving — exactly what we don't want.
  (window as any).__sessionInner?.restoreSidebarVisibility?.();
}

export function closeImpl(this: any): boolean | Promise<boolean> {
  const appEl = document.getElementById("app");
  if (!appEl?.classList.contains("settings-mode")) return true;
  // Re-entrant callers (two listeners handling one navigation click, Escape
  // racing a view switch) share the in-flight close instead of stacking a
  // second discard prompt.
  if (this._closePromise) return this._closePromise;

  const finish = (): boolean => {
    if (typeof this._disposeAllFormDialogs === "function") this._disposeAllFormDialogs();
    finishClose.call(this);
    return true;
  };

  // A panel may still hold an unsaved draft. Leaving settings destroys it, so
  // ask first — same contract as the code editor's unsaved-tab prompt.
  // Cancelling keeps the settings view (and the draft) exactly as-is.
  const dirty = typeof this._dirtyFormEditors === "function" ? this._dirtyFormEditors() : [];
  if (dirty.length === 0) return finish();

  const name = dirty[0].editor.querySelector(".panel-editor-title-text")?.textContent
    || dirty[0].editor.querySelector(".toast-title")?.textContent
    || "";
  const promise = Dialog.confirm(t("sessionInner.closeUnsavedTitle"), t("sessionInner.closeUnsavedMessage", {
    name
  }), {
    primary: t("sessionInner.discardChanges")
  }).then((ok: boolean) => {
    this._closePromise = null;
    if (!ok) return false;
    if (!document.getElementById("app")?.classList.contains("settings-mode")) return true;
    return finish();
  });
  this._closePromise = promise;
  return promise;
}

/**
 * Best-effort teardown of every transient overlay a settings panel may
 * have created.  We only target overlays that are unconditionally safe
 * to remove (the settings view is already hidden at this point).
 */
export function _cleanupTransientOverlaysImpl(this: any): void {
  // Close any still-open dropdown menus so they don't pop up the
  // moment the user moves the mouse.
  document.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
  // Registered popups/surfaces (inline editors, full-screen forms, pending
  // confirms, registered dropdowns) are closed by the scope host before this
  // runs; this only closes any remaining unregistered dropdown node.
}

export function focusSearchImpl(this: any): void {
  if (!document.getElementById("app")?.classList.contains("settings-mode")) {
    this.open();
  }
  setTimeout(() => this.searchInput?.focus(), 50);
}

export function onSearchInputImpl(this: any): void {
  if (!this.searchInput) return;
  clearTimeout(this.searchTimer);
  const q = this.searchInput.value.trim().toLowerCase();
  this.searchTimer = window.setTimeout(() => {
    this.filterNavItems(q);
  }, 100);
}

export function filterNavItemsImpl(this: any, q: string): void {
  const matchedPanels = new Set(
    q ? searchSettingsNavItems(q).map((n) => n.panel) : SETTINGS_NAV_ITEMS.map((n) => n.panel),
  );
  const lower = q.toLowerCase();
  let firstMatch: HTMLElement | null = null;
  let firstPanelId: string | null = null;

  this.nav.querySelectorAll<HTMLElement>(".settings-nav-item").forEach((item) => {
    const panel = item.getAttribute("data-panel") as string;
    let matches = matchedPanels.has(panel);
    // Never reveal the developer nav item unless dev mode is on.
    if (panel === "developer" && !isDevModeEnabled()) matches = false;
    item.style.display = matches ? "" : "none";

    if (matches && !firstMatch) {
      firstMatch = item;
      firstPanelId = panel;
    }
  });

  if (lower && firstMatch && firstPanelId) {
    if (firstPanelId !== this.currentPanel) {
      this.switchPanel(firstPanelId as PanelId);
    }
    setTimeout(() => this.highlightInPanel(firstPanelId as PanelId, lower), 150);
  }

  this._updateDividerVisibility();
}

/** Hide dividers that separate groups where all items are hidden by search. */
export function _updateDividerVisibilityImpl(this: any): void {
  const children = this.nav.children;
  let lastVisibleIdx = -1;
  for (let i = 0; i < children.length; i++) {
    const child = children[i] as HTMLElement;
    if (child.classList.contains("settings-nav-item")) {
      if (child.style.display !== "none") {
        lastVisibleIdx = i;
      }
    } else if (child.classList.contains("settings-nav-divider")) {
      let hasVisibleAfter = false;
      for (let j = i + 1; j < children.length; j++) {
        const next = children[j] as HTMLElement;
        if (next.classList.contains("settings-nav-divider")) break;
        if (next.classList.contains("settings-nav-item") && next.style.display !== "none") {
          hasVisibleAfter = true;
          break;
        }
      }
      const hasVisibleBefore = lastVisibleIdx >= 0;
      child.style.display = hasVisibleBefore && hasVisibleAfter ? "" : "none";
    }
  }
}

export function highlightInPanelImpl(this: any, panelId: PanelId, query: string): void {
  const panel = this.panels[panelId];
  if (!panel) return;

  this.clearHighlights();

  const walker = document.createTreeWalker(panel, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => {
      if (!node.textContent || !node.textContent.toLowerCase().includes(query)) {
        return NodeFilter.FILTER_REJECT;
      }
      let parent = node.parentElement;
      while (parent && parent !== panel) {
        const style = window.getComputedStyle(parent);
        if (style.display === "none" || style.visibility === "hidden") return NodeFilter.FILTER_REJECT;
        parent = parent.parentElement;
      }
      return NodeFilter.FILTER_ACCEPT;
    },
  });

  const firstNode = walker.nextNode();
  if (!firstNode) return;

  let target: HTMLElement | null = firstNode.parentElement;
  while (target && !this.isHighlightable(target, panel)) {
    target = target.parentElement;
  }
  if (!target) return;

  target.scrollIntoView({ behavior: smoothScrollBehavior(), block: "center" });
  target.classList.add("settings-search-flash");
  setTimeout(() => target?.classList.remove("settings-search-flash"), 1600);
}

export function isHighlightableImpl(el: HTMLElement, panel: HTMLElement): boolean {
  if (el === panel) return false;
  const tag = el.tagName.toLowerCase();
  if (tag === "span" || tag === "p" || tag === "div" || tag === "h3" || tag === "h4" ||
      tag === "label" || tag === "button" || tag === "pre" || tag === "code" ||
      tag === "td" || tag === "th") {
    return true;
  }
  return false;
}

export function clearHighlightsImpl(): void {
  document.querySelectorAll(".settings-search-flash").forEach((el) => {
    el.classList.remove("settings-search-flash");
  });
}

export function refreshCurrentPanelImpl(this: any): void {
  this.switchPanel(this.currentPanel);
}

/**
 * Single writer for the settings-nav highlight. The highlight marks the panel
 * currently open in the content area; in compact layout the sidebar root page
 * has no content panel open, so no item stays highlighted there. Desktop
 * layout (or a compact subpage, where the sidebar is covered) keeps the active
 * plate on the current panel.
 */
export function syncSidebarNavActive(this: any): void {
  const app = document.getElementById("app");
  const compactRoot = document.body.classList.contains("compact-mode")
    && !app?.classList.contains("compact-subpage-open");
  const activePanel = compactRoot ? null : this.currentPanel;
  this.nav.querySelectorAll<HTMLElement>(".settings-nav-item").forEach((item) => {
    item.classList.toggle("active", !!activePanel && item.getAttribute("data-panel") === activePanel);
  });
}

export function switchPanelImpl(this: any, id: PanelId): void {
  // Cancel any active shortcut recording before switching panels — the
  // capture handler is document-level and would otherwise keep recording
  // from the wrong panel.
  if (this._recordingShortcutId) {
    if (this._captureHandler) {
      document.removeEventListener("keydown", this._captureHandler, true);
    }
    this._stopShortcutCountdown();
    this._recordingShortcutId = null;
    delete document.documentElement.dataset.shortcutRecording;
    this.renderShortcuts();
  }

  // Every floating surface that belongs to a settings panel is owned by the
  // scope host: draft editors and full-screen forms shelf across panel hops,
  // transient confirms/pickers/progress are discarded. Must run before
  // currentPanel is overwritten: it doubles as the outgoing panel key.
  // Re-entering the same panel passes "" so the restore path still runs.
  const prevPanel = (this.currentPanel as string) || "";
  setSurfacePanel(id);
  // A panel hop is a view switch: transient panel dialogs (confirms, pickers,
  // progress) close instead of surviving and later resurfacing on the panel
  // they came from. Draft editors stay panel-owned and shelf via `restore: true`.
  Dialog.cancelScope("panel");
  swapSurfacePanel(prevPanel === id ? "" : prevPanel, id);
  this.currentPanel = id;
  this.modelCreateActive = false;
  delete document.documentElement.dataset.shortcutPanelActive;
  (window as any).electronAPI?.setWinKeyCapture?.(false);

  syncSidebarNavActive.call(this);

  // Sequential fade: outgoing panels fade out in place first; the incoming
  // panel is painted synchronously for its data side effects but held
  // invisible (`.panel-enter-pending`) until the exit finishes, then fades in.
  // No crossfade overlap means no ghost of the previous page remains.
  const targetId = `panel-${id}`;
  const activePanels = Array.from(
    document.querySelectorAll<HTMLElement>("#settings-view .settings-panel.active"),
  );
  const visibleOutgoing = activePanels.filter(
    (panel) =>
      panel.id !== targetId
      && !panel.classList.contains("panel-enter-pending")
      && !panel.classList.contains("leaving"),
  );
  clearPanelTransition();
  const exitMs = TransitionHelper.step("--duration-fast", 120);
  const delayIncoming = visibleOutgoing.length > 0 && exitMs > 0;
  activePanels.forEach((panel) => {
    if (panel.id === targetId) return;
    if (delayIncoming && visibleOutgoing.includes(panel)) {
      // Keep `.active`: the leaving panel must fade in its own settled layout.
      panel.classList.add("leaving");
    } else {
      panel.classList.remove("active");
    }
  });

  Object.entries(this.panels).forEach(([key, el]) => {
    if (el.id === targetId || (delayIncoming && visibleOutgoing.includes(el))) return;
    el.classList.remove("active");
  });

  if (id === "skills") {
    this.panels.skills.classList.add("active");
    this.renderSkills();
  } else if (id === "account") {
    this.panels.account.classList.add("active");
    this.renderAccount();
  } else if (id === "hooks") {
    this.panels.hooks.classList.add("active");
    this.requestModeHooks();
    this.renderHooks();
  } else if (id === "workspace") {
    this.panels.workspace.classList.add("active");
    this.renderWorkspacePanel();
  } else if (id === "flow") {
    this.panels.flow.classList.add("active");
    this.renderFlow();
  } else if (id === "personalization") {
    this.panels.personalization.classList.add("active");
    this.renderPersonalization();
  } else if (id === "model") {
    this.panels.model.classList.add("active");
    this.renderModel();
  } else if (id === "gateway") {
    this.panels.gateway.classList.add("active");
    // Pull a fresh snapshot on every visit: connector plugins may have been
    // registered or hot-reloaded after the socket connected.
    send({ type: "get_gateway_status" });
    this.renderGateway();
  } else if (id === "assist") {
    // Assist Panels: one landing page lists every auxiliary surface
    // (Terminal / Explorer / Review / Browser) as storage-page "Data Center"
    // controls; the top-right arrow drills into its editor card. The render
    // is skipped while a card is open so the draft survives panel hops.
    this.panels.assist.classList.add("active");
    this.renderAssistPanel();
  } else if (id === "git") {
    this.panels.git.classList.add("active");
    this.renderGit();
  } else if (id === "worktrees") {
    this.panels.worktrees.classList.add("active");
    this.renderWorktrees();
  } else if (id === "ssh") {
    this.panels.ssh.classList.add("active");
    // Refresh the snapshot so local ~/.ssh/config edits show up on every visit.
    send({ type: "get_config", session_id: getState().sessionId });
    this.renderSsh();
  } else if (id === "agent") {
    this.panels.agent.classList.add("active");
    this.renderAgent();
  } else if (id === "firmiana") {
    // Firmiana hosts the self-evolution console; the memory graph is a drill-in
    // view of this panel, not a separate settings destination.
    // one.
    this.panels.firmiana.classList.add("active");
    this.renderFirmianaPanel();
  } else if (id === "usage") {
    this.panels.usage.classList.add("active");
    void this._renderUsageSection();
  } else if (id === "shortcuts") {
    this.panels.shortcuts.classList.add("active");
    this.renderShortcuts();
    document.documentElement.dataset.shortcutPanelActive = "true";
    (window as any).electronAPI?.setWinKeyCapture?.(true);
  } else if (id === "storage") {
    this.panels.storage.classList.add("active");
    this.renderStorage();
  } else if (id === "library") {
    this.panels.library.classList.add("active");
    this.renderLibrary();
  } else if (id === "developer") {
    this.panels.developer.classList.add("active");
    this.renderDeveloper();
  } else if (id === "plugins") {
    this.panels.plugins.classList.add("active");
    this.renderPlugins();
  } else if (id === "about") {
    this.panels.about.classList.add("active");
    this.renderAbout();
  } else {
    // Plugin-contributed panels are not part of the constructor-time
    // `panels` snapshot; resolve them from the DOM by id.
    const el = this.panels[id as PanelId] || document.getElementById(`panel-${id}`);
    el?.classList.add("active");
  }

  // Mark it painted: `renderAll` refreshes exactly the panels that have been
  // on screen (so a data/locale update keeps them live) and skips the rest
  // until the reader opens them.
  this._paintedPanels.add(id);

  if (delayIncoming) {
    document.getElementById(targetId)?.classList.add("panel-enter-pending");
  }
  if (delayIncoming) {
    const leaving = Array.from(
      document.querySelectorAll<HTMLElement>("#settings-view .settings-panel.leaving"),
    );
    const pending = Array.from(
      document.querySelectorAll<HTMLElement>("#settings-view .settings-panel.panel-enter-pending"),
    );
    let finished = false;
    const onExitEnd = (ev: Event): void => {
      const anim = ev as AnimationEvent;
      if (anim.animationName !== "settings-panel-leave") return;
      const target = ev.target as HTMLElement | null;
      if (!target) return;
      remaining.delete(target);
      if (remaining.size === 0) revealIncoming();
    };
    const remaining = new Set<HTMLElement>(leaving);
    const revealIncoming = (): void => {
      if (finished) return;
      finished = true;
      if (_panelExitTimer) {
        window.clearTimeout(_panelExitTimer);
        _panelExitTimer = 0;
      }
      document.removeEventListener("animationend", onExitEnd, true);
      _panelExitCleanup = null;
      // Exit-complete signal: the outgoing panel is fully gone before the
      // incoming panel is released to fade in.
      leaving.forEach((panel) => panel.classList.remove("leaving", "active"));
      pending.forEach((panel) => panel.classList.remove("panel-enter-pending"));
    };
    document.addEventListener("animationend", onExitEnd, true);
    // Fallback covers reduced motion / hidden hosts where animationend never
    // arrives; it only fires after the stylesheet's exit duration has elapsed.
    _panelExitTimer = window.setTimeout(revealIncoming, exitMs + 60);
    _panelExitCleanup = () => {
      document.removeEventListener("animationend", onExitEnd, true);
    };
  } else if (document.querySelector("#settings-view .settings-panel.leaving")) {
    clearPanelTransition();
  }
}

export function showSkillDetailImpl(this: any, skillName: string, isEdit = false): void {
  this._renderSkillDetailDialog(skillName, isEdit);
}

export function showSkillListImpl(this: any): void {
  this.panels.skills.classList.add("active");
  this.renderSkills();
}

export function showAgentCreateImpl(this: any, existing?: import("../core/types.js").SubAgentConfig): void {
  this._renderAgentCreateDialog(existing);
}

export function showAgentListImpl(this: any): void {
  this.panels.agent.classList.add("active");
  this.renderAgent();
}

export function showProviderCreateImpl(this: any): void {
  this.modelCreateActive = true;
  this._renderProviderDialog();
}

export function showProviderEditImpl(this: any, idx: number): void {
  this.modelCreateActive = true;
  this._renderProviderDialog(idx);
}

export function renderAllImpl(this: any): void {
  // Per-panel boundaries and per-panel scheduler keys: a broken settings
  // panel keeps its old DOM, never prevents the remaining panels from
  // rendering, and repeated calls in one frame coalesce like every other
  // surface.
  //
  // Only panels that the reader can actually see are painted: the active one
  // plus every panel visited earlier in this session (it may be revealed
  // again without a fresh render request). Painting all sixteen panels on
  // open was the bulk of the "opening settings is slow" delay — a panel that
  // has never been shown has no visible DOM to keep fresh, so `switchPanel`
  // paints it on first activation instead.
  const active = String((this.currentPanel as string) || "general");
  const painted: Set<string> = this._paintedPanels;
  const visible = (id: string): boolean => id === active || painted.has(id);
  const run = (id: string, fn: () => void) => {
    if (!visible(id)) return;
    scheduleRender(`settings:${id}`, () => runRenderPhase("settings-panel", id, fn), 60);
  };
  run("account", () => this.renderAccount());
  run("general", () => this.renderGeneral());
  run("personalization", () => this.renderPersonalization());
  run("flow", () => this.renderFlow());
  if (visible("usage")) {
    scheduleRender("settings:usage", () => {
      void guardAsync("settings-panel", "usage", () => this._renderUsageSection());
    }, 60);
  }
  run("shortcuts", () => this.renderShortcuts());
  run("model", () => this.renderModel());
  run("gateway", () => this.renderGateway());
  run("assist", () => this.renderAssistPanel());
  run("library", () => this.renderLibrary());
  run("skills", () => this.renderSkills());
  run("hooks", () => this.renderHooks());
  run("firmiana", () => this.renderFirmianaPanel());
  run("git", () => this.renderGit());
  run("worktrees", () => this.renderWorktrees());
  run("ssh", () => this.renderSsh());
  run("agent", () => this.renderAgent());
  run("about", () => this.renderAbout());
  if (isDevModeEnabled()) run("developer", () => this.renderDeveloper());
}
