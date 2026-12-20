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
 * Provider create/edit dialog: model rows, the per-model detail sub-page
 * (context window, capabilities, sampling), and the Save & Test / Save Only
 * paths. The validation cache lets unchanged models reuse their last
 * verified capabilities instead of re-probing the endpoint.
 *
 * Every function takes the settings panel as `this` and uses its helpers for
 * escaping, dropdowns, dialogs and panel repaints.
 */
import { getState, setProviders, showToast, openRoutedLink } from "../core/state.js";
import { send } from "../core/ws.js";
import { waitForModelValidation, waitForModelsFetched } from "../core/stream.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { iconButton } from "../ui/icon-button.js";
import type { DropdownOption } from "../ui/dropdown.js";
import { runListReorder } from "../ui/drag.js";
import { lucideIcon, settingsCard, settingsItemRow, settingsItemInfo, settingsItemControl, modelFormRow, modelFormLabel, modelFormHelpButton, spinnerHtml } from "../ui/primitives.js";

/** Wraps an async operation with a loading spinner on the button. */
export async function withLoading<T>(btn: HTMLButtonElement | null, fn: () => Promise<T>): Promise<T> {
  // Live-saving editors call save routines without a button — nothing to
  // decorate, just run the work.
  if (!btn) return fn();
  const origText = btn.innerHTML;

  const origDisabled = btn.disabled;
  btn.innerHTML = `${spinnerHtml("btn-loading-icon")} ${origText}`;
  btn.classList.add("btn-loading");
  btn.disabled = true;
  try {
    return await fn();
  } finally {
    btn.innerHTML = origText;
    btn.classList.remove("btn-loading");
    btn.disabled = origDisabled;
  }
}

/** Context-window presets (union of officially documented provider windows). */
const CTX_PRESETS: Array<{ v: number; label: string }> = [
  { v: 0, label: "Auto" },
  { v: 8192, label: "8K" },
  { v: 16384, label: "16K" },
  { v: 32768, label: "32K" },
  { v: 65536, label: "64K" },
  { v: 131072, label: "128K" },
  { v: 200000, label: "200K" },
  { v: 262144, label: "256K" },
  { v: 400000, label: "400K" },
  { v: 524288, label: "512K" },
  { v: 1048576, label: "1M" },
  { v: 2097152, label: "2M" },
  { v: 10000000, label: "10M" },
];

// Fallback window persisted when a probe resolves no context window at all.
// A row that runs unvalidated against an unbounded window never triggers
// compaction, so 128K is the safe default instead of "unknown".
const DEFAULT_CONTEXT_WINDOW = 131072;

// Validation outcomes are cached so a slow or failing endpoint never forces a
// full re-run: the next save only re-probes the models that failed, timed out
// or whose configuration changed.  The cache key is the identity of the probe
// inputs (backend, endpoint, credentials, headers, model ID and display name);
// any change to those re-validates the row.
const VALIDATION_CACHE_TTL_MS = 30 * 60 * 1000;
let _validationCache: Map<string, { result: unknown; at: number }> = new Map();

function _validationSignature(backend: string, baseUrl: string, apiKey: string, headers: Record<string, string>, modelId: string, name: string): string {
  return JSON.stringify([backend, baseUrl, apiKey, Object.keys(headers).sort().map((k) => [k, headers[k]]), modelId, name]);
}

function _validationCacheKey(signature: string, multimodal: boolean, probeReasoning: boolean, tokensDefault: number): string {
  // "v3" busts persisted stamps computed by Save Only runs that predate the
  // refreshed context window and the answer-checked vision probe: every saved
  // row re-probes once and persists the resolved context window.
  return JSON.stringify(["v3", signature, multimodal, probeReasoning, tokensDefault]);
}

function _cachePut(key: string, result: unknown): void {
  _validationCache.set(key, { result, at: Date.now() });
}

function _cacheGet(key: string): unknown | null {
  const hit = _validationCache.get(key);
  if (!hit) return null;
  if (Date.now() - hit.at > VALIDATION_CACHE_TTL_MS) {
    _validationCache.delete(key);
    return null;
  }
  return hit.result;
}

// The in-memory cache dies with the renderer, so an app restart -- or an edit
// days later -- re-probed every model of a provider even when only one row
// was new. This digest is the persistent counterpart: it is saved with the
// model (ModelConfig.validated_key) and recomputed on every save. A row
// whose digest matches already passed validation for exactly this config, so
// the probe is skipped and its stored results are reused; any change to
// credentials, endpoint, headers, model id, name or capability toggles moves
// the digest and re-validates just that row. The API key feeds the digest
// but is never stored in it.
function _validationStamp(cacheKey: string, apiKey: string): string {
  const input = `${cacheKey}\u0000${apiKey}`;
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < input.length; i++) {
    const ch = input.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}

/** Per-model detail state edited inside the model sub-page. Every field is
 * scoped to one model row: same provider, different models may differ. */
type ProvModelDetail = {
  context_window: number;
  level: string;
  multimodal: boolean;
  /** Last recorded live verdict for the multimodal toggle. */
  multimodal_support?: "supported" | "unsupported" | "unknown";
  thinking: boolean;
  temperature?: number;
  top_p?: number;
  top_k?: number;
  /** Digest of the validation probe this row passed (empty = unvalidated). */
  validated_key?: string;
  /** OpenAI-family wire protocol override; empty = backend family default. */
  protocol?: string;
};

/** Provenance payload returned by the backend's ``validate_model`` probe. */
type ProbeResult = {
  multimodal_support?: "supported" | "unsupported" | "unknown";
  reasoning_levels?: string[];
  capabilities?: Record<string, string>;
  context_window?: number;
};

function _defaultModelDetail(): ProvModelDetail {
  return { context_window: 0, level: "", multimodal: false, multimodal_support: "unknown", thinking: true };
}

/** Build a probe-shaped result from a saved model row. */
function _metaProbeResult(m: import("../core/types.js").ProviderModelMeta): ProbeResult {
  return {
    multimodal_support: m.multimodal_support,
    reasoning_levels: Array.isArray(m.reasoning_levels) ? m.reasoning_levels : [],
    capabilities: m.capabilities || {},
    context_window: m.context_window,
  };
}

/**
 * Merge a Save Only result with the stored probe payload.
 *
 * Save Only refreshes exactly two things -- the context window and the
 * reasoning levels -- so the full-validation facts (multimodal verdict and
 * the per-kind capability map) are kept only while the row's validation stamp
 * still matches.  A changed endpoint/credential drops them, so the next
 * Save & Test re-probes instead of persisting a stale verdict.
 */
function _mergeSaveOnlyResult(
  result: ProbeResult,
  prev: import("../core/types.js").ProviderModelMeta | undefined,
  keepPrev: boolean,
): ProbeResult {
  const reasoning = Array.isArray(result.reasoning_levels) && result.reasoning_levels.length > 0
    ? result.reasoning_levels
    : keepPrev && Array.isArray(prev?.reasoning_levels) ? prev!.reasoning_levels! : [];
  return {
    multimodal_support: keepPrev ? (prev?.multimodal_support ?? "unknown") : "unknown",
    reasoning_levels: reasoning,
    capabilities: {
      ...(keepPrev ? prev?.capabilities || {} : {}),
      ...(result.capabilities || {}),
    },
    context_window: Number(result.context_window) > 0
      ? Number(result.context_window)
      : 0,
  };
}

function _buildValidatedModel(r: { model_id: string; name: string; enabled: boolean; detail: ProvModelDetail }, result: any, tokensDefault: number): import("../core/types.js").ProviderModelMeta {
  // Capability outcomes: only a definitive probe negative keeps the
  // capability off for that model. An inconclusive probe ("unknown" -- 400
  // quirks, 429, WAF, timeout) must never veto the user's explicit toggle:
  // relays often reject the tiny probe image yet accept real ones, and the
  // probe's own contract says unknown is not a permanent negative.
  // Capabilities and sampling come from the per-model sub-page, never from a
  // provider-level switch.
  const multiOk = r.detail.multimodal && result?.multimodal_support !== "unsupported";
  // Thinking is opt-in and evidence-backed: only a definitive positive probe
  // ("supported", or a non-empty verified level list) keeps it on. An
  // inconclusive probe ("unknown"/timeout) must not enable reasoning tokens,
  // because the model may reject them and the turn would fail.
  const reasoningDetected = result?.capabilities?.reasoning === "supported"
    || (Array.isArray(result?.reasoning_levels) && result.reasoning_levels.length > 0);
  const thinkingOn = r.detail.thinking && reasoningDetected;
  // A user-entered window always wins; otherwise persist the value resolved
  // by the backend so a fresh row has a real number from the first save.
  // When the probe resolves nothing at all, fall back to 128K so the row is
  // never persisted without a window.
  const probedWindow = Number(result?.context_window) > 0 ? Number(result.context_window) : 0;
  const contextWindow = r.detail.context_window > 0
    ? r.detail.context_window
    : probedWindow > 0 ? probedWindow : DEFAULT_CONTEXT_WINDOW;
  return {
    name: r.name || r.model_id,
    model_id: r.model_id,
    // Per-turn output budget is only written when explicitly resolved; the
    // catalog ships no per-provider default.
    ...(tokensDefault > 0 ? { max_tokens: tokensDefault } : {}),
    context_window: contextWindow,
    enabled: r.enabled,
    multimodal: multiOk,
    multimodal_support: result?.multimodal_support,
    reasoning_levels: Array.isArray(result?.reasoning_levels) ? result.reasoning_levels : [],
    capabilities: result?.capabilities || {},
    thinking_config: thinkingOn
      ? { type: "enabled" as const, enabled: true, level: r.detail.level, selectable: true }
      : { type: "disabled" as const, enabled: false, level: "", selectable: false },
    ...(r.detail.temperature !== undefined ? { temperature: r.detail.temperature } : {}),
    ...(r.detail.top_p !== undefined ? { top_p: r.detail.top_p } : {}),
    ...(r.detail.top_k !== undefined ? { top_k: Math.round(r.detail.top_k) } : {}),
    ...(r.detail.validated_key ? { validated_key: r.detail.validated_key } : {}),
    // Protocol is a stored, user-chosen setting (not a probe result), so it
    // must survive a settings save verbatim instead of falling back to the
    // backend default.
    ...(r.detail.protocol ? { protocol: r.detail.protocol } : {}),
  };
}

export function renderProviderDialogImpl(this: any, editIdx?: number): void {
  const isEdit = editIdx !== undefined;
  const providers = getState().providers || [];
  const existing = isEdit ? providers[editIdx!] : undefined;
  const title = isEdit
    ? `Provider : ${this.esc(this._providerDisplayName(existing))}`
    : "Provider";
  const catalog = this._getCatalog();

  const catalogProviders = [...catalog.providers].sort((a, b) => a.label.localeCompare(b.label));
  const providerOptions: DropdownOption[] = catalogProviders.map(p => ({ id: p.id, label: p.label }));
  const initialBackend = existing?.backend_type || (catalogProviders.length > 0 ? catalogProviders[0].id : "");
  const catalogProvider = this._findProvider(initialBackend);
  const tokensDefault = this._maxTokensDefault(initialBackend);

  // Model rows: model ID + display name + detail entry (opens the
  // per-model sub-page) + delete + enable. Context window, capabilities
  // and sampling all live in the sub-page and are stored per model --
  // same provider, different models, independently recorded configs.
  const legacySampling = {
    temperature: existing?.temperature,
    top_p: existing?.top_p,
    top_k: existing?.top_k,
  };
  const detailFromMeta = (m?: import("../core/types.js").ProviderModelMeta): ProvModelDetail => ({
    context_window: m?.context_window || 0,
    level: m?.thinking_config?.level || "",
    multimodal: m?.multimodal ?? false,
    multimodal_support: m?.multimodal_support ?? "unknown",
    thinking: m ? m.thinking_config?.selectable !== false : true,
    // Provider-level sampling stored on the provider itself seeds each model
    // so the per-model values survive the migration on first save.
    temperature: m?.temperature ?? legacySampling.temperature,
    top_p: m?.top_p ?? legacySampling.top_p,
    top_k: m?.top_k ?? legacySampling.top_k,
    validated_key: m?.validated_key || "",
    protocol: m?.protocol || "",
  });
  const initialDetails: ProvModelDetail[] = [];
  const makeModelRow = (m?: import("../core/types.js").ProviderModelMeta): string => {
    initialDetails.push(m ? detailFromMeta(m) : _defaultModelDetail());
    return `
      <div class="prov-model-row">
        <div class="prov-model-main">
          <span class="prov-model-drag" draggable="true" data-tooltip="${t("settings.modelDragHint")}">${lucideIcon("grip-vertical")}</span>
          <input type="text" class="model-form-input prov-m-id" placeholder="${t("settings.modelId")}" value="${m ? this.esc(m.model_id) : ""}" />
          <input type="text" class="model-form-input prov-m-name" placeholder="${t("settings.displayName")}" value="${m ? this.esc(m.name) : ""}" />
          <button type="button" class="btn-icon prov-model-detail" data-tooltip="${t("settings.modelDetail")}">
            ${lucideIcon("settings-2")}
          </button>
          ${iconButton({ extraClass: "prov-model-remove", tooltip: t("settings.remove") })}
          <label class="prov-model-enable" data-tooltip="${t("settings.enabled")}">
            <span class="toggle-switch toggle-sm">
              <input type="checkbox" class="prov-m-enabled" ${m?.enabled !== false ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </span>
          </label>
        </div>
      </div>`;
  };

  const initialRows = (existing?.models || []).map(m => makeModelRow(m)).join("") || makeModelRow();

  const headerRowHtml = (k = "", v = ""): string => `
      <div class="mcp-env-row prov-header-row">
        <input type="text" class="model-form-input prov-h-key" placeholder="${t("settings.mcpEnvKey")}" value="${this.esc(k)}" />
        <input type="text" class="model-form-input prov-h-value" placeholder="${t("settings.mcpEnvValue")}" value="${this.esc(v)}" />
        ${iconButton({ extraClass: "mcp-env-remove", tooltip: t("settings.remove") })}
      </div>`;
  const initialHeaderRows = Object.entries(existing?.headers || {}).map(([k, v]) => headerRowHtml(k, v)).join("");

  // Main view + per-model sub-page live in the same dialog container
  // (workspace-settings style): opening a model's detail page swaps the
  // visible view instead of stacking another dialog.
  const bodyHtml = `
      <div id="prov-main-view">
      ${modelFormRow(`${modelFormLabel("prov-backend")}<span class="model-form-required">*</span>${t("settings.providerSelect")}</label>
        <div class="model-form-dropdown-row">
          ${this.renderDropdown("prov-backend", providerOptions, initialBackend, () => {})}
          <input type="hidden" id="prov-backend-hidden" value="${this.esc(initialBackend)}" />
        </div>
      `)}
      ${modelFormRow(`${modelFormLabel("prov-name")}<span class="model-form-required">*</span>${t("settings.providerName")}</label>
        <input type="text" id="prov-name" class="model-form-input" placeholder="${t("settings.providerNamePlaceholder")}" value="${existing?.name ? this.esc(existing.name) : ""}" autocomplete="off" />
      `, ` id="prov-name-row" style="${initialBackend === "openai_compatible" ? "" : "display:none"}"`)}
      ${modelFormRow(`${modelFormLabel("prov-apikey")}
          <span class="model-form-required" id="prov-key-required">*</span>${t("settings.apiKey")}
          ${catalogProvider?.docs ? `<a href="${this.esc(catalogProvider.docs)}" class="model-get-apikey-link">${t("settings.getApiKey")}</a>` : ""}
        </label>
        <div class="model-form-input-wrap">
          <input type="password" id="prov-apikey" class="model-form-input model-form-input--reveal" placeholder="${t("settings.enterApiKey")}" value="${existing ? this.esc(existing.api_key) : ""}" autocomplete="off" />
          <button class="model-form-eye-btn" type="button" data-eye-target="prov-apikey" title="${t("settings.revealSecret")}"><i data-lucide="eye"></i></button>
        </div>
      `)}
      ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="prov-url">
          <span class="model-form-required">*</span>${t("settings.baseUrl")}
          ${modelFormHelpButton(t("settings.baseUrlHint"))}
        </label>
        <input type="text" id="prov-url" class="model-form-input" placeholder="${t("settings.baseUrlPlaceholder")}" value="${existing ? this.esc(existing.base_url) : (catalogProvider ? this.esc(catalogProvider.base_url) : "")}" />
      `)}
      <div class="model-form-row" style="flex-direction:column;align-items:stretch">
        <div class="prov-sec-row">
          <span class="prov-sec-label"><span class="model-form-required">*</span>${t("settings.providerModelConfig")}</span>
          <div class="prov-sec-actions">
            <button type="button" class="btn-icon" id="prov-fetch-models" data-tooltip="${t("settings.fetchModels")}">
              <svg class="lucide" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>
            </button>
            <button type="button" class="btn-icon" id="prov-add-model" data-tooltip="${t("settings.addModel")}">
              ${lucideIcon("plus")}
            </button>
          </div>
        </div>
        <div id="prov-model-list">${initialRows}</div>
      </div>
      <div class="model-form-row" style="flex-direction:column;align-items:stretch">
        <div class="prov-sec-row">
          <span class="prov-sec-label">${t("settings.customHeaders")}</span>
          <button type="button" class="btn-icon" id="prov-add-header" data-tooltip="${t("settings.addHeader")}">
            ${lucideIcon("plus")}
          </button>
        </div>
        <div id="prov-header-list">${initialHeaderRows}</div>
      </div>
      </div>
      <div id="prov-model-view" style="display:none"></div>`;

  const { overlay, close, registerDirtyProbe } = this._showFormDialog(title, bodyHtml, true);
  const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
  // Two save paths: "Save & Test" (default confirm) runs the live endpoint
  // probes before persisting; "Save Only" persists without probing.  Both
  // share one save routine below.
  okBtn.textContent = t("settings.saveAndTest");
  const footerEl = overlay.querySelector(".dialog-footer") as HTMLElement | null;
  const saveOnlyBtn = document.createElement("button");
  saveOnlyBtn.type = "button";
  saveOnlyBtn.className = "btn";
  saveOnlyBtn.id = "dialog-form-save-only";
  saveOnlyBtn.textContent = t("settings.saveOnly");
  if (footerEl) footerEl.insertBefore(saveOnlyBtn, okBtn);
  this._bindEyeToggles(overlay);

  // API keys never contain whitespace: sanitize pastes so a key copied
  // with trailing spaces / newlines lands clean instead of poisoning the
  // form with invisible characters.
  const apiKeyInput = overlay.querySelector("#prov-apikey") as HTMLInputElement | null;
  apiKeyInput?.addEventListener("paste", (e) => {
    const text = e.clipboardData?.getData("text") ?? "";
    const cleaned = text.replace(/\s+/g, "");
    if (!cleaned) {
      e.preventDefault();
      return;
    }
    if (text === cleaned) return;
    e.preventDefault();
    const el = e.currentTarget as HTMLInputElement;
    const start = el.selectionStart ?? el.value.length;
    const end = el.selectionEnd ?? el.value.length;
    el.value = el.value.slice(0, start) + cleaned + el.value.slice(end);
    const caret = start + cleaned.length;
    el.setSelectionRange(caret, caret);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  });

  // Seed each initial row with its per-model detail state (from the saved
  // meta, or defaults for a brand-new row).  Detail state rides on the row
  // element, so deleting a row drops its config with it.
  const rowDetail = (row: Element): ProvModelDetail => {
    if (!(row as any)._detail) (row as any)._detail = _defaultModelDetail();
    return (row as any)._detail as ProvModelDetail;
  };
  overlay.querySelectorAll(".prov-model-row").forEach((row: Element, i: number) => {
    (row as any)._detail = initialDetails[i] ?? _defaultModelDetail();
  });
  // Per-model detail lives on the row (`_detail`), not in the main-view DOM:
  // once the sub-page flips back to the list those inputs are gone, so include
  // the folded state in the shared dirty fingerprint as a probe.
  registerDirtyProbe(() =>
    (Array.from(overlay.querySelectorAll(".prov-model-row") as NodeListOf<Element>))
      .map((row) => JSON.stringify(rowDetail(row)))
      .join("|"),
  );

  // ── Per-model sub-page (workspace-settings style) ───────────────────
  // Same dialog container, swapped views: the model list hides while the
  // detail page (context window / capabilities / sampling) shows. Every
  // field is scoped to one model -- never shared across the provider.
  const mainView = overlay.querySelector("#prov-main-view") as HTMLElement;
  const modelView = overlay.querySelector("#prov-model-view") as HTMLElement;
  const titleEl = (overlay.querySelector(".panel-editor-title-text") as HTMLElement | null)
    || (overlay.querySelector(".toast-title") as HTMLElement | null);
  const mainTitle = titleEl?.textContent || "";
  const panelBack = overlay.querySelector(".panel-editor-back") as HTMLElement | null;
  // The footer (Cancel / Confirm) belongs to the main page only: both
  // buttons always operate on the whole provider, never on a single model
  // sub-page. Two consequences under the shared arrow contract: a
  // save/cancel main page auto-hides the top-bar arrow (no reveal needed
  // here), and the sub-page navigates back via the arrow instead.
  // `footerEl` is declared above (Save-Only button insertion).
  let inDetail = false;
  let curDetail: ProvModelDetail | null = null;

  const goBackToMain = () => {
    modelView.innerHTML = "";
    modelView.style.display = "none";
    mainView.style.display = "";
    if (titleEl) titleEl.textContent = mainTitle;
    if (panelBack) panelBack.style.display = "none";
    if (footerEl) footerEl.style.display = "";
    curDetail = null;
    inDetail = false;
  };

  // Sampling range checks run on the way out of the sub-page so a typo
  // cannot poison the model config.
  const _detailNum = (root: HTMLElement, id: string): number | undefined => {
    const raw = (root.querySelector(id) as HTMLInputElement)?.value?.trim() ?? "";
    if (raw === "") return undefined;
    const n = Number(raw);
    return Number.isFinite(n) ? n : undefined;
  };
  const _applyDetail = (detail: ProvModelDetail): boolean => {
    const temp = _detailNum(modelView, "#prov-m-temperature");
    const topP = _detailNum(modelView, "#prov-m-top-p");
    const topK = _detailNum(modelView, "#prov-m-top-k");
    if (temp !== undefined && (temp < 0 || temp > 2)) {
      showToast(t("settings.invalidSampling", { field: t("settings.temperature") }), "", "error", "Settings");
      return false;
    }
    if (topP !== undefined && (topP < 0 || topP > 1)) {
      showToast(t("settings.invalidSampling", { field: t("settings.topP") }), "", "error", "Settings");
      return false;
    }
    if (topK !== undefined && topK < 0) {
      showToast(t("settings.invalidSampling", { field: t("settings.topK") }), "", "error", "Settings");
      return false;
    }
    detail.temperature = temp;
    detail.top_p = topP;
    detail.top_k = topK !== undefined ? Math.round(topK) : undefined;
    return true;
  };

  let detailSeq = 0;
  const openModelDetail = (row: HTMLElement) => {
    const detail = rowDetail(row);
    const modelId = (row.querySelector(".prov-m-id") as HTMLInputElement)?.value?.trim() || "";
    const modelName = (row.querySelector(".prov-m-name") as HTMLInputElement)?.value?.trim() || modelId;
    const cw = detail.context_window || 0;
    const known = CTX_PRESETS.some(p => p.v === cw);
    const ctxOptions: DropdownOption[] = (known ? CTX_PRESETS : [{ v: cw, label: `${Math.round(cw / 1000)}K` }, ...CTX_PRESETS])
      .map(p => ({ id: String(p.v), label: p.label }));
    const ctxId = `prov-m-ctx-${detailSeq++}`;
    // Surface the recorded probe verdict so the dialog never silently keeps
    // saying "unknown" after a Save & Test verified (or rejected) the model.
    const mmStatusText = detail.multimodal_support === "supported"
      ? t("settings.multimodalStatusSupported")
      : detail.multimodal_support === "unsupported"
        ? t("settings.multimodalStatusUnsupported")
        : t("settings.multimodalStatusUnknown");
    modelView.innerHTML = `
        ${settingsCard(' style="margin-bottom:var(--space-3)"')}
          ${settingsItemRow(settingsItemInfo(`${t("settings.contextWindow")}`, `${t("settings.contextWindowHint")}`), `
            ${settingsItemControl()}
              <div class="model-form-dropdown-row">
                ${this.renderDropdown(ctxId, ctxOptions, String(cw), () => {})}
              </div>
            </div>`)}
        </div>
        <div class="model-form-thinking-card" style="margin-bottom:var(--space-3)">
          <div class="model-form-thinking-info">
            <div class="model-form-thinking-title">${t("settings.multimodalToggle")}</div>
            <div class="model-form-thinking-desc">${t("settings.multimodalHint")}</div>
            <div class="model-form-thinking-desc">${mmStatusText}</div>
          </div>
          <label class="toggle-switch">
            <input type="checkbox" id="prov-m-multimodal" ${detail.multimodal ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>
        <div class="model-form-thinking-card" style="margin-bottom:var(--space-3)">
          <div class="model-form-thinking-info">
            <div class="model-form-thinking-title">${t("settings.enableThinkingLevel")}</div>
            <div class="model-form-thinking-desc">${t("settings.enableThinkingLevelHint")}</div>
          </div>
          <label class="toggle-switch">
            <input type="checkbox" id="prov-m-thinking" ${detail.thinking ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="prov-m-temperature">${t("settings.temperature")}
            ${modelFormHelpButton(t("settings.temperatureHint"))}
          </label>
          <input type="number" id="prov-m-temperature" class="model-form-input" min="0" max="2" step="0.1"
            placeholder="${t("settings.temperaturePlaceholder")}"
            value="${detail.temperature !== undefined ? detail.temperature : ""}" />
        `)}
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="prov-m-top-p">${t("settings.topP")}
            ${modelFormHelpButton(t("settings.topPHint"))}
          </label>
          <input type="number" id="prov-m-top-p" class="model-form-input" min="0" max="1" step="0.05"
            placeholder="${t("settings.topPPlaceholder")}"
            value="${detail.top_p !== undefined ? detail.top_p : ""}" />
        `)}
        ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="prov-m-top-k">${t("settings.topK")}
            ${modelFormHelpButton(t("settings.topKHint"))}
          </label>
          <input type="number" id="prov-m-top-k" class="model-form-input" min="0" step="1"
            placeholder="${t("settings.topKPlaceholder")}"
            value="${detail.top_k !== undefined ? detail.top_k : ""}" />
        `)}`;
    // Every control writes straight into the row's detail state, so the
    // sub-page stays a pure editor over one model's configuration.
    this.bindDropdown(ctxId, (val: string) => {
      detail.context_window = parseInt(val, 10) || 0;
    });
    modelView.querySelector("#prov-m-multimodal")?.addEventListener("change", (e) => {
      detail.multimodal = (e.target as HTMLInputElement).checked;
    });
    modelView.querySelector("#prov-m-thinking")?.addEventListener("change", (e) => {
      detail.thinking = (e.target as HTMLInputElement).checked;
    });
    // Sampling inputs write through immediately (same pattern as the ctx
    // dropdown and the toggles above): no matter which path leaves the
    // sub-page, the typed value is already on the model's detail state.
    // The exit hook (_applyDetail) only re-reads for range validation.
    const bindSampling = (id: string, key: "temperature" | "top_p" | "top_k") => {
      modelView.querySelector(`#${id}`)?.addEventListener("input", () => {
        const n = _detailNum(modelView, `#${id}`);
        detail[key] = key === "top_k" && n !== undefined ? Math.round(n) : n;
      });
    };
    bindSampling("prov-m-temperature", "temperature");
    bindSampling("prov-m-top-p", "top_p");
    bindSampling("prov-m-top-k", "top_k");
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: modelView });
    }
    mainView.style.display = "none";
    modelView.style.display = "";
    if (titleEl) titleEl.textContent = modelName ? `Model : ${modelName}` : "Model";
    if (panelBack) panelBack.style.display = "";
    // Hide the footer on the sub-page: Cancel/Confirm are whole-provider
    // operations and live on the main page only (see goBackToMain).
    if (footerEl) footerEl.style.display = "none";
    curDetail = detail;
    inDetail = true;
  };

  // Capture-phase routing while the sub-page is open: the top-bar back
  // arrow means "back to the model list" (syncing the sub-page inputs into
  // the row's detail state first) and must not trigger the editor-level
  // close handler that shares the same button.
  overlay.addEventListener("click", (e: Event) => {
    if (!inDetail) return;
    const target = e.target as HTMLElement;
    const back = target.closest(".panel-editor-back");
    if (back) {
      e.stopPropagation();
      e.preventDefault();
      if (curDetail && _applyDetail(curDetail)) goBackToMain();
    }
  }, true);

  const _wireApiKeyLink = () => {
    const apiKeyLink = overlay.querySelector(".model-get-apikey-link") as HTMLAnchorElement | null;
    if (!apiKeyLink) return;
    const p = this._findProvider((overlay.querySelector("#prov-backend-hidden") as HTMLInputElement)?.value);
    apiKeyLink.href = p?.docs || "#";
    apiKeyLink.style.display = p?.docs ? "" : "none";
    apiKeyLink.onclick = (e) => {
      e.preventDefault();
      const url = apiKeyLink.href;
      if (!url || url === "#") return;
      openRoutedLink(url);
    };
  };
  _wireApiKeyLink();

  this.bindDropdown("prov-backend", (v: string) => {
    const hidden = overlay.querySelector("#prov-backend-hidden") as HTMLInputElement;
    if (hidden) hidden.value = v;
    _wireApiKeyLink();
    // Custom providers (OpenAI-Compatible) reveal the user-defined name
    // field; built-in ones hide it (their identity is the catalog label).
    const nameRow = overlay.querySelector("#prov-name-row") as HTMLElement | null;
    if (nameRow) nameRow.style.display = v === "openai_compatible" ? "" : "none";
    // Switching providers prefills the official endpoint, but a manually
    // edited URL always wins (same rule as the MCP dialog).
    const urlEl = overlay.querySelector("#prov-url") as HTMLInputElement;
    const p = this._findProvider(v);
    if (urlEl && !urlEl.dataset.userModified) urlEl.value = p?.base_url || "";
  });
  overlay.querySelector("#prov-url")?.addEventListener("input", () => {
    const el = overlay.querySelector("#prov-url") as HTMLInputElement;
    if (el) el.dataset.userModified = "true";
  });

  const modelList = overlay.querySelector("#prov-model-list") as HTMLElement | null;
  overlay.querySelector("#prov-add-model")?.addEventListener("click", () => {
    if (!modelList) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = makeModelRow();
    const row = tmp.firstElementChild as HTMLElement | null;
    if (!row) return;
    modelList.appendChild(row);
    // Brand-new rows start with default per-model detail state.
    (row as any)._detail = _defaultModelDetail();
    bindRowNameSync(row);
    row.querySelector<HTMLInputElement>(".prov-m-id")?.focus();
    // Newly inserted nodes need their lucide icons created, otherwise the
    // remove button renders as an empty shell.
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: row });
    }
  });

  // ── Fetch latest models from the provider ───────────────────────────
  // Probes the endpoint with the credentials currently in the form
  // (`fetch_models` → `models_fetched`, throw-away backend, nothing
  // persisted) and opens a checkbox picker; confirmed picks are appended
  // as normal model rows.  Ids already present in the list are disabled
  // in the picker so a re-fetch never creates duplicates.
  const collectHeaders = (): Record<string, string> => {
    const out: Record<string, string> = {};
    (overlay.querySelectorAll(".prov-header-row") as NodeListOf<HTMLElement>).forEach((r) => {
      const k = (r.querySelector(".prov-h-key") as HTMLInputElement)?.value.trim() || "";
      const v = (r.querySelector(".prov-h-value") as HTMLInputElement)?.value.trim() || "";
      if (k) out[k] = v;
    });
    return out;
  };
  // Sync the display name with the model ID for freshly created rows:
  // while the name field is still empty it mirrors the ID, and a manual
  // name entry always wins over the mirror.
  const bindRowNameSync = (row: HTMLElement): void => {
    const idInput = row.querySelector<HTMLInputElement>(".prov-m-id");
    const nameInput = row.querySelector<HTMLInputElement>(".prov-m-name");
    if (!idInput || !nameInput) return;
    const sync = () => {
      if (!nameInput.value.trim()) nameInput.value = idInput.value;
    };
    idInput.addEventListener("input", sync);
  };

  const appendModelRow = (modelId: string): void => {
    if (!modelList) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = makeModelRow();
    const row = tmp.firstElementChild as HTMLElement | null;
    if (!row) return;
    const idInput = row.querySelector<HTMLInputElement>(".prov-m-id");
    if (idInput) idInput.value = modelId;
    const nameInput = row.querySelector<HTMLInputElement>(".prov-m-name");
    if (nameInput) nameInput.value = modelId;
    bindRowNameSync(row);
    modelList.appendChild(row);
    (row as any)._detail = _defaultModelDetail();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: row });
    }
  };
  overlay.querySelector("#prov-fetch-models")?.addEventListener("click", (e: Event) => {
    const btn = e.currentTarget as HTMLButtonElement;
    const backend = (overlay.querySelector("#prov-backend-hidden") as HTMLInputElement)?.value || initialBackend;
    const apiKey = (overlay.querySelector("#prov-apikey") as HTMLInputElement)?.value.trim() || "";
    const baseUrl = (overlay.querySelector("#prov-url") as HTMLInputElement)?.value.trim() || "";
    const catalogEntry = this._findProvider(backend);
    const needsKey = catalogEntry ? !["none", "aws_iam"].includes(catalogEntry.auth) : true;
    if (needsKey && !apiKey) {
      showToast(t("common.pleaseFillRequired"), t("settings.enterApiKey"), "error", "Settings");
      return;
    }
    if (!baseUrl) {
      showToast(t("common.pleaseFillRequired"), t("settings.baseUrlPlaceholder"), "error", "Settings");
      return;
    }
    void withLoading(btn, async () => {
      send({
        type: "fetch_models", backend_type: backend, api_key: apiKey,
        base_url: baseUrl, headers: collectHeaders(),
      } as any);
      let ids: string[] = [];
      try {
        ids = await waitForModelsFetched();
      } catch (err) {
        showToast(t("settings.fetchModelsFailed"), String(err || ""), "error", "Settings");
        return;
      }
      // Ids already configured in the dialog are skipped: they show as
      // disabled "already added" entries so the picker reflects reality.
      const presentIds = new Set(
        Array.from(overlay.querySelectorAll(".prov-model-row .prov-m-id") as NodeListOf<HTMLInputElement>)
          .map((i) => i.value.trim().toLowerCase())
          .filter(Boolean),
      );
      const seen = new Set<string>();
      const items: Array<{ id: string; added: boolean }> = [];
      for (const raw of ids) {
        const id = String(raw || "").trim();
        if (!id) continue;
        const key = id.toLowerCase();
        if (seen.has(key)) continue;
        seen.add(key);
        items.push({ id, added: presentIds.has(key) });
      }
      const contentEl = document.createElement("div");
      contentEl.className = "prov-fetch-wrap";
      if (items.length === 0) {
        // Nothing usable came back — show the app's standard empty state
        // instead of a blank list.
        contentEl.innerHTML = `
          <div class="si-empty-center prov-fetch-empty">
            ${lucideIcon("inbox", "lucide", "width:30px;height:30px;color:var(--text-muted);opacity:0.4;")}
            <span class="si-empty-title">${t("settings.fetchModelsEmpty")}</span>
          </div>`;
      } else {
        contentEl.innerHTML = `
          <div class="prov-fetch-list">
            ${items.map((it) => `
              <label class="prov-fetch-item${it.added ? " prov-fetch-item--added" : ""}">
                <input type="checkbox" class="prov-fetch-check" value="${this.esc(it.id)}" ${it.added ? "disabled" : "checked"} />
                <span class="prov-fetch-id">${this.esc(it.id)}</span>
                ${it.added ? `<span class="prov-fetch-badge">${t("settings.fetchModelsAlreadyAdded")}</span>` : ""}
              </label>
            `).join("")}
          </div>`;
      }
      // Stacked on top of the open provider dialog via the Dialog queue
      // (a second `_showFormDialog` would replace the provider editor for
      // this panel — panel editors are one-per-panel).
      // Inline SVGs (not lucide placeholders): lucide's createIcons replaces
      // the <i> node after mount and the icon can be lost when the dialog
      // is re-queued/toggled — static SVG always renders.
      const SEARCH_SVG = '<svg class="lucide" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>';
      const CLOSE_SVG = '<svg class="lucide" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';
      const titleSearch = document.createElement("div");
      titleSearch.className = "prov-fetch-titlesearch";
      titleSearch.innerHTML = `
        <div class="market-search prov-fetch-search">
          <input type="text" class="market-search-input" placeholder="${t("settings.fetchModelsSearchPlaceholder")}" autocomplete="off" />
        </div>
        <button type="button" class="btn-icon prov-fetch-search-btn" data-tooltip="${t("settings.fetchModelsSearchPlaceholder")}">
          ${SEARCH_SVG}
        </button>`;
      const searchInput = titleSearch.querySelector("input.market-search-input") as HTMLInputElement | null;
      const searchToggle = titleSearch.querySelector(".prov-fetch-search-btn") as HTMLButtonElement | null;
      const setSearchOpen = (open: boolean): void => {
        titleSearch.classList.toggle("open", open);
        if (searchToggle) searchToggle.innerHTML = open ? CLOSE_SVG : SEARCH_SVG;
        if (open) searchInput?.focus();
        else if (searchInput) {
          searchInput.value = "";
          searchInput.dispatchEvent(new Event("input"));
        }
      };
      if (searchToggle && searchInput) {
        searchToggle.addEventListener("click", () => {
          setSearchOpen(!titleSearch.classList.contains("open"));
        });
        searchInput.addEventListener("input", () => {
          const q = searchInput.value.trim().toLowerCase();
          contentEl.querySelectorAll(".prov-fetch-item").forEach((el: Element) => {
            const id = (el.querySelector(".prov-fetch-id") as HTMLElement)?.textContent?.toLowerCase() || "";
            (el as HTMLElement).style.display = !q || id.includes(q) ? "" : "none";
          });
        });
        searchInput.addEventListener("keydown", (e: KeyboardEvent) => {
          if (e.key === "Escape") {
            e.stopPropagation();
            setSearchOpen(false);
            searchToggle.focus();
          }
        });
      }
      const commit = (close: () => void) => {
        const checked = Array.from(contentEl.querySelectorAll(".prov-fetch-check") as NodeListOf<HTMLInputElement>)
          .filter((c) => c.checked && !c.disabled)
          .map((c) => c.value);
        if (checked.length === 0) {
          showToast(t("settings.fetchModelsNoneSelected"), "", "error", "Settings");
          return;
        }
        for (const id of checked) appendModelRow(id);
        close();
      };
      const buttons: Array<{ label: string; primary?: boolean; onClick: (close: () => void) => void }> = [
        { label: t("common.cancel"), onClick: (close) => close() },
      ];
      if (items.length > 0) {
        buttons.push({ label: t("settings.fetchModelsConfirm"), primary: true, onClick: commit });
      }
      void Dialog.showCustomDialog(t("settings.fetchModelsTitle"), contentEl, buttons,
        { scope: "panel", titleExtra: items.length > 0 ? titleSearch : undefined });
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: contentEl });
      }
    });
  });

  // ── Drag-to-reorder the model rows ──────────────────────────────────
  // Shared sortable-list binding: the grip starts the drag, the insertion
  // marker tracks the half-row slot, and the DOM order is read back at save
  // time, so nothing is sent here.
  if (modelList) {
    runListReorder(modelList, {
      itemSelector: ".prov-model-row",
      handleSelector: ".prov-model-drag",
      dragKind: "row",
      mode: "dom",
    });
  }
  modelList?.addEventListener("click", (e) => {
    const det = (e.target as HTMLElement).closest(".prov-model-detail");
    if (det) {
      const row = det.closest(".prov-model-row") as HTMLElement | null;
      if (row) openModelDetail(row);
      return;
    }
    const del = (e.target as HTMLElement).closest(".prov-model-remove");
    if (del) { (del.closest(".prov-model-row") as HTMLElement | null)?.remove(); }
  });

  const headerList = overlay.querySelector("#prov-header-list") as HTMLElement | null;
  overlay.querySelector("#prov-add-header")?.addEventListener("click", () => {
    if (!headerList) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = headerRowHtml();
    const row = tmp.firstElementChild as HTMLElement | null;
    if (!row) return;
    headerList.appendChild(row);
    row.querySelector<HTMLInputElement>(".prov-h-key")?.focus();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: row });
    }
  });
  headerList?.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest(".mcp-env-remove");
    if (btn) (btn.closest(".prov-header-row") as HTMLElement | null)?.remove();
  });

  // One save routine, two entry points: "Save & Test" probes every model
  // against the live endpoint first; "Save Only" persists immediately and
  // keeps each model's last known capabilities.  The footer's confirm button
  // is Save & Test; the extra Save Only button sits beside it.
  const saveProvider = async (runTests: boolean, btn: HTMLButtonElement) => {
    try {
      // Inside the model sub-page the footer is hidden, so this guard is a
      // safety net only: apply the sub-page inputs and go back to the list.
      if (inDetail && curDetail) {
        if (_applyDetail(curDetail)) goBackToMain();
        return;
      }
      const backend = (overlay.querySelector("#prov-backend-hidden") as HTMLInputElement)?.value || initialBackend;
      const apiKey = (overlay.querySelector("#prov-apikey") as HTMLInputElement)?.value.trim();
      const baseUrl = (overlay.querySelector("#prov-url") as HTMLInputElement)?.value.trim();
      const catalogEntry = this._findProvider(backend);
      // Local / IAM-style providers do not take a static API key.
      const needsKey = catalogEntry ? !["none", "aws_iam"].includes(catalogEntry.auth) : true;
      if (needsKey && !apiKey) {
        showToast(t("common.pleaseFillRequired"), t("settings.enterApiKey"), "error", "Settings");
        return;
      }
      // Base URL is mandatory for every provider that talks HTTP; only the
      // local transformers backend (no endpoint) and Bedrock (region-based)
      // are exempt.
      const needsUrl = backend !== "local" && !(catalogEntry && catalogEntry.auth === "aws_iam");
      if (needsUrl && !baseUrl) {
        showToast(t("common.pleaseFillRequired"), t("settings.baseUrlPlaceholder"), "error", "Settings");
        return;
      }

      // Provider names share one namespace: built-in providers are identified
      // by their official catalog label (each can be configured once), custom
      // ones by the user-defined name. A custom provider may not reuse any
      // existing name -- e.g. "DeepSeek" is refused while the built-in
      // DeepSeek provider is configured.
      const providerName = backend === "openai_compatible"
        ? ((overlay.querySelector("#prov-name") as HTMLInputElement)?.value.trim() || "")
        : "";
      if (backend === "openai_compatible" && !providerName) {
        showToast(t("common.pleaseFillRequired"), t("settings.providerNamePlaceholder"), "error", "Settings");
        return;
      }
      const resolvedName = backend === "openai_compatible"
        ? providerName
        : this._providerLabel(backend);
      const duplicate = (getState().providers || []).some((p, i) => {
        if (isEdit && i === editIdx) return false;
        const other = p.backend_type === "openai_compatible"
          ? (p.name || "").trim()
          : this._providerLabel(p.backend_type);
        return !!other && other.toLowerCase() === resolvedName.toLowerCase();
      });
      if (duplicate) {
        showToast(t("settings.providerNameDuplicate", { name: resolvedName }), "", "error", "Settings");
        return;
      }

      // Collect model rows; every row needs at least a model ID.  Capabilities
      // and sampling come from each row's per-model detail state (sub-page).
      const rows: Array<{ model_id: string; name: string; enabled: boolean; detail: ProvModelDetail }> = [];
      let rowMissing = false;
      overlay.querySelectorAll(".prov-model-row").forEach((row: Element) => {
        const modelId = (row.querySelector(".prov-m-id") as HTMLInputElement)?.value?.trim() || "";
        if (!modelId) { rowMissing = true; return; }
        rows.push({
          model_id: modelId,
          name: (row.querySelector(".prov-m-name") as HTMLInputElement)?.value?.trim() || "",
          enabled: (row.querySelector(".prov-m-enabled") as HTMLInputElement | null)?.checked !== false,
          detail: rowDetail(row),
        });
      });
      if (rowMissing) {
        showToast(t("common.pleaseFillRequired"), "", "error", "Settings");
        return;
      }
      // At least one model must be configured (the section is required).
      if (rows.length === 0) {
        showToast(t("common.pleaseFillRequired"), "", "error", "Settings");
        return;
      }

      // Collect custom headers. A row without a key is dropped -- an empty
      // key cannot address anything, so it is not written to the config. An
      // empty value is kept as-is: a header that exists but carries no body
      // is a valid, meaningful entry.
      const headers: Record<string, string> = {};
      headerList?.querySelectorAll(".prov-header-row").forEach((row) => {
        const k = (row.querySelector(".prov-h-key") as HTMLInputElement)?.value?.trim();
        const v = (row.querySelector(".prov-h-value") as HTMLInputElement)?.value || "";
        if (k) headers[k] = v;
      });

      const prevActiveId = getState().modelConfigs[getState().activeModelIndex]?.model_id || "";
      const validatedModels: import("../core/types.js").ProviderModelMeta[] = [];
      const failures: string[] = [];
      // Last known probe results per model id: "Save Only" falls back to them
      // (then to unknown) so a model keeps its verified capabilities without
      // re-probing the endpoint.
      const prevMetaById = new Map<string, import("../core/types.js").ProviderModelMeta>();
      (existing?.models || []).forEach((m) => { if (m.model_id) prevMetaById.set(m.model_id, m); });
      // Correlation ids for probe responses: model ids repeat across
      // providers, so every in-flight validate_model gets its own unique
      // request_id and the response is routed by it, not by model_id.
      let validationSeq = 0;
      // One loop for both buttons.  Save & Test runs the full live probe;
      // Save Only sends the same request with ``save_only`` so the backend
      // refreshes exactly the context window and (when the thinking toggle is
      // on) the reasoning levels -- no multimodal or other capability probe.
      // On Save & Test, rows whose persisted validation digest still matches
      // are reused without a network call, so adding one model to a validated
      // provider re-probes only that row.
      await withLoading(btn, async () => {
        const pending: {
          row: typeof rows[number];
          cacheKey: string;
          prev?: import("../core/types.js").ProviderModelMeta;
          promise: Promise<any>;
        }[] = [];
        for (const r of rows) {
          const signature = _validationSignature(backend, baseUrl, apiKey || "", headers, r.model_id, r.name);
          // Capability toggles are per-model now, so they participate in
          // the cache key alongside the row identity.
          const cacheKey = _validationCacheKey(signature, r.detail.multimodal, r.detail.thinking, tokensDefault);
          const stamp = _validationStamp(cacheKey, apiKey || "");
          const prev = prevMetaById.get(r.model_id);
          if (runTests) {
            const cached = _cacheGet(cacheKey);
            if (cached !== null) {
              r.detail.validated_key = stamp;
              const built = _buildValidatedModel(r, cached, tokensDefault);
              r.detail.multimodal_support = built.multimodal_support;
              validatedModels.push(built);
              continue;
            }
            if (prev && prev.validated_key === stamp) {
              // Validated for exactly this config in an earlier validation --
              // reuse the stored probe results, no network call.
              r.detail.validated_key = stamp;
              const built = _buildValidatedModel(r, _metaProbeResult(prev), tokensDefault);
              r.detail.multimodal_support = built.multimodal_support;
              validatedModels.push(built);
              continue;
            }
          }
          const requestId = `${r.model_id}#${++validationSeq}-${Date.now()}`;
          send({
            type: "validate_model", backend_type: backend, api_key: apiKey || "",
            base_url: baseUrl, model_id: r.model_id,
            ...(tokensDefault > 0 ? { max_tokens: tokensDefault } : {}),
            name: r.name,
            // Save Only never probes multimodal; Save & Test does so only for
            // rows whose per-model toggle is enabled.
            multimodal: runTests && r.detail.multimodal,
            probe_reasoning: r.detail.thinking,
            save_only: !runTests,
            headers: Object.keys(headers).length > 0 ? headers : undefined,
            // Sampling overrides ride along so the probe hits the relay
            // with the exact config the model will run with.
            temperature: r.detail.temperature, top_p: r.detail.top_p, top_k: r.detail.top_k,
            request_id: requestId,
          } as any);
          pending.push({ row: r, cacheKey, prev, promise: waitForModelValidation(r.model_id, requestId) });
        }
        // Await every outstanding probe concurrently; results are re-sorted
        // back into row order so provider.models keeps its UI order.
        const outcomes = await Promise.all(
          pending.map(async ({ row, cacheKey, prev, promise }) => {
            try {
              const result = await promise;
              return { row, cacheKey, prev, result, error: "" };
            } catch (e: any) {
              return { row, cacheKey, prev, result: null, error: `${row.model_id}: ${t("common.connectionFailed")}${e ? `: ${e}` : ""}` };
            }
          })
        );
        for (const o of outcomes) {
          const stamp = _validationStamp(o.cacheKey, apiKey || "");
          if (o.result) {
            if (runTests) {
              _cachePut(o.cacheKey, o.result);
              o.row.detail.validated_key = stamp;
            } else {
              // Save Only does not run the full probe, so it only keeps a
              // validation stamp that was already earned for this exact config.
              o.row.detail.validated_key = o.prev && o.prev.validated_key === stamp ? stamp : "";
            }
            const result = runTests
              ? o.result
              : _mergeSaveOnlyResult(o.result, o.prev, !!o.prev && o.prev.validated_key === stamp);
            const built = _buildValidatedModel(o.row, result, tokensDefault);
            o.row.detail.multimodal_support = built.multimodal_support;
            validatedModels.push(built);
          } else if (runTests) {
            o.row.detail.validated_key = "";
            failures.push(o.error);
          } else {
            // Save Only must still persist even when the reasoning probe
            // fails: fall back to the row's recorded probe payload.
            const fallback = o.prev ? _metaProbeResult(o.prev) : { multimodal_support: "unknown" as const };
            const built = _buildValidatedModel(o.row, fallback, tokensDefault);
            o.row.detail.multimodal_support = built.multimodal_support;
            validatedModels.push(built);
          }
        }
      });
      if (failures.length > 0) {
        showToast(failures.join("\n"), "", "error", "Settings");
        return;
      }

      // Sampling overrides live on each model now (sub-page); the provider
      // keeps only credentials + headers.
      const newProvider: import("../core/types.js").ProviderConfigMeta = {
        backend_type: backend,
        ...(providerName ? { name: providerName } : {}),
        api_key: apiKey || "", base_url: baseUrl || "",
        ...(Object.keys(headers).length > 0 ? { headers } : {}),
        // Preserve the provider's master switch across an edit: saving the
        // provider must never silently switch a disabled provider back on.
        enabled: existing ? existing.enabled !== false : true,
        models: validatedModels,
      };
      const current = [...(getState().providers || [])];
      if (isEdit && editIdx! < current.length) current[editIdx!] = newProvider;
      else current.push(newProvider);

      // Keep the active flat index pointing at the same model when possible;
      // otherwise fall back to the saved provider's first model.
      let offset = 0;
      for (let i = 0; i < (isEdit ? editIdx! : current.length - 1); i++) offset += current[i]?.models?.length || 0;
      let activeIdx = -1;
      if (prevActiveId) {
        let n = 0;
        for (const p of current) {
          const j = (p.models || []).findIndex(m => m.model_id === prevActiveId);
          if (j >= 0) { activeIdx = n + j; break; }
          n += p.models?.length || 0;
        }
      }
      if (activeIdx < 0) activeIdx = validatedModels.length > 0 ? offset : 0;

      setProviders(current);
      send({ type: "update_providers", providers: current, active_model_index: activeIdx });
      this.renderModel();
      close();
    } catch (err) {
      // A throw anywhere above (unexpected saved metadata, DOM drift, a
      // backend reply that never arrived) would otherwise reject the click
      // handler silently: the dialog would just sit there and nothing would
      // be saved.  Surface it so the save-only action can never fail without
      // telling the user why.
      console.error("[saveProvider]", err);
      showToast(t("settings.error"), String((err as Error)?.message || err || ""), "error", "Settings");
    }
  };

  okBtn.addEventListener("click", () => { void saveProvider(true, okBtn); });
  saveOnlyBtn.addEventListener("click", () => { void saveProvider(false, saveOnlyBtn); });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: overlay });
  }
}
