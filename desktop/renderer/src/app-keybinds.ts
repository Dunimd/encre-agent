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
 * Global keyboard shortcuts: building the shortcut action table, applying
 * shortcut hints to labelled elements, rendering the shortcut-hints card, and
 * binding the global keydown dispatcher.
 *
 * Every exported function is meant to be invoked with the app instance as
 * `this`; it reads the keybind state fields (`_keybindActions`,
 * `_shortcutsApplied`, `_shortcutSub`) and the shared sub-controllers
 * (`chat`, `settings`, `search`, `sessionInner`, …) from that instance.
 */
import { send, sendRetry } from "./core/ws.js";
import {
  startAssistantMessage,
  setSessionState,
  setTheme,
  setThemePreference,
  setSettings,
  getState,
  subscribe,
  resetChat,
  clearAllNotifications,
  setTempChat,
  removeBranchMessages,
  realUserMessages,
  setActiveToolId,
} from "./core/state.js";
import { setRequestedSessionId, refreshAllData } from "./core/stream.js";
import { t, getLocale, setLocale, LOCALES } from "./features/i18n.js";
import { Dialog } from "./ui/dialog.js";
import { lookupShortcut, augmentTitle, formatShortcut } from "./ui/shortcut-display.js";
import { scopeAllows } from "./ui/keybind-scope.js";
import { dispatchBrowserShortcut } from "./features/browser.js";
import { showRenameDialogForSession } from "./session/session.js";
import { isFirmianaSession } from "./chat/firmiana_profile.js";
import type { PanelId } from "./settings/settings.js";
import type { TabDef } from "./session/session_inner.js";

/** Populate `this._keybindActions` with one handler per shortcut id. */
export function initKeybindActionsImpl(this: any): void {
  const a = this._keybindActions;

  // ── Application ──────────────────────────────────────────────────
  a["quit"] = () => (window as any).electronAPI?.windowClose?.();
  a["devtools"] = () => {
    const devMode = (typeof localStorage !== "undefined") && localStorage.getItem("encre-dev-mode") === "1";
    if (!devMode) return;
    (window as any).electronAPI?.toggleDevTools?.();
  };
  a["reload"] = () => {
    refreshAllData();
    this.chat.render();
  };
  a["fullscreen"] = () => {
    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      document.documentElement.requestFullscreen();
    }
  };

  // ── Session Management ───────────────────────────────────────────
  a["new_session"] = () => {
    this.automationPanel.hide();
    if (isFirmianaSession(getState().sessionId)) {
      this.closeFirmianaOverlay();
      return;
    }
    this.exitTempChat();
    // Clear all residual content-area widgets (sub-agent view, tool
    // detail panel, pending panel, model dropdown, …) before requesting
    // a brand-new session.  resetChat() below wipes the state slice
    // but does not touch the DOM directly.
    this.cleanupContentArea({ keepAutomationFlag: false });
    resetChat();
    const requestId = crypto.randomUUID();
    setRequestedSessionId("", requestId);
    send({ type: "new_session", request_id: requestId });
  };
  a["new_temp_chat"] = () => {
    if (getState().tempChat) return;
    // Temp chat is a normal-mode feature; ignore in workspace mode.
    if (getState().workspaceMode === "workspace") return;
    this.automationPanel.hide();
    this.exitTempChat();
    this.cleanupContentArea({ keepAutomationFlag: false });
    resetChat();
    setTempChat(true);
    document.getElementById("btn-temp-chat")?.classList.add("active");
    const requestId = crypto.randomUUID();
    setRequestedSessionId("", requestId);
    send({ type: "new_session", request_id: requestId });
  };
  a["close_tab"] = () => {
    const app = document.getElementById("app");
    if (app?.classList.contains("settings-mode")) {
      this.settings.close();
    } else if (getState().sessionId) {
      const requestId = crypto.randomUUID();
      setRequestedSessionId("", requestId);
      send({ type: "new_session", request_id: requestId });
    }
  };
  a["next_session"] = () => {
    const sessions = getState().sessionsList;
    if (!sessions || sessions.length === 0) return;
    const currentId = getState().sessionId;
    const idx = sessions.findIndex(s => s.session_id === currentId);
    const next = sessions[(idx + 1) % sessions.length];
    if (next) this.resumeSession(next.session_id);
  };
  a["prev_session"] = () => {
    const sessions = getState().sessionsList;
    if (!sessions || sessions.length === 0) return;
    const currentId = getState().sessionId;
    const idx = sessions.findIndex(s => s.session_id === currentId);
    const prev = sessions[(idx - 1 + sessions.length) % sessions.length];
    if (prev) this.resumeSession(prev.session_id);
  };
  a["delete_session"] = async () => {
    const sid = getState().sessionId;
    if (!sid) return;
    const sessions = getState().sessionsList;
    const s = sessions?.find(x => x.session_id === sid);
    const name = s?.name || s?.preview || sid.slice(0, 8);
    const ok = await Dialog.confirm(t("session.confirmDeleteTitle"), t("session.confirmDelete", { name }), { scope: "session" });
    if (ok) {
      send({ type: "delete_session", session_id: sid });
      resetChat();
    }
  };
  a["rename_session"] = () => {
    const sid = getState().sessionId;
    if (sid) showRenameDialogForSession(sid);
  };
  a["export_session"] = () => {
    const sid = getState().sessionId;
    if (sid) send({ type: "export_session", session_id: sid });
  };

  // ── Message Operations ──────────────────────────────────────────
  a["edit_last_message"] = () => {
    const btns = document.querySelectorAll<HTMLElement>(".msg-rollback-btn");
    if (btns.length > 0) btns[btns.length - 1].click();
  };
  a["copy_last_response"] = () => {
    const msgs = getState().messages;
    for (let i = msgs.length - 1; i >= 0; i--) {
      if (msgs[i].role === "assistant" && msgs[i].content) {
        navigator.clipboard.writeText(msgs[i].content).catch(() => {});
        break;
      }
    }
  };
  a["undo_message"] = () => {
    const btns = document.querySelectorAll<HTMLElement>(".msg-rollback-btn");
    if (btns.length > 0) btns[btns.length - 1].click();
  };
  a["delete_message"] = () => {
    const btns = document.querySelectorAll<HTMLElement>(".msg-delete-btn");
    if (btns.length > 0) btns[btns.length - 1].click();
  };
  const doRetry = (mode: "normal" | "detailed" | "concise") => {
    const msgs = getState().messages;
    const lastAssistantIdx = msgs.length - 1;
    if (lastAssistantIdx < 0 || msgs[lastAssistantIdx].role !== "assistant") return;
    // 0-based among REAL user turns: the notice modes (compact_marker /
    // compact_notice / model_switch) are user-role but consume no
    // data-user-idx, so counting them drifted the retry one turn early.
    const userMsgIdx = realUserMessages(msgs.slice(0, lastAssistantIdx)).length - 1;
    if (userMsgIdx < 0) return;
    const removed = new Set<string>();
    for (let i = lastAssistantIdx; i < msgs.length; i++) removed.add(msgs[i].id);
    removeBranchMessages(removed);
    startAssistantMessage();
    setSessionState("running");
    const branchId = getState().activeBranchId;
    sendRetry(branchId, userMsgIdx, mode);
  };
  a["retry"] = () => doRetry("normal");
  a["retry_detailed"] = () => doRetry("detailed");
  a["retry_concise"] = () => doRetry("concise");

  // ── Search ──────────────────────────────────────────────────────
  a["search_global"] = () => this.search.open();
  a["search_settings"] = () => {
    const app = document.getElementById("app");
    if (app?.classList.contains("settings-mode")) {
      this.settings.focusSearch();
    }
  };

  // ── Settings ─────────────────────────────────────────────────────
  const openSetting = (panel: PanelId) => {
    this.automationPanel.hide();
    this.settings.open();
    this.settings.switchPanel(panel);
  };
  a["open_settings"] = () => openSetting("general");
  a["settings_general"] = () => openSetting("general");
  a["settings_models"] = () => openSetting("model");
  a["settings_skills"] = () => openSetting("skills");
  a["settings_mcp"] = () => openSetting("mcp");
  a["settings_agent"] = () => openSetting("agent");
  a["settings_library"] = () => openSetting("library");
  // The four auxiliary surfaces share the Assist panel settings page;
  // their dedicated keybind actions land there too.
  a["settings_terminal"] = () => openSetting("assist");
  a["settings_editor"] = () => openSetting("assist");
  a["settings_review"] = () => openSetting("assist");
  a["settings_browser"] = () => openSetting("assist");
  a["settings_firmiana"] = () => openSetting("firmiana");
  a["settings_usage"] = () => openSetting("usage");
  a["settings_about"] = () => openSetting("about");
  a["settings_gateway"] = () => openSetting("gateway");
  a["settings_plugins"] = () => openSetting("plugins");
  a["settings_shortcuts"] = () => openSetting("shortcuts");
  a["settings_storage"] = () => openSetting("storage");
  a["settings_developer"] = () => {
    // The developer nav entry only exists in dev mode.
    if (!document.getElementById("settings-nav-developer")?.offsetParent) return;
    openSetting("developer");
  };

  // ── Navigation / Sidebar ─────────────────────────────────────────
  a["toggle_sidebar"] = () => {
    this.userToggledSidebar = true;
    document.getElementById("app")?.classList.toggle("sidebar-collapsed");
  };
  a["view_chat"] = () => this.viewManager.switchTo("chat");
  a["view_automation"] = () => this.toggleAutomationPage();

  // ── Input Area ───────────────────────────────────────────────────
  a["attach_file"] = () => { this.files.promptForFiles(); };
  a["upload_file"] = () => { this.files.promptForFiles(); };
  a["history_prev"] = () => {
    if (this._inputHistory.length === 0) return;
    if (this._inputHistoryIdx > 0) {
      this._inputHistoryIdx--;
      const mode = this.getCurrentMode();
      this.input.innerHTML = "";
      if (mode) this.insertModeChip(mode);
      document.execCommand("insertText", false, this._inputHistory[this._inputHistoryIdx]);
    }
  };
  a["history_next"] = () => {
    const mode = this.getCurrentMode();
    if (this._inputHistoryIdx < this._inputHistory.length - 1) {
      this._inputHistoryIdx++;
      this.input.innerHTML = "";
      if (mode) this.insertModeChip(mode);
      document.execCommand("insertText", false, this._inputHistory[this._inputHistoryIdx]);
    } else {
      this._inputHistoryIdx = this._inputHistory.length;
      this.input.innerHTML = "";
      if (mode) this.insertModeChip(mode);
    }
  };

  // ── Modes ────────────────────────────────────────────────────────
  a["toggle_goal_mode"] = () => {
    this.input.focus();
    document.execCommand("insertText", false, "/goal ");
  };
  a["toggle_spec_mode"] = () => {
    this.input.focus();
    document.execCommand("insertText", false, "/spec ");
  };
  a["cancel"] = () => this.cancel();

  // ── Panel Tabs (session inner sidebar) ───────────────────────────
  const ensureTab = (id: string) => {
    const tabs = this.sessionInner.getTabs();
    if (tabs.some((t: TabDef) => t.id === id)) {
      this.sessionInner.activateTab(id);
    } else {
      this.sessionInner.createTab(id);
    }
  };
  a["toggle_terminal"] = () => ensureTab("terminal");
  a["toggle_editor"] = () => ensureTab("editor");
  a["toggle_review"] = () => ensureTab("review");
  a["toggle_info"] = () => ensureTab("info");
  a["prev_tab"] = () => {
    const tabs = this.sessionInner.getTabs();
    if (tabs.length < 2) return;
    const active = this.sessionInner.getActiveTab();
    const idx = tabs.findIndex((t: TabDef) => t.id === active);
    const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
    this.sessionInner.activateTab(prev.id);
  };
  a["next_tab"] = () => {
    const tabs = this.sessionInner.getTabs();
    if (tabs.length < 2) return;
    const active = this.sessionInner.getActiveTab();
    const idx = tabs.findIndex((t: TabDef) => t.id === active);
    const next = tabs[(idx + 1) % tabs.length];
    this.sessionInner.activateTab(next.id);
  };

  // ── Theme / Language / Voice ─────────────────────────────────────
  a["toggle_theme"] = () => {
    const current = getState().themePreference || "system";
    const next = current === "dark" ? "light" : current === "light" ? "system" : "dark";
    Dialog.confirm(t("theme.switchTitle"), t("theme.switchConfirm", { label: t(`theme.${next}`) }), { priority: "low", scope: "app" }).then(ok => {
      if (!ok) return;
      setThemePreference(next);
      if (next === "system") {
        const isDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        setTheme(isDark ? "dark" : "light");
      } else {
        setTheme(next as "dark" | "light");
      }
      localStorage.setItem("encre-theme", next);
    });
  };
  a["toggle_language"] = () => {
    // Cycle through ALL supported locales (matches the picker order in LOCALES).
    const current = (getState().settings.language as string) || getLocale();
    const idx = Math.max(0, (LOCALES as readonly string[]).indexOf(current));
    const next = LOCALES[(idx + 1) % LOCALES.length];
    Dialog.confirm(t("language.switchTitle"), t("language.switchConfirm", { label: t(`language.${next}`) }), { priority: "low", scope: "app" }).then(ok => {
      if (!ok) return;
      const settings = { ...getState().settings, language: next };
      setSettings(settings);
      setLocale(next);
      send({ type: "configure", config: { language: next } });
    });
  };
  // ── Automation ───────────────────────────────────────────────────
  a["automation_open"] = () => this.toggleAutomationPage();
  a["automation_new"] = () => {
    document.getElementById("automation-create-btn")?.click();
  };
  a["automation_run"] = () => {
    const firstEdit = document.querySelector<HTMLElement>('[data-action="edit"]');
    firstEdit?.click();
  };
  a["automation_toggle"] = () => {
    const firstToggle = document.querySelector<HTMLElement>(".auto-toggle");
    if (firstToggle) {
      firstToggle.click();
    }
  };
  a["automation_history"] = () => {
    const btn = document.querySelector<HTMLElement>("[data-automation-tab=\"history\"]");
    btn?.click();
  };

  // ── Workspace ────────────────────────────────────────────────────
  a["workspace_open"] = () => this.workspace.openFolder();
  a["workspace_close"] = () => this.workspace.forceExit();
  // ── Browser / ESD sub-app (Edge-parity; scope `browser` gates these) ─
  a["browser_back"] = () => dispatchBrowserShortcut("browser_back");
  a["browser_forward"] = () => dispatchBrowserShortcut("browser_forward");
  a["browser_reload"] = () => dispatchBrowserShortcut("browser_reload");
  a["browser_bookmark"] = () => dispatchBrowserShortcut("browser_bookmark");
  a["browser_bookmarks"] = () => dispatchBrowserShortcut("browser_bookmarks");
  a["browser_settings"] = () => dispatchBrowserShortcut("browser_settings");
  a["browser_new_tab"] = () => dispatchBrowserShortcut("browser_new_tab");
  // ── Notifications ────────────────────────────────────────────────
  a["notifications_open"] = () => {
    if (!document.getElementById("encre-menu-dropdown")) this.openEncreMenu();
    this.showEncreNotifications();
  };
  a["notifications_clear"] = () => clearAllNotifications();
  a["show_shortcuts"] = () => this.toggleShortcutsCard();

}

/**
 * Apply shortcut hints to every element carrying a `data-shortcut` attribute by
 * appending the key combo to its existing title. No-ops until keybind settings
 * have loaded; subscribes to settings changes once if they have not.
 */
export function applyShortcutHintsImpl(this: any): void {
  if (this._shortcutsApplied) return;
  const cfg = (getState().settings.keybinds as any);
  const binds: any[] = cfg?.keybinds || [];
  if (binds.length === 0) {
    if (!this._shortcutSub) this._shortcutSub = subscribe(() => this.applyShortcutHints(), ["settings"]);
    return;
  }
  this._shortcutsApplied = true;
  if (this._shortcutSub) { this._shortcutSub(); this._shortcutSub = undefined; }
  const els = document.querySelectorAll<HTMLElement>("[data-shortcut]");
  for (const el of els) {
    const id = el.getAttribute("data-shortcut");
    if (!id) continue;
    const shortcut = lookupShortcut(id);
    if (!shortcut) continue;
    const existingTitle = el.getAttribute("title") || el.getAttribute("data-i18n-title") || "";
    if (existingTitle) {
      el.setAttribute("title", augmentTitle(existingTitle, shortcut));
    }
  }
}

/**
 * Build and show the keyboard-shortcuts card: a grid of categories, each
 * listing the localized description and key combo for every bound shortcut.
 * The Browser/ESD section is always rendered as its own bottom section
 * regardless of the persisted keybind order.
 */
export function toggleShortcutsCardImpl(this: any): void {
  const cfg = (getState().settings.keybinds as any);
  const binds: any[] = cfg?.keybinds || [];
  if (binds.length === 0) return;

  const scroll = document.createElement("div");
  scroll.className = "shortcuts-scroll";

  const grid = document.createElement("div");
  grid.className = "shortcuts-grid";

  const categories = new Map<string, Array<{ id: string; keys: string[]; desc: string }>>();
  for (const b of binds) {
    const cat = b.category || "general";
    if (!categories.has(cat)) categories.set(cat, []);
    categories.get(cat)!.push({ id: b.id, keys: b.keys, desc: b.description || b.id });
  }

  // Browser/ESD section always renders LAST (separate bottom section,
  // below workspace/notifications) regardless of persisted keybind order.
  const catOrder: string[] = [];
  for (const cat of categories.keys()) if (cat !== "browser") catOrder.push(cat);
  if (categories.has("browser")) catOrder.push("browser");

  for (const cat of catOrder) {
    const items = categories.get(cat)!;
    const cell = document.createElement("div");
    cell.className = "sc-category";
    const catKey = "settings.shortcutCategory" + cat.charAt(0).toUpperCase() + cat.slice(1);
    cell.textContent = t(catKey) || cat.charAt(0).toUpperCase() + cat.slice(1);
    grid.appendChild(cell);

    for (const item of items) {
      const cellDesc = document.createElement("div");
      cellDesc.className = "sc-cell sc-cell-desc";
      cellDesc.textContent = t("shortcuts." + item.id);
      grid.appendChild(cellDesc);

      const keyText = item.keys && item.keys.length > 0
        ? formatShortcut(item.keys[0])
        : "—";
      const cellKey = document.createElement("div");
      cellKey.className = "sc-cell sc-cell-key";
      cellKey.textContent = keyText;
      grid.appendChild(cellKey);
    }
  }

  scroll.appendChild(grid);
  Dialog.showHtmlDialog(t("settings.keyboardShortcuts"), scroll, { priority: "low", scope: "app" });
}

/**
 * Bind the single global keydown dispatcher. It resolves the pressed key to a
 * normalized `modifier+key` pattern, then fires the first bound shortcut whose
 * scope is satisfied, suppressing the native browser handling only for keys
 * that will actually dispatch.
 */
export function bindKeyboardShortcutsImpl(this: any): void {
  document.addEventListener("keydown", (e) => {
    // Skip when shortcut recording is active in settings
    if (document.documentElement.dataset.shortcutRecording === "true") return;
    // When shortcuts panel is open, only allow Escape to close settings
    if (document.documentElement.dataset.shortcutPanelActive === "true") {
      if (e.key === "Escape") {
        this.settings.close();
        setActiveToolId(null);
      }
      return;
    }

    const key = e.key;
    const mod = e.ctrlKey || e.metaKey;
    const alt = e.altKey;
    const shift = e.shiftKey;

    let parts: string[] = [];
    if (mod) parts.push("ctrlcmd");
    if (alt) parts.push("alt");
    if (shift) parts.push("shift");

    const mappedKey = key === "Escape" ? "escape"
      : key === " " ? "space"
      : key === "," ? ","
      : key === "." ? "."
      : key === "`" ? "`"
      : key === "=" ? "="
      : key === "-" ? "-"
      : key === "[" ? "["
      : key === "]" ? "]"
      : key === ";" ? ";"
      : key === "'" ? "'"
      : key === "\\" ? "\\"
      : key === "/" ? "/"
      : key.toLowerCase();
    parts.push(mappedKey);
    const pattern = parts.join("+");

    if (pattern === "escape") {
      // Escape has two roles: dismiss an open overlay (settings / search),
      // or — when nothing is open — fall through to the keybind table so
      // the `cancel` action can stop generation.  Returning unconditionally
      // here would leave the `cancel` binding dead code.
      const wasSettingsOpen = document.getElementById("app")?.classList.contains("settings-mode") ?? false;
      const wasSearchOpen = !document.getElementById("search-overlay")?.classList.contains("hidden");

      // Firmiana: Escape dismisses it back to the ordinary conversation view
      // (checked before settings/search so an open Firmiana conversation never
      // swallows the settings/search dismissal roles below).
      if (isFirmianaSession(getState().sessionId)) {
        this.closeFirmianaOverlay();
        return;
      }

      this.settings.close();
      setActiveToolId(null);
      this.search.close();

      if (wasSettingsOpen || wasSearchOpen) return;
      // Otherwise fall through — the dispatch loop below will fire
      // `cancel` (bound to `escape`) if its scope is satisfied.
    }

    // Never intercept Shift-only + printable character (e.g. shift+? = typing ?)
    if (shift && !mod && !alt && key.length === 1) {
      return;
    }

    const keybindsCfg = (getState().settings.keybinds as any);
    const binds: any[] = keybindsCfg?.keybinds || [];

    // Block native browser handling only for keys that will actually fire.
    // A key whose scope is unsatisfied (e.g. `Ctrl+Z` pressed while the
    // settings panel is foregrounded) must fall through to the browser's
    // own handler so a settings form field can still undo.
    if (mappedKey.match(/^f(1[0-2]|[1-9])$/) || binds.some((kb) => kb.keys && kb.keys.includes(pattern) && scopeAllows(kb.id))) {
      // Don't intercept Ctrl+Z when the composer is focused — let the
      // browser handle the native undo for the contenteditable.
      if (!(mappedKey === 'z' && mod && this.input.contains(document.activeElement))) {
        e.preventDefault();
      }
    }

    for (const kb of binds) {
      if (!kb.keys || !kb.keys.includes(pattern) || !scopeAllows(kb.id)) continue;
      // Skip undo_message when the composer is focused (native browser undo)
      if (kb.id === "undo_message" && this.input.contains(document.activeElement)) {
        return;
      }
      const action = this._keybindActions[kb.id];
      if (action) {
        e.preventDefault();
        action();
        return;
      }
    }
  });
}
