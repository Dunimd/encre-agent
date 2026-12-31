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
 * Reusable "target model selection" widget (frontend half).
 *
 * A target-model selection is a list of model ids chosen to restrict which
 * configured models may serve a given feature (e.g. a gateway adapter's
 * allowed models in Settings -> Gateway).  This module is the UI + value
 * handling counterpart of ``encre.model_selection`` on the backend:
 *
 * - ``renderTargetModelSelection`` -- build the selection card HTML
 *   (a toggle switch that reveals a multi-select list of enabled models).
 * - ``bindTargetModelSelection`` -- wire up the toggle + click handlers
 *   after the HTML is inserted into the DOM.
 * - ``readTargetModelSelection`` -- collect the currently selected model
 *   ids from the DOM.
 * - ``parseTargetModelSelection`` / ``serializeTargetModelSelection`` --
 *   convert between the JSON string stored in settings
 *   (``adapter_<id>_models``) and the ``string[]`` in memory.
 *
 * The module is framework-agnostic and has no dependency on the settings
 * page: pass in the configured models, the initially selected ids and a
 * translation function, and it renders / binds / reads itself.
 */

import type { ModelConfigMeta } from "../core/types.js";
import { escapeHtml } from "../core/text.js";
import { isDemoMode, demoModelName } from "../features/demo_mode.js";
import { tryParseJson } from "../core/json.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import { settingsCard, settingsItemInfo, settingsItemRow, settingsItemControl, statusDot } from "../ui/primitives.js";
import { setCollapsed } from "../ui/animate.js";

/** Options for {@link renderTargetModelSelection}: the selectable model list,
 * its current selection and the i18n / state flags that shape the widget. */
export interface TargetModelSelectionOptions {
  /** Unique id suffix for DOM ids (e.g. a gateway adapter id). */
  id: string;
  /** All configured models; enabled ones are shown as selectable items. */
  models: ModelConfigMeta[];
  /** Model ids selected when the widget renders. */
  selected: string[];
  /**
   * Explicitly force the enable toggle on/off.  When omitted the toggle
   * state is derived from ``selected`` (on when at least one model is
   * selected).  Use this to persist an "enabled but nothing picked yet"
   * state (e.g. per-workspace model restriction).
   */
  checked?: boolean;
  /**
   * Global master-switch off: disables the toggle and greys out the card.
   * Clicks are ignored; the UI reflects that the pool is disabled globally.
   */
  disabled?: boolean;
  /** i18n lookup; defaults to the settings-page keys. */
  t: (key: string) => string;
  /** Optional i18n keys overriding the defaults. */
  titleKey?: string;
  hintKey?: string;
  emptyKey?: string;
}



/** Parse a stored selection (JSON string) into a string[]; never throws. */
export function parseTargetModelSelection(raw: string | undefined | null): string[] {
  const parsed = tryParseJson<unknown>(raw);
  return Array.isArray(parsed) ? parsed.map(String) : [];
}

/** Serialize a selection into the JSON string persisted in settings. */
export function serializeTargetModelSelection(ids: string[]): string {
  return JSON.stringify(ids);
}

/** Resolve the persisted pool switch.  Explicit boolean-like values win;
 *  legacy records without a switch fall back to "on when models were picked".
 *  Keeping this shared makes workspace and connector pools read the same way. */
export function resolveTargetModelSelectionEnabled(raw: unknown, selected: string[]): boolean {
  if (raw === true || raw === 1) return true;
  if (raw === false || raw === 0) return false;
  if (typeof raw === "string") {
    const v = raw.trim().toLowerCase();
    if (v === "true" || v === "1" || v === "yes" || v === "on") return true;
    if (v === "false" || v === "0" || v === "no" || v === "off") return false;
  }
  return selected.length > 0;
}

/** Build the selection card HTML. Insert the result, then call bindTargetModelSelection. */
export function renderTargetModelSelection(opts: TargetModelSelectionOptions): string {
  const { id } = opts;
  const t = opts.t;
  const titleKey = opts.titleKey ?? "settings.adapterTargetModel";
  const hintKey = opts.hintKey ?? "settings.adapterTargetModelHint";
  const emptyKey = opts.emptyKey ?? "settings.noModelConfigured";

  const title = t(titleKey);
  const hint = t(hintKey);
  const disabled = !!opts.disabled;
  const enabledModels = (opts.models ?? []).filter(m => m.enabled !== false);
  const selected = opts.selected ?? [];
  const on = opts.checked !== undefined ? !!opts.checked : selected.length > 0;

  const listHtml = enabledModels.length === 0
    ? `<span style="color:var(--text-muted);font-size:13px">${t(emptyKey)}</span>`
    : enabledModels.map(m => {
        const isSel = selected.includes(m.model_id);
        const displayName = isDemoMode() ? demoModelName(m.model_id) : (m.name || m.model_id);
        // Provider label mirrors every model picker: dimmed, right-aligned
        // after the name, hidden when the provider snapshot cannot resolve it.
        const provider = modelProviderDisplayNameImpl.call(null, opts.models.indexOf(m));
        const providerHtml = provider
          ? `<span class="auto-push-gw-provider">${escapeHtml(provider)}</span>`
          : "";
        return `<div class="auto-push-gw-item${isSel ? " selected" : ""} ${disabled ? "disabled" : ""}" data-model-id="${escapeHtml(m.model_id)}">
              <span class="auto-push-gw-name">${escapeHtml(displayName)}</span>
              ${providerHtml}
              ${statusDot(isSel ? "status-dot--selected" : "status-dot--active", `data-tooltip="${isDemoMode() ? "" : escapeHtml(m.model_id)}"`)}
              <span class="auto-push-gw-check"></span>
            </div>`;
      }).join("");

  const disabledAttr = disabled ? "disabled" : "";
  const disabledClass = disabled ? " model-selection-card--disabled" : "";

  return `
      ${settingsCard(` style="overflow:hidden"`, ` model-selection-card${disabledClass}`)}
        ${settingsItemRow(settingsItemInfo(`<span>${title}</span>`, disabled ? t("settings.modelPoolGlobalDisabled") : hint), `${settingsItemControl()}
            <label class="toggle-switch" data-tooltip="${title}">
              <input type="checkbox" id="adapter-model-toggle-${id}" ${on ? "checked" : ""} ${disabledAttr} />
              <span class="toggle-slider"></span>
            </label>
          </div>`)}
        <div id="adapter-models-row-${id}" class="ea-collapse${on && !disabled ? "" : " is-collapsed"}">
          <div class="ea-collapse-inner">
            <div class="auto-push-gateways">
              <div class="auto-push-gateways-label">${title}</div>
              <div id="dlg-models-${id}" class="model-selection-list">${listHtml}</div>
            </div>
          </div>
        </div>
      </div>`;
}

/** Bind the toggle switch and model item clicks inside the dialog.
 * Skips binding when the parent card has class model-selection-card--disabled
 * (global pool master switch is off). */
export function bindTargetModelSelection(
  root: HTMLElement,
  id: string,
  onChange?: (selected: string[]) => void,
): void {
  const toggle = root.querySelector<HTMLInputElement>(`#adapter-model-toggle-${id}`);
  if (!toggle) return;
  const card = toggle.closest<HTMLElement>(".settings-card.model-selection-card");
  const disabled = card ? card.classList.contains("model-selection-card--disabled") : false;
  const container = root.querySelector<HTMLElement>(`#dlg-models-${id}`);
  const row = root.querySelector<HTMLElement>(`#adapter-models-row-${id}`);
  const emit = (): void => {
    if (onChange) onChange(readTargetModelSelection(root, id));
  };
  if (disabled) return;
  if (row) {
    toggle.addEventListener("change", () => {
      setCollapsed(row, !toggle.checked);
      emit();
    });
  }
  if (!container) return;
  container.querySelectorAll(".auto-push-gw-item").forEach(item => {
    item.addEventListener("click", (e) => {
      e.stopPropagation();
      const selected = item.classList.toggle("selected");
      const dot = item.querySelector(".status-dot");
      dot?.classList.toggle("status-dot--selected", selected);
      dot?.classList.toggle("status-dot--active", !selected);
      emit();
    });
  });
}

/** Read the currently selected model ids from the DOM.  A switched-off pool
 *  means the pool is explicitly empty, regardless of hidden row state. */
export function readTargetModelSelection(root: HTMLElement, id: string): string[] {
  const toggle = root.querySelector<HTMLInputElement>(`#adapter-model-toggle-${id}`);
  if (toggle && !toggle.checked) return [];
  const container = root.querySelector<HTMLElement>(`#dlg-models-${id}`);
  if (!container) return [];
  return Array.from(container.querySelectorAll<HTMLElement>(".auto-push-gw-item.selected"))
    .map(item => item.getAttribute("data-model-id")!)
    .filter(Boolean);
}

/** Read whether the enable toggle is currently switched on. */
export function readTargetModelSelectionEnabled(root: HTMLElement, id: string): boolean {
  const toggle = root.querySelector<HTMLInputElement>(`#adapter-model-toggle-${id}`);
  return toggle ? toggle.checked : false;
}
