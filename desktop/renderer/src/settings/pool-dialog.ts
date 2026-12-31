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
 * Model pool settings dialog: the main view with the pool master toggle,
 * and the strategy sub-page with fallback toggle, drag-to-reorder cycle
 * order, cooldown / recycle / max-fallback fields.
 *
 * Both views are rendered once and never rebuilt — only swapped — so the
 * editor's dirty baseline stays accurate. The cycle order is a list of
 * provider-qualified member keys (`<provider><US><model_id>`); bare
 * model ids are resolved against the first provider declaring them. The
 * cycle list live-refreshes while the editor is open whenever the member
 * set changes.
 *
 * Every function takes the settings panel as `this` and uses its helpers
 * for escaping, dialogs, dirty baselines and panel repaints.
 */

import { getState, setSettings, subscribe } from "../core/state.js";
import { isCustomProviderBackend } from "../core/types.js";
import { send } from "../core/ws.js";
import { isDemoMode, demoModelName } from "../features/demo_mode.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { runListReorder } from "../ui/drag.js";
import { lucideIcon, settingsCard, settingsItemRow, settingsItemInfo, settingsItemControl, modelFormRow, modelFormLabel, modelFormHelpButton } from "../ui/primitives.js";

/** Column-stack override for `.model-form-row`: stack the label above a full-width control. */
const POOL_STACK_COL = "flex-direction:column;align-items:stretch";

export function renderModelPoolSettingsDialogImpl(this: any, _idx: number): void {
  const st = getState();
  const tFn = t;
  // model_pool_enabled is stored as settings field; undefined/null → ON (backwards compat)
  const poolEnabled = st.settings.model_pool_enabled !== false;
  const current = st.settings.model_pool_fallback_enabled === true;
  // Cycling strategy (one global policy inherited by every pool scope).
  // Numbers follow: -1 (default) = unlimited, 0 = immediate, N = N units.
  const secOf = (raw: unknown): number => {
    if (raw === undefined || raw === null || raw === "") return -1;
    const n = Number(raw);
    if (!Number.isFinite(n)) return -1;
    return n < 0 ? -1 : Math.round(n / 1000);
  };
  const intOf = (raw: unknown): number => {
    if (raw === undefined || raw === null || raw === "") return -1;
    const n = Number(raw);
    if (!Number.isFinite(n)) return -1;
    const v = Math.trunc(n);
    return v < -1 ? -1 : v;
  };
  const cooldownSec = secOf(st.settings.model_pool_cooldown_ms);
  const recycleSec = secOf(st.settings.model_pool_recycle_wait_ms);
  const maxFallbacks = intOf(st.settings.model_pool_max_fallbacks);
  // Cycle order list: one row per configured provider entry (enabled or
  // not — a disabled one keeps its slot and dims; the cycle itself skips
  // it), each row labelled with its provider.
  // Pool members are provider-qualified entries: "<provider><US><model_id>".
  // Two providers declaring the same model_id are separate members (the
  // backend resolves candidates by the same key), so every flat entry gets
  // its own row and nothing is deduped. Persisted entries without
  // the separator are matched to the first provider declaring that id.
  const POOL_KEY_SEP = "\u001f";
  const savedOrderRaw = (st.settings as Record<string, unknown>).model_pool_cycle_order;
  const savedOrder: string[] = Array.isArray(savedOrderRaw)
    ? (savedOrderRaw as string[]).filter((x) => typeof x === "string" && x)
    : [];
  const catalogLabel = (backendId: string): string =>
    (getState().modelCatalog?.providers?.find((c: { id: string }) => c.id === backendId)?.label) || backendId;
  type PoolEntry = { key: string; id: string; name: string; provider: string; enabled: boolean };
  let entries: PoolEntry[] = [];
  let entryByKey = new Map<string, PoolEntry>();
  let firstKeyById = new Map<string, string>();
  let defaultOrder: string[] = [];
  const rebuildEntries = (): void => {
    entries = [];
    for (const p of getState().providers || []) {
      const qualified = isCustomProviderBackend(p.backend_type);
      const pkey = qualified ? (p.name?.trim() || p.backend_type) : p.backend_type;
      const label = qualified ? (p.name?.trim() || catalogLabel(p.backend_type)) : catalogLabel(p.backend_type);
      for (const m of p.models || []) {
        const entry: PoolEntry = {
          key: `${pkey}${POOL_KEY_SEP}${m.model_id}`,
          id: m.model_id,
          name: (m as { name?: string }).name || m.model_id,
          provider: label,
          enabled: m.enabled !== false && p.enabled !== false,
        };
        entries.push(entry);
        if (!entryByKey.has(entry.key)) entryByKey.set(entry.key, entry);
        if (!firstKeyById.has(entry.id)) firstKeyById.set(entry.id, entry.key);
      }
    }
    defaultOrder = entries.map((e) => e.key);
  };
  rebuildEntries();
  // Resolve a persisted key to a CURRENT key: qualified keys pass through
  // when the member still exists; separator-less keys are bare ids.
  const resolveKey = (key: string): string | undefined => {
    if (entryByKey.has(key)) return key;
    if (!key.includes(POOL_KEY_SEP)) return firstKeyById.get(key);
    return undefined;
  };
  // The drag list shows the effective order: saved custom order resolved to
  // surviving members first, then every configured member missing from it
  // (the same merge rule the backend applies when resolving candidates).
  const mergeOrder = (saved: string[]): string[] => {
    const out: string[] = [];
    for (const key of saved) {
      const k = resolveKey(key);
      if (k && !out.includes(k)) out.push(k);
    }
    for (const key of defaultOrder) if (!out.includes(key)) out.push(key);
    return out;
  };
  const initialOrder: string[] = mergeOrder(savedOrder);

  const cycleRowHtml = (key: string, i: number): string => {
    const entry = entryByKey.get(key);
    const disabled = entry ? !entry.enabled : false;
    const name = entry ? (isDemoMode() ? demoModelName(entry.id) : (entry.name || key)) : key;
    const provider = entry?.provider || "";
    return `
        <div class="pool-cycle-row${disabled ? " pool-cycle-row--disabled" : ""}" data-pool-key="${this.esc(key)}">
          <span class="pool-cycle-drag" draggable="true">
            ${lucideIcon("grip-vertical")}
          </span>
          <span class="pool-cycle-name">${this.esc(name)}</span>
          <span class="pool-cycle-provider">${this.esc(provider)}</span>
          <span class="pool-cycle-pos">${i + 1}</span>
        </div>`;
  };

  // Both views are rendered once up front and never rebuilt: the strategy
  // fields stay mounted (hidden) while the main view shows, so the dirty
  // check is accurate across view swaps and a save always carries every
  // field's current value.
  const bodyHtml = `
      <div id="pool-main-view">
      <div class="model-form-thinking-card" style="margin-bottom:var(--space-3)">
        <div class="model-form-thinking-info">
          <div class="model-form-thinking-title">${tFn("settings.modelPoolEnableTitle")}</div>
          <div class="model-form-thinking-desc">${tFn("settings.modelPoolEnableDesc")}</div>
        </div>
        <label class="toggle-switch">
          <input type="checkbox" id="model-pool-enabled-toggle" ${poolEnabled ? "checked" : ""} />
          <span class="toggle-slider"></span>
        </label>
      </div>
      ${settingsCard(' style="margin-bottom:var(--space-3)" id="pool-strategy-entry"')}
        ${settingsItemRow(settingsItemInfo(`${tFn("settings.modelPoolFallbackTitle")}`, `${tFn("settings.modelPoolFallbackDesc")}`), `
          ${settingsItemControl()}
            <button class="btn-icon" id="pool-strategy-open" data-tooltip="${tFn("settings.modelPoolSettings")}">
              ${lucideIcon("arrow-up-right", "", "width:16px;height:16px")}
            </button>
          </div>`)}
      </div>
      </div>
      <div id="pool-strategy-view" style="display:none">
      <div class="model-form-thinking-card" style="margin-bottom:var(--space-3)">
        <div class="model-form-thinking-info">
          <div class="model-form-thinking-title model-form-thinking-title--with-help">
            ${tFn("settings.modelPoolFallbackTitle")}
            ${modelFormHelpButton(tFn("settings.modelPoolFallbackCacheHint"))}
          </div>
          <div class="model-form-thinking-desc">${tFn("settings.modelPoolFallbackDesc")}</div>
        </div>
        <label class="toggle-switch">
          <input type="checkbox" id="model-pool-fallback-toggle" ${current ? "checked" : ""} />
          <span class="toggle-slider"></span>
        </label>
      </div>
      <div id="pool-strategy-fields" style="${current ? "" : "display:none"}">
      <div class="model-form-row" style="${POOL_STACK_COL};margin-bottom:var(--space-3)">
        <div class="prov-sec-row">
          <span class="prov-sec-label">
            ${tFn("settings.modelPoolCycleOrder")}
            ${modelFormHelpButton(tFn("settings.modelPoolCycleOrderHint"))}
          </span>
          <button type="button" class="btn-icon" id="pool-order-reset" data-tooltip="${tFn("settings.modelPoolOrderReset")}">
            ${lucideIcon("rotate-ccw")}
          </button>
        </div>
        <div id="pool-cycle-list" class="pool-cycle-list">${initialOrder.map(cycleRowHtml).join("")}</div>
      </div>
      ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="model-pool-cooldown">
          ${tFn("settings.modelPoolCooldown")}
          ${modelFormHelpButton(tFn("settings.modelPoolCooldownHint"))}
        </label>
        <input type="number" id="model-pool-cooldown" class="model-form-input" min="-1" step="1"
          placeholder="-1" value="${cooldownSec}" />
      `, ` style="${POOL_STACK_COL};margin-bottom:var(--space-3)"`)}
      ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="model-pool-recycle">
          ${tFn("settings.modelPoolRecycleWait")}
          ${modelFormHelpButton(tFn("settings.modelPoolRecycleWaitHint"))}
        </label>
        <input type="number" id="model-pool-recycle" class="model-form-input" min="-1" step="1"
          placeholder="-1" value="${recycleSec}" />
      `, ` style="${POOL_STACK_COL};margin-bottom:var(--space-3)"`)}
      ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="model-pool-max-fallbacks">
          ${tFn("settings.modelPoolMaxFallbacks")}
          ${modelFormHelpButton(tFn("settings.modelPoolMaxFallbacksHint"))}
        </label>
        <input type="number" id="model-pool-max-fallbacks" class="model-form-input" min="-1" step="1"
          placeholder="-1" value="${maxFallbacks}" />
      `, ` style="${POOL_STACK_COL}"`)}
      </div>
      </div>`;

  const { overlay, close } = this._showFormDialog(
    tFn("settings.modelPoolSettings"),
    bodyHtml,
    false,
    // The main view is real-time (the model-pool toggle applies on flip) but
    // keeps Save/Cancel in the template for the strategy sub-page, so the
    // unified default would hide the arrow — force it back on: the main
    // view exits through the top-bar arrow.
    { back: true },
  ) as { overlay: HTMLElement; close: () => void };
  const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
  okBtn.textContent = tFn("common.save");

  const mainView = overlay.querySelector("#pool-main-view") as HTMLElement;
  const strategyView = overlay.querySelector("#pool-strategy-view") as HTMLElement;
  const titleEl = (overlay.querySelector(".panel-editor-title-text") as HTMLElement | null)
    || (overlay.querySelector(".toast-title") as HTMLElement | null);
  const mainTitle = titleEl?.textContent || "";
  // Back arrow always visible: on the strategy sub-page it means "back to
  // the toggles" (capture-intercepted); on the main view it is the way out
  // of the editor (the generic requestClose: prompt-if-dirty, then close).
  // `{ back: true }` in the dialog options above ships it revealed —
  // no per-open style flip needed (shared arrow contract).
  // The footer lives only on the sub-page: the main view's model-pool toggle
  // applies on flip, and Cancel/Save own the strategy form.
  const footerEl = overlay.querySelector(".dialog-footer") as HTMLElement | null;
  if (footerEl) footerEl.style.display = "none";

  // One save routine, one entry point (the footer Save button): every value
  // is read straight from the form DOM — both views' fields are always
  // mounted, so a save carries the whole form no matter which view is open.
  const applyPoolSettings = () => {
    const poolToggle = overlay.querySelector<HTMLInputElement>("#model-pool-enabled-toggle");
    const fbToggle = overlay.querySelector<HTMLInputElement>("#model-pool-fallback-toggle");
    const order = Array.from(overlay.querySelectorAll<HTMLElement>("#pool-cycle-list .pool-cycle-row"))
      .map((r) => r.dataset.poolKey || "")
      .filter(Boolean);
    const num = (sel: string): number => {
      const raw = (overlay.querySelector(sel) as HTMLInputElement | null)?.value?.trim() ?? "";
      if (raw === "") return -1;
      const n = Number(raw);
      if (!Number.isFinite(n)) return -1;
      const v = Math.trunc(n);
      return v < -1 ? -1 : v;
    };
    const _cd = num("#model-pool-cooldown");
    const _rw = num("#model-pool-recycle");
    const payload: Record<string, unknown> = {
      model_pool_enabled: poolToggle ? poolToggle.checked : poolEnabled,
      model_pool_fallback_enabled: fbToggle ? fbToggle.checked : current,
      model_pool_cycle_order: order,
      model_pool_cooldown_ms: _cd < 0 ? -1 : _cd * 1000,
      model_pool_recycle_wait_ms: _rw < 0 ? -1 : _rw * 1000,
      model_pool_max_fallbacks: num("#model-pool-max-fallbacks"),
    };
    setSettings({ ...getState().settings, ...payload });
    send({ type: "configure", config: payload });
    this.renderModel();
  };

  // ── Strategy sub-page (view swap only — the DOM is static) ──────────
  let inStrategy = false;
  // Edit-session snapshot: captured from the applied state (st.settings)
  // when the sub-page opens; Cancel restores it, Save re-captures it.
  let snapshot: { fallback: boolean; cooldown: number; recycle: number; max: number; order: string[] } | null = null;
  const captureSnapshot = () => {
    const s = getState().settings as Record<string, unknown>;
    const savedRaw = s.model_pool_cycle_order;
    const saved: string[] = Array.isArray(savedRaw)
      ? (savedRaw as string[]).filter((x) => typeof x === "string" && x)
      : [];
    snapshot = {
      fallback: s.model_pool_fallback_enabled === true,
      cooldown: secOf(s.model_pool_cooldown_ms),
      recycle: secOf(s.model_pool_recycle_wait_ms),
      max: intOf(s.model_pool_max_fallbacks),
      order: mergeOrder(saved),
    };
  };
  // Single rebuild path for the drag list (initial render, snapshot
  // restore, the reset button and live refresh all go through here).
  const renderCycleList = (order: string[]): void => {
    const list = overlay.querySelector("#pool-cycle-list") as HTMLElement | null;
    if (!list) return;
    list.innerHTML = order.map(cycleRowHtml).join("");
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: list });
    }
  };
  // Re-snapshot the shell's dirty baseline (the _serializePanelEditor
  // comparison): call it whenever the form lands in a state that is
  // already persisted — after Save, after the main-view toggle flip,
  // after a snapshot restore — so exiting the editor never nags about
  // changes that are in fact saved.
  const rebaseline = (): void => {
    this._editorBaselines.set(overlay, this._serializePanelEditor(overlay));
  };
  const restoreSnapshot = () => {
    if (!snapshot) return;
    const fb = overlay.querySelector<HTMLInputElement>("#model-pool-fallback-toggle");
    if (fb) fb.checked = snapshot.fallback;
    const setNum = (sel: string, v: number) => {
      const el = overlay.querySelector<HTMLInputElement>(sel);
      if (el) el.value = String(v);
    };
    setNum("#model-pool-cooldown", snapshot.cooldown);
    setNum("#model-pool-recycle", snapshot.recycle);
    setNum("#model-pool-max-fallbacks", snapshot.max);
    renderCycleList(snapshot.order);
    syncFields();
    // The restore puts the form back to the saved state; the baseline
    // must follow it or a later exit still nags about discarded edits.
    rebaseline();
  };
  const showFooter = (show: boolean) => {
    if (footerEl) footerEl.style.display = show ? "" : "none";
  };
  const goBackToMain = () => {
    strategyView.style.display = "none";
    mainView.style.display = "";
    if (titleEl) titleEl.textContent = mainTitle;
    showFooter(false);
    inStrategy = false;
  };
  const renumberCycleRows = () => {
    overlay.querySelectorAll<HTMLElement>("#pool-cycle-list .pool-cycle-row").forEach((r, i) => {
      const pos = r.querySelector(".pool-cycle-pos") as HTMLElement | null;
      if (pos) pos.textContent = String(i + 1);
    });
  };
  const openStrategy = () => {
    mainView.style.display = "none";
    strategyView.style.display = "";
    if (titleEl) titleEl.textContent = tFn("settings.modelPoolFallbackTitle");
    captureSnapshot();
    syncFields();
    showFooter(true);
    inStrategy = true;
  };
  // The enable toggle lives here (sub-page): flipping it shows/hides the
  // strategy fields below (values apply on Save, not on flip).
  const syncFields = () => {
    const fb = overlay.querySelector<HTMLInputElement>("#model-pool-fallback-toggle");
    const fields = overlay.querySelector("#pool-strategy-fields") as HTMLElement | null;
    if (fields && fb) fields.style.display = fb.checked ? "" : "none";
  };
  overlay.querySelector("#model-pool-fallback-toggle")?.addEventListener("change", syncFields);
  // Drag-to-reorder (shared sortable list binding): grip handles start the
  // drag, the insertion marker tracks the half-row slot, and only the DOM
  // order changes — nothing is sent until Save.
  const listEl = overlay.querySelector("#pool-cycle-list") as HTMLElement;
  runListReorder(listEl, {
    itemSelector: ".pool-cycle-row",
    handleSelector: ".pool-cycle-drag",
    dragKind: "row",
    mode: "dom",
    onReorder: renumberCycleRows,
  });
  overlay.querySelector("#pool-order-reset")?.addEventListener("click", () => {
    renderCycleList(defaultOrder);
  });
  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: overlay });
  }

  // Only the corner arrow enters the strategy sub-page (the gateway
  // adapter-card pattern: expand button, not the row). The classic modal
  // fallback has no back arrow to return from the sub-page, so the entry
  // is not offered there at all.
  if (!overlay.classList.contains("panel-editor")) {
    overlay.querySelector("#pool-strategy-entry")?.remove();
  }
  overlay.querySelector("#pool-strategy-open")?.addEventListener("click", (e) => {
    e.stopPropagation();
    openStrategy();
  });
  // The main view's model-pool toggle applies on flip (single key) — it is the
  // only control on the main view, and there is no footer there.
  overlay.querySelector("#model-pool-enabled-toggle")?.addEventListener("change", (e) => {
    const on = (e.target as HTMLInputElement).checked;
    setSettings({ ...getState().settings, model_pool_enabled: on });
    send({ type: "configure", config: { model_pool_enabled: on } });
    this.renderModel();
    rebaseline();
  });
  // Sub-page edit-session helpers: `subpageValues` reads the form as it
  // stands, `subpageDirty` compares it against the entry snapshot, and
  // `discardStrategyEdits` is the one exit that never persists — it asks
  // before throwing edits away (Cancel and ← both route through it), then
  // restores the snapshot. Nothing on these paths writes to the backend.
  const subpageValues = () => {
    const fb = overlay.querySelector<HTMLInputElement>("#model-pool-fallback-toggle");
    const num = (sel: string): number => {
      const raw = (overlay.querySelector(sel) as HTMLInputElement | null)?.value?.trim() ?? "";
      if (raw === "") return -1;
      const n = Number(raw);
      if (!Number.isFinite(n)) return -1;
      const v = Math.trunc(n);
      return v < -1 ? -1 : v;
    };
    const order = Array.from(overlay.querySelectorAll<HTMLElement>("#pool-cycle-list .pool-cycle-row"))
      .map((r) => r.dataset.poolKey || "")
      .filter(Boolean);
    return {
      fallback: fb ? fb.checked : current,
      cooldown: num("#model-pool-cooldown"),
      recycle: num("#model-pool-recycle"),
      max: num("#model-pool-max-fallbacks"),
      order,
    };
  };
  const subpageDirty = (): boolean => {
    if (!snapshot) return false;
    const v = subpageValues();
    return v.fallback !== snapshot.fallback
      || v.cooldown !== snapshot.cooldown
      || v.recycle !== snapshot.recycle
      || v.max !== snapshot.max
      || v.order.join("\u0000") !== snapshot.order.join("\u0000");
  };
  const discardStrategyEdits = async (): Promise<void> => {
    if (subpageDirty()) {
      const ok = await Dialog.confirm(
        t("sessionInner.closeUnsavedTitle"),
        t("sessionInner.closeUnsavedMessage", { name: tFn("settings.modelPoolFallbackTitle") }),
        { primary: t("sessionInner.discardChanges") },
      );
      if (!ok) return;
    }
    restoreSnapshot();
    goBackToMain();
  };
  // Capture-phase routing on the sub-page: Cancel and ← both discard (with a
  // prompt when the form was touched) and must never trigger the
  // editor-level close that shares the same controls, nor write anything.
  // On the main view the generic requestClose (prompt-if-dirty) runs
  // untouched.
  overlay.addEventListener("click", (e) => {
    if (!inStrategy) return;
    const target = e.target as HTMLElement;
    if (target.closest("#dialog-form-cancel")) {
      e.stopPropagation();
      e.preventDefault();
      void discardStrategyEdits();
      return;
    }
    const back = target.closest(".panel-editor-back");
    if (!back) return;
    e.stopPropagation();
    e.preventDefault();
    void discardStrategyEdits();
  }, true);
  // Save commits the strategy form and lands back on the main view.
  okBtn.addEventListener("click", () => {
    if (!inStrategy) return;
    applyPoolSettings();
    captureSnapshot();
    // Everything just written is persisted — align the shell's dirty
    // baseline with it so closing the editor right after saving does not
    // prompt "unsaved changes".
    rebaseline();
    goBackToMain();
  });

  // Live-refresh the cycle list while the editor is open: models added,
  // removed or reordered in a provider dialog are pushed into providers /
  // modelConfigs and the list follows automatically (no manual close/reopen
  // needed).  The current DOM order is preserved for surviving members,
  // newly added ones are appended, removed ones drop out, and the rebuild
  // only happens when the member set actually changed — an in-progress
  // drag or the row numbers are never clobbered by no-op pushes.
  const memberKey = (r: HTMLElement): string => r.dataset.poolKey || "";
  let lastMemberSet = Array.from(overlay.querySelectorAll<HTMLElement>("#pool-cycle-list .pool-cycle-row"))
    .map(memberKey)
    .join("\u0000");
  const unsubscribeModels = subscribe(() => {
    if (!overlay.isConnected) { unsubscribeModels(); return; }
    rebuildEntries();
    const set = defaultOrder.join("\u0000");
    if (set === lastMemberSet) return;
    lastMemberSet = set;
    const rows = Array.from(overlay.querySelectorAll<HTMLElement>("#pool-cycle-list .pool-cycle-row")).map(memberKey);
    renderCycleList(mergeOrder(rows));
    renumberCycleRows();
  }, ["modelConfigs", "providers"]);
}
