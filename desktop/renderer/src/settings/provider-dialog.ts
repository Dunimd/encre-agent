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
 * (context window, sampling), the provider-level model-capabilities sub-page,
 * and the Save & Test / Save Only paths. Saves are incremental: unchanged
 * configured items reuse their stored data while only changed items are
 * live-probed.
 *
 * Every function takes the settings panel as `this` and uses its helpers for
 * escaping, dropdowns, dialogs and panel repaints.
 */
import { getState, setProviders, showToast, openRoutedLink } from "../core/state.js";
import { isCustomProviderBackend } from "../core/types.js";
import { send } from "../core/ws.js";
import { waitForModelValidation, waitForModelsFetched } from "../core/stream.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { iconButton } from "../ui/icon-button.js";
import type { DropdownOption } from "../ui/dropdown.js";
import { runListReorder } from "../ui/drag.js";
import { createFetchPicker } from "../ui/fetch-picker.js";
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
  { v: 128000, label: "128K" },
  { v: 200000, label: "200K" },
  { v: 262144, label: "256K" },
  { v: 400000, label: "400K" },
  { v: 524288, label: "512K" },
  { v: 1048576, label: "1M" },
  { v: 2097152, label: "2M" },
  { v: 10000000, label: "10M" },
];

/**
 * Build the context-window dropdown options for a stored value.
 *
 * Auto always stays first; an unlisted value is inserted below it. A value
 * matching a preset exactly uses that preset, so backend default 128000 and
 * the 128K preset are one and the same option.
 */
function _contextWindowSelect(current: number): { options: DropdownOption[]; value: string } {
  const options: DropdownOption[] = CTX_PRESETS.map((p) => ({ id: String(p.v), label: p.label }));
  // Older builds stored the 128K fallback as 131072; fold it into the single
  // canonical 128K preset.
  const value = current > 0 ? (current === 131072 ? 128000 : current) : 0;
  const exact = CTX_PRESETS.find((p) => p.v === value);
  if (exact) return { options, value: String(exact.v) };
  const label = `${Math.round(value / 1000)}K`;
  const sameLabel = CTX_PRESETS.find((p) => p.label === label);
  if (sameLabel) return { options, value: String(sameLabel.v) };
  return {
    options: [options[0], { id: String(value), label }, ...options.slice(1)],
    value: String(value),
  };
}

// Fallback window persisted when a probe resolves no context window at all.
// A row that runs unvalidated against an unbounded window never triggers
// compaction, so 128K is the safe default instead of "unknown".
const DEFAULT_CONTEXT_WINDOW = 128000;

// User-facing capability catalogue shown inside the per-model capability
// sub-page. Internal protocol nodes (chat / models / responses / batches /
// fine-tuning / realtime) are intentionally not listed: only product
// capabilities the user can actually choose to use are selectable.
type CapabilityNodeDef = { id: string; labelKey: string };
type CapabilityGroupDef = { id: string; titleKey: string; hintKey: string; items: CapabilityNodeDef[] };

const CAPABILITY_GROUPS: CapabilityGroupDef[] = [
  {
    id: "input",
    titleKey: "settings.capabilityGroupInput",
    hintKey: "settings.capabilityGroupInputHint",
    items: [
      { id: "multimodal_input", labelKey: "settings.capabilityVision" },
      { id: "images_generation", labelKey: "settings.capabilityImageGeneration" },
      { id: "images_edit", labelKey: "settings.capabilityImageEdit" },
      { id: "images_variation", labelKey: "settings.capabilityImageVariation" },
      { id: "video_generation", labelKey: "settings.capabilityVideoGeneration" },
    ],
  },
  {
    id: "audio",
    titleKey: "settings.capabilityGroupAudio",
    hintKey: "settings.capabilityGroupAudioHint",
    items: [
      { id: "audio_transcription", labelKey: "settings.capabilityAudioTranscription" },
      { id: "audio_translation", labelKey: "settings.capabilityAudioTranslation" },
      { id: "text_to_speech", labelKey: "settings.capabilityTextToSpeech" },
    ],
  },
  {
    id: "retrieval",
    titleKey: "settings.capabilityGroupRetrieval",
    hintKey: "settings.capabilityGroupRetrievalHint",
    items: [
      { id: "embeddings", labelKey: "settings.capabilityEmbeddings" },
      { id: "moderation", labelKey: "settings.capabilityModeration" },
      { id: "rerank", labelKey: "settings.capabilityRerank" },
    ],
  },
  {
    id: "data",
    titleKey: "settings.capabilityGroupData",
    hintKey: "settings.capabilityGroupDataHint",
    items: [
      { id: "files", labelKey: "settings.capabilityFiles" },
      { id: "decisions", labelKey: "settings.capabilityDecisions" },
    ],
  },
];

const CAPABILITY_ORDER: string[] = CAPABILITY_GROUPS.flatMap((group) => group.items.map((item) => item.id));
const SELECTABLE_CAPABILITY_IDS = new Set(CAPABILITY_ORDER);
// Per-model media verdicts derived by probing the image node once. They are
// stored beside the selectable nodes so each model keeps its own input
// surface; the provider checklist still unions only selectable nodes.
const MULTIMODAL_MEDIA_NODES: readonly string[] = [
  "multimodal_input_pdf",
  "multimodal_input_audio",
  "multimodal_input_video",
];
function _storedCapabilityNodes(selectedNodes: readonly string[]): string[] {
  if (!selectedNodes.includes("multimodal_input")) return [...selectedNodes];
  return [...selectedNodes, ...MULTIMODAL_MEDIA_NODES];
}
function _isStoredCapabilityNode(node: string): boolean {
  return SELECTABLE_CAPABILITY_IDS.has(node) || MULTIMODAL_MEDIA_NODES.includes(node);
}

/** Selected capability nodes in stable catalogue order. */
function _selectedCapabilityNodes(capabilities: Record<string, string>): string[] {
  return CAPABILITY_ORDER.filter((node) => capabilities[node] === "supported");
}

/** Capability verdicts for the given nodes from one model payload. */
function _selectedVerdicts(result: any, nodes: string[]): Record<string, string> {
  const verdicts: Record<string, string> = {};
  for (const node of nodes) {
    let verdict = result?.capabilities?.[node];
    if (node === "multimodal_input" && verdict === undefined) verdict = result?.multimodal_support;
    if (verdict === "supported" || verdict === "unsupported") verdicts[node] = verdict;
  }
  return verdicts;
}

// Provider saves are incremental: unchanged configured items keep their
// stored data, while only changed capabilities/models are live-probed.  The
// digest below records the full validation state of a model in
// ModelConfig.validated_key so a Save Only edit cannot look fully validated
// after changing wire-relevant or probe-relevant settings.
function _validationSignature(
  backend: string,
  baseUrl: string,
  headers: Record<string, string>,
  protocol: string,
  capabilityNodes: string[],
  tokensDefault: number,
  detail: ProvModelDetail,
  modelId: string,
  name: string,
): string {
  return JSON.stringify([
    backend,
    baseUrl,
    Object.keys(headers).sort().map((k) => [k, headers[k]]),
    protocol,
    capabilityNodes,
    tokensDefault,
    modelId,
    name,
    detail.thinking,
    detail.level || "",
    detail.temperature ?? null,
    detail.top_p ?? null,
    detail.top_k ?? null,
  ]);
}

function _validationStamp(signature: string, apiKey: string): string {
  const input = `${signature}\u0000${apiKey}`;
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < input.length; i++) {
    const ch = input.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return `v6:${(4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36)}`;
}

/** Per-model detail state edited inside the model sub-page. Every field is
 * scoped to one model row: same provider, different models may differ. */
type ProvModelDetail = {
  context_window: number;
  /** True once the user explicitly picked a window in the sub-page; an
   * untouched stored value is only a previous probe and must be refreshable. */
  context_window_manual?: boolean;
  level: string;
  thinking: boolean;
  temperature?: number;
  top_p?: number;
  top_k?: number;
  /** Digest of the validation probe this row passed (empty = unvalidated). */
  validated_key?: string;
};

/** Provenance payload returned by the backend's ``validate_model`` probe. */
type ProbeResult = {
  multimodal_support?: "supported" | "unsupported" | "unknown";
  reasoning_levels?: string[];
  capabilities?: Record<string, string>;
  context_window?: number;
};

function _defaultModelDetail(): ProvModelDetail {
  return { context_window: 0, level: "", thinking: true };
}

/** Build a probe-shaped result from a saved model row. */
function _metaProbeResult(m: import("../core/types.js").ProviderModelMeta): ProbeResult {
  // Preserve this model's own stored capability verdicts; untouched rows must
  // not lose their declaration when another row/item is saved incrementally.
  const capabilities: Record<string, string> = {};
  for (const [node, verdict] of Object.entries(m.capabilities || {})) {
    if (_isStoredCapabilityNode(node) && (verdict === "supported" || verdict === "unsupported")) {
      capabilities[node] = verdict;
    }
  }
  if (m.thinking_config?.selectable) capabilities.reasoning = "supported";
  return {
    multimodal_support: m.multimodal_support,
    reasoning_levels: Array.isArray(m.reasoning_levels) ? m.reasoning_levels : [],
    capabilities,
    context_window: m.context_window,
  };
}

function _buildValidatedModel(r: { model_id: string; name: string; enabled: boolean; detail: ProvModelDetail }, result: any, tokensDefault: number): import("../core/types.js").ProviderModelMeta {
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
  const manualWindow = r.detail.context_window_manual && r.detail.context_window > 0;
  const contextWindow = manualWindow
    ? r.detail.context_window
    : probedWindow > 0 ? probedWindow
      : r.detail.context_window > 0 ? r.detail.context_window : DEFAULT_CONTEXT_WINDOW;
  const modelCapabilities = _selectedVerdicts(
    result,
    _storedCapabilityNodes(CAPABILITY_ORDER),
  );
  const visionVerdict = modelCapabilities.multimodal_input;
  return {
    name: r.name || r.model_id,
    model_id: r.model_id,
    // Per-turn output budget is only written when explicitly resolved; the
    // catalog ships no per-provider default.
    ...(tokensDefault > 0 ? { max_tokens: tokensDefault } : {}),
    context_window: contextWindow,
    enabled: r.enabled,
    // Vision state comes from this model's own verdict map, not the provider
    // summary: sibling models under one provider can differ.
    multimodal: visionVerdict === "supported",
    multimodal_support: visionVerdict === "supported"
      ? "supported"
      : visionVerdict === "unsupported" ? "unsupported" : "unknown",
    capabilities: modelCapabilities,
    reasoning_levels: Array.isArray(result?.reasoning_levels) ? result.reasoning_levels : [],
    thinking_config: thinkingOn
      ? { type: "enabled" as const, enabled: true, level: r.detail.level, selectable: true }
      : { type: "disabled" as const, enabled: false, level: "", selectable: false },
    ...(r.detail.temperature !== undefined ? { temperature: r.detail.temperature } : {}),
    ...(r.detail.top_p !== undefined ? { top_p: r.detail.top_p } : {}),
    ...(r.detail.top_k !== undefined ? { top_k: Math.round(r.detail.top_k) } : {}),
    ...(r.detail.validated_key ? { validated_key: r.detail.validated_key } : {}),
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
  const officialBaseUrl = catalogProvider?.base_url || "";
  const storedBaseUrl = existing?.base_url?.trim() || "";
  // Legacy saves could carry another provider's endpoint (e.g. DeepSeek's URL
  // stuck on every newly created provider). Built-in providers whose stored
  // URL is another catalog default are repaired to their own official URL;
  // genuine user mirrors that match no catalog default are preserved.
  const inheritedOtherBaseUrl = !!storedBaseUrl
    && !isCustomProviderBackend(initialBackend)
    && storedBaseUrl !== officialBaseUrl
    && catalogProviders.some(p => p.id !== initialBackend && p.base_url === storedBaseUrl);
  const initialBaseUrl = inheritedOtherBaseUrl ? officialBaseUrl : (storedBaseUrl || officialBaseUrl);
  const tokensDefault = this._maxTokensDefault(initialBackend);
  const initialSupportsProtocols = !!catalogProvider?.supports_protocols;
  let providerProtocol = existing?.protocol
    || (initialSupportsProtocols ? (catalogProvider?.default_protocol || "openai-chat") : "");
  // Provider-level capability checklist: union of manually declared provider
  // capabilities and every model's supported declaration. A capability counts
  // for the provider when at least one configured model supports it.
  const initialProviderCapabilities: Record<string, string> = {};
  if (existing?.capabilities) {
    for (const [node, verdict] of Object.entries(existing.capabilities)) {
      if (SELECTABLE_CAPABILITY_IDS.has(node) && verdict === "supported") {
        initialProviderCapabilities[node] = "supported";
      }
    }
  }
  for (const m of existing?.models || []) {
    for (const [node, verdict] of Object.entries(m.capabilities || {})) {
      if (SELECTABLE_CAPABILITY_IDS.has(node) && verdict === "supported") {
        initialProviderCapabilities[node] = "supported";
      }
    }
    if (m.multimodal && m.multimodal_support === "supported" && !initialProviderCapabilities.multimodal_input) {
      initialProviderCapabilities.multimodal_input = "supported";
    }
  }
  let providerCapabilities: Record<string, string> = { ...initialProviderCapabilities };

  // Model rows: model ID + display name + detail entry (opens the
  // per-model sub-page) + delete + enable. Context window, capabilities
  // and sampling all live in the sub-page and are stored per model --
  // same provider, different models, independently recorded configs.
  const legacySampling = {
    temperature: existing?.temperature,
    top_p: existing?.top_p,
    top_k: existing?.top_k,
  };
  const detailFromMeta = (m?: import("../core/types.js").ProviderModelMeta): ProvModelDetail => {
    return {
      context_window: m?.context_window || 0,
      context_window_manual: false,
      level: m?.thinking_config?.level || "",
      thinking: m ? m.thinking_config?.selectable !== false : true,
      // Provider-level sampling stored on the provider itself seeds each model
      // so the per-model values survive the migration on first save.
      temperature: m?.temperature ?? legacySampling.temperature,
      top_p: m?.top_p ?? legacySampling.top_p,
      top_k: m?.top_k ?? legacySampling.top_k,
      validated_key: m?.validated_key || "",
    };
  };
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
      `, ` id="prov-name-row" style="${isCustomProviderBackend(initialBackend) ? "" : "display:none"}"`)}
      ${modelFormRow(`${modelFormLabel("prov-apikey")}
          <span class="model-form-required" id="prov-key-required">*</span>${t("settings.apiKey")}
          ${catalogProvider?.docs ? `<a href="${this.esc(catalogProvider.docs)}" class="model-get-apikey-link">${t("settings.getApiKey")}</a>` : ""}
        </label>
        <div class="model-form-input-wrap">
          <input type="password" id="prov-apikey" class="model-form-input model-form-input--reveal" placeholder="${t("settings.enterApiKey")}" value="${existing ? this.esc(existing.api_key) : ""}" autocomplete="off" />
          <button class="model-form-eye-btn" type="button" data-eye-target="prov-apikey" title="${t("settings.revealSecret")}"><i data-lucide="eye"></i></button>
        </div>
      `, ` id="prov-key-row"`)}
      ${modelFormRow(`<label class="model-form-label model-form-label--inline" for="prov-url">
          <span class="model-form-required">*</span>${t("settings.baseUrl")}
          ${modelFormHelpButton(t("settings.baseUrlHint"))}
        </label>
        <input type="text" id="prov-url" class="model-form-input" placeholder="${t("settings.baseUrlPlaceholder")}" value="${this.esc(initialBaseUrl)}" />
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
      <div class="prov-sec-row prov-cap-row" id="prov-capabilities-row" role="button" tabindex="0">
        <span class="prov-sec-label">${t("settings.modelCapabilities")}</span>
        <button type="button" class="btn-icon" id="prov-capabilities-open" data-tooltip="${t("settings.modelCapabilities")}">
          ${lucideIcon("chevron-right")}
        </button>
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
      <div id="prov-model-view" style="display:none"></div>
      <div id="prov-capabilities-view" style="display:none"></div>`;

  const { overlay, close, registerDirtyProbe } = this._showFormDialog(title, bodyHtml, true);
  const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
  const footerEl = overlay.querySelector(".dialog-footer") as HTMLElement | null;
  // Two intentionally different save paths: "Save & Test" runs the full live
  // validation and capability probes; "Save Only" only refreshes context
  // window / reasoning levels so a rate-limited endpoint can still be saved.
  okBtn.textContent = t("settings.saveAndTest");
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

  // ── Dialog sub-pages (workspace-settings style) ─────────────────────
  // Same dialog container, swapped views: the main provider form, the
  // per-model detail page (thinking / context window / sampling), and the
  // provider-level capabilities page (protocol + capability checklist).
  const mainView = overlay.querySelector("#prov-main-view") as HTMLElement;
  const modelView = overlay.querySelector("#prov-model-view") as HTMLElement;
  const capabilitiesView = overlay.querySelector("#prov-capabilities-view") as HTMLElement;
  const titleEl = (overlay.querySelector(".panel-editor-title-text") as HTMLElement | null)
    || (overlay.querySelector(".toast-title") as HTMLElement | null);
  const mainTitle = titleEl?.textContent || "";
  const panelBack = overlay.querySelector(".panel-editor-back") as HTMLElement | null;
  // The footer (Cancel / Confirm) belongs to the main page only: both
  // buttons always operate on the whole provider, never on a sub-page.
  let activeView: "main" | "model" | "capabilities" = "main";
  let curDetail: ProvModelDetail | null = null;
  let curModelTitle = "";

  const goBackToMain = () => {
    capabilitiesView.innerHTML = "";
    capabilitiesView.style.display = "none";
    modelView.innerHTML = "";
    modelView.style.display = "none";
    mainView.style.display = "";
    if (titleEl) titleEl.textContent = mainTitle;
    if (panelBack) panelBack.style.display = "none";
    if (footerEl) footerEl.style.display = "";
    curDetail = null;
    curModelTitle = "";
    activeView = "main";
  };

  // Sampling range checks run on the way out of the model sub-page so a typo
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

  // Provider-level capabilities sub-page: interface protocol (OpenAI-family
  // providers only) plus the product capability checklist shared by every
  // model under this provider.  Saving probes selected nodes per model and
  // keeps only those confirmed supported.
  const openCapabilitiesDetail = () => {
    const currentBackend = (overlay.querySelector("#prov-backend-hidden") as HTMLInputElement)?.value || initialBackend;
    const protocolProvider = this._findProvider(currentBackend);
    const supportsProtocols = !!protocolProvider?.supports_protocols;
    const defaultProtocol = protocolProvider?.default_protocol || "openai-chat";
    if (!supportsProtocols) providerProtocol = "";
    const protocolId = `prov-cap-protocol-${detailSeq++}`;
    const infoBtn = (hint: string) =>
      `<button type="button" class="model-form-help-btn cap-info-btn" data-tooltip="${hint}" tabindex="-1">${lucideIcon("info", "lucide lucide-sm")}</button>`;
    const protocolRow = supportsProtocols ? settingsItemRow(
      settingsItemInfo(t("settings.modelProtocol"), t("settings.modelProtocolHint")),
      `${settingsItemControl()}
        <div class="model-form-dropdown-row">
          ${this.renderDropdown(protocolId, [
            { id: "openai-chat", label: t("settings.protocolChat") },
            { id: "openai-responses", label: t("settings.protocolResponses") },
          ], providerProtocol || defaultProtocol, () => {})}
        </div>
      </div>`,
      ' id="prov-cap-protocol-row"',
    ) : "";
    // Mirrors the keyboard-shortcuts settings card: one card, muted uppercase
    // category labels with an info button, then full-width setting rows.
    const groupsHtml = CAPABILITY_GROUPS.map((group) => `
        <div class="shortcut-category-label cap-category-label">
          <span>${t(group.titleKey)}</span>
          ${infoBtn(t(group.hintKey))}
        </div>
        ${group.items.map((item) => settingsItemRow(
          settingsItemInfo(t(item.labelKey)),
          `<label class="toggle-switch">
            <input type="checkbox" class="prov-cap-toggle" data-cap-node="${item.id}" ${providerCapabilities[item.id] === "supported" ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>`,
        )).join("")}`).join("");
    capabilitiesView.innerHTML = `${settingsCard(' id="prov-capabilities-card"')}${protocolRow}${groupsHtml}</div>`;
    if (supportsProtocols) {
      this.bindDropdown(protocolId, (val: string) => {
        providerProtocol = val;
      });
    }
    capabilitiesView.querySelectorAll<HTMLInputElement>(".prov-cap-toggle").forEach((input) => {
      input.addEventListener("change", () => {
        const node = input.dataset.capNode || "";
        if (!node) return;
        if (input.checked) providerCapabilities[node] = "supported";
        else delete providerCapabilities[node];
      });
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: capabilitiesView });
    }
    mainView.style.display = "none";
    modelView.style.display = "none";
    capabilitiesView.style.display = "";
    if (titleEl) titleEl.textContent = t("settings.modelCapabilities");
    if (panelBack) panelBack.style.display = "";
    if (footerEl) footerEl.style.display = "none";
    activeView = "capabilities";
  };
  overlay.querySelector("#prov-capabilities-row")?.addEventListener("click", () => openCapabilitiesDetail());
  overlay.querySelector("#prov-capabilities-row")?.addEventListener("keydown", (e: Event) => {
    const key = (e as KeyboardEvent).key;
    if (key === "Enter" || key === " ") {
      e.preventDefault();
      openCapabilitiesDetail();
    }
  });

  let detailSeq = 0;
  const openModelDetail = (row: HTMLElement) => {
    const detail = rowDetail(row);
    const modelId = (row.querySelector(".prov-m-id") as HTMLInputElement)?.value?.trim() || "";
    const modelName = (row.querySelector(".prov-m-name") as HTMLInputElement)?.value?.trim() || modelId;
    const cw = detail.context_window || 0;
    const ctxSelect = _contextWindowSelect(cw);
    if (Number(ctxSelect.value) !== cw) detail.context_window = Number(ctxSelect.value);
    const ctxId = `prov-m-ctx-${detailSeq++}`;
    modelView.innerHTML = `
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
        ${settingsCard(' style="margin-bottom:var(--space-3)"')}
          ${settingsItemRow(settingsItemInfo(`${t("settings.contextWindow")}`, `${t("settings.contextWindowHint")}`), `
            ${settingsItemControl()}
              <div class="model-form-dropdown-row">
                ${this.renderDropdown(ctxId, ctxSelect.options, ctxSelect.value, () => {})}
              </div>
            </div>`)}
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
      detail.context_window_manual = true;
    });
    modelView.querySelector("#prov-m-thinking")?.addEventListener("change", (e) => {
      detail.thinking = (e.target as HTMLInputElement).checked;
    });
    // Sampling inputs write through immediately (same pattern as the ctx
    // dropdown above): no matter which path leaves the sub-page, the typed
    // value is already on the model's detail state.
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
    capabilitiesView.innerHTML = "";
    capabilitiesView.style.display = "none";
    modelView.style.display = "";
    curModelTitle = modelName ? `Model : ${modelName}` : "Model";
    if (titleEl) titleEl.textContent = curModelTitle;
    if (panelBack) panelBack.style.display = "";
    // Hide the footer on the sub-page: Cancel/Confirm are whole-provider
    // operations and live on the main page only (see goBackToMain).
    if (footerEl) footerEl.style.display = "none";
    curDetail = detail;
    activeView = "model";
  };

  // Capture-phase routing while sub-pages are open: the top-bar back arrow
  // returns to the main provider form and must not trigger the editor-level
  // close handler that shares the same button.
  overlay.addEventListener("click", (e: Event) => {
    if (activeView === "main") return;
    const target = e.target as HTMLElement;
    const back = target.closest(".panel-editor-back");
    if (back) {
      e.stopPropagation();
      e.preventDefault();
      if (activeView === "model") {
        if (curDetail && _applyDetail(curDetail)) goBackToMain();
        return;
      }
      goBackToMain();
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
  const _syncAuthField = (backend: string) => {
    const entry = this._findProvider(backend);
    const needsKey = entry ? !["none", "aws_iam"].includes(entry.auth) : true;
    const row = overlay.querySelector("#prov-key-row") as HTMLElement | null;
    if (row) row.style.display = needsKey ? "" : "none";
    const req = overlay.querySelector("#prov-key-required") as HTMLElement | null;
    if (req) req.style.display = needsKey ? "" : "none";
  };
  _syncAuthField(initialBackend);
  _wireApiKeyLink();

  this.bindDropdown("prov-backend", (v: string) => {
    const hidden = overlay.querySelector("#prov-backend-hidden") as HTMLInputElement;
    if (hidden) hidden.value = v;
    _wireApiKeyLink();
    _syncAuthField(v);
    // Custom compatible providers reveal the user-defined name field;
    // built-in ones hide it (their identity is the catalog label).
    const nameRow = overlay.querySelector("#prov-name-row") as HTMLElement | null;
    if (nameRow) nameRow.style.display = isCustomProviderBackend(v) ? "" : "none";
    // Switching the backend always refreshes the URL field from that
    // provider's real catalog endpoint. Keeping a URL edited for the previous
    // backend leaked it onto every subsequently selected provider.
    const urlEl = overlay.querySelector("#prov-url") as HTMLInputElement;
    const p = this._findProvider(v);
    if (urlEl) urlEl.value = p?.base_url || "";
    // Likewise, an API key typed for one backend must never be submitted to a
    // different backend; only returning to the edited provider restores its saved key.
    const keyEl = overlay.querySelector("#prov-apikey") as HTMLInputElement | null;
    if (keyEl) {
      if (v === initialBackend && existing) keyEl.value = existing.api_key || "";
      else if (v !== initialBackend) keyEl.value = "";
    }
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

  const fillModelRow = (row: HTMLElement, modelId: string): void => {
    const idInput = row.querySelector<HTMLInputElement>(".prov-m-id");
    if (idInput) idInput.value = modelId;
    const nameInput = row.querySelector<HTMLInputElement>(".prov-m-name");
    if (nameInput && !nameInput.value.trim()) nameInput.value = modelId;
    bindRowNameSync(row);
  };

  const appendModelRow = (modelId: string): void => {
    if (!modelList) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = makeModelRow();
    const row = tmp.firstElementChild as HTMLElement | null;
    if (!row) return;
    fillModelRow(row, modelId);
    modelList.appendChild(row);
    (row as any)._detail = _defaultModelDetail();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: row });
    }
  };

  /** Fill the first still-empty model row (e.g. the blank row shown for a new
   * provider) before appending; avoids leaving an empty row beside picked ids. */
  const fillOrAppendModelRow = (modelId: string): void => {
    if (!modelList) return;
    const emptyRow = Array.from(modelList.querySelectorAll<HTMLElement>(".prov-model-row"))
      .find((row) => !(row.querySelector<HTMLInputElement>(".prov-m-id")?.value || "").trim());
    if (emptyRow) {
      fillModelRow(emptyRow, modelId);
      return;
    }
    appendModelRow(modelId);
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
      showToast(t("common.pleaseFillRequired"), t("settings.baseUrl"), "error", "Settings");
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
      const picker = createFetchPicker({
        items,
        emptyText: t("settings.fetchModelsEmpty"),
        searchPlaceholder: t("settings.fetchModelsSearchPlaceholder"),
        alreadyAddedText: t("settings.fetchModelsAlreadyAdded"),
      });
      const contentEl = picker.contentEl;
      const titleSearch = picker.titleSearch;
      const commit = (close: () => void) => {
        const checked = picker.getSelected();
        if (checked.length === 0) {
          showToast(t("settings.fetchModelsNoneSelected"), "", "error", "Settings");
          return;
        }
        for (const id of checked) fillOrAppendModelRow(id);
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

  // Two entry points sharing one save routine: "Save & Test" runs
  // connectivity + live capability probes and keeps only verified-supported
  // capabilities; "Save Only" probes only context window / reasoning levels
  // and persists the current capability checklist as manually declared, so a
  // rate-limited endpoint can still be configured.
  const saveProvider = async (runTests: boolean, btn: HTMLButtonElement) => {
    try {
      // Sub-page safety net: the footer is hidden there, so just either
      // return to the provider form or apply the model detail edits first.
      if (activeView === "capabilities") {
        goBackToMain();
        return;
      }
      if (activeView === "model" && curDetail) {
        if (_applyDetail(curDetail)) goBackToMain();
        return;
      }
      const backend = (overlay.querySelector("#prov-backend-hidden") as HTMLInputElement)?.value || initialBackend;
      const apiKey = (overlay.querySelector("#prov-apikey") as HTMLInputElement)?.value.trim();
      const baseUrl = (overlay.querySelector("#prov-url") as HTMLInputElement)?.value.trim();
      const catalogEntry = this._findProvider(backend);
      const supportsProtocols = !!catalogEntry?.supports_protocols;
      const defaultProtocol = catalogEntry?.default_protocol || "openai-chat";
      const effectiveProtocol = supportsProtocols ? (providerProtocol || defaultProtocol) : "";
      const selectedCapabilityNodes = _selectedCapabilityNodes(providerCapabilities);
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
        showToast(t("common.pleaseFillRequired"), t("settings.baseUrl"), "error", "Settings");
        return;
      }

      // Provider names share one namespace: built-in providers are identified
      // by their official catalog label (each can be configured once), custom
      // ones by the user-defined name. A custom provider may not reuse any
      // existing name -- e.g. "DeepSeek" is refused while the built-in
      // DeepSeek provider is configured.
      const customProvider = isCustomProviderBackend(backend);
      const providerName = customProvider
        ? ((overlay.querySelector("#prov-name") as HTMLInputElement)?.value.trim() || "")
        : "";
      if (customProvider && !providerName) {
        showToast(t("common.pleaseFillRequired"), t("settings.providerNamePlaceholder"), "error", "Settings");
        return;
      }
      const resolvedName = customProvider
        ? providerName
        : this._providerLabel(backend);
      const duplicate = (getState().providers || []).some((p, i) => {
        if (isEdit && i === editIdx) return false;
        const other = isCustomProviderBackend(p.backend_type)
          ? (p.name || "").trim()
          : this._providerLabel(p.backend_type);
        return !!other && other.toLowerCase() === resolvedName.toLowerCase();
      });
      if (duplicate) {
        showToast(t("settings.providerNameDuplicate", { name: resolvedName }), "", "error", "Settings");
        return;
      }

      // Collect model rows; every row needs at least a model ID.  Protocol and
      // provider capabilities are configured once for the whole provider;
      // sampling and thinking remain per-model detail state.
      const rows: Array<{ model_id: string; name: string; enabled: boolean; detail: ProvModelDetail }> = [];
      let rowMissing = false;
      overlay.querySelectorAll(".prov-model-row").forEach((row: Element) => {
        const modelId = (row.querySelector(".prov-m-id") as HTMLInputElement)?.value?.trim() || "";
        if (!modelId) { rowMissing = true; return; }
        const detail = rowDetail(row);
        rows.push({
          model_id: modelId,
          name: (row.querySelector(".prov-m-name") as HTMLInputElement)?.value?.trim() || "",
          enabled: (row.querySelector(".prov-m-enabled") as HTMLInputElement | null)?.checked !== false,
          detail,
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
      // Last known probe payload per model id: unchanged items reuse it
      // instead of hitting the endpoint again.
      const prevMetaById = new Map<string, import("../core/types.js").ProviderModelMeta>();
      (existing?.models || []).forEach((m) => { if (m.model_id) prevMetaById.set(m.model_id, m); });
      // A connection-level edit (backend/endpoint/key/headers/protocol)
      // invalidates every stored probe payload; smaller edits only touch their item.
      const normalizeHeaders = (h?: Record<string, string>): string =>
        JSON.stringify(Object.keys(h || {}).sort().map((k) => [k, (h || {})[k]]));
      const connectionChanged = !existing
        || existing.backend_type !== backend
        || (existing.api_key || "") !== (apiKey || "")
        || (existing.base_url || "") !== (baseUrl || "")
        || (existing.protocol || "") !== effectiveProtocol
        || normalizeHeaders(existing.headers) !== normalizeHeaders(headers);
      // Save & Test probes capability nodes per model: each row reuses its own
      // stored verdicts (supported or unsupported) and only probes selected
      // nodes it has no verdict for yet (new model / newly checked node), or
      // every selected node after a connection-level edit. Save Only skips
      // capability probing entirely.
      // Correlation ids for probe responses: model ids repeat across
      // providers, so every in-flight validate_model gets its own unique
      // request_id and the response is routed by it, not by model_id.
      let validationSeq = 0;
      await withLoading(btn, async () => {
        type RowPlan = {
          prev?: import("../core/types.js").ProviderModelMeta;
          probeConnectivity: boolean;
          probeContext: boolean;
          probeCapabilities: string[];
          probeReasoning: boolean;
        };
        type RowOutcome = {
          result: ProbeResult | null;
          error: string;
          plan: RowPlan;
        };
        const outcomes = new Map<number, RowOutcome>();
        const pending: {
          index: number;
          row: typeof rows[number];
          plan: RowPlan;
          promise: Promise<any>;
        }[] = [];

        // Phase 1: diff each model row against its saved configuration and
        // queue only the probes whose corresponding item actually changed.
        rows.forEach((r, index) => {
          const prev = prevMetaById.get(r.model_id);
          const prevThinkingOn = !!prev
            && prev.thinking_config?.type !== "disabled"
            && prev.thinking_config?.selectable !== false;
          const samplingChanged = !prev
            || prev.temperature !== r.detail.temperature
            || prev.top_p !== r.detail.top_p
            || prev.top_k !== r.detail.top_k
            || (prev.max_tokens || 0) !== (tokensDefault || 0);
          const contextNeedsProbe = !r.detail.context_window_manual && (
            !prev || connectionChanged || !(Number(prev.context_window) > 0)
          );
          const prevLevels = Array.isArray(prev?.reasoning_levels) ? (prev?.reasoning_levels || []) : [];
          const reasoningNeedsProbe = r.detail.thinking && (
            !prev || connectionChanged || !prevThinkingOn
            || prevLevels.length === 0
            || (!!r.detail.level && !prevLevels.includes(r.detail.level))
          );
          const prevCapabilities = _selectedVerdicts(
            prev ? { capabilities: prev.capabilities, multimodal_support: prev.multimodal_support } : undefined,
            CAPABILITY_ORDER,
          );
          const probeCapabilities = runTests
            ? selectedCapabilityNodes.filter((node) =>
                connectionChanged || !prev
                || (prevCapabilities[node] !== "supported" && prevCapabilities[node] !== "unsupported"))
            : [];
          const connectivityNeedsProbe = runTests && (
            !prev || connectionChanged || samplingChanged
          );
          const plan: RowPlan = {
            prev,
            probeConnectivity: connectivityNeedsProbe,
            probeContext: contextNeedsProbe,
            probeCapabilities,
            probeReasoning: reasoningNeedsProbe,
          };
          const requested = plan.probeConnectivity
            || plan.probeContext
            || plan.probeCapabilities.length > 0
            || plan.probeReasoning;
          if (!requested) {
            outcomes.set(index, {
              result: prev ? _metaProbeResult(prev) : { multimodal_support: "unknown" },
              error: "",
              plan,
            });
            return;
          }
          const requestId = `${r.model_id}#${++validationSeq}-${Date.now()}`;
          send({
            type: "validate_model", backend_type: backend, api_key: apiKey || "",
            base_url: baseUrl, model_id: r.model_id,
            ...(tokensDefault > 0 ? { max_tokens: tokensDefault } : {}),
            name: r.name,
            multimodal: plan.probeCapabilities.includes("multimodal_input"),
            capabilities: plan.probeCapabilities,
            protocol: supportsProtocols ? effectiveProtocol : undefined,
            probe_connectivity: plan.probeConnectivity,
            probe_context_window: plan.probeContext,
            probe_reasoning: plan.probeReasoning,
            headers: Object.keys(headers).length > 0 ? headers : undefined,
            // Sampling overrides ride along so the probe hits the relay
            // with the exact config the model will run with.
            temperature: r.detail.temperature, top_p: r.detail.top_p, top_k: r.detail.top_k,
            request_id: requestId,
          } as any);
          pending.push({ index, row: r, plan, promise: waitForModelValidation(r.model_id, requestId) });
        });

        // Phase 2: await all changed probes concurrently, keyed by row index.
        const settled = await Promise.all(
          pending.map(async ({ index, row, plan, promise }) => {
            try {
              return { index, row, plan, result: await promise, error: "" };
            } catch (e: any) {
              return {
                index, row, plan, result: null,
                error: `${row.model_id}: ${t("common.connectionFailed")}${e ? `: ${e}` : ""}`,
              };
            }
          })
        );
        for (const s of settled) {
          outcomes.set(s.index, { result: s.result, error: s.error, plan: s.plan });
        }

        // Phase 3: overlay only probed fields on the stored payload, then
        // write models in original row order. Each model keeps its own
        // capability verdicts; the provider checklist is their supported union.
        const rowResults: Array<{ row: typeof rows[number]; result: ProbeResult }> = [];
        for (let index = 0; index < rows.length; index++) {
          const r = rows[index];
          const o = outcomes.get(index)!;
          if (!o.result) {
            r.detail.validated_key = "";
            if (runTests) {
              failures.push(o.error);
              continue;
            }
            // Save Only still persists when its lightweight probe fails,
            // falling back to the row's recorded payload.
            const prevResult = o.plan.prev ? _metaProbeResult(o.plan.prev) : { multimodal_support: "unknown" as const };
            rowResults.push({ row: r, result: prevResult });
            continue;
          }
          const prevResult = o.plan.prev ? _metaProbeResult(o.plan.prev) : undefined;
          const probed = o.result;
          const capabilitiesWereProbed = o.plan.probeCapabilities.length > 0 || o.plan.probeReasoning;
          const merged: ProbeResult = {
            multimodal_support: o.plan.probeCapabilities.includes("multimodal_input")
              ? (probed.multimodal_support ?? "unknown")
              : (prevResult?.multimodal_support ?? probed.multimodal_support ?? "unknown"),
            reasoning_levels: o.plan.probeReasoning
              ? (Array.isArray(probed.reasoning_levels) ? probed.reasoning_levels : [])
              : (prevResult?.reasoning_levels ?? []),
            capabilities: {
              ...(prevResult?.capabilities || {}),
              ...(capabilitiesWereProbed ? (probed.capabilities || {}) : {}),
            },
            context_window: o.plan.probeContext && Number(probed.context_window) > 0
              ? Number(probed.context_window)
              : (prevResult?.context_window || 0),
          };
          const mergedCapabilities = {
            ...(prevResult?.capabilities || {}),
            ...(capabilitiesWereProbed ? (probed.capabilities || {}) : {}),
          };
          const selectedVerdicts = _selectedVerdicts(
            { capabilities: mergedCapabilities, multimodal_support: merged.multimodal_support },
            _storedCapabilityNodes(selectedCapabilityNodes),
          );
          merged.capabilities = {
            ...selectedVerdicts,
            ...(mergedCapabilities.reasoning ? { reasoning: String(mergedCapabilities.reasoning) } : {}),
          };
          const signature = _validationSignature(
            backend, baseUrl, headers, effectiveProtocol, selectedCapabilityNodes,
            tokensDefault, r.detail, r.model_id, r.name,
          );
          const stamp = _validationStamp(signature, apiKey || "");
          r.detail.validated_key = runTests || o.plan.prev?.validated_key === stamp ? stamp : "";
          rowResults.push({ row: r, result: merged });
        }

        if (runTests) {
          // Provider summary: a capability is valid when at least one model
          // declares it supported. Per-model verdicts were merged above, so
          // unchanged rows still contribute their stored support.
          const finalCaps: Record<string, string> = {};
          for (const { result } of rowResults) {
            const verdicts = _selectedVerdicts(result, selectedCapabilityNodes);
            for (const node of selectedCapabilityNodes) {
              if (verdicts[node] === "supported") finalCaps[node] = "supported";
            }
          }
          providerCapabilities = finalCaps;
        }
        // Save Only skips capability probing and persists the checked provider
        // checklist as user-declared; each model keeps its own stored verdicts
        // only, without inheriting the provider aggregate.
        for (const { row, result } of rowResults) {
          validatedModels.push(_buildValidatedModel(row, result, tokensDefault));
        }
      });
      if (failures.length > 0) {
        showToast(failures.join("\n"), "", "error", "Settings");
        return;
      }

      // Protocol and capabilities are provider-owned (one setting per
      // provider); sampling overrides live per model.
      const newProvider: import("../core/types.js").ProviderConfigMeta = {
        backend_type: backend,
        ...(providerName ? { name: providerName } : {}),
        api_key: apiKey || "", base_url: baseUrl || "",
        protocol: effectiveProtocol,
        capabilities: providerCapabilities,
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
      // be saved.  Surface it so saving can never fail without telling the
      // user why.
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
