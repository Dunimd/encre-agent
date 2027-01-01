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
 * The Firmiana presentation profile.
 *
 * Firmiana is the single, persistent direct-send conversation. It is an ordinary
 * session (`firmiana-main`) rendered by the one `#chat-view` and the one `Chat`
 * singleton, with one presentation profile on top: a messenger look where both
 * sides get bubbles and the agent's working machinery (header, thinking, tool
 * cards, action rows) stays out of the view.
 */

import { getLocale } from "../features/i18n.js";
import {
  formatConfiguredDate,
  formatConfiguredTime,
  formatConfiguredWeekday,
  getTimeDisplaySettings,
  localDateParts,
  localDayKey,
} from "../core/format.js";

/** The single, persistent Firmiana conversation's session id.  Firmiana is one ongoing
 *  user↔agent thread, not a per-task session, so every Firmiana surface keys off
 *  this one id.  Defined once here so the literal never scatters across call
 *  sites. */
export const FIRMIANA_SESSION_ID = "firmiana-main";

/** The default brand label for the Firmiana conversation and its UI action bar. */
export const FIRMIANA_DISPLAY_NAME = "Firmiana";

/** Live display name; defaults to the product name and follows the user's
 *  profile choice from `firmiana_status` / `firmiana_profile` replies. */
let firmianaDisplayName = FIRMIANA_DISPLAY_NAME;

/** The name Firmiana currently introduces herself with in the UI. */
export function getFirmianaDisplayName(): string {
  return firmianaDisplayName;
}

/** Apply a profile-provided display name and notify mounted Firmiana surfaces. */
export function setFirmianaDisplayName(name: string | null | undefined): void {
  const next = String(name || "").trim() || FIRMIANA_DISPLAY_NAME;
  if (next === firmianaDisplayName) return;
  firmianaDisplayName = next;
  window.dispatchEvent(new CustomEvent("firmiana-display-name", { detail: next }));
}

/** True when *sessionId* is the persistent Firmiana conversation. */
export function isFirmianaSession(sessionId: string | null | undefined): boolean {
  return sessionId === FIRMIANA_SESSION_ID;
}

/**
 * Turn the Firmiana presentation profile on or off.
 *
 * The `firmiana-mode` body class is the one switch behind the Firmiana look: bubbles for
 * both sides, no agent header, no thinking blocks, no tool cards, no message
 * actions, no model selector, and WeChat-style time separators. Firmiana keeps the
 * ordinary renderer and the ordinary message pipeline — this only changes what
 * is *painted*, never how a turn is sent or stored. Navigation away from the
 * Firmiana session clears the class synchronously; it never waits for the next
 * `session_ready`.
 */
export function setFirmianaMode(on: boolean): void {
  document.body.classList.toggle("firmiana-mode", on);
}

/** True while the Firmiana presentation profile is active. */
export function isFirmianaMode(): boolean {
  return document.body.classList.contains("firmiana-mode");
}

/** Sessions whose time labels are currently shown in their expanded (full) form.
 *  The toggle is session-scoped: one click flips every time label in the
 *  session's transcript, and the state survives re-renders and navigation. */
const expandedTimeSessions = new Set<string>();

/** True when *sessionId*'s time labels are expanded. */
export function isTimeExpanded(sessionId: string | null | undefined): boolean {
  return !!sessionId && expandedTimeSessions.has(sessionId);
}

/** Flip the expanded time state for *sessionId*; returns the new state. */
export function toggleTimeExpanded(sessionId: string | null | undefined): boolean {
  if (!sessionId) return false;
  const next = !expandedTimeSessions.has(sessionId);
  if (next) expandedTimeSessions.add(sessionId);
  else expandedTimeSessions.delete(sessionId);
  return next;
}

/** Gaps longer than this get a WeChat-style time separator. */
const TIME_GAP_MS = 5 * 60 * 1000;

/**
 * Formats *timestamp* the way WeChat labels a chat: bare clock time within the
 * current day, "yesterday + time" for the previous day, weekday + time inside
 * the last week, and a full date beyond that. Uses Intl so every locale gets
 * its own wording without extra translation keys.
 */
export function formatFirmianaTime(timestamp: number): string {
  const locale = getLocale();
  const time = formatConfiguredTime(timestamp);
  const dayKey = localDayKey(timestamp);
  const nowKey = localDayKey();
  if (dayKey === nowKey) return time;
  if (dayKey === localDayKey(Date.now() - 86_400_000)) {
    return `${new Intl.RelativeTimeFormat(locale, { numeric: "auto" }).format(-1, "day")} ${time}`;
  }
  const days = Math.floor(
    (Date.UTC(...(nowKey.split("-").map(Number) as [number, number, number])) -
      Date.UTC(...(dayKey.split("-").map(Number) as [number, number, number]))) /
      86_400_000,
  );
  if (days >= 0 && days < 7) {
    return `${formatConfiguredWeekday(timestamp)} ${time}`;
  }
  return `${formatConfiguredDate(timestamp)} ${time}`;
}

/** Whether a separator belongs *before* a message at *timestamp*. */
export function needsTimeSeparator(timestamp: number, previousTimestamp: number): boolean {
  if (!timestamp) return false;
  return !previousTimestamp || timestamp - previousTimestamp >= TIME_GAP_MS;
}

/** CJK calendar-date wording (`2026年12月6日`) in the configured timezone. */
function formatCjkDate(timestamp: number, locale: string): string {
  const p = localDateParts(timestamp);
  const year = `${p.year}${locale === "ko" ? "년" : "年"}`;
  const month = `${p.month}${locale === "ko" ? "월" : "月"}`;
  const day = `${p.day}${locale === "ko" ? "일" : "日"}`;
  const order = getTimeDisplaySettings().dateFormat;
  if (order === "MM/DD/YYYY") return `${month}${day}${year}`;
  if (order === "DD/MM/YYYY" || order === "DD.MM.YYYY") return `${day}${month}${year}`;
  return `${year}${month}${day}`;
}

/**
 * The expanded form of a time divider: weekday, calendar date and clock time.
 *
 * The date follows the Settings `date_format` field order and `timezone`, the
 * clock follows `time_format` (24h/12h), and the weekday is the active
 * locale's long name for that same zoned calendar day. zh/ja/ko lead with the
 * date in their own units (2026年12月6日 星期日 21:17, 年月日星期时间); the
 * others lead with the weekday (Saturday, 12/06/2026 9:17 PM).
 */
export function formatFirmianaTimeFull(timestamp: number): string {
  const locale = getLocale();
  const timePart = formatConfiguredTime(timestamp);
  const weekPart = formatConfiguredWeekday(timestamp);
  if (/^(zh|ja|ko)(-|$)/.test(locale)) {
    return `${formatCjkDate(timestamp, locale)} ${weekPart} ${timePart}`;
  }
  return `${weekPart}, ${formatConfiguredDate(timestamp)} ${timePart}`;
}
