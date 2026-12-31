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
 * Automation panel controller.
 *
 * Manages the "Automation" content-area page (a demoted view — it covers the
 * main slot like settings does, without touching the sidebar or the mode).
 *
 * Visibility is expressed as the shared `hidden` class plus the shared
 * sub-view motion: `showViewAnimated` / `hideViewAnimated` from ui/animate.ts
 * drive the shared opacity entrance and exit declared in the
 * "Sub-view switch" block near the end of styles.css — the exact same motion
 * settings / search / agents use.
 *
 * This controller therefore animates nothing itself. It flips state, fires
 * its callbacks and lets the stylesheet move things.
 */

import { showViewAnimated, hideViewAnimated } from "../ui/animate.js";

export class AutomationPanel {
  private _automationView: HTMLElement | null = null;
  /** Logical visibility. The DOM keeps `.view-leaving` until its exit fade
   *  ends, so reading `.hidden` alone left the page "active" for a few frames
   *  after hide() — toggles and sibling-view switches raced against the fade. */
  private _visible = false;

  /** Called each time the automation panel opens */
  public onShow: (() => void) | null = null;
  /** Called each time the automation panel hides */
  public onHide: (() => void) | null = null;

  constructor() {
    this._automationView = document.getElementById("automation-view");
    this._visible = !!this._automationView && !this._automationView.classList.contains("hidden");
  }

  /** Whether the automation view is currently visible. */
  get isActive(): boolean {
    return this._visible;
  }

  /** Shows the automation view. No-op when already open.
   *
   *  Demoted view: automation does not hide the sidebar — it renders as a
   *  plain content-area page (like settings), so the sidebar stays as-is.
   *  Entrance rides the shared sub-view opacity fade (`@starting-style`). */
  show(): void {
    if (!this._automationView || this._visible) return;
    this._visible = true;
    // The session width rules (transcript column, expanding composer) belong to
    // a conversation view; automation keeps its own layout.
    document.body.classList.remove("session-view");
    showViewAnimated(this._automationView);
    this.onShow?.();
  }

  /** Hides the automation view. No-op when not open.
   *  Exit fades through the shared `.view-leaving` step in ui/animate.ts;
   *  `immediate` hands the content slot to another view without a fade. */
  hide(opts?: { immediate?: boolean }): void {
    if (!this._automationView) return;
    const immediate = !!opts?.immediate;
    if (!this._visible && !immediate) return;
    if (this._visible) {
      this._visible = false;
      document.body.classList.add("session-view");
      this.onHide?.();
    }
    hideViewAnimated(this._automationView, { immediate, force: immediate });
  }

  /** Toggles automation panel visibility (show when hidden, hide when shown). */
  toggle(): void {
    if (this.isActive) {
      this.hide();
    } else {
      this.show();
    }
  }
}
