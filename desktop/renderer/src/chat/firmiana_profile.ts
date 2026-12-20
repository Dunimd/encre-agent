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
  getTimeDisplaySettings,
  localDayKey,
} from "../core/format.js";

/** The single, persistent Firmiana conversation's session id.  Firmiana is one ongoing
 *  user↔agent thread, not a per-task session, so every Firmiana surface keys off
 *  this one id.  Defined once here so the literal never scatters across call
 *  sites. */
export const FIRMIANA_SESSION_ID = "firmiana-main";

/** The label the session bar shows while the Firmiana conversation is open. */
export const FIRMIANA_DISPLAY_NAME = "Firmiana";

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

/** Gaps longer than this get a WeChat-style time separator. */
const TIME_GAP_MS = 5 * 60 * 1000;

/**
 * Formats *timestamp* the way WeChat labels a chat: bare clock time within the
 * current day, "yesterday + time" for the previous day, weekday + time inside
 * the last week, and a full date beyond that. Uses Intl so every locale gets
 * its own wording without extra translation keys.
 */
export function formatFirmianaTime(timestamp: number): string {
  const d = new Date(timestamp);
  const locale = getLocale();
  const time = formatConfiguredTime(timestamp);
  const dayKey = localDayKey(timestamp);
  const nowKey = localDayKey();
  if (dayKey === nowKey) return time;
  if (dayKey === localDayKey(Date.now() - 86_400_000)) {
    return `${new Intl.RelativeTimeFormat(locale, { numeric: "auto" }).format(-1, "day")} ${time}`;
  }
  const tz = getTimeDisplaySettings().timezone;
  const timeZone = !tz || tz === "system" ? undefined : tz;
  const option: Intl.DateTimeFormatOptions = timeZone ? { weekday: "long", timeZone } : { weekday: "long" };
  const days = Math.floor(
    (Date.UTC(...(nowKey.split("-").map(Number) as [number, number, number])) -
      Date.UTC(...(dayKey.split("-").map(Number) as [number, number, number]))) /
      86_400_000,
  );
  if (days >= 0 && days < 7) {
    return `${new Intl.DateTimeFormat(locale, option).format(d)} ${time}`;
  }
  return `${formatConfiguredDate(timestamp)} ${time}`;
}

/** Whether a separator belongs *before* a message at *timestamp*. */
export function needsTimeSeparator(timestamp: number, previousTimestamp: number): boolean {
  if (!timestamp) return false;
  return !previousTimestamp || timestamp - previousTimestamp >= TIME_GAP_MS;
}

/**
 * The expanded form of a time divider: calendar date, weekday and clock time,
 * ordered and worded by the active locale's own rules (zh-CN: 2026年12月6日
 * 星期日 21:17 · en: Saturday, December 6, 2026 at 9:17 PM).
 */
export function formatFirmianaTimeFull(timestamp: number): string {
  const d = new Date(timestamp);
  const locale = getLocale();
  const tz = getTimeDisplaySettings().timezone;
  const timeZone = !tz || tz === "system" ? undefined : tz;
  const weekOption: Intl.DateTimeFormatOptions = timeZone ? { weekday: "long", timeZone } : { weekday: "long" };
  const weekPart = new Intl.DateTimeFormat(locale, weekOption).format(d);
  const datePart = formatConfiguredDate(timestamp);
  const timePart = formatConfiguredTime(timestamp);
  return `${datePart}\u2003${weekPart}\u2003${timePart}`;
}
