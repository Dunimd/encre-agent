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
 * Container-aware modal dialog system with priority queues.
 *
 * Every dialog declares the SCOPE it belongs to — `app` for global actions
 * (fixed overlay on <body>, whole window), `session` for one conversation and
 * `panel` for one settings panel (docked into the active content view root —
 * chat/settings, automation or market — so it covers only the page it belongs
 * to). The scope decides both where it paints and what happens to it when the
 * user switches views (see core/scope.ts). `options.container` naming a
 * content root docks the same way; `container` + `inline: true` docks inside a
 * widget (a sidebar, a tab body); any other bare container only owns the
 * overlay's queue/lifecycle.
 *
 * Each mount element maintains its own independent priority queue, so dialogs
 * from different scopes can coexist (e.g. one global confirm and one session
 * permission prompt). Within a single queue only one modal dialog is visible
 * at a time; when it is dismissed the next-highest-priority dialog from that
 * queue is shown automatically.
 *
 * z-index values are assigned from a global monotonically-increasing
 * counter so that later dialogs always stack above earlier ones, regardless
 * of which container they live in.
 *
 * Progress dialogs use a separate overlay layer per container and do not
 * participate in the modal queue — they can coexist with a modal dialog in
 * the same container.
 */

import { t } from "../features/i18n.js";
import { removeAnimated } from "./animate.js";
import { modelFormLabel, modelFormRow, spinnerHtml } from "./primitives.js";
import { escapeHtml } from "../core/text.js";
import {
  currentSurfacePanel,
  defaultSurfaceScope,
  hasSurface,
  isContentSurfaceRoot,
  registerSurface,
  surfaceRoot,
  unregisterSurface,
  type SurfaceScope,
} from "../core/scope.js";

type Resolve<T> = (value: T) => void;

/** Priority level for modal dialogs. */
export type DialogPriority = "low" | "normal" | "high" | "critical";

const PRIORITY_RANK: Record<DialogPriority, number> = {
  low: 0,
  normal: 1,
  high: 2,
  critical: 3,
};

/** Monotonic id source so `promptFields` labels can `for=` their input. */
let promptFieldSeq = 0;

// ── Options ──────────────────────────────────────────────────────────────

export interface DialogOptions {
  priority?: DialogPriority;
  /** Explicit paint target. Leave unset to mount by scope: app-scope dialogs
   *  paint a fixed overlay on <body> over the whole window; session/panel
   *  dialogs dock into the active content view root (chat/settings,
   *  automation or market) so they only cover the page they belong to.
   *  Passing one of those content roots as `container` also docks the dialog
   *  there; `inline: true` docks inside a narrow widget host; any other bare
   *  container only owns the overlay's queue/lifecycle and keeps a fixed
   *  window-level paint. */
  container?: HTMLElement;
  inline?: boolean;
  /** Who this dialog belongs to. Defaults to the view the user is in: the
   *  open settings panel, otherwise the active conversation. */
  scope?: SurfaceScope;
  /** Session-scope only: the backend is waiting on this answer, so keep the
   *  dialog alive across a switch to another conversation (it comes back only
   *  while that session is still running). */
  restore?: boolean;
  /** Extra element appended to the right edge of the title row (e.g. an
   *  inline action button such as a search toggle). */
  titleExtra?: HTMLElement;
}

export interface ConfirmOptions extends DialogOptions {
  primary?: string;
  secondary?: string;
}

export interface PromptOptions extends DialogOptions {
  primary?: string;
  secondary?: string;
  placeholder?: string;
  inputClass?: string;
  defaultValue?: string;
}

export interface ConfirmInstallOptions extends DialogOptions {
  primary?: string;
  secondary?: string;
  hint?: string;
}

export interface TripleConfirmOptions extends DialogOptions {
  primary?: string;
  tertiary?: string;
  secondary?: string;
}

export interface ProgressOptions {
  cancellable?: boolean;
  onCancel?: () => void;
  indeterminate?: boolean;
  container?: HTMLElement;
  scope?: SurfaceScope;
  restore?: boolean;
}

export interface ProgressHandle {
  update(progress: number, message?: string): void;
  setMessage(message: string): void;
  setSubMessage(message: string): void;
  succeed(message: string): void;
  fail(message: string): void;
  cancel(): void;
}

// ── Internal queue ──────────────────────────────────────────────────────

interface ModalEntry {
  priority: DialogPriority;
  build: () => HTMLElement;
  resolve: Resolve<any>;
  reject: (reason?: any) => void;
  scope: SurfaceScope;
  panelKey: string;
  restore: boolean;
}

interface ContainerState {
  queue: ModalEntry[];
  currentOverlay: HTMLElement | null;
  currentResolve: Resolve<any> | null;
  currentScope: SurfaceScope | null;
  currentPanelKey: string;
}

/**
 * Static collection of modal dialog builders.
 *
 * Every method returns a Promise that resolves when the user dismisses the
 * dialog. Modal dialogs are queued by priority per container and displayed
 * one at a time per container.
 */
export class Dialog {
  private static containerStates: Map<HTMLElement, ContainerState> = new Map();
  private static progressOverlays: Map<HTMLElement, HTMLElement> = new Map();
  private static progressScopes: Map<HTMLElement, SurfaceScope> = new Map();
  /**
   * Global z-index counter, incremented for every overlay so later dialogs
   * always stack above earlier ones. The start value sits above every other
   * app layer — toast-overlay form dialogs (9999), the workspace manager
   * overlay (10000) and its context menu (10050), notification toasts
   * (10000) — while staying below the custom tooltip (2147483647), which is
   * a non-blocking hover aid and may legitimately appear over dialogs.
   */
  private static zCounter: number = 100000;

  // ── Mount + scope helpers ─────────────────────────────────────────

  /**
   * Turn the caller's declaration into a concrete mount: the scope decides the
   * default paint target, and an explicit `container` only ever overrides
   * WHERE the dialog is painted — never what owns it.
   */
  private static resolveMount(opts?: DialogOptions & ProgressOptions): {
    container: HTMLElement;
    scope: SurfaceScope;
    panelKey: string;
    restore: boolean;
    docked: boolean;
  } {
    const scope = opts?.scope || defaultSurfaceScope();
    // Ownership decides the paint target:
    //  - `app` dialogs are window-level: fixed overlay on <body>, covering
    //    the whole app including header, sidebar and dock.
    //  - `session` / `panel` dialogs belong to a page: they mount into the
    //    active content view root (`#main-content` for chat/settings,
    //    `#automation-view` / `#market-view` when those pages are open) and
    //    paint `absolute`, so the scrim only covers that page while the app
    //    chrome stays intact.
    //  - an explicit `container` naming a content root docks the same way;
    //    `inline: true` docks into a narrow widget host; any other bare
    //    container keeps the legacy window-level fixed paint.
    const container = opts?.container
      || ((opts?.inline || scope !== "app") ? surfaceRoot(scope) : document.body);
    return {
      container,
      scope,
      panelKey: scope === "panel" ? currentSurfacePanel() : "",
      restore: opts?.restore ?? false,
      docked: opts?.container
        ? (!!opts?.inline || isContentSurfaceRoot(opts.container))
        : container !== document.body,
    };
  }

  private static getContainerState(container: HTMLElement): ContainerState {
    let cs = this.containerStates.get(container);
    if (!cs) {
      cs = {
        queue: [],
        currentOverlay: null,
        currentResolve: null,
        currentScope: null,
        currentPanelKey: "",
      };
      this.containerStates.set(container, cs);
    }
    return cs;
  }

  // ── DOM helpers ─────────────────────────────────────────────────────

  private static makeOverlay(docked = false): HTMLElement {
    const overlay = document.createElement("div");
    overlay.className = docked ? "encre-dialog-overlay encre-dialog-overlay--docked" : "encre-dialog-overlay";
    return overlay;
  }

  private static card(overlay: HTMLElement): HTMLElement {
    const card = document.createElement("div");
    card.className = "encre-dialog-card";
    overlay.appendChild(card);
    return card;
  }

  private static titleEl(card: HTMLElement, text: string): void {
    const h = document.createElement("h3");
    h.className = "encre-dialog-title";
    h.textContent = text;
    card.appendChild(h);
  }

  private static bodyEl(card: HTMLElement, text: string): void {
    const p = document.createElement("p");
    p.className = "encre-dialog-body";
    p.textContent = text;
    card.appendChild(p);
  }

  private static buttons(card: HTMLElement, primary: string, secondary: string): {
    primaryBtn: HTMLButtonElement;
    secondaryBtn: HTMLButtonElement | null;
    footer: HTMLElement;
  } {
    const footer = document.createElement("div");
    footer.className = "encre-dialog-footer";
    card.appendChild(footer);

    let sec: HTMLButtonElement | null = null;
    if (secondary) {
      sec = document.createElement("button");
      sec.className = "btn";
      sec.textContent = secondary;
      footer.appendChild(sec);
    }

    const pri = document.createElement("button");
    pri.className = "btn btn--primary";
    pri.textContent = primary;
    footer.appendChild(pri);

    return { primaryBtn: pri, secondaryBtn: sec, footer };
  }

  /** Apply inline card styling (smaller card for narrow containers). */
  private static applyInline(overlay: HTMLElement, card: HTMLElement): void {
    card.classList.add("encre-dialog-card--inline");
  }

  // ── Queue management (per-container) ────────────────────────────────

  /**
   * Show the highest-priority entry from the container's queue, if any and
   * if no modal dialog is currently visible in that container.
   */
  private static processQueue(container: HTMLElement): void {
    const cs = this.getContainerState(container);
    const activePanel = currentSurfacePanel();
    // Drop queued panel dialogs whose panel is no longer active. A dialog
    // queued on one settings panel must never surface on another panel (or
    // outside settings) when the queue advances.
    for (let i = cs.queue.length - 1; i >= 0; i--) {
      const entry = cs.queue[i];
      if (entry.scope === "panel" && entry.panelKey && entry.panelKey !== activePanel) {
        cs.queue.splice(i, 1);
        entry.resolve(undefined);
      }
    }
    // A panel re-render can wipe a mounted overlay without dismissing it.
    // Treat an overlay that is both out of the DOM and no longer owned as
    // closed (resolve as cancelled) so the per-container queue cannot
    // deadlock: otherwise every later dialog would queue forever behind a node
    // that no longer exists. A surface the scope host is only shelving stays
    // registered, so it keeps its slot — and its unanswered promise — instead
    // of being silently cancelled because a session switch took it off-screen.
    if (cs.currentOverlay && !cs.currentOverlay.isConnected && !hasSurface(cs.currentOverlay)) {
      cs.currentOverlay = null;
      cs.currentScope = null;
      cs.currentPanelKey = "";
      const staleResolve = cs.currentResolve;
      cs.currentResolve = null;
      if (staleResolve) staleResolve(undefined);
    }
    if (cs.currentOverlay) {
      // A panel-scoped overlay that survived its panel (e.g. a queued picker
      // opened before the panel switched) is closed, never re-shown.
      if (cs.currentScope === "panel" && cs.currentPanelKey && cs.currentPanelKey !== activePanel) {
        const staleOverlay = cs.currentOverlay;
        this.forceDismiss(container, staleOverlay);
        return;
      }
      return;
    }
    if (cs.queue.length === 0) return;

    let bestIdx = 0;
    let bestRank = PRIORITY_RANK[cs.queue[0].priority];
    for (let i = 1; i < cs.queue.length; i++) {
      const r = PRIORITY_RANK[cs.queue[i].priority];
      if (r > bestRank) {
        bestRank = r;
        bestIdx = i;
      }
    }

    const entry = cs.queue.splice(bestIdx, 1)[0];
    const overlay = entry.build();
    cs.currentOverlay = overlay;
    cs.currentResolve = entry.resolve;
    cs.currentScope = entry.scope;
    cs.currentPanelKey = entry.panelKey;
    overlay.style.zIndex = String(++this.zCounter);
    container.appendChild(overlay);
    registerSurface(overlay, {
      scope: entry.scope,
      ...(entry.scope === "panel" ? { panelKey: entry.panelKey } : {}),
      parent: container,
      restore: entry.restore,
      onClose: () => this.forceDismiss(container, overlay),
    });
  }

  /**
   * Close a dialog that the scope host decided cannot survive — its session
   * went idle, or its view was destroyed. The node leaves at once (the view
   * switch already took it away, so there is nothing to animate) and its
   * promise settles as cancelled, which every caller already treats as
   * "the user did not confirm".
   */
  private static forceDismiss(container: HTMLElement, overlay: HTMLElement): void {
    const cs = this.getContainerState(container);
    unregisterSurface(overlay);
    overlay.remove();
    if (cs.currentOverlay === overlay) {
      cs.currentOverlay = null;
      cs.currentScope = null;
      cs.currentPanelKey = "";
      const resolve = cs.currentResolve;
      cs.currentResolve = null;
      resolve?.(undefined);
    }
    this.processQueue(container);
  }

  /**
   * Dismiss the currently visible modal dialog in the given container
   * (remove overlay, resolve its promise, and show the next queued dialog
   * for that container).
   */
  private static dismissCurrent(container: HTMLElement, value: any): void {
    const cs = this.getContainerState(container);
    if (!cs.currentOverlay) return;
    const overlay = cs.currentOverlay;
    const resolve = cs.currentResolve;
    this.dismissAnimated(container, overlay, () => {
      if (resolve) resolve(value);
    });
  }

  /**
   * Play the dialog's shared exit motion on `overlay`, then detach it and
   * settle the container: release the overlay/resolve slot, resolve the
   * dialog's promise and paint the next queued dialog.
   *
   * The slot is only released once the node is gone, so a dialog enqueued by
   * the resolution continuation cannot be painted on top of the one still
   * fading out, and dismissing the same overlay twice is a no-op — the first
   * dismissal wins (`removeAnimated` bails on the marker class).
   */
  private static dismissAnimated(
    container: HTMLElement,
    overlay: HTMLElement,
    settle: () => void,
  ): void {
    removeAnimated(
      overlay,
      () => {
        unregisterSurface(overlay);
        const cs = this.getContainerState(container);
        if (cs.currentOverlay === overlay) {
          cs.currentOverlay = null;
          cs.currentResolve = null;
          cs.currentScope = null;
          cs.currentPanelKey = "";
        }
        settle();
        this.processQueue(container);
      },
      "encre-dialog-dismissing",
    );
  }

  /**
   * Enqueue a modal dialog into the container's queue. When it reaches the
   * front of the queue, `build` is called to create the overlay element
   * which is appended to the container. The overlay is automatically
   * removed when the dialog is dismissed.
   */
  private static enqueue<T>(
    mount: { container: HTMLElement; scope: SurfaceScope; panelKey: string; restore: boolean },
    priority: DialogPriority,
    build: (resolve: Resolve<T>) => HTMLElement,
  ): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      const cs = this.getContainerState(mount.container);
      cs.queue.push({
        priority,
        build: () => build(resolve),
        resolve,
        reject,
        scope: mount.scope,
        panelKey: mount.panelKey,
        restore: mount.restore,
      });
      this.processQueue(mount.container);
    });
  }

  /**
   * Cancel every dialog and progress card owned by `scope`: queued entries are
   * settled as cancelled, mounted overlays are removed immediately, and
   * progress cards are torn down. Used when leaving settings (panel scope) so
   * an unanswered confirm or picker can never resurface later.
   */
  static cancelScope(scope: SurfaceScope): void {
    for (const [container, cs] of [...this.containerStates]) {
      const keep: ModalEntry[] = [];
      for (const entry of cs.queue) {
        if (entry.scope === scope) entry.resolve(undefined);
        else keep.push(entry);
      }
      cs.queue = keep;
      if (cs.currentOverlay && cs.currentScope === scope) {
        const overlay = cs.currentOverlay;
        this.forceDismiss(container, overlay);
      }
    }
    for (const [container, overlay] of [...this.progressOverlays]) {
      if (this.progressScopes.get(overlay) !== scope) continue;
      unregisterSurface(overlay);
      overlay.remove();
      this.progressOverlays.delete(container);
      this.progressScopes.delete(overlay);
    }
  }

  // ── Public API ─────────────────────────────────────────────────────

  /**
   * Shows a confirm dialog; resolves `true` for the primary button,
   * `false` otherwise.
   *
   * @param options.container - Widget container for the dialog's overlay and
   *                            queue. With `inline: true` the overlay docks
   *                            inside it (must be a positioned element);
   *                            without `inline` it stays a window-level fixed
   *                            overlay owned by that container. Defaults to
   *                            <body> for `app` scope and the content area
   *                            (`#main-content`) for session / panel scope.
   * @param options.inline    - Use smaller card styling + click-outside-to-
   *                            dismiss (for narrow containers like sidebars).
   */
  static confirm(
    title: string,
    message: string,
    options?: ConfirmOptions,
  ): Promise<boolean> {
    const mount = this.resolveMount(options);
    return this.enqueue<boolean>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);
      this.bodyEl(card, message);
      const { primaryBtn, secondaryBtn } = this.buttons(
        card,
        options?.primary || t("dialog.confirm"),
        options?.secondary ?? t("dialog.cancel"),
      );

      const done = (val: boolean) => {
        this.dismissAnimated(mount.container, overlay, () => resolve(val));
      };

      primaryBtn.addEventListener("click", () => done(true));
      if (secondaryBtn) secondaryBtn.addEventListener("click", () => done(false));
      primaryBtn.focus();

      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") done(false);
      });
      if (options?.inline) {
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) done(false);
        });
      }

      return overlay;
    });
  }

  /**
   * Shows a confirm dialog confined to a given container (e.g. the session
   * sidebar) instead of the full screen. Convenience wrapper around
   * {@link confirm} with inline styling enabled.
   */
  static confirmIn(
    container: HTMLElement,
    title: string,
    message: string,
    options?: { primary?: string; secondary?: string },
  ): Promise<boolean> {
    return this.confirm(title, message, { ...options, container, inline: true });
  }

  /**
   * Shows a text-input prompt; resolves the entered value, or `null` on
   * cancel.
   */
  static prompt(
    title: string,
    message: string,
    options?: PromptOptions,
  ): Promise<string | null> {
    const mount = this.resolveMount(options);
    return this.enqueue<string | null>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);
      this.bodyEl(card, message);

      const input = document.createElement("input");
      input.type = "text";
      input.className = `encre-dialog-input${options?.inputClass ? ` ${options.inputClass}` : ""}`;
      input.value = options?.defaultValue ?? "";
      if (options?.placeholder) input.placeholder = options.placeholder;
      card.appendChild(input);

      const { primaryBtn, secondaryBtn } = this.buttons(
        card,
        options?.primary || t("dialog.save"),
        options?.secondary ?? t("dialog.cancel"),
      );

      const done = (val: string | null) => {
        this.dismissAnimated(mount.container, overlay, () => resolve(val));
      };

      primaryBtn.addEventListener("click", () => done(input.value));
      if (secondaryBtn) secondaryBtn.addEventListener("click", () => done(null));
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") done(input.value);
        if (e.key === "Escape") done(null);
      });
      setTimeout(() => {
        input.focus();
        input.setSelectionRange(0, input.value.length);
      }, 100);

      // Confirm-style dialogs never close on scrim clicks — the answer must
      // come from the buttons. Only inline sidebars keep click-outside.
      if (options?.inline) {
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) done(null);
        });
      }

      return overlay;
    });
  }

  /**
   * Inline prompt (inside a sidebar container, not a full-screen modal).
   * Convenience wrapper around {@link prompt} with inline styling enabled.
   */
  static promptIn(
    container: HTMLElement,
    title: string,
    message: string,
    defaultValue = "",
    options?: { primary?: string; secondary?: string; placeholder?: string; inputClass?: string },
  ): Promise<string | null> {
    return this.prompt(title, message, { ...options, defaultValue, container, inline: true });
  }

  /**
   * Multi-field prompt: one modal with several labeled text inputs, returned
   * together on save. Used where two sequential prompts are clunky — e.g. the
   * ESD browser bookmark editor must show Name and URL side by side so both
   * are visibly editable in a single dialog.
   *
   * Each field reuses the shared form components (`modelFormRow` /
   * `modelFormLabel` / `.model-form-input`, the same markup every settings and
   * provider dialog uses); a field with `onBrowse` reuses the review form's
   * `.si-review-field-row` + `.btn` folder picker row.
   *
   * Resolves the array of field values on save, or `null` when cancelled.
   */
  static promptFields(
    title: string,
    fields: Array<{ label: string; value?: string; placeholder?: string; required?: boolean; onBrowse?: () => Promise<string | null> }>,
    options?: DialogOptions & { primary?: string; secondary?: string },
  ): Promise<string[] | null> {
    const mount = this.resolveMount(options);
    return this.enqueue<string[] | null>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);

      const inputs: HTMLInputElement[] = [];
      // Render every field with the app's shared form components — one
      // `.model-form-row` carrying a `.model-form-label` + `.model-form-input`
      // (`modelFormRow`/`modelFormLabel`), the exact markup every settings and
      // provider dialog uses. A field with `onBrowse` reuses the review form's
      // `.si-review-field-row` + shared `.btn` folder-picker row.
      const formEl = document.createElement("div");
      formEl.innerHTML = fields
        .map((f, idx) => {
          const id = `encre-dialog-field-${++promptFieldSeq}`;
          const control =
            `<input id="${id}" type="text" class="model-form-input" value="${escapeHtml(f.value ?? "")}"` +
            `${f.placeholder ? ` placeholder="${escapeHtml(f.placeholder)}"` : ""}` +
            `${f.required ? " required" : ""} autocomplete="off" />`;
          const row = f.onBrowse
            ? `<div class="si-review-field-row">${control}<button type="button" class="btn" data-browse="${idx}">${escapeHtml(t("settings.chooseFolder"))}</button></div>`
            : control;
          return modelFormRow(
            `${modelFormLabel(id)}${escapeHtml(f.label)}${f.required ? ' <span class="model-form-required">*</span>' : ""}</label>${row}`,
          );
        })
        .join("");
      card.appendChild(formEl);
      inputs.push(...Array.from(formEl.querySelectorAll<HTMLInputElement>("input.model-form-input")));
      formEl.querySelectorAll<HTMLButtonElement>("button[data-browse]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.dataset.browse);
          void fields[idx]?.onBrowse?.().then((picked) => {
            if (picked && inputs[idx]) inputs[idx].value = picked;
          });
        });
      });

      const { primaryBtn, secondaryBtn } = this.buttons(
        card,
        options?.primary || t("dialog.save"),
        options?.secondary ?? t("dialog.cancel"),
      );

      const readAll = () => inputs.map((i) => i.value);
      const validate = () => {
        for (const input of inputs) {
          if (!input.reportValidity()) {
            input.focus();
            return false;
          }
        }
        return true;
      };
      const done = (vals: string[] | null) => {
        this.dismissAnimated(mount.container, overlay, () => resolve(vals));
      };

      primaryBtn.addEventListener("click", () => {
        if (validate()) done(readAll());
      });
      if (secondaryBtn) secondaryBtn.addEventListener("click", () => done(null));
      inputs.forEach((input, idx) => {
        input.addEventListener("keydown", (e) => {
          if (e.key === "Enter" && validate()) done(readAll());
          if (e.key === "Escape") done(null);
          // Enter in any field submits; keep the focus flow natural.
          if (e.key === "Enter" && idx < inputs.length - 1) e.preventDefault();
        });
      });
      setTimeout(() => {
        inputs[0]?.focus();
        inputs[0]?.setSelectionRange(0, inputs[0].value.length);
      }, 100);

      if (options?.inline) {
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) done(null);
        });
      }

      return overlay;
    });
  }

  /** Shows an informational alert with a single OK button. */
  static alert(
    title: string,
    message: string,
    options?: DialogOptions,
  ): Promise<void> {
    const mount = this.resolveMount(options);
    return this.enqueue<void>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);
      this.bodyEl(card, message);
      const { primaryBtn } = this.buttons(card, t("dialog.ok"), "");

      const done = () => {
        this.dismissAnimated(mount.container, overlay, () => resolve());
      };

      primaryBtn.addEventListener("click", done);
      primaryBtn.focus();
      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape" || e.key === "Enter") done();
      });

      return overlay;
    });
  }

  // ── Engine / driver install prompt ──────────────────────────────────

  /**
   * Confirm dialog variant used for engine/driver install prompts.
   */
  static confirmInstall(
    title: string,
    body: string,
    options?: ConfirmInstallOptions,
  ): Promise<boolean> {
    const mount = this.resolveMount(options);
    return this.enqueue<boolean>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);
      this.bodyEl(card, body);
      if (options?.hint) {
        const hint = document.createElement("p");
        hint.className = "encre-dialog-hint";
        hint.textContent = options.hint;
        card.appendChild(hint);
      }
      const { primaryBtn, secondaryBtn } = this.buttons(
        card,
        options?.primary || t("dialog.confirm"),
        options?.secondary ?? t("dialog.cancel"),
      );

      const done = (val: boolean) => {
        this.dismissAnimated(mount.container, overlay, () => resolve(val));
      };

      primaryBtn.addEventListener("click", () => done(true));
      if (secondaryBtn) secondaryBtn.addEventListener("click", () => done(false));
      primaryBtn.focus();

      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") done(false);
      });
      if (options?.inline) {
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) done(false);
        });
      }

      return overlay;
    });
  }

  /**
   * Three-button confirm dialog. Resolves with the clicked button's key:
   * `"primary"`, `"secondary"`, or `"tertiary"`.
   */
  static tripleConfirm(
    title: string,
    body: string,
    options?: TripleConfirmOptions,
  ): Promise<"primary" | "tertiary" | "secondary"> {
    const mount = this.resolveMount(options);
    return this.enqueue<"primary" | "tertiary" | "secondary">(
      mount,
      options?.priority ?? "normal",
      (resolve) => {
        const overlay = this.makeOverlay(mount.docked);
        const card = this.card(overlay);
        if (options?.inline) this.applyInline(overlay, card);
        this.titleEl(card, title);
        this.bodyEl(card, body);

        const footer = document.createElement("div");
        footer.className = "encre-dialog-footer";
        card.appendChild(footer);

        let secBtn: HTMLButtonElement | null = null;
        if (options?.secondary) {
          secBtn = document.createElement("button");
          secBtn.className = "btn";
          secBtn.textContent = options.secondary;
          footer.appendChild(secBtn);
        }

        let terBtn: HTMLButtonElement | null = null;
        if (options?.tertiary) {
          terBtn = document.createElement("button");
          terBtn.className = "btn";
          terBtn.textContent = options.tertiary;
          footer.appendChild(terBtn);
        }

        const priBtn = document.createElement("button");
        priBtn.className = "btn btn--primary";
        priBtn.textContent = options?.primary || t("dialog.confirm");
        footer.appendChild(priBtn);

        const done = (choice: "primary" | "tertiary" | "secondary") => {
          this.dismissAnimated(mount.container, overlay, () => resolve(choice));
        };

        priBtn.addEventListener("click", () => done("primary"));
        if (secBtn) secBtn.addEventListener("click", () => done("secondary"));
        if (terBtn) terBtn.addEventListener("click", () => done("tertiary"));
        priBtn.focus();

        overlay.addEventListener("keydown", (e) => {
          if (e.key === "Escape") done("secondary");
        });
        if (options?.inline) {
          overlay.addEventListener("click", (e) => {
            if (e.target === overlay) done("secondary");
          });
        }

        return overlay;
      },
    );
  }

  // ── Progress dialog (separate layer per container) ──────────────────

  /**
   * Shows a progress dialog and returns a handle to drive it.
   *
   * Progress uses a dedicated overlay layer per container so it never
   * conflicts with modal dialogs in the same container.
   */
  static progress(
    title: string,
    initialMessage: string,
    options?: ProgressOptions,
  ): ProgressHandle {
    const mount = this.resolveMount(options);

    // Remove any existing progress overlay for this container
    const existing = this.progressOverlays.get(mount.container);
    if (existing) {
      unregisterSurface(existing);
      existing.remove();
      this.progressOverlays.delete(mount.container);
      this.progressScopes.delete(existing);
    }

    const overlay = document.createElement("div");
    overlay.className = mount.docked
      ? "encre-dialog-overlay encre-dialog-overlay--docked"
      : "encre-dialog-overlay";
    overlay.style.zIndex = String(++this.zCounter);
    this.progressOverlays.set(mount.container, overlay);
    this.progressScopes.set(overlay, mount.scope);
    overlay.onclick = (e) => {
      if (e.target !== overlay) return;
      if (options?.cancellable === false) return;
    };
    const card = this.card(overlay);
    card.classList.add("encre-dialog-card--progress");
    this.titleEl(card, title);

    const status = document.createElement("div");
    status.className = "encre-dialog-progress-status";
    status.textContent = initialMessage;
    card.appendChild(status);

    const track = document.createElement("div");
    track.className = "encre-dialog-progress-track";
    const fill = document.createElement("div");
    fill.className = "encre-dialog-progress-fill";
    if (options?.indeterminate) {
      track.classList.add("is-indeterminate");
      track.innerHTML = spinnerHtml();
    } else {
      track.appendChild(fill);
    }
    card.appendChild(track);

    const sub = document.createElement("div");
    sub.className = "encre-dialog-progress-sub";
    sub.textContent = "";
    card.appendChild(sub);

    const pct = document.createElement("span");
    pct.className = "encre-dialog-progress-pct";
    pct.textContent = options?.indeterminate ? "" : "0%";
    status.appendChild(pct);

    let cancelBtn: HTMLButtonElement | null = null;
    if (options?.cancellable !== false) {
      const footer = document.createElement("div");
      footer.className = "encre-dialog-footer";
      card.appendChild(footer);
      cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn";
      cancelBtn.textContent = t("dialog.cancel");
      cancelBtn.addEventListener("click", () => {
        handle.cancel();
      });
      footer.appendChild(cancelBtn);
    }

    let done = false;

    const close = () => {
      removeAnimated(
        overlay,
        () => {
          unregisterSurface(overlay);
          if (this.progressOverlays.get(mount.container) === overlay) {
            this.progressOverlays.delete(mount.container);
          }
          this.progressScopes.delete(overlay);
        },
        "encre-dialog-dismissing",
      );
    };

    const setFill = (value: number) => {
      const clamped = Math.max(0, Math.min(100, value));
      fill.style.width = `${clamped}%`;
    };

    const handle: ProgressHandle = {
      update(progress: number, message?: string) {
        if (done) return;
        if (!options?.indeterminate) {
          setFill(progress);
          pct.textContent = `${Math.round(progress)}%`;
        }
        if (message !== undefined)
          status.firstChild
            ? (status.firstChild.textContent = message)
            : (status.textContent = message);
        if (status.contains(pct) && !options?.indeterminate) {
          status.appendChild(pct);
        }
      },
      setMessage(message: string) {
        if (done) return;
        const text = document.createTextNode(message);
        status.insertBefore(text, status.firstChild);
        if (status.contains(pct) && !options?.indeterminate) {
          status.appendChild(pct);
        }
      },
      setSubMessage(message: string) {
        if (done) return;
        sub.textContent = message;
      },
      succeed(message: string) {
        if (done) return;
        done = true;
        setFill(100);
        pct.textContent = "100%";
        status.firstChild
          ? (status.firstChild.textContent = message)
          : (status.textContent = message);
        if (status.contains(pct)) status.appendChild(pct);
        track.classList.add("is-success");
        if (cancelBtn) {
          cancelBtn.textContent = t("dialog.ok");
          cancelBtn.removeEventListener("click", () => handle.cancel());
          cancelBtn.addEventListener("click", close);
        } else {
          setTimeout(close, 1200);
        }
      },
      fail(message: string) {
        if (done) return;
        done = true;
        status.firstChild
          ? (status.firstChild.textContent = message)
          : (status.textContent = message);
        if (status.contains(pct)) status.appendChild(pct);
        track.classList.add("is-fail");
        if (cancelBtn) {
          cancelBtn.textContent = t("dialog.ok");
          cancelBtn.removeEventListener("click", () => handle.cancel());
          cancelBtn.addEventListener("click", close);
        } else {
          setTimeout(close, 1800);
        }
      },
      cancel() {
        if (done) return;
        done = true;
        if (options?.onCancel) options.onCancel();
        close();
      },
    };

    overlay.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && options?.cancellable !== false) {
        handle.cancel();
      }
    });

    mount.container.appendChild(overlay);
    registerSurface(overlay, {
      scope: mount.scope,
      ...(mount.scope === "panel" ? { panelKey: mount.panelKey } : {}),
      parent: mount.container,
      restore: mount.restore,
      onClose: () => {
        unregisterSurface(overlay);
        overlay.remove();
        if (this.progressOverlays.get(mount.container) === overlay) {
          this.progressOverlays.delete(mount.container);
        }
        this.progressScopes.delete(overlay);
      },
    });

    return handle;
  }

  /** Shows a dialog whose body is an arbitrary HTML element; resolves on close. */
  static showHtmlDialog(
    title: string,
    contentEl: HTMLElement,
    options?: DialogOptions,
  ): Promise<void> {
    const mount = this.resolveMount(options);
    return this.enqueue<void>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);
      card.appendChild(contentEl);

      const footer = document.createElement("div");
      footer.className = "encre-dialog-footer";
      const closeBtn = document.createElement("button");
      closeBtn.className = "btn btn--primary";
      closeBtn.textContent = t("dialog.confirm");
      footer.appendChild(closeBtn);
      card.appendChild(footer);

      const done = () => {
        this.dismissAnimated(mount.container, overlay, () => resolve());
      };

      closeBtn.addEventListener("click", done);
      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") done();
      });
      if (options?.inline) {
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) done();
        });
      }
      closeBtn.focus();

      return overlay;
    });
  }

  /** Shows a dialog whose body is an arbitrary HTML element and whose footer
   *  is a caller-defined button row; resolves on close.  `buttons` entries
   *  receive a `close()` callback — calling it dismisses and resolves. */
  static showCustomDialog(
    title: string,
    contentEl: HTMLElement,
    buttons: Array<{ label: string; primary?: boolean; onClick: (close: () => void) => void }>,
    options?: DialogOptions,
  ): Promise<void> {
    const mount = this.resolveMount(options);
    return this.enqueue<void>(mount, options?.priority ?? "normal", (resolve) => {
      const overlay = this.makeOverlay(mount.docked);
      const card = this.card(overlay);
      if (options?.inline) this.applyInline(overlay, card);
      this.titleEl(card, title);
      if (options?.titleExtra) {
        const h = card.querySelector(".encre-dialog-title");
        if (h) h.appendChild(options.titleExtra);
      }
      card.appendChild(contentEl);

      const footer = document.createElement("div");
      footer.className = "encre-dialog-footer";
      card.appendChild(footer);

      const done = () => {
        this.dismissAnimated(mount.container, overlay, () => resolve());
      };

      for (const b of buttons) {
        const btn = document.createElement("button");
        btn.className = "btn" + (b.primary ? " btn--primary" : "");
        btn.textContent = b.label;
        btn.addEventListener("click", () => b.onClick(done));
        footer.appendChild(btn);
      }
      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") done();
      });
      if (options?.inline) {
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) done();
        });
      }
      (footer.lastElementChild as HTMLElement | null)?.focus();

      return overlay;
    });
  }
}
