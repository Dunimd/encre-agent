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

import { spinnerHtml } from "../ui/primitives.js";

/**
 * Reusable loading indicator.
 *
 * Ring mode (default): renders the app-wide unified loading ring
 * (`.ea-spinner`, defined in design-system.css). Every in-app loading state
 * — chat / sub-app waiting, file diff & stats, market, logs, memory detail,
 * browser loading — uses this one visual.
 *
 * Brand mode (`opts.staticSrc` supplied; the startup splash only): renders
 * the brand mark instead. The still logo follows light/dark theme, and
 * `setAnimated(true)` swaps in the looping `assets/Encre-load.svg` for the
 * error → retry cycle. The startup splash is the only place that keeps the
 * brand animation.
 */

/**
 * EALoader - a reusable loading indicator: unified ring by default, brand
 * mark only for the splash screen.
 */
export class EALoader {
  private readonly el: HTMLDivElement;
  private img: HTMLImageElement | null = null;
  /** The full-size flex holder `mountCentered` wraps this loader in.  It
   *  must die with the loader: it is a 100%×100% box, and a stale one
   *  pushes later appends (e.g. Monaco's editor DOM, which is appended
   *  rather than innerHTML-overwritten) out of the visible container. */
  private holder: HTMLElement | null = null;
  private observer: MutationObserver | null = null;
  private isDark: boolean;
  private readonly _brandMode: boolean;
  private _showAnimated = false;
  private readonly _staticLightSrc: string | undefined;
  private readonly _staticDarkSrc: string | undefined;

  /**
   * Creates the loader inside `parent`.
   *
   * @param parent - Element to append the loader to.
   * @param opts   - Brand mode only: `maxWidth` (CSS width cap for the mark),
   *                 `staticSrc` (light-mode still logo; enables brand mode)
   *                 and `staticDarkSrc` (dark-mode still logo). Omit all of
   *                 them for the default unified ring.
   */
  constructor(parent: HTMLElement, opts: { maxWidth?: string; staticSrc?: string; staticDarkSrc?: string } = {}) {
    this._brandMode = !!opts.staticSrc;
    this._staticLightSrc = opts.staticSrc;
    this._staticDarkSrc = opts.staticDarkSrc;
    this.isDark = EALoader.readDark();
    this.el = document.createElement("div");
    this.el.className = "ea-loader";
    if (this._brandMode) {
      if (opts.maxWidth) this.el.style.setProperty("--ea-loader-max-w", opts.maxWidth);
      const img = document.createElement("img");
      img.alt = "";
      img.draggable = false;
      img.decoding = "async";
      img.src = this.resolveSrc();
      this.el.classList.add("ea-loader--static");
      this.el.appendChild(img);
      this.img = img;
      if (typeof MutationObserver !== "undefined") {
        this.observer = new MutationObserver(() => this.refresh());
        this.observer.observe(document.documentElement, {
          attributes: true,
          attributeFilter: ["data-theme"],
        });
      }
    } else {
      this.el.classList.add("ea-loader--spinner");
      this.el.innerHTML = spinnerHtml();
    }
    parent.appendChild(this.el);
  }

  /** Re-read the current theme and swap the brand mark's source if it flipped.
   *  No-op for ring loaders (their colours are CSS tokens). */
  refresh(): void {
    if (!this.img) return;
    const nowDark = EALoader.readDark();
    if (nowDark !== this.isDark) {
      this.isDark = nowDark;
      this.img.src = this.resolveSrc();
    }
  }

  /** Switch a brand-mode loader between the still logo and the looping
   *  animated SVG. No-op for ring loaders (they are already animated). */
  setAnimated(on: boolean): void {
    if (!this._brandMode || !this.img) return;
    if (this._showAnimated === on) return;
    this._showAnimated = on;
    this.img.src = this.resolveSrc();
  }

  private resolveSrc(): string {
    if (!this._showAnimated) {
      return this.isDark && this._staticDarkSrc ? this._staticDarkSrc : this._staticLightSrc!;
    }
    return EALoader.srcFor(this.isDark);
  }

  /**
   * Convenience factory: mounts a ring loader centred in `parent` inside a
   * full-size flex holder, replacing any loader previously mounted into the
   * same parent.  Use `destroyMounted` when real content takes over.
   */
  static mountCentered(parent: HTMLElement): EALoader {
    EALoader.destroyMounted(parent);
    const host = parent as HTMLElement & { _eaLoader?: EALoader };
    const holder = document.createElement("div");
    holder.style.cssText =
      "display:flex;align-items:center;justify-content:center;width:100%;height:100%;";
    parent.appendChild(holder);
    const loader = new EALoader(holder);
    loader.holder = holder;
    host._eaLoader = loader;
    return loader;
  }

  /** Destroys a loader previously mounted into `parent` via mountCentered. */
  static destroyMounted(parent: HTMLElement): void {
    const host = parent as HTMLElement & { _eaLoader?: EALoader };
    if (host._eaLoader) {
      host._eaLoader.destroy();
      host._eaLoader = undefined;
    }
  }

  /** Detach listeners and remove the loader from the DOM — together with
   *  its `mountCentered` holder, so the parent is left exactly as it was
   *  before the mount (no phantom full-size box stacking up). */
  destroy(): void {
    if (this.observer) {
      this.observer.disconnect();
      this.observer = null;
    }
    if (this.el.parentNode) this.el.parentNode.removeChild(this.el);
    if (this.holder) {
      if (this.holder.parentNode) this.holder.parentNode.removeChild(this.holder);
      this.holder = null;
    }
  }

  private static srcFor(_dark: boolean): string {
    return "assets/Encre-load.svg";
  }

  private static readDark(): boolean {
    const attr = document.documentElement.getAttribute("data-theme");
    if (attr === "dark") return true;
    if (attr === "light") return false;
    try {
      return window.matchMedia("(prefers-color-scheme: dark)").matches;
    } catch {
      return true;
    }
  }
}