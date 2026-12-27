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
 * Unified connector authorization surface — TWO stages, one hardcoded shell.
 *
 * The SKELETON is hardcoded here once and applies to EVERY connector: icon
 * pair with a flowing link animation, headline, permission list, primary CTA
 * ("Go to configure") and the privacy footer.  The connector contributes only
 * DATA (name, permission rows, CTA copy) — the presentation can never fork per
 * adapter.
 *
 * Stage 1 (preview) dismisses on ANY click that is not the CTA button, and
 * on Esc.  Stage 2 (config) swaps the permission slot for the connector's
 * real config surface (a QR-scan area or the credential input fields) and
 * LOCKS the surface: backdrop/Esc clicks no longer dismiss — only the
 * explicit Cancel (always) and Save (manual connectors) buttons close it.
 *
 * The overlay is appended to a scoped HOST (defaults to the active content
 * view root: chat/settings, automation or market) instead of `document.body`,
 * so it never covers the sidebar/titlebar — it stays inside the interface the
 * user is looking at, exactly like the in-panel editors.
 */

import { t } from "../features/i18n.js";
import { activeContentRoot } from "../core/scope.js";
import { escapeAttr, escapeHtml } from "../core/text.js";
import { lucideIcon } from "./primitives.js";
import { overlayGlyphSvg, appMarkHtml } from "./icons.js";
import { validateFields, type FieldValidationRules } from "./form_validation.js";

export interface ConnectorAuthPermission {
  /** Lucide icon name, drawn as the row glyph. */
  icon: string;
  /** Direct permission headline (plugin-supplied text). */
  label?: string;
  /** Renderer-locale key resolving to the headline (preferred over label). */
  labelKey?: string;
}

/** One credential input on the manual stage-2 surface. */
export interface ConnectorAuthField {
  /** Config key (stored as `adapter_<id>_<key>`). */
  key: string;
  /** Renderer-locale key for the field label. */
  labelKey: string;
  type: "text" | "password" | "number" | "textarea";
  /** Renderer-locale key for the placeholder (optional). */
  placeholderKey?: string;
  /** Current value (from the persisted adapter settings). */
  value?: string;
}

/** The stage-2 config content supplied by the caller (data-driven). */
export interface ConnectorAuthConfigStage {
  /** HTML for the config slot (QR-scan area or credential input rows),
   *  mounted in the permission-slot position. */
  html: string;
  /** Called once the slot is inserted into the DOM (bind scan events etc). */
  onMount?: (root: HTMLElement) => void;
  /** Show the green-check success surface immediately on open (no form):
   *  the caller already persisted the config and only wants the card's
   *  "configuration successful" confirmation. */
  successOnMount?: boolean;
  /** Manual connectors show a Save button; QR scan shows Cancel only. */
  showSave?: boolean;
  /** Overrides the Save button label (e.g. "unbind" for a connected QR). */
  saveLabel?: string;
  /** Danger styling for the Save button (e.g. the unbind action). */
  saveDanger?: boolean;
  /** Called with the collected field values (and the config root so the
   *  caller can read model-selection widgets that carry no field keys). */
  onSave?: (values: Record<string, string>, root: HTMLElement) => void;
  /** Optional second configuration page (e.g. model pool).  When set, page 1
   *  shows a Next button (validating its required fields first), page 2 shows
   *  Previous + Save, and neither page can be skipped manually. */
  secondPage?: { html: string };
  /** Per-field validation rules keyed by config key (`data-connector-key`),
   *  letting each field enforce its own required/format constraints. */
  fieldRules?: FieldValidationRules;
  /** Danger "unbind" footer button (configured connectors only): shown when
   *  set.  `done` closes the surface after the unbind commits. */
  unbindLabel?: string;
  onUnbind?: (done: () => void) => void;
}

export interface ConnectorAuthSpec {
  /** Display name of the connector (used for the default headline). */
  connectorName: string;
  /** Ready-to-use `<img>` markup for the connector's icon tile. */
  connectorIconHtml: string;
  /** Optional markup override for the app's own icon tile; defaults to the
   *  shared inline SVG app mark. */
  appIconHtml?: string;
  /** Permission rows (all non-default manifest grants, shown as icons with hover labels). */
  permissions: ConnectorAuthPermission[];
  /** Privacy footer copy override. */
  privacy?: string;
  /** Mount host for the scoped overlay (defaults to `#main-content`, else
   *  `document.body`).  Never covers the whole app window. */
  host?: HTMLElement;
  /** Stage-2 config content.  When omitted the surface stays preview-only
   *  (CTA dismisses after the preview, for data that needs no config). */
  config?: ConnectorAuthConfigStage;
  /** Called when the CTA is clicked, replacing the built-in stage-2 swap:
   *  the surface animates out first, then this callback opens the real
   *  config surface (used when stage 2 lives outside this shell). */
  onContinue?: () => void;
  /** Mount directly in stage 2 (skip the preview): used when the connector
   *  is already configured, so "start configuring that" never flashes and the user
   *  lands straight in the edit surface. */
  startAtConfig?: boolean;
  /** Called when the surface is dismissed/cancelled (either stage). */
  onCancel?: () => void;
}

/**
 * Mount the connector auth surface.  Returns a `close()` handle for
 * programmatic dismissal (the surface also closes on Esc and, in stage 1,
 * on any non-CTA click).
 */
export function openConnectorAuth(spec: ConnectorAuthSpec): { close: () => void; dismiss: () => void } {
  const overlay = document.createElement("div");
  overlay.className = "connector-auth-overlay";

  // Permissions are the connector plugin package's own manifest declaration,
  // resolved through the SAME vocabulary and locale keys the plugin manager
  // uses.  Every declared permission is shown as a centered icon; hovering
  // (or focusing) the icon reveals its single-line permission name.
  const perms = (spec.permissions ?? []).map((p) => {
    const label = (p.labelKey ? t(p.labelKey) : "") || p.label || "";
    return `
    <span class="connector-auth-perm" tabindex="0" aria-label="${escapeAttr(label)}">
      <span class="connector-auth-perm-icon">${lucideIcon(p.icon)}</span>
      <span class="connector-auth-perm-tip" role="tooltip">${escapeHtml(label)}</span>
    </span>`;
  }).join("");
  const permsBlock = perms.length > 0
    ? `<div class="connector-auth-perms"><div class="connector-auth-perms-label">${t("connector.permsLabel", { name: spec.connectorName })}</div><div class="connector-auth-perm-row">${perms}</div></div>`
    : "";

  const card = document.createElement("div");
  card.className = "connector-auth-card";
  card.innerHTML = `
    <div class="connector-auth-icons">
      <span class="connector-auth-icon-tile">${spec.connectorIconHtml}</span>
      <span class="connector-auth-flow" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="connector-auth-icon-tile connector-auth-icon-app">${spec.appIconHtml ?? appMarkHtml(34)}</span>
    </div>
    <h2 class="connector-auth-title">${t("connector.connect")} ${spec.connectorName}</h2>
    <div class="connector-auth-slot" data-slot="preview">${permsBlock}</div>
    <div class="connector-auth-footer">
      <button type="button" class="connector-auth-cta">${t("connector.cta")}</button>
    </div>
    <div class="connector-auth-privacy">
      <span>${spec.privacy ?? t("connector.privacy")}</span>
    </div>`;
  overlay.appendChild(card);

  const EXIT_MS = 200;
  const slot = card.querySelector<HTMLElement>(".connector-auth-slot")!;
  const footer = card.querySelector<HTMLElement>(".connector-auth-footer")!;
  const ctaBtn = card.querySelector<HTMLButtonElement>(".connector-auth-cta")!;
  const privacyEl = card.querySelector<HTMLElement>(".connector-auth-privacy")!;

  let stage: 1 | 2 = 1;
  let closed = false;
  const dismiss = (): void => animatedExit(() => spec.onCancel?.());

  // Stage 1: ANY click that is not the CTA button dismisses (the user said
  // "before go-to-configure, clicking anywhere except the button exits").  Stage 2:
  // locked — only Cancel/Save close it.
  const onOverlayClick = (e: MouseEvent): void => {
    if (stage === 2) return;
    if (ctaBtn.contains(e.target as Node)) return;
    dismiss();
  };
  const onKey = (e: KeyboardEvent): void => {
    if (e.key === "Escape") {
      if (stage === 1) dismiss();
      // Stage 2 ignores Esc: config is locked, Cancel is the way out.
    }
  };

  // Exit mirrors the enter animation (overlay fade + card drop), so the
  // hand-off reads as one continuous motion instead of an instant swap.
  const animatedExit = (then?: () => void): void => {
    if (closed) return;
    closed = true;
    overlay.classList.remove("open");
    document.removeEventListener("keydown", onKey, true);
    window.setTimeout(() => {
      overlay.remove();
      then?.();
    }, EXIT_MS);
  };

  // A committed config shows the same green-check success the QR scan does
  // before the surface closes — manual save and scan-connect now share one
  // "success flash → close" path.  Reuses the QR success palette (#07C160
  // green circle + white check) so both read as the same confirmation.
  const CONNECTOR_SUCCESS_MS = 3000;
  const showSaveSuccess = (): void => {
    card.classList.add("connector-auth-card--success");
    slot.innerHTML = `<div class="connector-auth-success"><span class="connector-auth-success-icon">${overlayGlyphSvg("check")}</span></div>`;
    // Terminal state: the slot shows only the centered green check and the
    // footer buttons are removed (not just disabled).
    footer.style.display = "none";
  };

  const enterStage2 = (): void => {
    stage = 2;
    card.classList.add("connector-auth-card--config");
    // Config pages show the configuration directly: the preview's icon pair
    // and "Connect <name>" headline belong to the entry surface only.
    const titleEl = card.querySelector<HTMLElement>(".connector-auth-title");
    if (titleEl) titleEl.style.display = "none";
    const iconsEl = card.querySelector<HTMLElement>(".connector-auth-icons");
    if (iconsEl) iconsEl.style.display = "none";
    // Swap the permission slot for the real config surface.  When a second
    // page exists, both pages stay mounted so inputs/model selections survive
    // Previous/Next; only visibility and the footer change.
    const config = spec.config;
    const second = config?.secondPage;
    slot.innerHTML = "";
    if (config) {
      slot.innerHTML = second
        ? `<div class="connector-auth-config-page" data-config-page="1">${config.html}</div><div class="connector-auth-config-page" data-config-page="2" hidden>${second.html}</div>`
        : config.html;
      slot.dataset.slot = "config";
      slot.dataset.configPage = "1";
    }
    // The privacy footer belongs to the ENTRY surface only ("entry screen"):
    // once the user is configuring, the "secure data guarantee" line is gone.
    privacyEl.style.display = "none";

    // Two-step wizard header: a centered, non-interactive stepper; the user
    // can only move through Next/Previous.
    let configHeaderEl: HTMLElement | null = null;
    if (second) {
      configHeaderEl = document.createElement("div");
      configHeaderEl.className = "connector-auth-config-header";
      configHeaderEl.innerHTML = `
        <div class="connector-auth-stepper" role="group" aria-label="${escapeAttr(t("connector.stepProgress", { current: 1, total: 2 }))}">
          <span class="connector-auth-step is-active" data-step="1"><span class="connector-auth-step-index">1</span><span class="connector-auth-step-label">${escapeHtml(t("connector.stepConfig"))}</span></span>
          <span class="connector-auth-step-line" aria-hidden="true"></span>
          <span class="connector-auth-step" data-step="2"><span class="connector-auth-step-index">2</span><span class="connector-auth-step-label">${escapeHtml(t("connector.stepModelPool"))}</span></span>
        </div>`;
      card.insertBefore(configHeaderEl, slot);
    }

    let configPage: 1 | 2 = 1;
    const pageEls = Array.from(slot.querySelectorAll<HTMLElement>("[data-config-page]"));

    const validateRequired = (scope: ParentNode = slot): boolean => {
      const result = validateFields(scope, {
        rules: config?.fieldRules,
        onBeforeReveal: (field) => {
          if (second && field.closest<HTMLElement>('[data-config-page="1"]') && configPage !== 1) {
            showConfigPage(1);
          }
        },
      });
      return result.valid;
    };

    const bindFooterActions = (): void => {
      const cancelBtn = footer.querySelector<HTMLButtonElement>(".connector-auth-cancel")!;
      cancelBtn.addEventListener("click", () => {
        if (!second || configPage === 1) {
          dismiss();
        } else {
          showConfigPage(1);
        }
      });
      footer.querySelector<HTMLButtonElement>(".connector-auth-next")?.addEventListener("click", () => {
        // Validate the page being left so hidden page-2 controls never block
        // advancing from page 1.
        const firstPage = pageEls.find((el) => el.dataset.configPage === "1") ?? slot;
        if (!validateRequired(firstPage)) return;
        showConfigPage(2);
      });
      const saveBtn = footer.querySelector<HTMLButtonElement>(".connector-auth-save");
      if (saveBtn) {
        saveBtn.addEventListener("click", () => {
          if (!config?.onSave) return;
          // Shared inline required-field validation (no native browser bubble).
          if (!validateRequired(slot)) return;
          // Collect values from the input fields the caller rendered (both
          // config pages stay mounted so page-2 saves include page-1 fields).
          const values: Record<string, string> = {};
          slot.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input[data-connector-key], textarea[data-connector-key]")
            .forEach((el) => { values[el.dataset.connectorKey!] = el.value; });
          config.onSave?.(values, slot);
          // Save buttons are explicit commits. A successful config flashes the
          // green-check success before closing (same as scan-connect); the
          // danger unbind action is driven by its own confirm dialog, so it
          // closes immediately instead of flashing success.
          if (config.saveDanger) {
            animatedExit();
          } else {
            showSaveSuccess();
            window.setTimeout(() => animatedExit(), CONNECTOR_SUCCESS_MS);
          }
        });
      }
      footer.querySelector<HTMLButtonElement>(".connector-auth-unbind")?.addEventListener("click", () => {
        // The unbind action is driven by its own confirm dialog (settings side);
        // `done` closes the surface only after the unbind actually commits.
        config?.onUnbind?.(() => animatedExit());
      });
    };

    function renderConfigFooter(): void {
      const onFirstPage = !second || configPage === 1;
      const cancelLabel = !second || configPage === 1 ? t("connector.cancel") : t("connector.prev");
      const cancelClass = `connector-auth-cancel${second && configPage === 2 ? " connector-auth-prev" : ""}`;
      const onlyCancel = !second && !config?.showSave && !config?.onUnbind;
      footer.classList.toggle("connector-auth-footer--center", onlyCancel);
      footer.classList.toggle("connector-auth-footer--split", !!second);
      let primary = "";
      if (second && configPage === 1) {
        primary = `<button type="button" class="connector-auth-next">${t("connector.next")}</button>`;
      } else if (config?.showSave) {
        primary = `<button type="button" class="connector-auth-save${config.saveDanger ? " connector-auth-save--danger" : ""}">${config.saveLabel ?? t("connector.save")}</button>`;
      }
      const cancelHtml = `<button type="button" class="${cancelClass}">${cancelLabel}</button>`;
      const unbind = onFirstPage && config?.onUnbind
        ? `<button type="button" class="connector-auth-cancel connector-auth-unbind">${config.unbindLabel ?? ""}</button>`
        : "";
      footer.innerHTML = second
        ? `<span class="connector-auth-footer-side">${cancelHtml}${unbind}</span>${primary}`
        : `${cancelHtml}${unbind}${primary}`;
      bindFooterActions();
    }

    function updateConfigHeader(): void {
      if (!configHeaderEl) return;
      configHeaderEl.classList.toggle("is-second", configPage === 2);
      configHeaderEl.querySelectorAll<HTMLElement>(".connector-auth-step").forEach((el) => {
        const step = Number(el.dataset.step);
        el.classList.toggle("is-active", step === configPage);
        el.classList.toggle("is-done", step < configPage);
        const index = el.querySelector<HTMLElement>(".connector-auth-step-index");
        if (index) index.innerHTML = step < configPage ? lucideIcon("check") : String(step);
      });
      const stepper = configHeaderEl.querySelector<HTMLElement>(".connector-auth-stepper");
      if (stepper) {
        stepper.setAttribute("aria-label", t("connector.stepProgress", { current: configPage, total: 2 }));
      }
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: configHeaderEl });
      }
    }

    function showConfigPage(page: 1 | 2): void {
      configPage = page;
      slot.dataset.configPage = String(page);
      for (const el of pageEls) {
        el.hidden = Number(el.dataset.configPage) !== page;
      }
      updateConfigHeader();
      renderConfigFooter();
    }

    showConfigPage(1);
    config?.onMount?.(slot);
    if (config?.successOnMount) showSaveSuccess();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: overlay });
    }
  };

  overlay.addEventListener("click", onOverlayClick);
  document.addEventListener("keydown", onKey, true);
  ctaBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    // `onContinue` replaces the built-in stage-2 swap: animate out first,
    // then hand off to the caller's real config surface.
    if (spec.onContinue) {
      animatedExit(() => spec.onContinue?.());
      return;
    }
    enterStage2();
  });

  // Scope to the connector interface: the active content view (chat/settings,
  // automation or market), else the supplied host, else the body.
  const host = spec.host ?? activeContentRoot();
  host.appendChild(overlay);
  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: overlay });
  }
  // Already-configured connectors skip the preview: land in the edit surface
  // immediately (before the enter animation frame, so nothing flashes).
  if (spec.startAtConfig) enterStage2();
  // Enter animation on the next frame so the initial styles are committed.
  requestAnimationFrame(() => overlay.classList.add("open"));
  return {
    close: (): void => animatedExit(),
    dismiss: (): void => animatedExit(),
  };
}
