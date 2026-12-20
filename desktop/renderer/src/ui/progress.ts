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
 * The progress bar the app draws — 3px track and green fill, one-shot
 * `completing` fill for actions that run to their end (install, remove,
 * switch).  Indeterminate waits (no known end) render the unified loading
 * ring instead — the same spinner used by every other loading state.
 *
 * Neither invents a percentage.  A caller that shows `completing` owes it
 * PROGRESS_HOLD_MS of uninterrupted screen time — see the note on that value.
 */
import { spinnerHtml } from "./primitives.js";

/** One full pass of the `completing` fill, and therefore the shortest time a
 *  completing bar may stay on screen.  Mirrors `--progress-hold` in
 *  styles.css; a lifecycle reply usually lands well before this, and painting
 *  the new state then would cut the bar off half-run. */
export const PROGRESS_HOLD_MS = 1100;

/** Backstop for a lost lifecycle reply: without it the held repaint would never
 *  be released and the surface would freeze on a full bar. */
export const PROGRESS_WATCHDOG_MS = 30_000;

export function progressBar(kind: "indeterminate" | "completing"): string {
  if (kind === "indeterminate") {
    return `<div class="workflow-progress-bar workflow-progress-bar--indeterminate">${spinnerHtml()}</div>`;
  }
  return `<div class="workflow-progress-bar">
  <div class="workflow-progress-fill completing"></div>
</div>`;
}
