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
 * Human-readable size and date formatters for the whole renderer.
 *
 * Each function owns one display convention (for example `5 B` vs `5.0 B`),
 * so callers select the formatter matching their surface. First-party views
 * and the plugin SDK share this module.
 */

import { getLocale, t } from "../features/i18n.js";
import { getState } from "./state.js";

/** Timeline tool-result size. Empty for missing/invalid values. */
export function fmtSize(bytes: number): string {
  if (!bytes || bytes < 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Data-centre sizes, e.g. `1.2 GB` / `0 B`. Shared shape with the tray. */
export function formatBytes(n: number): string {
  if (!n) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v >= 100 ? Math.round(v) : v.toFixed(1)} ${units[i]}`;
}

/** Tab tooltip file size, base 1024. */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`;
}

/** Supported date-format identifiers; must match backend encre.time_format. */
export type DateFormatId = "YYYY-MM-DD" | "MM/DD/YYYY" | "DD/MM/YYYY" | "YYYY/MM/DD" | "DD.MM.YYYY";
/** Supported clock-format identifiers. */
export type TimeFormatId = "24h" | "12h";

export const DATE_FORMAT_IDS: readonly DateFormatId[] = [
  "YYYY-MM-DD",
  "MM/DD/YYYY",
  "DD/MM/YYYY",
  "YYYY/MM/DD",
  "DD.MM.YYYY",
];
export const TIME_FORMAT_IDS: readonly TimeFormatId[] = ["24h", "12h"];

/** Timezone/date/time defaults applied when the UI language changes. */
export interface LocaleTimeDefaults {
  timezone: string;
  dateFormat: DateFormatId;
  timeFormat: TimeFormatId;
}

/**
 * Best-fit timezone, date pattern and clock pattern for each supported UI
 * language.  Changing the language in Settings applies this bundle so dates,
 * times and timezone follow the selected language without extra steps.
 */
export const LOCALE_TIME_DEFAULTS: Record<string, LocaleTimeDefaults> = {
  zh: { timezone: "Asia/Shanghai", dateFormat: "YYYY-MM-DD", timeFormat: "24h" },
  "zh-Hant": { timezone: "Asia/Taipei", dateFormat: "YYYY/MM/DD", timeFormat: "12h" },
  en: { timezone: "system", dateFormat: "MM/DD/YYYY", timeFormat: "12h" },
  ja: { timezone: "Asia/Tokyo", dateFormat: "YYYY/MM/DD", timeFormat: "24h" },
  ko: { timezone: "Asia/Seoul", dateFormat: "YYYY-MM-DD", timeFormat: "24h" },
  de: { timezone: "Europe/Berlin", dateFormat: "DD.MM.YYYY", timeFormat: "24h" },
  es: { timezone: "Europe/Madrid", dateFormat: "DD/MM/YYYY", timeFormat: "24h" },
  pt: { timezone: "Europe/Lisbon", dateFormat: "DD/MM/YYYY", timeFormat: "24h" },
  tr: { timezone: "Europe/Istanbul", dateFormat: "DD.MM.YYYY", timeFormat: "24h" },
  ar: { timezone: "Asia/Riyadh", dateFormat: "DD/MM/YYYY", timeFormat: "12h" },
  he: { timezone: "Asia/Jerusalem", dateFormat: "DD/MM/YYYY", timeFormat: "24h" },
};

/** Return the locale's time-display defaults, falling back to English. */
export function getLocaleTimeDefaults(locale: string): LocaleTimeDefaults {
  return LOCALE_TIME_DEFAULTS[locale] || LOCALE_TIME_DEFAULTS.en;
}

/** Persisted time-display preferences from the flat UI settings bag. */
export interface TimeDisplaySettings {
  timezone: string;
  dateFormat: DateFormatId;
  timeFormat: TimeFormatId;
}

/** Read timezone/date/time format preferences with safe defaults. */
export function getTimeDisplaySettings(): TimeDisplaySettings {
  let bag: Record<string, unknown> = {};
  try {
    bag = (getState()?.settings as Record<string, unknown>) || {};
  } catch {
    bag = {};
  }
  const rawTz = typeof bag.timezone === "string" ? bag.timezone.trim() : "";
  const rawDate = typeof bag.date_format === "string" ? bag.date_format : "";
  const rawTime = typeof bag.time_format === "string" ? bag.time_format : "";
  return {
    timezone: rawTz || "system",
    dateFormat: (DATE_FORMAT_IDS as readonly string[]).includes(rawDate)
      ? (rawDate as DateFormatId)
      : "YYYY-MM-DD",
    timeFormat: rawTime === "12h" ? "12h" : "24h",
  };
}

interface ZonedParts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  second: number;
}

const zoneFormatters = new Map<string, Intl.DateTimeFormat>();

function zonedParts(ms: number, timezone: string): ZonedParts {
  const d = new Date(ms);
  if (!timezone || timezone === "system" || timezone === "auto" || timezone === "local") {
    return {
      year: d.getFullYear(),
      month: d.getMonth() + 1,
      day: d.getDate(),
      hour: d.getHours(),
      minute: d.getMinutes(),
      second: d.getSeconds(),
    };
  }
  let formatter = zoneFormatters.get(timezone);
  if (!formatter) {
    try {
      formatter = new Intl.DateTimeFormat("en-US", {
        timeZone: timezone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hourCycle: "h23",
      });
    } catch {
      formatter = undefined;
    }
    if (!formatter) {
      return zonedParts(ms, "system");
    }
    zoneFormatters.set(timezone, formatter);
  }
  const out: Record<string, number> = {};
  try {
    for (const part of formatter.formatToParts(d)) {
      if (part.type !== "literal") out[part.type] = Number(part.value);
    }
  } catch {
    return zonedParts(ms, "system");
  }
  return {
    year: out.year,
    month: out.month,
    day: out.day,
    hour: out.hour === 24 ? 0 : out.hour,
    minute: out.minute,
    second: out.second,
  };
}

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function formatDateParts(p: ZonedParts, dateFormat: DateFormatId): string {
  const year = String(p.year).padStart(4, "0");
  const month = pad2(p.month);
  const day = pad2(p.day);
  switch (dateFormat) {
    case "MM/DD/YYYY":
      return `${month}/${day}/${year}`;
    case "DD/MM/YYYY":
      return `${day}/${month}/${year}`;
    case "YYYY/MM/DD":
      return `${year}/${month}/${day}`;
    case "DD.MM.YYYY":
      return `${day}.${month}.${year}`;
    default:
      return `${year}-${month}-${day}`;
  }
}

function formatTimeParts(p: ZonedParts, timeFormat: TimeFormatId, seconds = false): string {
  const minute = pad2(p.minute);
  if (timeFormat === "12h") {
    const hour12 = p.hour % 12 || 12;
    const suffix = p.hour < 12 ? "AM" : "PM";
    const base = `${hour12}:${minute}${seconds ? `:${pad2(p.second)}` : ""}`;
    return `${base} ${suffix}`;
  }
  return `${pad2(p.hour)}:${minute}${seconds ? `:${pad2(p.second)}` : ""}`;
}

/** Format a date in the configured timezone and date format. */
export function formatConfiguredDate(ms: number, override?: Partial<TimeDisplaySettings>): string {
  if (!Number.isFinite(ms)) return "";
  const prefs = { ...getTimeDisplaySettings(), ...(override || {}) };
  return formatDateParts(zonedParts(ms, prefs.timezone), prefs.dateFormat);
}

/** Format a clock time in the configured timezone and 12/24-hour format. */
export function formatConfiguredTime(
  ms: number,
  options: { seconds?: boolean } & Partial<TimeDisplaySettings> = {},
): string {
  if (!Number.isFinite(ms)) return "";
  const prefs = { ...getTimeDisplaySettings(), ...options };
  return formatTimeParts(zonedParts(ms, prefs.timezone), prefs.timeFormat, !!options.seconds);
}

const weekdayFormatters = new Map<string, Intl.DateTimeFormat>();

/**
 * Localized weekday name for *ms* in the configured timezone.
 *
 * The calendar date is resolved through the same zoned parts as every other
 * configured formatter (so an invalid/`system` timezone falls back to the OS
 * zone instead of throwing), then named by the active UI locale.
 */
export function formatConfiguredWeekday(ms: number): string {
  if (!Number.isFinite(ms)) return "";
  const p = zonedParts(ms, getTimeDisplaySettings().timezone);
  const locale = getLocale();
  let formatter = weekdayFormatters.get(locale);
  if (!formatter) {
    try {
      formatter = new Intl.DateTimeFormat(locale, { weekday: "long", timeZone: "UTC" });
    } catch {
      formatter = new Intl.DateTimeFormat("en-US", { weekday: "long", timeZone: "UTC" });
    }
    weekdayFormatters.set(locale, formatter);
  }
  return formatter.format(new Date(Date.UTC(p.year, p.month - 1, p.day)));
}

/** Format a calendar date (year/month/day numbers) in the configured format. */
export function formatCalendarDate(
  year: number,
  month: number,
  day: number,
  override?: Partial<TimeDisplaySettings>,
): string {
  const prefs = { ...getTimeDisplaySettings(), ...(override || {}) };
  return formatDateParts({ year, month, day, hour: 0, minute: 0, second: 0 }, prefs.dateFormat);
}

/** Format an abstract `YYYY-MM-DD` day key in the configured date format. */
export function formatDayKey(dayKey: string, override?: Partial<TimeDisplaySettings>): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dayKey);
  if (!match) return dayKey;
  return formatCalendarDate(Number(match[1]), Number(match[2]), Number(match[3]), override);
}

/** Format a date+time in the configured timezone and formats. */
export function formatConfiguredDateTime(
  ms: number,
  options: { seconds?: boolean; includeYear?: boolean } & Partial<TimeDisplaySettings> = {},
): string {
  if (!Number.isFinite(ms)) return "";
  const prefs = { ...getTimeDisplaySettings(), ...options };
  const parts = zonedParts(ms, prefs.timezone);
  let date: string;
  if (options.includeYear === false) {
    const month = pad2(parts.month);
    const day = pad2(parts.day);
    if (prefs.dateFormat === "DD/MM/YYYY") date = `${day}/${month}`;
    else if (prefs.dateFormat === "DD.MM.YYYY") date = `${day}.${month}`;
    else date = `${month}/${day}`;
  } else {
    date = formatDateParts(parts, prefs.dateFormat);
  }
  return `${date} ${formatTimeParts(parts, prefs.timeFormat, !!options.seconds)}`;
}

/** Configured-timezone `YYYY-MM-DD` calendar key for day bucketing. */
export function localDayKey(ms: number = Date.now(), timezone?: string): string {
  const tz = timezone ?? getTimeDisplaySettings().timezone;
  const p = zonedParts(ms, tz);
  return `${String(p.year).padStart(4, "0")}-${pad2(p.month)}-${pad2(p.day)}`;
}

/** Configured-timezone `YYYY-MM` month key. */
export function localMonthKey(ms: number = Date.now(), timezone?: string): string {
  const tz = timezone ?? getTimeDisplaySettings().timezone;
  const p = zonedParts(ms, tz);
  return `${String(p.year).padStart(4, "0")}-${pad2(p.month)}`;
}

/** Configured-timezone calendar parts for UI math (year/month/day/hour). */
export function localDateParts(ms: number, timezone?: string): ZonedParts {
  const tz = timezone ?? getTimeDisplaySettings().timezone;
  return zonedParts(ms, tz);
}

/** Configured-timezone hour of day (0-23). */
export function localHour(ms: number = Date.now(), timezone?: string): number {
  return zonedParts(ms, timezone ?? getTimeDisplaySettings().timezone).hour;
}

/** Timezone choices for the settings dropdown (`system` + IANA zones). */
export function getAvailableTimezones(): string[] {
  let zones: string[] = [];
  try {
    const intl: any = Intl as any;
    if (typeof intl.supportedValuesOf === "function") {
      zones = intl.supportedValuesOf("timeZone") as string[];
    }
  } catch {
    zones = [];
  }
  if (!zones.length) {
    zones = [
      "UTC",
      "Asia/Shanghai",
      "Asia/Tokyo",
      "Asia/Singapore",
      "Europe/London",
      "Europe/Paris",
      "Europe/Berlin",
      "America/New_York",
      "America/Chicago",
      "America/Denver",
      "America/Los_Angeles",
      "Australia/Sydney",
    ];
  }
  return ["system", ...zones];
}

/** Localised date + time, or "" when the timestamp is unusable. */
export function formatTimestamp(ms: number, _locale?: string): string {
  if (!Number.isFinite(ms) || ms <= 0) return "";
  try {
    return formatConfiguredDateTime(ms);
  } catch {
    return new Date(ms).toLocaleString();
  }
}

/** Configured short date + time; ISO when formatting fails. */
export function formatDateMs(ms: number): string {
  if (!Number.isFinite(ms)) return "";
  try {
    return formatConfiguredDateTime(ms);
  } catch {
    return new Date(ms).toISOString();
  }
}

/** Date label used by the automation history view. */
export function formatDateShort(unixTs: number): string {
  try {
    return formatConfiguredDate(unixTs * 1000);
  } catch {
    return new Date(unixTs * 1000).toISOString();
  }
}

/** Localized relative time for the notification centre. */
export function relativeTime(ts: number): string {
  const diff = Date.now() - ts;
  const secs = Math.floor(diff / 1000);
  if (secs < 60) return t("notifications.justNow");
  const mins = Math.floor(secs / 60);
  if (mins < 60) return t("notifications.minutesAgo", { n: mins });
  const hours = Math.floor(mins / 60);
  if (hours < 24) return t("notifications.hoursAgo", { n: hours });
  const days = Math.floor(hours / 24);
  return t("notifications.daysAgo", { n: days });
}

/** Cached-size short date/time formatter (configured timezone and formats). */
export function formatLocaleDateTime(ms: number): string {
  try {
    return formatConfiguredDateTime(ms);
  } catch {
    return new Date(ms).toISOString();
  }
}
