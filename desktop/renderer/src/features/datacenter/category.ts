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
 * One category's page: the modules inside that category, drilled into from the
 * home page. Navigation follows the automation sub-pages: the container swaps
 * wholesale and the breadcrumb's root is the way back.
 *
 * Each row is a plain `.si-home-card` — icon plus name — mirroring the four
 * category tiles on the home page. Nothing else: no file counts, no path
 * strings, no empty-state labels. Rows exist to be clicked; the details live
 * behind them. A module's *records* are the table (see `module.ts`).
 */

import { t } from "../i18n.js";
import { renderCrumbs } from "../../ui/crumbs.js";
import { subagentGlyph } from "../../ui/primitives.js";
import { MODULES, categoryById } from "./registry.js";
import type { DataProvider } from "./types.js";
import { runRenderPhase } from "../../core/render_scheduler.js";

/**
 * A module row's icon slot: the shared sub-agent glyph for the `subagent`
 * pseudo-name, otherwise the module's lucide icon. The glyph is the mark the
 * sub-agent panel and the delegation tool strips already draw, so a delegated
 * run looks the same everywhere it appears.
 */
function moduleIcon(icon: string): string {
  if (icon === "subagent") return subagentGlyph();
  return `<i data-lucide="${icon}" class="lucide si-home-icon"></i>`;
}

export interface CategoryPageOptions {
  provider: DataProvider;
  categoryId: string;
  /** Breadcrumb root — returns to the home page. */
  onBack(): void;
  /** A module row was activated. */
  onOpenModule(categoryId: string, moduleId: string): void;
}

export class CategoryPage {
  readonly root: HTMLElement;
  readonly categoryId: string;
  private readonly opts: CategoryPageOptions;

  constructor(parent: HTMLElement, opts: CategoryPageOptions) {
    this.opts = opts;
    this.categoryId = opts.categoryId;
    this.root = document.createElement("div");
    this.root.className = "dc-page";
    parent.appendChild(this.root);
    this.render();
  }

  /** Rebuilds the DOM in place — used on locale change and data refresh. */
  render(): void {
    // Same unified render boundary every other application surface uses.
    runRenderPhase("datacenter", `category:${this.categoryId}`, () => this._renderImpl());
  }

  private _renderImpl(): void {
    const cat = categoryById(this.opts.categoryId);
    const items = cat?.items ?? [];

    const rows = items
      .map((id) => {
        const meta = MODULES[id];
        if (!meta) return "";
        // Reuse the sidebar home card (`.si-home-card`) so the module list
        // matches the four category tiles above it — same background, border,
        // radius, hover and arrow animation. Only the row layout is
        // data-center-specific; see `.dc-mod-row.si-home-card` in styles.css.
        return `
        <button type="button" class="dc-mod-row si-home-card" data-mod="${id}">
          <span class="dc-mod-ico">${moduleIcon(meta.icon)}</span>
          <span class="dc-mod-name si-home-label">${t(meta.labelKey)}</span>
          <i data-lucide="chevron-right" class="lucide si-home-arrow dc-cat-go"></i>
        </button>`;
      })
      .join("");

    this.root.innerHTML = `
      <div class="dc-page-bar"></div>
      <div class="dc-page-body">
        <div class="dc-mod-list" role="list">${rows}</div>
      </div>`;

    renderCrumbs(this.root.querySelector(".dc-page-bar") as HTMLElement, [
      { label: t("settings.dataCenter"), onActivate: () => this.opts.onBack() },
      { label: cat ? t(cat.nameKey) : "" },
    ]);

    for (const row of Array.from(this.root.querySelectorAll<HTMLButtonElement>(".dc-mod-row"))) {
      row.addEventListener("click", () => {
        const id = row.dataset.mod || "";
        if (id) this.opts.onOpenModule(this.opts.categoryId, id);
      });
    }
  }
}
