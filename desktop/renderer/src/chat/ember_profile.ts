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
 * The Ember presentation profile.
 *
 * Ember is the single, persistent direct-send conversation. It is an ordinary
 * session (`ember-main`) rendered by the one `#chat-view` and the one `Chat`
 * singleton, with one presentation profile on top: a messenger look where both
 * sides get bubbles and the agent's working machinery (header, thinking, tool
 * cards, action rows) stays out of the view.
 */

import { getLocale } from "../features/i18n.js";

/** The single, persistent Ember conversation's session id.  Ember is one ongoing
 *  user↔agent thread, not a per-task session, so every Ember surface keys off
 *  this one id.  Defined once here so the literal never scatters across call
 *  sites. */
export const EMBER_SESSION_ID = "ember-main";

/** The label the session bar shows while the Ember conversation is open. */
export const EMBER_DISPLAY_NAME = "Ember";

/** True when *sessionId* is the persistent Ember conversation. */
export function isEmberSession(sessionId: string | null | undefined): boolean {
  return sessionId === EMBER_SESSION_ID;
}

/**
 * Turn the Ember presentation profile on or off.
 *
 * The `ember-mode` body class is the one switch behind the Ember look: bubbles for
 * both sides, no agent header, no thinking blocks, no tool cards, no message
 * actions, no model selector, and WeChat-style time separators. Ember keeps the
 * ordinary renderer and the ordinary message pipeline — this only changes what
 * is *painted*, never how a turn is sent or stored. Navigation away from the
 * Ember session clears the class synchronously; it never waits for the next
 * `session_ready`.
 */
export function setEmberMode(on: boolean): void {
  document.body.classList.toggle("ember-mode", on);
}

/** True while the Ember presentation profile is active. */
export function isEmberMode(): boolean {
  return document.body.classList.contains("ember-mode");
}

/** Gaps longer than this get a WeChat-style time separator. */
const TIME_GAP_MS = 5 * 60 * 1000;

/**
 * Formats *timestamp* the way WeChat labels a chat: bare clock time within the
 * current day, "yesterday + time" for the previous day, weekday + time inside
 * the last week, and a full date beyond that. Uses Intl so every locale gets
 * its own wording without extra translation keys.
 */
export function formatEmberTime(timestamp: number): string {
  const d = new Date(timestamp);
  const now = new Date();
  const locale = getLocale();
  const time = d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", hour12: false });
  if (d.toDateString() === now.toDateString()) return time;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (d.toDateString() === yesterday.toDateString()) {
    return `${new Intl.RelativeTimeFormat(locale, { numeric: "auto" }).format(-1, "day")} ${time}`;
  }
  const days = Math.floor((now.getTime() - d.getTime()) / 86_400_000);
  if (days >= 0 && days < 7) {
    return `${d.toLocaleDateString(locale, { weekday: "long" })} ${time}`;
  }
  return `${d.toLocaleDateString(locale)} ${time}`;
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
export function formatEmberTimeFull(timestamp: number): string {
  const d = new Date(timestamp);
  const locale = getLocale();
  // Date, weekday and clock are formatted separately and joined with em spaces:
  // `toLocaleString` glues them together in several locales (zh-CN renders
  const datePart = d.toLocaleDateString(locale, { year: "numeric", month: "long", day: "numeric" });
  const weekPart = d.toLocaleDateString(locale, { weekday: "long" });
  const timePart = d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
  return `${datePart}\u2003${weekPart}\u2003${timePart}`;
}
