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
 * Model selector attached to the conversation input box: the collapsed
 * trigger label kept in live sync, the dropdown menu rendering, model and
 * provider grouping plus retrieval, and active-model switching with its
 * tooltip text.
 *
 * Every function receives the app instance as `this` and reads its shared
 * helpers (escaping, summary panel, settings, workspace) from it.
 */
import { getState, subscribe, setModelConfigs, setProviders, locateModelInProviders, setAgentConfig } from "./core/state.js";
import { isCustomProviderBackend } from "./core/types.js";
import { send } from "./core/ws.js";
import { reportUiFault } from "./core/ui_boundary.js";
import { scheduleRender, runScheduledRenderNow } from "./core/render_scheduler.js";
import { t, onLocaleChange } from "./features/i18n.js";
import { isDemoMode, demoModelName, demoWorkspaceName, demoProviderName } from "./features/demo_mode.js";
import { emptyState, lucideIcon } from "./ui/primitives.js";
import {
  PERMISSION_MODES,
  SANDBOX_POSTURES,
  permissionModeGroup,
  permissionModeLabel,
  guardPermissionMode,
  dialogPermissionConfirm,
  sandboxPostureId,
  sandboxPostureLabel,
  guardSandboxPosture,
  dialogSandboxPostureConfirm,
} from "./core/permission_mode.js";
import { permissionModeIconHtml, sandboxPostureIconHtml } from "./ui/permission_picker.js";
import { placeDropdown } from "./ui/dropdown.js";
import { hideAnimated, showAnimated } from "./ui/animate.js";

/** Return the display name of the provider that owns the model at `flatIdx`, masked in demo mode. */
export function modelProviderDisplayNameImpl(this: any, flatIdx: number): string {
  const loc = locateModelInProviders(flatIdx);
  if (!loc) return "";
  const provider = (getState().providers || [])[loc.providerIdx];
  if (!provider) return "";
  const catalog = getState().modelCatalog;
  const catalogLabel = (id: string): string =>
    catalog?.providers?.find((c) => c.id === id)?.label || id;
  const name = isCustomProviderBackend(provider.backend_type)
    ? (provider.name?.trim() || catalogLabel(provider.backend_type))
    : catalogLabel(provider.backend_type);
  return isDemoMode() ? demoProviderName(name) : name;
}

/** Return the collapsed-selector tooltip: provider name plus the active permission-mode label. */
export function modelProviderTooltipTextImpl(this: any, flatIdx: number): string {
  const name = this.modelProviderDisplayName(flatIdx);
  if (!name) return "";
  const st = getState();
  const permGroup = permissionModeGroup(
    (st as any).agentConfig?.permission_mode || "auto",
  );
  return `${name} · ${permissionModeLabel(permGroup)}`;
}

/**
 * Bind the model selector attached to the conversation input: the collapsed
 * trigger label, the dropdown page structure (main / thinking / permission /
 * workspace), model+provider grouping, and active-model switching. Idempotent —
 * re-binding only re-renders.
 */
export function bindInputModelSelectorImpl(this: any): void {
  const selector = document.getElementById("input-model-selector");
  const dropdown = document.getElementById("input-model-dropdown");
  if (!selector || !dropdown) return;

  /** Centre the open menu on the selector in real time through the shared
   *  `placeDropdown` (same centred + clamped placement as every dropdown).
   *  No-op while the menu is hidden. */
  const positionMenu = (): void => {
    if (dropdown.classList.contains("hidden")) return;
    placeDropdown(dropdown, selector);
  };

  const formatLevel = (lvl: string): string => {
    if (!lvl || lvl === "default") return t("settings.thinkingDefault") || "Default";
    return lvl.charAt(0).toUpperCase() + lvl.slice(1);
  };

  // Reasoning levels are a live probe result stored per model (verified
  // against the endpoint at validation time) -- never a hardcoded set.
  // "default" (thinking on, provider-default effort) is always offered
  // first; verified levels follow.  An empty list means no level was
  // accepted (thinking is on/off only for that model).
  const getThinkingLevels = (): string[] => {
    const st = getState();
    const active = st.modelConfigs[st.activeModelIndex];
    return ["default", ...(active?.reasoning_levels || [])];
  };

  const isThinkingSelectable = (m: import("./core/types.js").ModelConfigMeta | undefined): boolean => {
    if (!m) return false;
    const tc = m.thinking_config;
    return tc ? tc.selectable === true : false;
  };

  const getCurrentLevel = (m: import("./core/types.js").ModelConfigMeta | undefined): string => {
    if (!m) return "default";
    const tc = m.thinking_config;
    const lvl = tc?.level || "";
    return lvl || "default";
  };

  // Permission-mode catalogue + guarded switch live in the shared
  // core/permission_mode module — every surface (model switcher, automation
  // dialog, ...) renders its own UI but applies switches through one gate.
  const workspaceLabelSuffix = (): string => {
    const s = getState();
    if (s.workspaceMode !== "workspace") return "";
    const ws = (s.workspaces || []).find((w) => w.path === s.activeWorkspace);
    if (ws && isDemoMode()) return " · " + demoWorkspaceName(ws.path);
    return " · " + (ws ? ws.name : t("workspace.selectWorkspace"));
  };

  /* ── Stacked sub-page navigation ────────────────────────────────────────
   * Every sub-page (thinking / permission / workspace) shares the same
   * skeleton: a back-arrow header + divider, per-page renderer, and one
   * "show page X, hide the others" switch.  These helpers are the single
   * implementation of that pattern — no sub-page re-wires its own back
   * button or sibling toggling. */
  const PAGE_IDS = ["main", "thinking", "permission", "sandbox", "workspace"] as const;
  type PageId = (typeof PAGE_IDS)[number];

  const pageEl = (id: PageId): HTMLElement | null =>
    dropdown.querySelector(`[data-page="${id}"]`) as HTMLElement | null;

  const hydrateIcons = (root: HTMLElement): void => {
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root });
    }
  };

  /** Back-arrow header + divider every sub-page starts with. */
  const subPageHeaderHtml = (title: string): string =>
    `<button class="mention-dropdown-item" data-action="back-model-main">
      ${lucideIcon("arrow-left")}
      <span>${title}</span>
    </button>
    <div class="si-divider mention-dropdown-divider"></div>`;

  /** Wires the page's back button: re-render + reveal the main page. */
  const bindSubPageBack = (page: HTMLElement): void => {
    const backEl = page.querySelector('[data-action="back-model-main"]') as HTMLElement | null;
    backEl?.addEventListener("click", (e: Event) => {
      e.stopPropagation();
      showModelPage("main");
    });
  };

  /** Renders `id`'s page, hides every sibling page. */
  const showModelPage = (id: PageId): void => {
    const renderers: Record<PageId, (el: HTMLElement) => void> = {
      main: renderMainPage,
      thinking: renderThinkingPage,
      permission: renderPermissionPage,
      sandbox: renderSandboxPage,
      workspace: renderWorkspacePage,
    };
    for (const p of PAGE_IDS) {
      const el = pageEl(p);
      if (!el) continue;
      if (p === id) {
        renderers[p](el);
        el.classList.remove("hidden");
      } else {
        el.classList.add("hidden");
      }
    }
    // Page switches change the menu's height/width, so re-centre it on the
    // trigger after every page render (no-op while the menu is closed).
    positionMenu();
  };

  const renderMainPage = (mainPage: HTMLElement) => {
    const st = getState();
    const allModels = st.modelConfigs || [];
    let activeIdx = st.activeModelIndex;
    const active = allModels[activeIdx];
    const enabledModels = allModels.filter((m) => m.enabled !== false);
    // Apply workspace model pool restriction when in workspace mode:
    // only show models that the active workspace has explicitly allowed.
    // The pool is "on" when explicitly enabled OR when a config
    // omitted models_enabled but still carries allowed models.  Critically,
    // an ENABLED pool with an empty selection yields NO usable models
    // (models=[]), not a fallback to the full list.
    let models = enabledModels;
    let poolActive = false;
    if (st.workspaceMode === "workspace" && st.activeWorkspace) {
      const wsConfig = st.workspaceConfigs[st.activeWorkspace];
      const wsModels = Array.isArray(wsConfig?.models) ? wsConfig.models : [];
      poolActive = wsConfig?.models_enabled === true
        || (wsConfig?.models_enabled !== false && wsModels.length > 0);
      if (poolActive) {
        const allowedSet = new Set(wsModels);
        models = enabledModels.filter((m) => allowedSet.has(m.model_id));
      }
    }
    let isActiveUsable = active && active.enabled !== false;
    // When a workspace model pool is active, the active model must itself
    // be inside the pool to count as usable.  An empty pool (enabled with
    // no selection) thus makes nothing usable and the label falls back to
    // "Auto" instead of showing a model that isn't actually selectable.
    if (poolActive) {
      isActiveUsable = isActiveUsable && models.some((m) => m.model_id === active?.model_id);
    }

    // Auto-fallback: if the active model is disabled or not in the model pool,
    // pick the first available model and update the backend.
    //
    // Never do this while `activeModelIndex` still belongs to the previous
    // session (`modelIndexSessionId` lags): a conversation that is being
    // opened has not told us its model yet, and guessing here would push the
    // fallback model onto it — the model would appear to change on its own
    // when switching conversations.
    const modelIndexSynced = !!st.sessionId && st.modelIndexSessionId === st.sessionId;
    if (modelIndexSynced && (!isActiveUsable || (models.length > 0 && !models.some(m => m.model_id === active?.model_id)))) {
      const fallback = models[0];
      if (fallback) {
        const fallbackIdx = allModels.indexOf(fallback);
        if (fallbackIdx >= 0 && fallbackIdx !== activeIdx) {
          activeIdx = fallbackIdx;
          isActiveUsable = true;
          setModelConfigs(allModels, activeIdx);
          send({ type: "set_active_model", model_index: activeIdx });
        }
      }
    }
    const activeLabelSrc = isActiveUsable ? (allModels[activeIdx]?.name || allModels[activeIdx]?.model_id || "Auto") : "Auto";
    const label = (isDemoMode() && isActiveUsable && allModels[activeIdx]
      ? demoModelName(allModels[activeIdx]!.model_id)
      : activeLabelSrc) + workspaceLabelSuffix();
    const labelEl = selector.querySelector(".input-selector-label") as HTMLElement | null;
    if (labelEl) {
      labelEl.textContent = label;
      // Hover tooltip on the collapsed selector as well: tells the user at a
      // glance WHICH provider the active model belongs to (two different
      // providers may legally expose the same model id / name).
      if (isActiveUsable) {
        const tip = this.modelProviderTooltipText(activeIdx);
        if (tip) labelEl.dataset.tooltip = tip;
        else delete labelEl.dataset.tooltip;
      } else {
        delete labelEl.dataset.tooltip;
      }
    }

    // Thinking level entry -- only if active model supports it
    let thinkingEntry = "";
    if (isActiveUsable && isThinkingSelectable(active)) {
      const lvlLabel = formatLevel(getCurrentLevel(active));
      thinkingEntry = `
        <button class="mention-dropdown-item" data-action="sub-thinking">
          <span>${t("settings.thinkingLevel")}</span>
          <span style="margin-inline-start:auto;color:var(--text-muted);font-size:12px">${this.esc(lvlLabel)}</span>
          ${lucideIcon("chevron-right")}
        </button>`;
    }

    // Permission mode entry -- always shown below the thinking entry.
    const currentPermGroup = permissionModeGroup(
      (st as any).agentConfig?.permission_mode || "auto",
    );
    const permissionEntry = `
      <button class="mention-dropdown-item" data-action="sub-permission">
        <span>${t("input.permissionMode")}</span>
        <span style="margin-inline-start:auto;color:var(--text-muted);font-size:12px">${this.esc(permissionModeLabel(currentPermGroup))}</span>
        ${lucideIcon("chevron-right")}
      </button>`;

    // Sandbox confinement entry -- one session-scoped posture on top of the
    // permission mode.  The current label stays visible in the collapsed row.
    const currentPosture = sandboxPostureId(
      (st as any).agentConfig?.sandbox_posture || "workspace-write",
    );
    const sandboxEntry = `
      <button class="mention-dropdown-item" data-action="sub-sandbox">
        <span>${t("input.sandboxPosture")}</span>
        <span style="margin-inline-start:auto;color:var(--text-muted);font-size:12px">${this.esc(sandboxPostureLabel(currentPosture))}</span>
        ${lucideIcon("chevron-right")}
      </button>`;

    // Workspace entry -- only in workspace (workspace) mode, below permission
    // mode and above add-model.  Switching is a pre-conversation decision:
    // once a message has been sent the session belongs to its workspace,
    // so the entry renders muted (greyed out, unclickable) instead of
    // allowing navigation to the sub-page.
    let workspaceEntry = "";
    if (st.workspaceMode === "workspace") {
      const wsList = st.workspaces || [];
      const activeWs = wsList.find((w) => w.path === st.activeWorkspace);
      const wsLabel = activeWs ? activeWs.name : t("workspace.selectWorkspace");
      const wsLocked = (st.messages?.length ?? 0) > 0;
      workspaceEntry = wsLocked
        ? `<button class="mention-dropdown-item" data-action="sub-workspace" disabled title="${t("input.workspaceLocked")}">
            <span>${t("input.workspace")}</span>
            <span style="margin-inline-start:auto;color:var(--text-muted);font-size:12px">${this.esc(wsLabel)}</span>
            ${lucideIcon("chevron-right", "lucide", "color:var(--text-muted)")}
          </button>`
        : `<button class="mention-dropdown-item" data-action="sub-workspace">
            <span>${t("input.workspace")}</span>
            <span style="margin-inline-start:auto;color:var(--text-muted);font-size:12px">${this.esc(wsLabel)}</span>
            ${lucideIcon("chevron-right")}
          </button>`;
    }

    // Model list — only show CONFIGURED models.  The catalog ("available
    // models") is a settings-side browsing aid for adding new models; it is
    // NOT a pickable model here, so when nothing is configured the selector
    // shows a muted hint plus the add-model action instead of a wall of
    // unconfigured sample models.
    let modelsHtml = "";
    if (models.length === 0) {
      const msg = poolActive ? t("app.noModelsInPool") : t("app.noModelsConfigured");
      modelsHtml = emptyState("cpu", msg);
    } else {
      // Provider-grouped picker (OpenCode-style, no icons): a small muted
      // provider header, the models it owns below, selected model keeping
      // its highlight.  Order is the CONFIGURED order — `models` already
      // follows `providers[].models` as saved from the settings dialog, so
      // reordering rows there reorders this picker too.  Only the provider
      // headers are sorted A→Z (locale-aware, case-insensitive, numeric-aware
      // so "GLM-4" < "GLM-10"); model rows keep the user's arrangement.
      const groups = new Map<string, Array<{ label: string; origIdx: number }>>();
      for (const m of models) {
        const origIdx = allModels.indexOf(m);
        const pname = this.modelProviderDisplayName(origIdx) || t("app.model");
        let list = groups.get(pname);
        if (!list) {
          list = [];
          groups.set(pname, list);
        }
        list.push({ label: isDemoMode() ? demoModelName(m.model_id || "") : (m.name || m.model_id || ""), origIdx });
      }
      const coll = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });
      modelsHtml = [...groups.entries()]
        .sort((a, b) => coll.compare(a[0], b[0]))
        .map(([pname, items]) => {
          return `<div class="model-picker-group-label">${this.esc(pname)}</div>`
            + items.map(({ label, origIdx }) => {
              const sel = origIdx === activeIdx ? " active" : "";
              return `<button class="mention-dropdown-item${sel}" data-idx="${origIdx}">${this.esc(label)}</button>`;
            }).join("");
        })
        .join("");
    }

    const divider = models.length > 0 ? `<div class="si-divider mention-dropdown-divider"></div>` : "";

    // Two regions, one scroll: the model list scrolls, while reasoning
    // level / permission mode / add-model live in a footer pinned under it,
    // so a long model set cannot push the three actions out of reach.
    mainPage.innerHTML = `
      <div class="model-picker-list">${modelsHtml}</div>
      <div class="model-picker-actions">${divider}${thinkingEntry}${permissionEntry}${sandboxEntry}${workspaceEntry}
        <button class="mention-dropdown-item add-model-btn" data-action="add-model">
          <span>${t("settings.addModel")}</span>
          ${lucideIcon("plus", "lucide", "margin-inline-start:auto")}
        </button>
      </div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: mainPage });
    }

    // Model item click
    mainPage.querySelectorAll(".mention-dropdown-item[data-idx]").forEach((item) => {
      item.addEventListener("click", (e: Event) => {
        e.stopPropagation();
        const idx = parseInt((item as HTMLElement).dataset.idx || "0");
        // Mirror the pick into the store immediately: the next menu render
        // (reopening to reach thinking level / permission mode) and the
        // `update_providers` write-back from the thinking page both read
        // `activeModelIndex`, so a stale value there snapped the picker back to
        // the default model. The backend's `models_updated` reply remains the
        // authoritative confirmation.
        if (allModels[idx]) setModelConfigs(allModels, idx);
        send({ type: "set_active_model", model_index: idx });
        const lbl = selector.querySelector(".input-selector-label") as HTMLElement | null;
        if (lbl) lbl.textContent = (isDemoMode() && allModels[idx]
          ? demoModelName(allModels[idx]!.model_id || "")
          : (allModels[idx]?.name || allModels[idx]?.model_id || t("app.model"))) + workspaceLabelSuffix();
        hideAnimated(dropdown);
      });
    });

    // Thinking entry -> navigate to thinking page
    const thinkingBtn = mainPage.querySelector('[data-action="sub-thinking"]') as HTMLElement | null;
    thinkingBtn?.addEventListener("click", (e: Event) => {
      e.stopPropagation();
      showModelPage("thinking");
    });

    // Permission entry -> navigate to permission page
    const permissionBtn = mainPage.querySelector('[data-action="sub-permission"]') as HTMLElement | null;
    permissionBtn?.addEventListener("click", (e: Event) => {
      e.stopPropagation();
      showModelPage("permission");
    });

    // Sandbox entry -> navigate to sandbox posture page
    const sandboxBtn = mainPage.querySelector('[data-action="sub-sandbox"]') as HTMLElement | null;
    sandboxBtn?.addEventListener("click", (e: Event) => {
      e.stopPropagation();
      showModelPage("sandbox");
    });

    // Workspace entry -> navigate to workspace page.  The locked variant
    // carries the disabled attribute, so it never reaches this handler.
    const workspaceBtn = mainPage.querySelector('[data-action="sub-workspace"]:not([disabled])') as HTMLElement | null;
    workspaceBtn?.addEventListener("click", (e: Event) => {
      e.stopPropagation();
      showModelPage("workspace");
    });

    // Add model
    const addBtn = mainPage.querySelector('[data-action="add-model"]') as HTMLElement | null;
    if (addBtn) {
      addBtn.addEventListener("click", (e: Event) => {
        e.stopPropagation();
        hideAnimated(dropdown);
        this.settings.openModelCreate();
      });
    }
  };

  const renderThinkingPage = (thinkingPage: HTMLElement) => {
    const st = getState();
    const active = st.modelConfigs[st.activeModelIndex];
    const currentLvl = getCurrentLevel(active);
    const levels = getThinkingLevels();

    const items = levels
      .map((lvl) => `<button class="mention-dropdown-item${lvl === currentLvl ? " active" : ""}" data-level="${lvl}">${this.esc(formatLevel(lvl))}</button>`)
      .join("");

    thinkingPage.innerHTML = subPageHeaderHtml(t("input.selectThinkingLevel")) + items;
    hydrateIcons(thinkingPage);
    bindSubPageBack(thinkingPage);

    // Level selection
    thinkingPage.querySelectorAll(".mention-dropdown-item[data-level]").forEach((lvlItem) => {
      lvlItem.addEventListener("click", (ev: Event) => {
        ev.stopPropagation();
        const lvl = (lvlItem as HTMLElement).dataset.level === "default" ? "" : ((lvlItem as HTMLElement).dataset.level || "");
        const currentState = getState();
        const idx = currentState.activeModelIndex;
        const loc = locateModelInProviders(idx);
        const providers = [...(currentState.providers || [])];
        if (!loc || loc.providerIdx >= providers.length) return;
        const prov = { ...providers[loc.providerIdx] };
        const provModels = [...(prov.models || [])];
        if (loc.modelIdx >= provModels.length) return;
        provModels[loc.modelIdx] = {
          ...provModels[loc.modelIdx],
          thinking_config: { type: "enabled", enabled: true, level: lvl, selectable: true },
        };
        prov.models = provModels;
        providers[loc.providerIdx] = prov;
        setProviders(providers);
        send({ type: "update_providers", providers, active_model_index: currentState.activeModelIndex });
        // Go back to main page
        showModelPage("main");
      });
    });
  };

  const renderPermissionPage = (permissionPage: HTMLElement) => {
    const st = getState();
    const currentGroup = permissionModeGroup(
      (st as any).agentConfig?.permission_mode || "auto",
    );

    const items = PERMISSION_MODES
      .map((m) => `
        <button class="mention-dropdown-item${m.id === currentGroup ? " active" : ""}" data-perm-mode="${m.id}">
          ${permissionModeIconHtml(m.id)}
          <span class="permission-mode-label">${this.esc(t(m.labelKey))}</span>
        </button>`)
      .join("");

    permissionPage.innerHTML = subPageHeaderHtml(t("input.selectPermissionMode")) + items;
    hydrateIcons(permissionPage);
    bindSubPageBack(permissionPage);

    // Mode selection: the switch goes through the shared guarded path —
    // "bypass" needs an explicit danger confirmation, rejection keeps the
    // current mode.  Persists via update_agent; agent_updated refreshes
    // the store, but re-render immediately for snappy feedback.
    permissionPage.querySelectorAll(".mention-dropdown-item[data-perm-mode]").forEach((item) => {
      item.addEventListener("click", (ev: Event) => {
        ev.stopPropagation();
        void (async () => {
          // Pass the live current mode so re-picking the mode the session is
          // already in (including "bypass") never re-prompts.
          const current = permissionModeGroup(
            (getState() as any).agentConfig?.permission_mode || "auto",
          );
          const mode = await guardPermissionMode(
            (item as HTMLElement).dataset.permMode || "default",
            dialogPermissionConfirm,
            current,
          );
          if (mode === null) { renderPermissionPage(permissionPage); return; }
          const cfg = (getState() as any).agentConfig;
          if (cfg) setAgentConfig({ ...cfg, permission_mode: mode });
          send({ type: "update_agent", permission_mode: mode });
          renderPermissionPage(permissionPage);
        })();
      });
    });
  };

  const renderSandboxPage = (sandboxPage: HTMLElement) => {
    const st = getState();
    const current = sandboxPostureId(
      (st as any).agentConfig?.sandbox_posture || "workspace-write",
    );
    const items = SANDBOX_POSTURES
      .map((m) => `
        <button class="mention-dropdown-item${m.id === current ? " active" : ""}" data-sandbox-posture="${m.id}">
          ${sandboxPostureIconHtml(m.id)}
          <span class="permission-mode-label">${this.esc(t(m.labelKey))}</span>
        </button>`)
      .join("");

    sandboxPage.innerHTML = subPageHeaderHtml(t("input.selectSandboxPosture")) + items;
    hydrateIcons(sandboxPage);
    bindSubPageBack(sandboxPage);

    sandboxPage.querySelectorAll(".mention-dropdown-item[data-sandbox-posture]").forEach((item) => {
      item.addEventListener("click", (ev: Event) => {
        ev.stopPropagation();
        void (async () => {
          const live = sandboxPostureId(
            (getState() as any).agentConfig?.sandbox_posture || "workspace-write",
          );
          const posture = await guardSandboxPosture(
            (item as HTMLElement).dataset.sandboxPosture || "workspace-write",
            dialogSandboxPostureConfirm,
            live,
          );
          if (posture === null) { renderSandboxPage(sandboxPage); return; }
          const cfg = (getState() as any).agentConfig;
          if (cfg) setAgentConfig({ ...cfg, sandbox_posture: posture });
          send({ type: "update_agent", sandbox_posture: posture });
          renderSandboxPage(sandboxPage);
        })();
      });
    });
  };

  const renderWorkspacePage = (wsPage: HTMLElement) => {
    const st = getState();
    const wsList = st.workspaces || [];
    const activePath = st.activeWorkspace;

    let items: string;
    if (wsList.length === 0) {
      items = emptyState("folder-open", t("workspace.noWorkspaces"));
    } else {
      items = wsList
        .map((w) => {
          const sel = w.path === activePath ? " active" : "";
          return `<button class="mention-dropdown-item${sel}" data-ws-path="${this.esc(w.path)}">
            <span>${this.esc(w.name)}</span>
          </button>`;
        })
        .join("");
    }

    wsPage.innerHTML = subPageHeaderHtml(t("workspace.selectWorkspace")) + items;
    hydrateIcons(wsPage);
    bindSubPageBack(wsPage);

    // Workspace selection: open the workspace and close the dropdown.
    // Picking the already active workspace just closes.
    wsPage.querySelectorAll(".mention-dropdown-item[data-ws-path]").forEach((item) => {
      item.addEventListener("click", (e: Event) => {
        e.stopPropagation();
        const path = (item as HTMLElement).dataset.wsPath || "";
        hideAnimated(dropdown);
        if (!path || path === getState().activeWorkspace) return;
        void this.workspace.open(path);
      });
    });
  };

  /** Keep the collapsed trigger in sync without rebuilding the menu. */
  const updateCollapsedLabel = () => {
    const s = getState();
    const list = s.modelConfigs || [];
    const idx = Math.min(Math.max(s.activeModelIndex || 0, 0), Math.max(list.length - 1, 0));
    const active = list[idx];
    const usable = !!active;
    // Demo mode: the collapsed trigger shows the masked label too — this is
    // the live-sync path that runs on every config/state push while the
    // menu is closed, so it must match renderMainPage's masking.
    const label = (usable
      ? (isDemoMode()
        ? demoModelName(active.model_id || "")
        : (active.name || active.model_id || "Auto"))
      : "Auto") + workspaceLabelSuffix();
    const labelEl = selector.querySelector(".input-selector-label") as HTMLElement | null;
    if (!labelEl) return;
    labelEl.textContent = label;
    if (usable) {
      const tip = this.modelProviderTooltipText(idx);
      if (tip) labelEl.dataset.tooltip = tip;
      else delete labelEl.dataset.tooltip;
    } else {
      delete labelEl.dataset.tooltip;
    }
  };

  const render = (force = false) => {
    // While the menu is closed only the collapsed trigger is visible.
    // Rebuilding the whole model page on every config/model push was a
    // measurable boot long task; the open handler calls render(true).
    if (!force && dropdown.classList.contains("hidden")) {
      updateCollapsedLabel();
      return;
    }
    // Ensure page structure exists: main visible, sub-pages hidden.
    for (const p of PAGE_IDS) {
      if (pageEl(p)) continue;
      const el = document.createElement("div");
      el.className = p === "main" ? "mention-page" : "mention-page hidden";
      el.setAttribute("data-page", p);
      dropdown.appendChild(el);
    }

    // Preserve whichever sub-page is currently open.  Store updates
    // (streaming stats, model list refresh, agent_updated, ...) arrive
    // asynchronously and must never snap the dropdown back to the main
    // page while the user is picking a reasoning level or a permission mode.
    const openPage = PAGE_IDS.find((p) => {
      const el = pageEl(p);
      return p !== "main" && el && !el.classList.contains("hidden");
    });
    showModelPage(openPage ?? "main");
  };

  // Only bind event listeners once
  if (selector.dataset.modelSelectorBound === "true") {
    render();
    return;
  }
  selector.dataset.modelSelectorBound = "true";

  selector.addEventListener("click", (e: Event) => {
    e.stopPropagation();
    if (dropdown.classList.contains("hidden")) {
      // Reopening always starts from the main page, even if a sub-page was
      // left open the last time the dropdown was visible.
      for (const p of PAGE_IDS) {
        if (p !== "main") pageEl(p)?.classList.add("hidden");
      }
      runScheduledRenderNow("model-menu", () => render(true), 40);
      showAnimated(dropdown);
      this.ownEphemeral(dropdown);
      // Real-time placement: centred on the selector and clamped into the
      // visible band, same as every dropdown (render() already placed it).
      positionMenu();
    } else {
      hideAnimated(dropdown);
    }
  });

  document.addEventListener("click", (e: MouseEvent) => {
    if (!selector.contains(e.target as Node) && !dropdown.contains(e.target as Node)) {
      hideAnimated(dropdown);
    }
  });

  // Real-time re-placement while the menu is open: a window resize or any
  // scroll changes the trigger rect / paint band, so re-centre next frame.
  let repositionRaf = 0;
  const scheduleReposition = (): void => {
    if (repositionRaf || dropdown.classList.contains("hidden")) return;
    repositionRaf = requestAnimationFrame(() => {
      repositionRaf = 0;
      positionMenu();
    });
  };
  window.addEventListener("resize", scheduleReposition);
  document.addEventListener("scroll", scheduleReposition, true);

  onLocaleChange(() => {
    if (!this.summaryPanel.classList.contains("hidden")) this.renderSummaryPanel();
  });

  // Deliberately NOT subscribed to "messages": streaming text changes that
  // field many times per second, and rebuilding the model list on each one
  // competed with the chat render for the same main thread.
  subscribe(() => {
    try {
      // Closed menu: only the collapsed label is visible. Open menu: the
      // rebuild goes through the same scheduler as every other surface.
      if (dropdown.classList.contains("hidden")) {
        updateCollapsedLabel();
        return;
      }
      scheduleRender("model-menu", () => render(), 40);
    } catch (e) {
      reportUiFault("model-menu", "subscribe", e);
    }
  }, ["modelConfigs", "activeModelIndex", "agentConfig", "workspaceMode", "activeWorkspace", "workspaceConfigs", "workspaces"]);

  render();
}
