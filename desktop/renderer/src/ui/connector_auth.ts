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
 * pair with a flowing link animation, headline, description, permission
 * list, primary CTA ("Go to configure") and the privacy footer.  The connector
 * contributes only DATA (name, description, permission rows, CTA copy) —
 * the presentation can never fork per adapter.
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
import { lucideIcon } from "./primitives.js";
import { overlayGlyphSvg, appMarkHtml } from "./icons.js";

export interface ConnectorAuthPermission {
  /** Lucide icon name, drawn as the row glyph. */
  icon: string;
  /** Direct permission headline (plugin-supplied text). */
  label?: string;
  /** Renderer-locale key resolving to the headline (preferred over label). */
  labelKey?: string;
  /** One-line explanation under the headline. */
  desc?: string;
  /** Renderer-locale key resolving to the explanation. */
  descKey?: string;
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
  /** Headline override; defaults to `Connect <connectorName>`. */
  title?: string;
  /** Paragraph under the headline. */
  desc?: string;
  /** Permission rows; never rendered empty (defaults kick in). */
  permissions: ConnectorAuthPermission[];
  /** CTA copy override. */
  cta?: string;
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

/** Serialized auth spec a connector may attach to its declarative `ui`. */
export interface ConnectorAuthUiSpec {
  title?: string;
  desc?: string;
  cta?: string;
  permissions?: ConnectorAuthPermission[];
}

export const DEFAULT_PERMISSIONS: ConnectorAuthPermission[] = [];

/**
 * Mount the connector auth surface.  Returns a `close()` handle for
 * programmatic dismissal (the surface also closes on Esc and, in stage 1,
 * on any non-CTA click).
 */
export function openConnectorAuth(spec: ConnectorAuthSpec): { close: () => void; dismiss: () => void } {
  const overlay = document.createElement("div");
  overlay.className = "connector-auth-overlay";

  // Permissions are ALWAYS the connector plugin's own declaration:
  // labelKey/descKey resolve through the central renderer locales, direct
  // label/desc are the plugin's raw text.  Nothing is invented here — an
  // adapter that declares no permission rows simply shows no list.
  const perms = (spec.permissions ?? []).map((p) => {
    const label = (p.labelKey ? t(p.labelKey) : "") || p.label || "";
    const desc = (p.descKey ? t(p.descKey) : "") || p.desc || "";
    return `
    <div class="connector-auth-perm">
      <span class="connector-auth-perm-icon">${lucideIcon(p.icon)}</span>
      <span class="connector-auth-perm-text">
        <span class="connector-auth-perm-label">${label}</span>
        ${desc ? `<span class="connector-auth-perm-desc">${desc}</span>` : ""}
      </span>
    </div>`;
  }).join("");
  const permsBlock = perms.length > 0
    ? `<div class="connector-auth-perms"><div class="connector-auth-perms-label">${t("connector.permsLabel", { name: spec.connectorName })}</div>${perms}</div>`
    : "";

  const card = document.createElement("div");
  card.className = "connector-auth-card";
  card.innerHTML = `
    <div class="connector-auth-icons">
      <span class="connector-auth-icon-tile">${spec.connectorIconHtml}</span>
      <span class="connector-auth-flow" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="connector-auth-icon-tile connector-auth-icon-app">${spec.appIconHtml ?? appMarkHtml(34)}</span>
    </div>
    <h2 class="connector-auth-title">${spec.title ?? `${t("connector.connect")} ${spec.connectorName}`}</h2>
    ${spec.desc ? `<p class="connector-auth-desc">${spec.desc}</p>` : ""}
    <div class="connector-auth-slot" data-slot="preview">${permsBlock}</div>
    <div class="connector-auth-footer">
      <button type="button" class="connector-auth-cta">${spec.cta ?? t("connector.cta")}</button>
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
    slot.innerHTML = `<div class="connector-auth-success"><span class="connector-auth-success-icon">${overlayGlyphSvg("check")}</span><span class="connector-auth-success-text">${t("connector.success")}</span></div>`;
    // Terminal state: the slot shows the green check and the footer buttons
    // are removed (not just disabled), so nothing remains to act on — only
    // the timed close is left.
    footer.style.display = "none";
  };

  const enterStage2 = (): void => {
    stage = 2;
    // Swap the permission slot for the real config surface.
    slot.innerHTML = "";
    if (spec.config) {
      slot.innerHTML = spec.config.html;
      slot.dataset.slot = "config";
    }
    // The privacy footer belongs to the ENTRY surface only ("entry screen"):
    // once the user is configuring, the "secure data guarantee" line is gone.
    privacyEl.style.display = "none";
    // Footer buttons: Cancel always; Save only for manual connectors.
    // A QR-scan surface (no Save, no Unbind yet) carries a lone Cancel —
    // center it there; manual-input surfaces stay right-aligned.
    const onlyCancel = !spec.config?.showSave && !spec.config?.onUnbind;
    footer.classList.toggle("connector-auth-footer--center", onlyCancel);
    footer.innerHTML = `
      <button type="button" class="connector-auth-cancel">${t("connector.cancel")}</button>
      ${spec.config?.showSave ? `<button type="button" class="connector-auth-save${spec.config.saveDanger ? " connector-auth-save--danger" : ""}">${spec.config.saveLabel ?? t("connector.save")}</button>` : ""}
      ${spec.config?.onUnbind ? `<button type="button" class="connector-auth-cancel connector-auth-unbind">${spec.config.unbindLabel ?? ""}</button>` : ""}`;
    const cancelBtn = footer.querySelector<HTMLButtonElement>(".connector-auth-cancel")!;
    cancelBtn.addEventListener("click", dismiss);
    const saveBtn = footer.querySelector<HTMLButtonElement>(".connector-auth-save");
    if (saveBtn) {
      saveBtn.addEventListener("click", () => {
        if (!spec.config?.onSave) return;
        // Native required-field validation: an empty credential must not
        // commit (the browser bubble is already localized).  The unbind
        // action carries no credential inputs, so it always passes.
        const requiredEls = slot.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
          "input[required][data-connector-key], textarea[required][data-connector-key]",
        );
        for (const el of requiredEls) {
          if (!el.value.trim()) { el.reportValidity(); return; }
        }
        // Collect values from the input fields the caller rendered.
        const values: Record<string, string> = {};
        slot.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input[data-connector-key], textarea[data-connector-key]")
          .forEach((el) => { values[el.dataset.connectorKey!] = el.value; });
        spec.config.onSave?.(values, slot);
        // Save buttons are explicit commits. A successful config flashes the
        // green-check success before closing (same as scan-connect); the
        // danger unbind action is driven by its own confirm dialog, so it
        // closes immediately instead of flashing success.
        if (spec.config.saveDanger) {
          animatedExit();
        } else {
          showSaveSuccess();
          window.setTimeout(() => animatedExit(), CONNECTOR_SUCCESS_MS);
        }
      });
    }
    const unbindBtn = footer.querySelector<HTMLButtonElement>(".connector-auth-unbind");
    if (unbindBtn) {
      unbindBtn.addEventListener("click", () => {
        // The unbind action is driven by its own confirm dialog (settings side);
        // `done` closes the surface only after the unbind actually commits.
        spec.config?.onUnbind?.(() => animatedExit());
      });
    }
    spec.config?.onMount?.(slot);
    if (spec.config?.successOnMount) showSaveSuccess();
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
