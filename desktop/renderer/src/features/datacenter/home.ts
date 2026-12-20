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
 * The data center's landing page: the four categories on the left, the donut
 * chart on the right, centred together as one composition. Nothing else — no
 * page title, no totals, no hint text.
 *
 * A tile is its icon and its name, nothing more: no module count, no byte
 * figure. The one number the page shows is the size (bytes on disk) in the
 * chart's centre, and it is always a bare figure — never a "total" label and
 * never a file count. Hovering a tile or a slice swaps the figure to that
 * category's size; leaving restores the install-wide total.
 *
 * Every number comes from the {@link DataProvider} (core's `datacenter_survey`)
 * and the chart's slices are weighted by bytes on disk. Before the survey lands
 * the page shows a spinner and repaints when it arrives.
 *
 * The category tiles double as the chart's legend: each tile's icon chip is
 * painted in the same hue as its slice, so no separate legend is needed.
 * Hovering either one highlights both, which is why the hover state lives here
 * and is pushed into {@link PieChart} rather than being driven by `:hover`.
 */

import { t } from "../i18n.js";
import { PieChart } from "./pie.js";
import { CATEGORIES } from "./registry.js";
import { formatBytes } from "../../core/format.js";
import { loadingCenter } from "../../ui/primitives.js";
import type { CategoryCount, DataProvider } from "./types.js";

export interface HomeOptions {
  provider: DataProvider;
  /** Fired when the user activates a category tile or a chart slice. */
  onOpen(categoryId: string): void;
}

export class HomeView {
  private readonly root: HTMLElement;
  private readonly opts: HomeOptions;
  private readonly pie: PieChart;

  private tiles = new Map<string, HTMLButtonElement>();
  private counts: CategoryCount[] = [];

  private centerNum!: HTMLElement;

  private hovered: string | null = null;
  private loaded = false;

  constructor(parent: HTMLElement, opts: HomeOptions) {
    // Own wrapper appended to the tab's container — the container belongs to
    // `index.ts` and must survive page swaps, so this view removes only its own
    // wrapper in destroy().
    this.root = document.createElement("div");
    this.root.className = "dc-home";
    this.root.style.position = "relative";
    parent.appendChild(this.root);
    this.opts = opts;
    this.root.innerHTML = `
      <div class="dc-home-main" style="display:none">
        <div class="dc-cat-col" role="list"></div>
        <div class="dc-chart-col">
          <div class="dc-pie-box">
            <svg class="dc-pie" viewBox="0 0 340 340" role="img"></svg>
            <div class="dc-pie-center">
              <div class="dc-pc-num"></div>
            </div>
          </div>
        </div>
      </div>
      <div class="dc-home-loading" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">${loadingCenter()}</div>`;

    this.centerNum = this.root.querySelector(".dc-pc-num") as HTMLElement;

    this.buildTiles();

    this.pie = new PieChart(this.root.querySelector(".dc-pie") as SVGSVGElement, {
      onHover: (id) => this.applyHover(id),
      onSelect: (id) => this.opts.onOpen(id),
    });
  }

  /** Removes the view's DOM (page swaps replace whole pages). */
  destroy(): void {
    this.root.remove();
  }

  /**
   * Re-reads counts from the provider and repaints the list and chart.
   *
   * Tiles are rebuilt rather than patched: their labels come from `t()`, so a
   * locale change must re-run them, and four nodes are cheap to recreate.
   */
  refresh(loaded?: boolean): void {
    if (loaded !== undefined) this.loaded = loaded;
    if (!this.loaded) return;
    this.root.querySelector(".dc-home-loading")?.remove();
    const main = this.root.querySelector(".dc-home-main") as HTMLElement | null;
    if (main) main.style.display = "";
    this.counts = this.opts.provider.countsByCategory();
    this.buildTiles();
    this.pie.render(this.counts);
    this.applyHover(this.hovered);
  }

  private buildTiles(): void {
    const col = this.root.querySelector(".dc-cat-col") as HTMLElement;
    col.textContent = "";
    this.tiles.clear();
    for (const cat of CATEGORIES) {
      const tile = document.createElement("button");
      tile.type = "button";
      // Reuse the project's sidebar home card (`.si-home-card`) so the four
      // data-center tiles present the exact same UI as the session inner home.
      // Only the row layout and arrow visibility are data-center-specific.
      tile.className = "dc-cat si-home-card";
      tile.dataset.id = cat.id;
      tile.setAttribute("role", "listitem");
      tile.innerHTML = `
        <span class="dc-cat-ico" style="--dc-cat-color:${cat.color}">
          <i data-lucide="${cat.icon}" class="lucide si-home-icon"></i>
        </span>
        <span class="dc-cat-name si-home-label">${t(cat.nameKey)}</span>
        <i data-lucide="chevron-right" class="lucide si-home-arrow dc-cat-go"></i>`;

      tile.addEventListener("click", () => this.opts.onOpen(cat.id));
      tile.addEventListener("mouseenter", () => this.setHover(cat.id));
      tile.addEventListener("mouseleave", () => this.setHover(null));
      tile.addEventListener("focus", () => this.setHover(cat.id));
      tile.addEventListener("blur", () => this.setHover(null));

      col.appendChild(tile);
      this.tiles.set(cat.id, tile);
    }
  }

  /** Sets the shared hover state (tile highlight + slice lift + centre figure). */
  setHover(id: string | null): void {
    this.hovered = id;
    this.pie.setHover(id);
    this.applyHover(id);
  }

  private applyHover(id: string | null): void {
    this.hovered = id;
    for (const [key, tile] of this.tiles) tile.classList.toggle("is-hover", key === id);

    // The centre carries one figure and nothing else: the hovered category's
    // size, or the install-wide total while nothing is hovered. No label, no
    // file count -- the four tiles are the legend, so the hue alone identifies
    // which figure is on screen.
    const bytes = id
      ? (this.counts.find((x) => x.id === id)?.bytes ?? 0)
      : this.counts.reduce((sum, x) => sum + x.bytes, 0);
    this.centerNum.textContent = formatBytes(bytes);
  }
}
