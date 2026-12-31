/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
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
 * Reusable floating dock.
 *
 * Lifts one existing content element out of its layout flow into a resizable
 * overlay anchored to the bottom of a positioned host. The real node is reused
 * (never cloned or reparented), so live state — scroll position, inputs,
 * observers — stays intact. The overlay can dock to either inline side; an
 * optional launcher element is dragged horizontally along the bottom and snaps
 * to the matching side.
 *
 * Geometry lives in CSS custom properties written on the content element and
 * consumed by the shared `.ea-floating-dock` rules. Both resize edges reuse the
 * shared `.ea-resize-sash` / `bindResizeSash` system and persist sizes, dock
 * side and launcher choice in the unified layout store. Open/close plays the
 * shared `ea-motion-in` / `ea-motion-out` scenes so the layer follows the same
 * motion language as every other surface.
 */

import { runExitMotion } from "./animate.js";
import {
  bindResizeSash,
  hideDragOverlay,
  playReflowEntries,
  readLayoutSize,
  readLayoutString,
  showDragOverlay,
  writeLayoutSize,
  writeLayoutString,
} from "./drag.js";
import { TransitionHelper } from "./transition-helper.js";

export type FloatingDockSide = "start" | "end";
export type FloatingDockLayoutKey = string | (() => string);

export interface FloatingDockInsets {
  /** Distance from the host's inline-start edge (px, default 12). */
  start?: number;
  /** Distance from the host's inline-end edge (px, default = start). */
  end?: number;
  /** Distance from the host's bottom edge (px, default 12). */
  bottom?: number;
  /** Minimum distance kept from the host's top edge (px, default 12). */
  top?: number;
}

export interface FloatingDockOptions {
  /** Positioned ancestor that owns the floating bounds. */
  host: HTMLElement;
  /** Existing content element lifted into the floating layer. */
  content: HTMLElement;
  /** Unified layout-store keys (or key getters, for scoped layouts) for the
   *  persisted width / height / side. */
  widthKey: FloatingDockLayoutKey;
  heightKey: FloatingDockLayoutKey;
  sideKey?: FloatingDockLayoutKey;
  /** Resting side when nothing is persisted (default `"start"`). */
  side?: FloatingDockSide;
  /** Optional bottom launcher that drags horizontally between the two sides. */
  launcher?: HTMLElement;
  /** Inline inset kept around the launcher (px, default = inset.start). */
  launcherInset?: number;
  /** Initial width when nothing is persisted (px, default 420). */
  defaultWidth?: number;
  /** Initial height when nothing is persisted (px or a function of the live
   *  maximum height). Defaults to 62% of the maximum height. */
  defaultHeight?: number | ((maxHeight: number) => number);
  minWidth?: number;
  minHeight?: number;
  /** Static width ceiling (px, default 720); live host bounds and
   *  `maxWidthRatio` are enforced on top of it. */
  maxWidth?: number;
  /** Maximum share of the host width (default 0.5). */
  maxWidthRatio?: number;
  inset?: FloatingDockInsets;
  /** Called whenever the open state changes. */
  onChange?: (open: boolean) => void;
}

const DOCK_CLASS = "ea-floating-dock";
const CLOSING_CLASS = "ea-floating-dock--closing";
const HOST_CLASS = "ea-floating-dock-host";
/** Shared floating-surface enter / exit scenes from design-system.css. */
const MOTION_IN_CLASS = "ea-pop";
const MOTION_OUT_CLASS = "ea-pop-exit";
const LAUNCHER_X_VAR = "--ea-float-launcher-x";
const LAUNCHER_DIR_VAR = "--ea-float-launcher-dir";
const LAUNCHER_INSET_VAR = "--ea-float-launcher-inset";
const LAUNCHER_DRAG_THRESHOLD = 4;
const GEOMETRY_VARS = [
  "--ea-float-start",
  "--ea-float-end",
  "--ea-float-bottom",
  "--ea-float-w",
  "--ea-float-h",
  "--ea-float-max-w",
  "--ea-float-max-h",
] as const;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export class FloatingDock {
  private readonly host: HTMLElement;
  private readonly content: HTMLElement;
  private readonly widthKey: FloatingDockLayoutKey;
  private readonly heightKey: FloatingDockLayoutKey;
  private readonly sideKey: FloatingDockLayoutKey | undefined;
  private readonly launcher: HTMLElement | undefined;
  private readonly launcherInset: number;
  private readonly defaultSide: FloatingDockSide;
  private readonly minWidth: number;
  private readonly minHeight: number;
  private readonly maxWidth: number;
  private readonly maxWidthRatio: number;
  private readonly defaultWidth: number;
  private readonly defaultHeight: number | ((maxHeight: number) => number) | undefined;
  private readonly insetStart: number;
  private readonly insetEnd: number;
  private readonly insetBottom: number;
  private readonly insetTop: number;
  private readonly onChange: ((open: boolean) => void) | undefined;
  private savedWidth: number;
  private savedHeight = 0;
  private hasSavedHeight = false;
  private currentWidth: number;
  private currentHeight = 0;
  private maxW: number;
  private maxH = 0;
  private opened = false;
  private side: FloatingDockSide;
  private observer: ResizeObserver | null = null;
  private readonly disposers: Array<() => void> = [];
  private readonly widthSash: HTMLElement;
  private readonly heightSash: HTMLElement;
  private closingCleanup: (() => void) | null = null;
  private closeWaiters: Array<() => void> = [];
  private snapCleanup: (() => void) | null = null;
  private repositionRaf = 0;
  private launcherOffset = 0;
  private hostPositionOwned = false;

  constructor(options: FloatingDockOptions) {
    this.host = options.host;
    this.content = options.content;
    this.widthKey = options.widthKey;
    this.heightKey = options.heightKey;
    this.sideKey = options.sideKey;
    this.defaultSide = options.side === "end" ? "end" : "start";
    this.side = this.defaultSide;
    this.launcher = options.launcher;
    this.launcherInset = options.launcherInset ?? options.inset?.start ?? 12;
    this.minWidth = options.minWidth ?? 280;
    this.minHeight = options.minHeight ?? 220;
    this.maxWidth = options.maxWidth ?? 720;
    this.maxWidthRatio = options.maxWidthRatio ?? 0.5;
    this.defaultWidth = options.defaultWidth ?? 420;
    this.defaultHeight = options.defaultHeight;
    this.insetStart = options.inset?.start ?? 12;
    this.insetEnd = options.inset?.end ?? this.insetStart;
    this.insetBottom = options.inset?.bottom ?? 12;
    this.insetTop = options.inset?.top ?? 12;
    this.onChange = options.onChange;

    this.host.classList.add(HOST_CLASS);
    if (getComputedStyle(this.host).position === "static") {
      this.host.style.position = "relative";
      this.hostPositionOwned = true;
    }

    // A zero fallback distinguishes "nothing persisted yet" (use the live
    // default height) from a stored size (restored, then clamped to bounds).
    this.savedWidth = this.defaultWidth;
    this.currentWidth = this.savedWidth;
    this.maxW = this.maxWidth;
    this.readPersistedLayout();

    this.widthSash = document.createElement("div");
    this.widthSash.className = "ea-resize-sash ea-floating-dock__sash ea-floating-dock__sash--inline-end";
    this.heightSash = document.createElement("div");
    this.heightSash.className = "ea-resize-sash ea-floating-dock__sash ea-floating-dock__sash--block-start";
    this.content.appendChild(this.widthSash);
    this.content.appendChild(this.heightSash);
    this.disposers.push(bindResizeSash(this.widthSash, {
      axis: "x",
      // End-docked panels grow from their mirrored inline-start edge.
      invert: () => this.side === "end",
      min: this.minWidth,
      max: () => this.maxW,
      getSize: () => this.currentWidth,
      setSize: (size) => {
        this.savedWidth = size;
        this.applyGeometry();
      },
      onCommit: (size) => {
        const key = this.resolveKey(this.widthKey);
        if (key) writeLayoutSize(key, size);
      },
    }));
    this.disposers.push(bindResizeSash(this.heightSash, {
      axis: "y",
      min: this.minHeight,
      max: () => this.maxH,
      getSize: () => this.currentHeight,
      setSize: (size) => {
        this.savedHeight = size;
        this.hasSavedHeight = true;
        this.applyGeometry();
      },
      onCommit: (size) => {
        const key = this.resolveKey(this.heightKey);
        if (key) writeLayoutSize(key, size);
      },
    }));

    this.applySideState();
    if (this.launcher) this.bindLauncher(this.launcher);

    if (typeof ResizeObserver !== "undefined") {
      this.observer = new ResizeObserver(() => {
        this.fit();
        const launcher = this.launcher;
        if (launcher && !launcher.classList.contains("is-dragging")) {
          this.syncLauncherPosition(false);
        }
      });
      this.observer.observe(this.host);
    }
  }

  isOpen(): boolean {
    return this.opened;
  }

  /** True while the layer is visible or still playing its shared exit scene. */
  isActive(): boolean {
    return this.opened || this.closingCleanup !== null;
  }

  getSide(): FloatingDockSide {
    return this.side;
  }

  /** Apply a dock side, persist it, and snap the launcher to that edge. */
  setSide(side: FloatingDockSide, opts: { animate?: boolean; persist?: boolean } = {}): void {
    const next: FloatingDockSide = side === "end" ? "end" : "start";
    const moved = next !== this.side;
    const oldRect = moved && opts.animate === true && this.isActive()
      ? this.content.getBoundingClientRect()
      : null;
    this.side = next;
    this.applySideState();
    if (oldRect) {
      this.applyGeometry();
      playReflowEntries([{ el: this.content, rect: oldRect }]);
    }
    if (opts.persist !== false) {
      const key = this.resolveKey(this.sideKey);
      if (key) writeLayoutString(key, this.side);
    }
    this.syncLauncherPosition(opts.animate === true);
  }

  /** Re-read the persisted size / side for the current layout scope. */
  refreshLayout(): void {
    const previousSide = this.side;
    const oldRect = this.isActive() ? this.content.getBoundingClientRect() : null;
    this.readPersistedLayout();
    const sideChanged = this.side !== previousSide;
    this.applySideState();
    if (sideChanged && oldRect) {
      this.applyGeometry();
      playReflowEntries([{ el: this.content, rect: oldRect }]);
    }
    this.currentWidth = this.savedWidth;
    this.syncLauncherPosition(false);
    if (this.opened || this.content.classList.contains(CLOSING_CLASS)) {
      this.applyGeometry();
    }
  }

  /** Show the floating layer and play the shared entrance scene. */
  open(): void {
    if (this.opened) return;
    this.cancelClosing();
    // Re-read on every open so the panel always restores the latest persisted
    // width/height/side for the active session scope.
    this.readPersistedLayout();
    this.applySideState();
    this.applyGeometry();
    this.syncLauncherPosition(false);
    this.content.classList.remove(CLOSING_CLASS, MOTION_OUT_CLASS, MOTION_IN_CLASS);
    this.opened = true;
    this.content.classList.add(DOCK_CLASS, MOTION_IN_CLASS);
    this.onChange?.(true);
  }

  /** Hide the floating layer; plays the shared exit scene unless immediate.
   *  `onSettled` runs when the overlay classes/geometry have been cleaned up,
   *  or is queued onto an already-running exit (cancelled by open/reset). */
  close(opts: { immediate?: boolean; onSettled?: () => void } = {}): void {
    if (!this.opened) {
      if (this.closingCleanup) {
        if (opts.onSettled) this.closeWaiters.push(opts.onSettled);
        return;
      }
      if (opts.immediate) {
        this.clearGeometryVars();
        opts.onSettled?.();
      }
      return;
    }
    this.opened = false;
    this.onChange?.(false);
    this.cancelClosing();
    this.content.classList.remove(DOCK_CLASS, MOTION_IN_CLASS);
    if (opts.immediate) {
      this.content.classList.remove(CLOSING_CLASS, MOTION_OUT_CLASS);
      this.clearGeometryVars();
      opts.onSettled?.();
      return;
    }
    if (opts.onSettled) this.closeWaiters.push(opts.onSettled);
    this.content.classList.add(CLOSING_CLASS);
    this.closingCleanup = runExitMotion(this.content, MOTION_OUT_CLASS, () => {
      this.closingCleanup = null;
      this.content.classList.remove(CLOSING_CLASS, MOTION_OUT_CLASS);
      this.clearGeometryVars();
      for (const settle of this.closeWaiters.splice(0)) settle();
    });
  }

  toggle(): boolean {
    if (this.opened) this.close();
    else this.open();
    return this.opened;
  }

  /** Drop the dock immediately without an exit animation. Used when the
   *  surrounding page state is torn down synchronously. */
  reset(): void {
    const wasOpen = this.opened;
    this.cancelClosing();
    this.opened = false;
    this.content.classList.remove(DOCK_CLASS, CLOSING_CLASS, MOTION_IN_CLASS, MOTION_OUT_CLASS);
    this.clearGeometryVars();
    if (wasOpen) this.onChange?.(false);
  }

  /** Re-clamp geometry to the current host bounds while visible. */
  fit(): void {
    if (!this.opened && !this.content.classList.contains(CLOSING_CLASS)) return;
    const rect = this.host.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    this.applyGeometry();
  }

  destroy(): void {
    this.reset();
    this.clearSnapCleanup();
    if (this.repositionRaf) cancelAnimationFrame(this.repositionRaf);
    this.repositionRaf = 0;
    this.observer?.disconnect();
    this.observer = null;
    for (const dispose of this.disposers.splice(0)) dispose();
    this.widthSash.remove();
    this.heightSash.remove();
    this.host.classList.remove(HOST_CLASS);
    if (this.hostPositionOwned) {
      this.host.style.removeProperty("position");
      this.hostPositionOwned = false;
    }
  }

  private resolveKey(key: FloatingDockLayoutKey | undefined): string | undefined {
    if (key === undefined) return undefined;
    return typeof key === "function" ? key() : key;
  }

  private readPersistedLayout(): void {
    const widthKey = this.resolveKey(this.widthKey);
    const heightKey = this.resolveKey(this.heightKey);
    const storedWidth = widthKey ? readLayoutSize(widthKey, 0, 0, 100000) : 0;
    const storedHeight = heightKey ? readLayoutSize(heightKey, 0, 0, 100000) : 0;
    this.savedWidth = storedWidth > 0 ? storedWidth : this.defaultWidth;
    this.hasSavedHeight = storedHeight > 0;
    this.savedHeight = storedHeight > 0 ? storedHeight : 0;
    const sideKey = this.resolveKey(this.sideKey);
    if (sideKey) {
      const raw = readLayoutString(sideKey, this.defaultSide);
      this.side = raw === "start" || raw === "end" ? raw : this.defaultSide;
    } else {
      this.side = this.defaultSide;
    }
  }

  private applySideState(): void {
    this.content.dataset.eaFloatSide = this.side;
    if (this.launcher) this.launcher.dataset.eaFloatSide = this.side;
  }

  private defaultHeightFor(maxHeight: number): number {
    const value = this.defaultHeight;
    if (typeof value === "function") return value(maxHeight);
    if (typeof value === "number") return value;
    return Math.round(maxHeight * 0.62);
  }

  private measureBounds(): { maxWidth: number; maxHeight: number } {
    const rect = this.host.getBoundingClientRect();
    const maxWidth = Math.max(
      this.minWidth,
      Math.min(this.maxWidth, rect.width * this.maxWidthRatio, rect.width - this.insetStart - this.insetEnd),
    );
    const maxHeight = Math.max(this.minHeight, rect.height - this.insetTop - this.insetBottom);
    return { maxWidth: Math.round(maxWidth), maxHeight: Math.round(maxHeight) };
  }

  private applyGeometry(): void {
    const { maxWidth, maxHeight } = this.measureBounds();
    this.maxW = maxWidth;
    this.maxH = maxHeight;
    const width = Math.round(clamp(this.savedWidth, this.minWidth, maxWidth));
    const rawHeight = this.hasSavedHeight ? this.savedHeight : this.defaultHeightFor(maxHeight);
    const height = Math.round(clamp(rawHeight, this.minHeight, maxHeight));
    this.currentWidth = width;
    this.currentHeight = height;
    const style = this.content.style;
    style.setProperty("--ea-float-start", `${this.insetStart}px`);
    style.setProperty("--ea-float-end", `${this.insetEnd}px`);
    style.setProperty("--ea-float-bottom", `${this.insetBottom}px`);
    style.setProperty("--ea-float-w", `${width}px`);
    style.setProperty("--ea-float-h", `${height}px`);
    style.setProperty("--ea-float-max-w", `${maxWidth}px`);
    style.setProperty("--ea-float-max-h", `${maxHeight}px`);
  }

  private clearGeometryVars(): void {
    for (const name of GEOMETRY_VARS) this.content.style.removeProperty(name);
  }

  private cancelClosing(): void {
    this.closeWaiters = [];
    const cleanup = this.closingCleanup;
    if (!cleanup) return;
    this.closingCleanup = null;
    cleanup();
    this.content.classList.remove(CLOSING_CLASS, MOTION_OUT_CLASS);
  }

  private launcherMaxOffset(): number {
    const launcher = this.launcher;
    if (!launcher) return 0;
    const parent = (launcher.offsetParent as HTMLElement | null) ?? launcher.parentElement;
    if (!parent) return 0;
    const rect = launcher.getBoundingClientRect();
    if (rect.width <= 0) return 0;
    return Math.max(0, parent.clientWidth - rect.width - this.launcherInset * 2);
  }

  private clearSnapCleanup(): void {
    const cleanup = this.snapCleanup;
    if (!cleanup) return;
    this.snapCleanup = null;
    cleanup();
  }

  private animateLauncherTo(target: number): void {
    const launcher = this.launcher;
    if (!launcher) return;
    this.clearSnapCleanup();
    launcher.classList.remove("is-dragging", "ea-drag-live", "is-repositioning");
    launcher.classList.add("is-snapping");
    // Flush the frozen drag offset so the shared transition starts from it.
    void launcher.offsetWidth;
    this.launcherOffset = target;
    launcher.style.setProperty(LAUNCHER_X_VAR, `${target}px`);
    let timer = 0;
    const cleanup = (): void => {
      window.clearTimeout(timer);
      launcher.removeEventListener("transitionend", onEnd);
      launcher.classList.remove("is-snapping");
      if (this.snapCleanup === cleanup) this.snapCleanup = null;
    };
    const onEnd = (e: TransitionEvent): void => {
      if (e.target === launcher && e.propertyName === "translate") cleanup();
    };
    timer = window.setTimeout(cleanup, TransitionHelper.step("--duration-base", 180) + 80);
    this.snapCleanup = cleanup;
    launcher.addEventListener("transitionend", onEnd);
  }

  private syncLauncherPosition(animate: boolean): void {
    const launcher = this.launcher;
    if (!launcher) return;
    if (launcher.classList.contains("hidden") || launcher.classList.contains("closing")) return;
    const rect = launcher.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const dir = getComputedStyle(launcher).direction === "rtl" ? -1 : 1;
    launcher.style.setProperty(LAUNCHER_DIR_VAR, String(dir));
    const target = this.side === "end" ? this.launcherMaxOffset() : 0;
    if (animate) {
      this.animateLauncherTo(target);
      return;
    }
    this.clearSnapCleanup();
    launcher.classList.remove("is-snapping", "is-dragging", "ea-drag-live");
    launcher.classList.add("is-repositioning");
    this.launcherOffset = target;
    launcher.style.setProperty(LAUNCHER_X_VAR, `${target}px`);
    if (this.repositionRaf) cancelAnimationFrame(this.repositionRaf);
    this.repositionRaf = requestAnimationFrame(() => {
      this.repositionRaf = 0;
      launcher.classList.remove("is-repositioning");
    });
  }

  /** Horizontal bottom drag: follows the pointer, then snaps to the nearest
   *  inline edge and persists that side through the unified layout store. */
  private bindLauncher(launcher: HTMLElement): void {
    launcher.style.setProperty(LAUNCHER_INSET_VAR, `${this.launcherInset}px`);
    let active = false;
    let dragging = false;
    let startX = 0;
    let startOffset = 0;
    let maxOffset = 0;
    let currentOffset = 0;
    let dir = 1;
    let suppressClick = false;
    let suppressTimer = 0;
    let dragBound = false;

    const removeWindowListeners = (): void => {
      if (!dragBound) return;
      dragBound = false;
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
      window.removeEventListener("blur", onCancel);
    };

    const cleanupVisuals = (): void => {
      hideDragOverlay();
      document.body.classList.remove("ea-dragging");
      launcher.classList.remove("is-dragging", "ea-drag-live");
    };

    const finishDrag = (commit: boolean): void => {
      if (!active) return;
      const wasDragging = dragging;
      const finalOffset = currentOffset;
      active = false;
      dragging = false;
      removeWindowListeners();
      cleanupVisuals();
      if (!wasDragging) return;
      suppressClick = true;
      window.clearTimeout(suppressTimer);
      suppressTimer = window.setTimeout(() => { suppressClick = false; }, 400);
      const side: FloatingDockSide = finalOffset >= maxOffset / 2 ? "end" : "start";
      this.setSide(commit ? side : this.side, { animate: true, persist: commit });
    };

    const onMove = (e: PointerEvent): void => {
      if (!active) return;
      const physicalDx = e.clientX - startX;
      if (!dragging) {
        if (Math.abs(physicalDx) < LAUNCHER_DRAG_THRESHOLD) return;
        dragging = true;
        this.clearSnapCleanup();
        launcher.classList.remove("is-snapping", "is-repositioning");
        launcher.classList.add("is-dragging", "ea-drag-live");
        document.body.classList.add("ea-dragging");
        showDragOverlay();
      }
      const offset = clamp(startOffset + physicalDx * dir, 0, maxOffset);
      if (offset === currentOffset) return;
      currentOffset = offset;
      this.launcherOffset = offset;
      launcher.style.setProperty(LAUNCHER_X_VAR, `${offset}px`);
    };

    const onUp = (): void => finishDrag(true);
    const onCancel = (): void => finishDrag(false);

    const onDown = (e: PointerEvent): void => {
      if (e.button !== 0 || active) return;
      if (launcher.classList.contains("hidden") || launcher.classList.contains("closing")) return;
      const rect = launcher.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const parent = (launcher.offsetParent as HTMLElement | null) ?? launcher.parentElement;
      if (!parent || parent.clientWidth <= 0) return;
      // A fresh press owns its click; clear any stale post-drag suppression.
      suppressClick = false;
      window.clearTimeout(suppressTimer);
      active = true;
      dragging = false;
      startX = e.clientX;
      dir = getComputedStyle(launcher).direction === "rtl" ? -1 : 1;
      launcher.style.setProperty(LAUNCHER_DIR_VAR, String(dir));
      this.clearSnapCleanup();
      launcher.classList.remove("is-snapping", "is-repositioning");
      maxOffset = this.launcherMaxOffset();
      startOffset = clamp(this.launcherOffset, 0, maxOffset);
      currentOffset = startOffset;
      launcher.style.setProperty(LAUNCHER_X_VAR, `${startOffset}px`);
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      window.addEventListener("pointercancel", onCancel);
      window.addEventListener("blur", onCancel);
      dragBound = true;
    };

    const onClickCapture = (e: MouseEvent): void => {
      if (!suppressClick) return;
      suppressClick = false;
      window.clearTimeout(suppressTimer);
      e.preventDefault();
      e.stopImmediatePropagation();
    };

    launcher.addEventListener("pointerdown", onDown);
    launcher.addEventListener("click", onClickCapture, true);
    this.disposers.push(() => {
      launcher.removeEventListener("pointerdown", onDown);
      launcher.removeEventListener("click", onClickCapture, true);
      window.clearTimeout(suppressTimer);
      active = false;
      dragging = false;
      removeWindowListeners();
      cleanupVisuals();
      launcher.classList.remove("is-dragging", "ea-drag-live", "is-snapping", "is-repositioning");
      launcher.style.removeProperty(LAUNCHER_X_VAR);
      launcher.style.removeProperty(LAUNCHER_DIR_VAR);
      launcher.style.removeProperty(LAUNCHER_INSET_VAR);
      delete launcher.dataset.eaFloatSide;
      this.launcherOffset = 0;
    });
  }
}
