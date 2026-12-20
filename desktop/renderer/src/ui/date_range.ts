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
 * The one date-range control: a start and an end calendar dropdown plus a
 * clear button, shared by the automation history and the data center's run
 * log. Both surfaces filter *rows by day*, so both mount this instead of
 * carrying a calendar of their own.
 *
 * It owns its subtree inside `host` and hands back a handle: the surfaces that
 * mount it rebuild their DOM on navigation, and a locale change must not lose
 * the picked range. Values are local `YYYY-MM-DD` day keys -- the same keys
 * `core/format.ts::localDayKey` produces -- so a row's day and a filter bound
 * compare as plain strings with no timezone conversion at the edge.
 *
 * The calendar labels reuse the existing `automation.dateStart` / `dateEnd` /
 * `clearDate` / `month1..12` / `weekday1..7` keys: they are the app's only
 * translated calendar vocabulary, and a second set would drift from it.
 */

import { t } from "../features/i18n.js";
import { localDateParts, localDayKey } from "../core/format.js";
import { lucideIcon } from "./primitives.js";

/** A picked range, as local day keys. `""` means "no bound". */
export interface DateRange {
  from: string;
  to: string;
}

export interface DateRangeHandle {
  /** The current range. */
  value(): DateRange;
  /** Replace the range without firing the change callback. */
  set(range: DateRange): void;
  /** Re-render placeholders and the clear button's title for the current
   *  locale, keeping the selection. */
  relabel(): void;
  destroy(): void;
}

/** The calendar glyph inside each date trigger (the same path lucide draws). */
const CALENDAR_GLYPH = '<svg class="lucide" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
  + ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
  + '<rect x="3" y="4" width="18" height="18" rx="2" ry="2"/>'
  + '<line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/>'
  + '<line x1="3" y1="10" x2="21" y2="10"/></svg>';

/**
 * Mount the control into `host`.
 *
 * @param host - Element the control owns.
 * @param id - Unique DOM id prefix (two mounts may coexist on one page).
 * @param onChange - Called after every user change, with the clamped range.
 * @returns The handle the mounting surface keeps.
 */
export function mountDateRange(
  host: HTMLElement,
  id: string,
  onChange: (range: DateRange) => void,
): DateRangeHandle {
  host.innerHTML = `
    <div class="history-date-range" id="${id}">
      <div class="history-date-field">
        <button type="button" class="history-date-btn" id="${id}-from-btn">
          <span id="${id}-from-text"></span>${CALENDAR_GLYPH}
        </button>
        <div class="settings-dropdown history-calendar-dropdown" id="${id}-from-cal"></div>
      </div>
      <span class="history-date-sep">—</span>
      <div class="history-date-field history-date-field--to">
        <button type="button" class="history-date-btn" id="${id}-to-btn">
          <span id="${id}-to-text"></span>${CALENDAR_GLYPH}
        </button>
        <div class="settings-dropdown history-calendar-dropdown" id="${id}-to-cal"></div>
      </div>
      <button type="button" class="history-date-clear" id="${id}-clear">${lucideIcon("x")}</button>
    </div>`;

  const el = <T extends HTMLElement>(suffix: string): T =>
    host.querySelector(`#${id}-${suffix}`) as T;

  const fromBtn = el<HTMLButtonElement>("from-btn");
  const toBtn = el<HTMLButtonElement>("to-btn");
  const fromCal = el<HTMLElement>("from-cal");
  const toCal = el<HTMLElement>("to-cal");
  const fromText = el<HTMLElement>("from-text");
  const toText = el<HTMLElement>("to-text");
  const clearBtn = el<HTMLButtonElement>("clear");

  const range: DateRange = { from: "", to: "" };
  let destroyed = false;

  const paintIcons = (root: HTMLElement): void => {
    const lucide = (window as unknown as { lucide?: { createIcons?: (o: { root: HTMLElement }) => void } }).lucide;
    lucide?.createIcons?.({ root });
  };

  const months = (): string[] => [
    t("automation.month1"), t("automation.month2"), t("automation.month3"),
    t("automation.month4"), t("automation.month5"), t("automation.month6"),
    t("automation.month7"), t("automation.month8"), t("automation.month9"),
    t("automation.month10"), t("automation.month11"), t("automation.month12"),
  ];
  const weekdays = (): string[] => [
    t("automation.weekday1"), t("automation.weekday2"), t("automation.weekday3"),
    t("automation.weekday4"), t("automation.weekday5"), t("automation.weekday6"),
    t("automation.weekday7"),
  ];

  const closeAll = (): void => {
    host.querySelectorAll(".history-calendar-dropdown.open").forEach((cal) => cal.classList.remove("open"));
  };

  /** Paint one month of the calendar; `cursor` is mutated by the nav buttons. */
  const renderCalendar = (
    cal: HTMLElement,
    cursor: { year: number; month: number },
    onSelect: (dayKey: string) => void,
  ): void => {
    const { year, month } = cursor;
    const firstDay = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const daysInPrev = new Date(year, month, 0).getDate();
    const today = localDayKey();

    let html = `<div class="cal-header">
      <button type="button" class="cal-header-btn" data-cal="prev">${lucideIcon("chevron-left")}</button>
      <span class="cal-title">${year} ${months()[month]}</span>
      <button type="button" class="cal-header-btn" data-cal="next">${lucideIcon("chevron-right")}</button>
    </div>
    <div class="cal-weekdays">${weekdays().map((d) => `<span class="cal-weekday">${d}</span>`).join("")}</div>
    <div class="cal-grid">`;

    // Monday-first grid: shift Sunday (0) to the end of the week.
    const startOffset = firstDay === 0 ? 6 : firstDay - 1;
    for (let i = 0; i < startOffset; i++) {
      html += `<span class="cal-day other-month">${daysInPrev - startOffset + i + 1}</span>`;
    }
    for (let d = 1; d <= daysInMonth; d++) {
      const dayKey = `${year}-${String(month + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      const cls = `cal-day${dayKey === today ? " today" : ""}${dayKey === range.from || dayKey === range.to ? " selected" : ""}`;
      html += `<span class="${cls}" data-date="${dayKey}">${d}</span>`;
    }
    const remaining = (7 - ((startOffset + daysInMonth) % 7)) % 7;
    for (let d = 1; d <= remaining; d++) html += `<span class="cal-day other-month">${d}</span>`;
    html += "</div>";
    cal.innerHTML = html;
    paintIcons(cal);

    cal.querySelectorAll<HTMLElement>("[data-cal]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        if (btn.dataset.cal === "prev") {
          if (--cursor.month < 0) { cursor.month = 11; cursor.year--; }
        } else if (++cursor.month > 11) { cursor.month = 0; cursor.year++; }
        renderCalendar(cal, cursor, onSelect);
      });
    });
    cal.querySelectorAll<HTMLElement>(".cal-day[data-date]").forEach((day) => {
      day.addEventListener("click", (e) => {
        e.stopPropagation();
        onSelect(day.dataset.date || "");
        closeAll();
      });
    });
  };

  /** The range stays ordered: a start after the end moves the end with it. */
  const clamp = (changed: "from" | "to"): void => {
    if (!range.from || !range.to || range.from <= range.to) return;
    if (changed === "from") range.to = range.from;
    else range.from = range.to;
  };

  const sync = (): void => {
    fromText.textContent = range.from || t("automation.dateStart");
    toText.textContent = range.to || t("automation.dateEnd");
    clearBtn.classList.toggle("hidden", !range.from && !range.to);
    clearBtn.setAttribute("title", t("automation.clearDate"));
  };

  const bindField = (btn: HTMLButtonElement, cal: HTMLElement, kind: "from" | "to"): void => {
    const parts = localDateParts(Date.now());
    const cursor = { year: parts.year, month: parts.month - 1 };
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const wasOpen = cal.classList.contains("open");
      closeAll();
      if (wasOpen) return;
      renderCalendar(cal, cursor, (dayKey) => {
        range[kind] = dayKey;
        clamp(kind);
        sync();
        onChange({ ...range });
      });
      cal.classList.add("open");
    });
  };

  bindField(fromBtn, fromCal, "from");
  bindField(toBtn, toCal, "to");

  clearBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    range.from = "";
    range.to = "";
    sync();
    onChange({ ...range });
  });

  // One document listener per control, removed with it: an open calendar
  // closes on any outside click, exactly like every other dropdown.
  const onDocClick = (): void => {
    if (!destroyed) closeAll();
  };
  document.addEventListener("click", onDocClick);

  sync();

  return {
    value(): DateRange {
      return { ...range };
    },
    set(next: DateRange): void {
      range.from = next.from;
      range.to = next.to;
      clamp("to");
      sync();
    },
    relabel(): void {
      sync();
    },
    destroy(): void {
      destroyed = true;
      document.removeEventListener("click", onDocClick);
      host.textContent = "";
    },
  };
}
