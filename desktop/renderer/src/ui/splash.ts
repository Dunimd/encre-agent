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

import { EALoader } from "../features/ealoader.js";
import { t, applyLocale, type Locale } from "../features/i18n.js";
import { getState, setTheme, setThemePreference } from "../core/state.js";
import { flashCopyButton } from "../chat/chat_tool_display.js";

/** Splash defaults to English + light. The error state additionally locks
 *  the whole document into English + light so the copyable error text is
 *  always readable regardless of the user's UI language/theme setting. */
const SPLASH_LOCALE: Locale = "en";
const SPLASH_THEME = "light" as const;
/** One full loop of the animated loader SVG (see assets/Encre-load.svg). */
const LOADER_CYCLE_MS = 1600;
/** Hold AFTER a loader cycle completes, so a state switch never lands on the
 *  frame the animation finishes — the eye needs a beat to read the settled
 *  mark before it is replaced. */
const SETTLE_MS = 260;
/** Splash error fold-out duration — mirrors `--motion-collapse`
 *  (`--duration-slow`), so "Try Again" folds the error block away before the
 *  animated loader takes over. */
const ERROR_EXIT_MS = 280;

  /** True once the animated loader SVG has been warmed into the browser
   *  cache, so toggling the loader to its animated mode on restart is
   *  instantaneous instead of flashing blank while the SVG loads. */
let loaderPreloaded = false;

export class SplashScreen {
  private loader: EALoader | null = null;
  private errorEl: HTMLElement | null = null;
  private copyBtn: HTMLElement | null = null;
  private titleEl: HTMLElement | null = null;
  private detailEl: HTMLElement | null = null;
  private detailWrapEl: HTMLElement | null = null;
  private onRestart: (() => void) | null = null;
  private restarting = false;
  private hiding = false;
  private cycleStart = 0;
  private prevLocale: Locale | null = null;
  private prevTheme: "dark" | "light" | null = null;
  private prevThemePref: "system" | "dark" | "light" | null = null;
  private locked = false;

  show(): void {
    document.body.classList.add("splash-mode");
    const el = document.getElementById("splash-screen")!;
    el.classList.remove("hidden");

    if (!loaderPreloaded) {
      loaderPreloaded = true;
      for (const src of ["assets/Encre-load.svg"]) {
        const warm = new Image();
        warm.src = src;
      }
    }

    if (!this.loader) {
      // index.html pre-paints the same still logo inside the stack (the one
      // flow container that also holds the error block). Hand the loader slot
      // to the loader, which owns theme swapping from here on.
      el.querySelector(".splash-preload")?.remove();
      const slot = el.querySelector(".splash-loader-slot") as HTMLElement | null;
      this.loader = new EALoader(slot ?? el, {
        maxWidth: "140px",
        staticSrc: "assets/Encre-lm.svg",
        staticDarkSrc: "assets/Encre-dm.svg",
      });
      // Startup shows the STILL product mark. The animated loop is reserved
      // for the error→retry cycle (see `beginRestart`), so a normal boot never
      // swaps the brand mark out for the loading animation.
    }

    // The error block ships as static markup inside the stack. Query it and
    // wire the two buttons; only the text is filled per-error in showError.
    this.errorEl = el.querySelector(".splash-error");
    this.titleEl = el.querySelector(".splash-error-title");
    this.detailEl = el.querySelector(".splash-error-detail");
    this.detailWrapEl = el.querySelector(".splash-error-detail-wrap");
    this.copyBtn = el.querySelector(".splash-error-copy-btn");
    const btn = el.querySelector(".splash-restart-btn") as HTMLButtonElement | null;
    if (btn) btn.onclick = () => this.triggerRestart();
    if (this.copyBtn) this.copyBtn.onclick = () => this.copyError();
    // Start from the folded state — a fresh show() must never inherit an
    // unfolded error block from a previous round.
    this.errorEl?.classList.add("is-collapsed");
  }

  /** Tear the splash down. Holds the still mark for one settle beat so the
   *  reveal never snaps the brand placeholder away on the same frame the
   *  data lands. A retry keeps its own full-loop wait (`awaitLoaderCycle`). */
  async hide(): Promise<void> {
    // Idempotent: a second hide() while the first is still settling must not
    // queue a second wait or tear down twice.
    if (this.hiding) return;
    this.hiding = true;
    if (this.loader) await new Promise((r) => setTimeout(r, SETTLE_MS));

    document.body.classList.remove("splash-mode");
    const el = document.getElementById("splash-screen");
    if (el) {
      el.classList.add("hidden");
      el.querySelector(".splash-error")?.classList.add("is-collapsed");
    }
    if (this.loader) {
      this.loader.destroy();
      this.loader = null;
    }
    this.errorEl = null;
    this.copyBtn = null;
    this.titleEl = null;
    this.detailEl = null;
    this.detailWrapEl = null;
    this.onRestart = null;
    this.restarting = false;
    this.hiding = false;
    this.unlockAppearance();
  }

  showError(titleKey: string, detail: string, onRestart?: () => void): void {
    const screen = document.getElementById("splash-screen");
    if (!screen) return;

    // Lock the document into English + light BEFORE any text is resolved, so
    // t() below always renders the English copy regardless of the user's
    // saved language/theme.
    this.lockAppearance();
    // Error state shows the still logo again after a restart animation.
    this.loader?.setAnimated(false);
    this.restarting = false;

    if (!this.errorEl) {
      // Defensive: show() wires the static block; if this ever runs without a
      // prior show(), re-query instead of failing silently.
      this.errorEl = screen.querySelector(".splash-error");
      this.titleEl = screen.querySelector(".splash-error-title");
      this.detailEl = screen.querySelector(".splash-error-detail");
      this.detailWrapEl = screen.querySelector(".splash-error-detail-wrap");
      this.copyBtn = screen.querySelector(".splash-error-copy-btn");
      const btn = screen.querySelector(".splash-restart-btn") as HTMLButtonElement | null;
      if (btn) btn.onclick = () => this.triggerRestart();
      if (this.copyBtn) this.copyBtn.onclick = () => this.copyError();
    }

    const btn = screen.querySelector(".splash-restart-btn") as HTMLButtonElement | null;
    if (btn) btn.textContent = t("app.splashRestart");

    if (this.titleEl) this.titleEl.textContent = t(titleKey);
    if (this.detailEl && this.detailWrapEl) {
      this.detailEl.textContent = detail;
      this.detailWrapEl.classList.toggle("hidden", !detail);
    }

    if (onRestart) this.onRestart = onRestart;
    if (this.errorEl?.classList.contains("is-collapsed")) {
      // Flush styles before unfolding so the shared grid fold also runs on the
      // very first showError, where the text was just filled in this frame —
      // without this the browser collapses the initial and final states and
      // the block pops open with no animation.
      void this.errorEl.offsetHeight;
      this.errorEl.classList.remove("is-collapsed");
    }
  }

  /** Begin a restart: fold the error block away (the shared collapse, so the
   *  logo glides back to centre with the re-centred layout), then switch to
   *  the looping animated loader. The caller then awaits `awaitLoaderCycle()`
   *  before judging the result so a decision never lands mid-animation. */
  beginRestart(): void {
    const screen = document.getElementById("splash-screen");
    if (!screen) return;
    this.restarting = true;
    this.errorEl?.classList.add("is-collapsed");
    setTimeout(() => {
      this.loader?.setAnimated(true);
      this.cycleStart = performance.now();
    }, ERROR_EXIT_MS);
  }

  /** Resolves at the end of the current loader loop plus the settle beat, so
   *  success/failure transitions never cut the animation short and always
   *  leave a readable pause on the finished frame. */
  awaitLoaderCycle(): Promise<void> {
    const elapsed = performance.now() - this.cycleStart;
    const wait = LOADER_CYCLE_MS - (elapsed % LOADER_CYCLE_MS) + SETTLE_MS;
    return new Promise(resolve => setTimeout(resolve, wait));
  }

  /** Copy the full error message (title + detail) to the clipboard. */
  private copyError(): void {
    const parts = [
      this.titleEl?.textContent?.trim() || "",
      this.detailEl?.textContent?.trim() || "",
    ].filter(Boolean);
    const text = parts.join("\n\n");
    if (!text || !this.copyBtn) return;
    navigator.clipboard
      .writeText(text)
      .then(() => flashCopyButton(this.copyBtn as HTMLElement))
      .catch(() => { /* clipboard denied: keep the original icon */ });
  }

  /** Restart button handler. The button is never disabled so the user can
   *  keep hammering it; only rapid-fire concurrent triggers while a single
   *  restart request is still in flight are collapsed. */
  private triggerRestart(): void {
    if (this.restarting || !this.onRestart) return;
    this.restarting = true;
    try {
      this.onRestart();
    } finally {
      this.restarting = false;
    }
  }

  /** Force English + light theme while the error state is active. This is
   *  needed because the error detail is a raw backend log string — showing
   *  it under a random UI language or a dark theme makes the payload
   *  harder to copy/paste for support. */
  private lockAppearance(): void {
    if (this.locked) return;
    this.locked = true;
    this.prevLocale = (localStorage.getItem("encre-locale") as Locale | null) || null;
    const attr = document.documentElement.getAttribute("data-theme");
    this.prevTheme = attr === "dark" || attr === "light" ? attr : null;
    try {
      this.prevThemePref = getState().themePreference;
    } catch {
      this.prevThemePref = this.prevTheme;
    }
    // applyLocale (not setLocale): the error state is a transient display
    // mode. setLocale would persist "en" into localStorage, the explicit-flag
    // and the main-process locale cache — and a hard kill inside the error
    // state would then boot the next session in English for real.
    applyLocale(SPLASH_LOCALE);
    setThemePreference(SPLASH_THEME);
    setTheme(SPLASH_THEME);
  }

  private unlockAppearance(): void {
    if (!this.locked) return;
    this.locked = false;
    if (this.prevLocale) applyLocale(this.prevLocale);
    if (this.prevThemePref) setThemePreference(this.prevThemePref);
    if (this.prevTheme) setTheme(this.prevTheme);
    this.prevLocale = null;
    this.prevTheme = null;
    this.prevThemePref = null;
  }
}