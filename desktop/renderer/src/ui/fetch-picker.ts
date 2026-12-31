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

/** Shared checkbox picker with collapsible search, used by the model fetch
 * dialog and the SSH system-connection import picker. */
import { lucideIcon } from "./primitives.js";

export interface FetchPickerItem {
  id: string;
  added?: boolean;
  checked?: boolean;
  detail?: string;
}

export interface FetchPickerOptions {
  items: FetchPickerItem[];
  emptyText: string;
  searchPlaceholder?: string;
  alreadyAddedText: string;
  showSearch?: boolean;
}

export interface FetchPickerHandle {
  contentEl: HTMLElement;
  titleSearch?: HTMLElement;
  getSelected(): string[];
}

function escapeHtml(value: string): string {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function createFetchPicker(options: FetchPickerOptions): FetchPickerHandle {
  const { items, emptyText, searchPlaceholder = "", alreadyAddedText, showSearch = true } = options;
  const contentEl = document.createElement("div");
  contentEl.className = "prov-fetch-wrap";
  if (items.length === 0) {
    contentEl.innerHTML = `
      <div class="si-empty-center prov-fetch-empty">
        ${lucideIcon("inbox", "lucide", "width:30px;height:30px;color:var(--text-muted);opacity:0.4;")}
        <span class="si-empty-title">${escapeHtml(emptyText)}</span>
      </div>`;
  } else {
    contentEl.innerHTML = `
      <div class="prov-fetch-list">
        ${items.map((it) => {
          const added = Boolean(it.added);
          const checked = !added && it.checked !== false;
          return `
            <label class="prov-fetch-item${added ? " prov-fetch-item--added" : ""}">
              <input type="checkbox" class="prov-fetch-check" value="${escapeHtml(it.id)}" ${added ? "disabled" : (checked ? "checked" : "")} />
              <span class="prov-fetch-id">${escapeHtml(it.id)}</span>
              ${it.detail ? `<span class="prov-fetch-detail">${escapeHtml(it.detail)}</span>` : ""}
              ${added ? `<span class="prov-fetch-badge">${escapeHtml(alreadyAddedText)}</span>` : ""}
            </label>`;
        }).join("")}
      </div>`;
  }

  let titleSearch: HTMLElement | undefined;
  if (showSearch) {
    // Static inline SVGs survive lucide re-renders when the dialog is re-queued.
    const SEARCH_SVG = '<svg class="lucide" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>';
    const CLOSE_SVG = '<svg class="lucide" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';
    titleSearch = document.createElement("div");
    titleSearch.className = "prov-fetch-titlesearch";
    titleSearch.innerHTML = `
      <div class="market-search prov-fetch-search">
        <input type="text" class="market-search-input" placeholder="${escapeHtml(searchPlaceholder)}" autocomplete="off" />
      </div>
      <button type="button" class="btn-icon prov-fetch-search-btn" data-tooltip="${escapeHtml(searchPlaceholder)}">
        ${SEARCH_SVG}
      </button>`;
    const searchInput = titleSearch.querySelector("input.market-search-input") as HTMLInputElement | null;
    const searchToggle = titleSearch.querySelector(".prov-fetch-search-btn") as HTMLButtonElement | null;
    const setSearchOpen = (open: boolean): void => {
      titleSearch?.classList.toggle("open", open);
      if (searchToggle) searchToggle.innerHTML = open ? CLOSE_SVG : SEARCH_SVG;
      if (open) searchInput?.focus();
      else if (searchInput) {
        searchInput.value = "";
        searchInput.dispatchEvent(new Event("input"));
      }
    };
    if (searchToggle && searchInput) {
      searchToggle.addEventListener("click", () => {
        setSearchOpen(!titleSearch?.classList.contains("open"));
      });
      searchInput.addEventListener("input", () => {
        const q = searchInput.value.trim().toLowerCase();
        contentEl.querySelectorAll(".prov-fetch-item").forEach((el: Element) => {
          const text = (el.textContent || "").toLowerCase();
          (el as HTMLElement).style.display = !q || text.includes(q) ? "" : "none";
        });
      });
      searchInput.addEventListener("keydown", (e: KeyboardEvent) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          setSearchOpen(false);
          searchToggle.focus();
        }
      });
    }
  }

  return {
    contentEl,
    titleSearch,
    getSelected(): string[] {
      return Array.from(contentEl.querySelectorAll(".prov-fetch-check") as NodeListOf<HTMLInputElement>)
        .filter((c) => c.checked && !c.disabled)
        .map((c) => c.value);
    },
  };
}
