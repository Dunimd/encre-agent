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
import { getState, setSettings, openRoutedLink } from "../core/state.js";
import { send } from "../core/ws.js";
import { renderPluginSlot, PLUGIN_SLOTS } from "../plugin_sdk/slots.js";
import { CONNECTOR_ICON, emptyCenter, emptyTitle, loadingCenter, lucideIcon, settingsCard, modelTableCell, statusDot } from "../ui/primitives.js";
import { isDataLoading } from "../core/data-load.js";
import { t } from "../features/i18n.js";
import { isDemoMode, demoProviderName, demoItemName } from "../features/demo_mode.js";
import { platformIconHtml } from "../ui/icons.js";
import { iconButton } from "../ui/icon-button.js";
import type { ModelConfigMeta, ProviderConfigMeta, ProviderEntry } from "../core/types.js";

interface AdapterFieldDef {
  key: string;
  labelKey: string;
  type: "text" | "password" | "number" | "textarea";
  placeholderKey?: string;
}

interface AdapterDef {
  id: string;
  name: string;
  desc: string;
  fields: AdapterFieldDef[];
  docs?: string;
}



export function renderModelImpl(this: any): void {
    const st = getState();
    const providers = st.providers || [];
    const catalog = st.modelCatalog;
    const providerLabel = (p: ProviderConfigMeta): string => {
      const label = p.backend_type === "openai_compatible"
        ? (p.name?.trim() || catalog.providers.find(x => x.id === p.backend_type)?.label || p.backend_type || "?")
        : catalog.providers.find(x => x.id === p.backend_type)?.label || p.backend_type || "?";
      return isDemoMode() ? demoProviderName(label) : label;
    };

    let rowsHtml = "";
    for (let i = 0; i < providers.length; i++) {
      const p = providers[i];
      const modelsAll = p.models || [];
      const total = modelsAll.length;
      // Master switch: when the provider is off every model under it counts as
      // unavailable (mirrors the backend, where the whole provider is skipped).
      const providerOn = p.enabled !== false;
      const available = providerOn ? modelsAll.filter((m: any) => m.enabled !== false).length : 0;
      // Generic plugin override point (PLUGIN_SLOTS.modelProviderRow): a plugin may
      // replace the row markup declaratively; the default markup below is
      // the guarded fallback (see core/ui_slots.ts).
      rowsHtml += renderPluginSlot(
        PLUGIN_SLOTS.modelProviderRow,
        { idx: i, name: providerLabel(p), total, available, providerOn, backend: p.backend_type || "" },
        () => `
        <div class="model-table-row${providerOn ? "" : " model-table-row--off"}" data-provider-idx="${i}">
          <div class="model-cell-name">
            <div class="model-name-wrap">
              <span class="model-name-text">${this.esc(providerLabel(p))}</span>
            </div>
          </div>
          ${modelTableCell("provider")}
            <span class="model-count${providerOn ? "" : " model-count--off"}"><span class="model-count-avail">${available}</span><span class="model-count-sep">/</span><span class="model-count-total">${total}</span></span>
          </div>
          ${modelTableCell("actions")}
            <label class="toggle-switch toggle-sm provider-master-switch" data-tooltip="${providerOn ? t("settings.enabled") : t("settings.disabled")}">
              <input type="checkbox" class="provider-enabled-toggle" data-idx="${i}" ${providerOn ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </label>
            <button class="btn-icon" data-action="edit" data-idx="${i}" data-tooltip="${t("settings.open")}">
              ${lucideIcon("arrow-up-right")}
            </button>
            ${iconButton({ attrs: { "data-action": "delete", "data-idx": String(i) }, tooltip: t("settings.deleteProvider") })}
          </div>
        </div>`,
      );
    }

    const tableHtml = `
        <div class="model-table">
          <div class="model-table-header">
            ${modelTableCell("name")}${t("settings.provider")}</div>
            ${modelTableCell("provider")}${t("settings.providerModelsCol")}</div>
            ${modelTableCell("actions")}${t("settings.actions")}</div>
          </div>
          ${rowsHtml}
        </div>`;
    const contentHtml = isDataLoading("config", providers.length > 0)
      ? loadingCenter()
      : providers.length === 0
        ? emptyCenter(lucideIcon("cpu") + emptyTitle(t("settings.noProvidersYet")))
        : settingsCard() + tableHtml + "</div>";

    this.panels.model.innerHTML = `
      <div class="settings-section-title">
        ${lucideIcon("cpu", "lucide section-title-icon")}
        ${t("settings.providerManagement")}
        <button type="button" class="btn-icon flex-spacer" id="btn-goto-create-provider" data-tooltip="${t("settings.addProvider")}">
          ${lucideIcon("plus")}
        </button>
        <button type="button" class="btn-icon" id="btn-model-pool-settings" data-tooltip="${t("settings.modelPoolSettings")}">
          ${lucideIcon("settings")}
        </button>
      </div>
      ${contentHtml}`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.model });
    }
  }

/** Header shared by both Connector modes: title on the left, the same shared
 *  `.seg` mode switcher used by the header's General/Work switch on the right. */
export function connectorHeaderHtml(mode: "im" | "mcp"): string {
  return `
    <div class="settings-section-title">
      ${lucideIcon(CONNECTOR_ICON, "lucide section-title-icon")}
      ${t("settings.gatewayManagement")}
      <div class="settings-section-actions">
        ${mode === "mcp" ? `<button type="button" class="btn-icon" id="btn-goto-create-mcp" data-tooltip="${t("settings.addMcpServer")}" aria-label="${t("settings.addMcpServer")}">
          ${lucideIcon("plus")}
        </button>` : ""}
        <div class="seg" role="tablist" aria-label="${t("settings.gatewayManagement")}">
          <button type="button" class="seg-item${mode === "im" ? " active" : ""}" role="tab"
            aria-selected="${mode === "im"}" data-connector-mode="im">
            <span>IM</span>
          </button>
          <button type="button" class="seg-item${mode === "mcp" ? " active" : ""}" role="tab"
            aria-selected="${mode === "mcp"}" data-connector-mode="mcp">
            <span>MCP</span>
          </button>
        </div>
      </div>
    </div>`;
}

export interface ConnectorCardOptions {
  iconHtml: string;
  name: string;
  statusHtml?: string;
  actionsHtml: string;
  attrs?: string;
}

/** Shared glass connector card (IM now, MCP next): direct platform icon, name
 *  + status, trailing controls. Intentionally carries no description line. */
export function connectorCardHtml(opts: ConnectorCardOptions): string {
  return `
    <div class="connector-card"${opts.attrs || ""}>
      <div class="connector-card-main">
        <span class="connector-card-icon" aria-hidden="true">${opts.iconHtml}</span>
        <span class="connector-card-title">
          <span class="connector-card-name">${opts.name}</span>
          ${opts.statusHtml || ""}
        </span>
      </div>
      <div class="connector-card-actions">${opts.actionsHtml}</div>
    </div>`;
}

export function renderGatewayImpl(this: any): void {
    if (this.gatewayMode === "mcp") {
      this.renderMcpList();
      return;
    }
    const st = getState();
    const s = st.settings;
    const gs = st.gatewayStatus;
    const adapters = gs?.adapters ?? [];

    let cardsHtml = "";
    // Connector cards are plugin-provided: each adapter entry in the gateway
    // status payload carries a declarative ``ui`` spec (fields/docs/qr) from
    // its ea-connector-* plugin. The plugin's own ui.name is the primary label
    // source — the renderer must never override plugin data, so uninstalling a
    // plugin removes its name instead of leaving stale entries. The
    // adapterName* locale keys only fill in for built-ins whose plugin spec
    // lacks a name.
    const localeOr = (key: string, fallback: string): string => {
      const v = t(key);
      return v && v !== key ? v : fallback;
    };
    // Deterministic A→Z order regardless of plugin load timing: connector
    // cards must read alphabetically by their visible name, never by which
    // ea-connector-* plugin happened to finish loading first.
    const connectorDisplayName = (stInfo: any): string => {
      const defId = stInfo.name;
      const ui = ((stInfo as any).ui ?? {}) as {
        name?: string; desc?: string; docs?: string; qr?: boolean;
        fields?: AdapterFieldDef[];
      };
      if (isDemoMode()) return demoItemName("Connector", defId);
      const adapterNameKey = `settings.adapterName${defId.charAt(0).toUpperCase() + defId.slice(1)}`;
      return ui.name || localeOr(adapterNameKey, stInfo.platform || defId);
    };
    const orderedAdapters = [...adapters]
      .filter((stInfo: any) => {
        const ui = ((stInfo as any).ui ?? {}) as { name?: string; fields?: AdapterFieldDef[] };
        return !!(ui.name || (ui.fields && ui.fields.length));
      })
      .sort((a: any, b: any) =>
        connectorDisplayName(a).localeCompare(connectorDisplayName(b), undefined, {
          sensitivity: "base",
          numeric: true,
        }));
    for (const stInfo of orderedAdapters) {
      const defId = stInfo.name;
      const ui = ((stInfo as any).ui ?? {}) as {
        name?: string;
        fields?: AdapterFieldDef[];
      };
      // Only plugin connectors carry a declarative card spec.  Built-in
      // infrastructure adapters are not IM connectors and stay out of this
      // panel entirely.
      if (!ui.name && !(ui.fields && ui.fields.length)) continue;
      const fields = ui.fields ?? [];
      const adapterNameKey = `settings.adapterName${defId.charAt(0).toUpperCase() + defId.slice(1)}`;
      const displayName = isDemoMode()
        ? demoItemName("Connector", defId)
        : (ui.name || localeOr(adapterNameKey, stInfo.platform || defId));
      const enabled = !!(s[`adapter_${defId}_enabled` as keyof typeof s]);
      const statusInfo = stInfo;
      const connected = statusInfo?.connected ?? false;
      const connErr = statusInfo?.error || null;

      const fieldCount = fields.length;
      const allConfigured = fields.every(f => {
        const val = s[`adapter_${defId}_${f.key}` as keyof typeof s];
        return val && String(val).length > 0;
      });

      // Unified status light: neutral when disabled, green when connected,
      // orange for configuration/connection attention. The localized label
      // remains available as the tooltip and accessible name.
      let statusLabel: string;
      let statusDotCls: string;
      if (!enabled) {
        statusLabel = t("settings.adapterDisabled");
        statusDotCls = "";
      } else if (!allConfigured) {
        statusLabel = t("settings.adapterNotConfigured");
        statusDotCls = "status-dot--attention";
      } else if (connected) {
        statusLabel = t("settings.adapterStatusConnected");
        statusDotCls = "status-dot--active";
      } else {
        // Keep the last connection error discoverable through the status
        // dot's tooltip; the card itself shows no description line.
        statusLabel = connErr && !isDemoMode() ? connErr : t("settings.adapterStatusDisconnected");
        statusDotCls = "status-dot--attention";
      }

      const iconHtml = platformIconHtml(defId, 22);
      const actionsHtml = `
        <label class="toggle-switch" onclick="event.stopPropagation()">
          <input type="checkbox" id="adapter-enable-${defId}" ${enabled ? "checked" : ""} />
          <span class="toggle-slider"></span>
        </label>
        <button type="button" class="btn-icon" id="adapter-expand-${defId}" data-adapter-expand="${defId}" data-tooltip="${t("settings.adapterConfig")}">
          ${lucideIcon("arrow-up-right", "", "width:16px;height:16px")}
        </button>`;

      cardsHtml += connectorCardHtml({
        iconHtml,
        name: this.esc(displayName),
        statusHtml: statusDot(statusDotCls, `role="img" aria-label="${this.esc(statusLabel)}" data-tooltip="${this.esc(statusLabel)}"`),
        actionsHtml,
      });
    }

    // Default panel: an empty adapter list still renders the section heading
    // plus an explanatory placeholder instead of a bare page, matching the
    // other settings panels (hooks/workspaces).  This happens while the
    // bundled connectors are still warming up, or when no connector package
    // is installed.
    if (!orderedAdapters.length) {
      const loading = !gs && isDataLoading("gateway");
      cardsHtml = loading
        ? loadingCenter()
        : emptyCenter(lucideIcon(CONNECTOR_ICON) + emptyTitle(this.esc(t("settings.connectorEmpty"))));
    } else {
      cardsHtml = `<div class="connector-list">${cardsHtml}</div>`;
    }

    this.panels.gateway.innerHTML = `
      ${connectorHeaderHtml("im")}
      ${cardsHtml}`;

    // Bind event listeners
    for (const stInfo of adapters) {
      const defId = stInfo.name;
      const def = { id: defId, docs: ((stInfo as any).ui ?? {}).docs as string | undefined };
      const enableToggle = document.getElementById(`adapter-enable-${def.id}`) as HTMLInputElement;
      if (enableToggle) {
        enableToggle.addEventListener("change", () => {
          const enabled = enableToggle.checked;
          const current = { ...getState().settings, [`adapter_${def.id}_enabled`]: enabled };
          setSettings(current as any);
          send({ type: "configure", config: { [`adapter_${def.id}_enabled`]: enabled } });
          this.renderGateway();
        });
      }

      const expandBtn = document.getElementById(`adapter-expand-${def.id}`);
      if (expandBtn) {
        expandBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this._showAdapterConfigDialog(def.id);
        });
      }

      const docsLink = document.querySelector(`[data-adapter-docs="${def.id}"]`) as HTMLAnchorElement;
      if (docsLink) {
        docsLink.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          openRoutedLink(def.docs || "");
        });
      }
    }
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.panels.gateway });
    }
  }
