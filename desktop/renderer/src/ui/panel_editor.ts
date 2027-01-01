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
 * The ONE model-editor shell: `.panel-editor` markup, the unified
 * back-arrow contract, the dirty fingerprint and the exit guard.
 *
 * Every editor card — settings panels, market, anything built like the
 * model-config editor — mounts through {@link mountPanelEditor} so the
 * chrome rules live nowhere else.  The shell mirrors the markup grammar
 * styled by `styles.css` under `.panel-editor`:
 *
 *   `toast-title panel-editor-title` → back arrow + title text
 *   `dialog-body`                    → the one scroll track
 *   `dialog-footer`                  → optional save/cancel row
 *
 * Unified back-arrow contract ({@link PanelEditorOptions}):
 *
 *  - Sub-pages (`subPage: true`) ALWAYS show the top-bar back arrow, even
 *    when a save/cancel footer exists (arrow and footer may coexist).
 *  - Main pages: the arrow is the exit by default; when the page ships
 *    Save/Cancel buttons the footer owns that exit, so the arrow is
 *    suppressed — `back: true` re-enables it, `back: false` re-hides it on
 *    a real-time page.  When the arrow is hidden the title simply starts
 *    at the card's left edge — the arrow's spot — on its own: hiding is
 *    presentational only, the button node always exists in the markup.
 *  - `footer: "none"` marks a real-time editor (every control persists the
 *    moment it changes): the footer row is dropped and closing NEVER
 *    prompts "discard changes" — there is nothing to discard.
 */

import { Dialog } from "./dialog.js";
import { registerSurface, type SurfaceScope } from "../core/scope.js";
import { t } from "../features/i18n.js";
import { attachInputExpand } from "./input-expand.js";
import { escapeHtml } from "../core/text.js";
import { lucideIcon } from "./primitives.js";

export interface PanelEditorOptions {
  /** Force-show / force-hide the top-bar back arrow on a main page
   *  (sub-pages ignore `false`).  Omit for the unified default. */
  back?: boolean;
  /** Sub-page marker: the back arrow is mandatory. */
  subPage?: boolean;
  /** `"none"` = real-time page: drop the footer, no discard-prompt. */
  footer?: "save" | "none";
}

/** The arrow rule, as a function: sub-pages always, explicit `back` wins on
 *  main pages, otherwise the arrow shows only when there is no Save/Cancel
 *  footer (real-time pages exit through the arrow). */
export function panelBackVisibility(chrome?: PanelEditorOptions): boolean {
  const isSubPage = chrome?.subPage === true;
  const noFooter = chrome?.footer === "none";
  return isSubPage ? true : chrome?.back !== undefined ? chrome.back : noFooter;
}

/** Optional probes supplied by editors whose draft state lives outside the
 *  DOM controls (folded sub-pages, custom pickers rendered as plain divs).
 *  Each probe returns a stable string; the guard appends them to the DOM
 *  fingerprint so every exit path sees the same dirty state. */
const DIRTY_PROBES = new WeakMap<HTMLElement, Array<() => string>>();

/** Attach a custom dirty probe to `root`. Callers normally use the handle's
 *  `registerDirtyProbe()` so the baseline is re-snapshotted immediately. */
export function registerPanelEditorDirtyProbe(root: HTMLElement, probe: () => string): void {
  const list = DIRTY_PROBES.get(root) ?? [];
  list.push(probe);
  DIRTY_PROBES.set(root, list);
}

/** Order-stable fingerprint of every editable control inside an editor.
 *  `querySelectorAll` walks in document order, and adding or removing a row
 *  changes the entry count, so structural edits read as dirty too. */
export function serializePanelEditorControls(root: HTMLElement): string {
  const parts: string[] = [];
  root.querySelectorAll<HTMLElement>(
    "input, textarea, [contenteditable], .settings-dropdown-wrap, .auto-push-gw-item, [data-pending-icon]"
  ).forEach((el) => {
    if (el.classList.contains("settings-dropdown-wrap")) {
      // Custom dropdowns: the permission picker keeps its current value on
      // the trigger (`data-value`), including before its option list is first
      // built; normal dropdowns mark the live item as `.selected`. Reading
      // both keeps opening a menu (without picking) from reading as dirty.
      const triggerVal = el.querySelector(".settings-dropdown-trigger")?.getAttribute("data-value");
      const sel = el.querySelector(".settings-dropdown-item.selected");
      parts.push(`dd:${triggerVal !== null ? triggerVal : (sel?.getAttribute("data-value") ?? "")}`);
    } else if (el.classList.contains("auto-push-gw-item")) {
      // Shared multi-select rows (model selection / push gateways): the
      // selection lives in a class, not in a form control.
      parts.push(`sel:${el.classList.contains("selected") ? "1" : "0"}`);
    } else if (el.hasAttribute("data-pending-icon")) {
      // Workspace settings stages a picked icon on this node. Fingerprint a
      // compact slice so a data URL does not bloat/value every keystroke.
      const icon = el.getAttribute("data-pending-icon") || "";
      parts.push(`icon:${icon.length}:${icon.slice(0, 96)}:${icon.slice(-32)}`);
    } else if (el.tagName === "TEXTAREA") {
      parts.push(`v:${(el as HTMLTextAreaElement).value}`);
    } else if (el.tagName === "INPUT") {
      const inp = el as HTMLInputElement;
      parts.push(inp.type === "checkbox" || inp.type === "radio" ? `cb:${inp.checked}` : `v:${inp.value}`);
    } else {
      parts.push(`v:${el.textContent ?? ""}`);
    }
  });
  const probes = DIRTY_PROBES.get(root);
  if (probes && probes.length > 0) {
    parts.push(`probes:${probes.map((probe) => probe()).join("\u0001")}`);
  }
  return parts.join("\u0000");
}

/** Options for {@link createPanelEditorGuard}. */
export interface PanelEditorGuardOptions {
  /** Display name used in the discard-confirmation message. */
  title: string;
  /** Close callback, run only after the dirty check passes. */
  onClose(): void;
  /** `false` disables the prompt (real-time surfaces such as `footer: "none"`). */
  prompt?: boolean;
  /** Shared dirty-baseline map (settings feeds one map for all editors). */
  baselines?: { get(key: HTMLElement): string | undefined; set(key: HTMLElement, value: string): unknown };
  /** Explicit ownership for the discard confirmation. Omit to inherit the
   *  default surface scope (settings panel / active content view); custom
   *  page overlays pass `"session"` so the prompt stays on that page. */
  scope?: SurfaceScope;
}

/** Shared dirty-state + discard-confirmation guard for every editable dialog
 *  (panel editors, settings modal forms, custom overlays). All Cancel/Back
 *  entry points must go through `requestClose()` so the interception lives in
 *  one place instead of being re-implemented per dialog. */
export interface PanelEditorGuard {
  isDirty(): boolean;
  rebaseline(): void;
  registerDirtyProbe(probe: () => string): void;
  /** Run the dirty check and close when confirmed; resolves `true` when the
   *  dialog actually closed, `false` when the user chose to stay. */
  requestClose(): Promise<boolean>;
}

export function createPanelEditorGuard(root: HTMLElement, opts: PanelEditorGuardOptions): PanelEditorGuard {
  const baselines = opts.baselines ?? new Map<HTMLElement, string>();
  baselines.set(root, serializePanelEditorControls(root));
  const isDirty = (): boolean => serializePanelEditorControls(root) !== baselines.get(root);
  const rebaseline = (): void => { baselines.set(root, serializePanelEditorControls(root)); };
  const registerDirtyProbe = (probe: () => string): void => {
    registerPanelEditorDirtyProbe(root, probe);
    rebaseline();
  };
  const requestClose = async (): Promise<boolean> => {
    if (opts.prompt !== false && isDirty()) {
      const ok = await Dialog.confirm(
        t("sessionInner.closeUnsavedTitle"),
        t("sessionInner.closeUnsavedMessage", { name: opts.title }),
        {
          primary: t("sessionInner.discardChanges"),
          ...(opts.scope ? { scope: opts.scope } : {}),
        },
      );
      if (!ok) return false;
    }
    opts.onClose();
    return true;
  };
  return { isDirty, rebaseline, registerDirtyProbe, requestClose };
}



/**
 * Register a mounted `.panel-editor` as a panel-owned surface.
 *
 * This is the ONE place the panel-editor self-shelving contract lives:
 * hopping to another settings panel hides the editor with
 * `.panel-editor-off` (draft intact), returning re-shows it, and leaving
 * settings discards it through the scope host. `restore: true` marks the
 * editor as a draft surface; transient panel dialogs stay `restore: false`
 * and are discarded on a panel hop.
 */
export function registerPanelEditorSurface(
  editor: HTMLElement,
  panelKey: string,
  onClose: () => void,
): void {
  registerSurface(editor, {
    scope: "panel",
    panelKey,
    mode: "self",
    restore: true,
    onHide: () => editor.classList.add("panel-editor-off"),
    onShow: () => editor.classList.remove("panel-editor-off"),
    onClose,
  });
}

/** Everything the mount gives back: the pieces callers still resolve by
 *  hand (`querySelector`) plus the shared dirty state and exit. */
export interface PanelEditorHandle {
  /** The `.panel-editor` element (the overlay/container — callers tag it
   *  with whatever dataset they own, e.g. `data-panel`). */
  editor: HTMLElement;
  /** The inner `.toast-dialog` card. */
  card: HTMLElement;
  /** The title text span (`.panel-editor-title-text`). */
  titleEl: HTMLElement | null;
  /** The top-bar back arrow button (always present in the markup). */
  backBtn: HTMLButtonElement;
  /** True when any control differs from the mount-time snapshot. */
  isDirty(): boolean;
  /** Re-snapshot the baseline (after persisting, restoring a snapshot…). */
  rebaseline(): void;
  /** Add a custom dirty probe and include its current state in the baseline. */
  registerDirtyProbe(probe: () => string): void;
  /** Swap the title text (view swaps that keep one card). */
  setTitle(text: string): void;
  /** The unified exit: prompt-if-dirty (only when a footer exists), then
   *  `onClose`. Same routine the arrow and cancel button run. Resolves `true`
   *  when closed, `false` when the user kept editing. */
  requestClose(): Promise<boolean>;
  /** Close without any prompt — for Save handlers that already committed. */
  close(): void;
}

export interface MountPanelEditorOpts {
  /** Card title (escaped into the header). */
  title: string;
  /** Body markup, dropped into `.dialog-body` verbatim. */
  bodyHtml: string;
  /** Wide card variant (`dialog-wide`). */
  wide?: boolean;
  /** Chrome options — the arrow / footer rules. */
  chrome?: PanelEditorOptions;
  /** Extra class(es) on the `.toast-dialog` card. */
  cardClass?: string;
  /** Custom footer buttons (default: Cancel + Confirm with
   *  `#dialog-form-cancel` / `#dialog-form-ok` ids). */
  footerButtonsHtml?: string;
  /** Selector for the "cancel" role when `footerButtonsHtml` is used
   *  (default `#dialog-form-cancel`). */
  cancelSelector?: string;
  /** Inline style on the body (the standard flex-column scroll track;
   *  pass `""` to keep the body styled purely by the stylesheet). */
  bodyStyle?: string;
  /** Dirty baselines owned by the mount. Pass a caller-owned map to share
   *  dirty state across flavours (settings feeds one map for all editors;
   *  a WeakMap works too — only get/set are used). */
  baselines?: { get(key: HTMLElement): string | undefined; set(key: HTMLElement, value: string): unknown };
  /** Editor-level close; must remove the editor from the DOM. */
  onClose(): void;
  /** Take over the back arrow entirely (reader-style trail navigation);
   *  default runs {@link PanelEditorHandle.requestClose}. */
  onBack?: () => void;
  /** Do not wire the arrow at all (`data-action` delegation handles it). */
  wireBack?: boolean;
}

/** Build + mount one editor card into `host`.  Appends, wires the chrome
 *  (arrow per the unified rule, footer, input expand + autogrow, icons) and
 *  the shared exit guard.  For settings, the panel-editor CSS applies via
 *  the `.panel-editor` class; the same grammar works over `#main-content`
 *  anywhere else (market), which is the point: one contract, one markup. */
export function mountPanelEditor(host: HTMLElement, opts: MountPanelEditorOpts): PanelEditorHandle {
  const chrome = opts.chrome ?? {};
  const isSubPage = chrome.subPage === true;
  const noFooter = chrome.footer === "none";
  const showBack = panelBackVisibility(chrome);

  const editor = document.createElement("div");
  editor.className = "panel-editor";
  // Same mount pattern as `.encre-dialog-overlay`: a direct child of a
  // stable positioned container, so `inset: 0` covers the surface the
  // underlying panel occupies regardless of what that panel is doing.
  editor.innerHTML = `
    <div class="toast-dialog ${opts.wide ? 'dialog-wide' : ''} panel-editor-dialog encre-dialog-card${opts.cardClass ? " " + opts.cardClass : ""}">
      <div class="toast-title panel-editor-title">
        <button type="button" class="btn-icon btn-icon--sm panel-editor-back" style="${showBack ? "" : "display:none"}" data-tooltip="${escapeHtml(t("sidebar.back"))}">
          ${lucideIcon("arrow-left")}
        </button>
        <span class="panel-editor-title-text">${escapeHtml(opts.title)}</span>
      </div>
      <div class="dialog-body"${opts.bodyStyle === undefined ? ' style="display:flex;flex-direction:column;width:100%;flex:1 1 auto;min-height:0;box-sizing:border-box"' : (opts.bodyStyle ? ` style="${opts.bodyStyle}"` : "")}>${opts.bodyHtml}</div>
      <div class="dialog-footer"${noFooter ? ' style="display:none"' : ""}>${opts.footerButtonsHtml ?? `
        <button class="btn" id="dialog-form-cancel">${t("common.cancel")}</button>
        <button class="btn btn--primary" id="dialog-form-ok">${t("common.confirm")}</button>`}
      </div>
    </div>`;
  host.appendChild(editor);

  const card = editor.querySelector(".toast-dialog") as HTMLElement;
  const titleEl = editor.querySelector(".panel-editor-title-text") as HTMLElement | null;
  const backBtn = editor.querySelector(".panel-editor-back") as HTMLButtonElement;

  // Same wiring as the modal flavour, so every dialog built on this entry
  // (expand toggle, auto-grow, lucide icons) behaves identically.
  attachInputExpand(editor);

  editor.querySelectorAll("textarea").forEach((ta) => {
    let raf = 0;
    const autoResize = () => {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        ta.style.height = "auto";
        ta.style.height = Math.min(ta.scrollHeight, 300) + "px";
      });
    };
    ta.addEventListener("input", autoResize);
    autoResize();
  });

  // Auto-resize contenteditable prompt-inputs in editors
  editor.querySelectorAll(".prompt-input[contenteditable]").forEach((el) => {
    const ph = el.parentElement?.querySelector(".prompt-placeholder") as HTMLElement;
    let raf = 0;
    const update = () => {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        (el as HTMLElement).style.height = "auto";
        (el as HTMLElement).style.height = Math.min((el as HTMLElement).scrollHeight, 300) + "px";
        if (ph) {
          ph.classList.toggle("hidden", (el.textContent || "").trim().length > 0);
        }
      });
    };
    el.addEventListener("input", update);
    update();
  });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: editor });
  }

  // ── Dirty state + unified exit guard ─────────────────────────────────
  // ONLY pages that own Save/Cancel buttons prompt on the way out — their
  // changes are pending until Save commits them.  Real-time pages
  // (`footer: "none"`) persisted every change the moment it was made, so
  // the arrow closes silently — no "discard changes" nag.  (Sub-pages route the
  // arrow through capture listeners BEFORE this handler; the guard here is
  // the editor-level exit, unchanged.)
  const guard = createPanelEditorGuard(editor, {
    title: opts.title,
    prompt: !noFooter,
    baselines: opts.baselines,
    onClose: opts.onClose,
  });

  if (opts.wireBack !== false) {
    backBtn.addEventListener("click", () => { void (opts.onBack ? opts.onBack() : guard.requestClose()); });
  }
  if (!noFooter) {
    editor.querySelector(opts.cancelSelector ?? "#dialog-form-cancel")
      ?.addEventListener("click", () => { void guard.requestClose(); });
  }

  return {
    editor, card, titleEl, backBtn,
    isDirty: guard.isDirty,
    rebaseline: guard.rebaseline,
    registerDirtyProbe: guard.registerDirtyProbe,
    setTitle: (text) => { if (titleEl) titleEl.textContent = text; },
    requestClose: guard.requestClose,
    close: opts.onClose,
  };
}
