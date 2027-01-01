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
 * Desktop client bridge for Firmiana, the product-layer personal agent.
 *
 * Firmiana's personal state (profile, goals, tasks, briefing, activity) lives in
 * the product layer, not in the evolution engine; this module is the single
 * renderer transport for those requests. Every request is a fire-and-forget
 * `send` whose reply arrives as the `encre-firmiana-*` DOM signal dispatched by
 * `stream.ts` (the same request/reply bridge the data-center page uses).
 */

import { send } from "../../core/ws.js";
import { FIRMIANA_DISPLAY_NAME, setFirmianaDisplayName } from "../../chat/firmiana_profile.js";
import type {
  ClientMessage,
  FirmianaAuthorizeEvent,
  FirmianaGoalEvent,
  FirmianaProfileEvent,
  FirmianaStatusEvent,
  FirmianaTaskEvent,
  FirmianaVetoEvent,
  FirmianaWatchEvent,
} from "../../core/types.js";

/** How long one request may stay unanswered before the caller sees failure. */
const REQUEST_TIMEOUT_MS = 15_000;

/** The latest status snapshot, kept for instant repaints. */
let lastStatus: FirmianaStatusEvent["status"] = null;

/**
 * Send one client message and await its reply signal (the transport is
 * fire-and-forget; the reply comes back as a `stream.ts`-dispatched DOM signal).
 */
function requestFrame<T>(
  msg: ClientMessage,
  signal: string,
): Promise<T | null> {
  return new Promise<T | null>((resolve) => {
    let settled = false;
    const finish = (value: T | null): void => {
      if (settled) return;
      settled = true;
      window.removeEventListener(signal, onSignal as EventListener);
      clearTimeout(timer);
      resolve(value);
    };
    const onSignal = (ev: Event): void => {
      finish((ev as CustomEvent).detail as T);
    };
    const timer = setTimeout(() => finish(null), REQUEST_TIMEOUT_MS);
    window.addEventListener(signal, onSignal as EventListener);
    void send(msg);
  });
}

/** Fetch the current snapshot; caches it for instant repaints. */
export async function loadFirmianaStatus(): Promise<FirmianaStatusEvent["status"]> {
  const reply = await requestFrame<FirmianaStatusEvent>(
    { type: "firmiana_status" } as ClientMessage,
    "encre-firmiana-status",
  );
  // A stopped evolution engine still returns the product-layer personal data
  // (profile, goals, tasks, briefing, activity) alongside the engine error.
  if (!reply || !reply.status) return lastStatus;
  lastStatus = reply.status;
  setFirmianaDisplayName(reply.status.profile?.name || FIRMIANA_DISPLAY_NAME);
  return lastStatus;
}

/** Apply the user's veto over one evolution decision. */
export async function vetoFirmianaTask(
  taskId: string,
  reason: string,
): Promise<FirmianaVetoEvent["result"]> {
  const reply = await requestFrame<FirmianaVetoEvent>(
    { type: "firmiana_veto", task_id: taskId, reason } as ClientMessage,
    "encre-firmiana-veto",
  );
  if (reply?.result?.ok) {
    void loadFirmianaStatus();
  }
  return reply?.result ?? null;
}

/** Grant or revoke one Firmiana capability scope. */
export async function authorizeFirmiana(
  scope: string,
  granted: boolean,
  reason = "",
): Promise<FirmianaAuthorizeEvent["result"]> {
  const reply = await requestFrame<FirmianaAuthorizeEvent>(
    { type: "firmiana_authorize", scope, granted, reason } as ClientMessage,
    "encre-firmiana-authorize",
  );
  if (reply?.result?.ok) void loadFirmianaStatus();
  return reply?.result ?? null;
}

/** Update Firmiana's conversation style and proactivity. */
export async function updateFirmianaProfile(
  patch: { style?: string; proactivity?: string },
): Promise<FirmianaProfileEvent["result"]> {
  const reply = await requestFrame<FirmianaProfileEvent>(
    { type: "firmiana_profile", ...patch } as ClientMessage,
    "encre-firmiana-profile",
  );
  if (reply?.result?.ok) void loadFirmianaStatus();
  return reply?.result ?? null;
}

/** Create, update or transition one of Firmiana's long-running goals. */
export async function goalAction(
  op: string,
  payload: {
    goal_id?: string;
    title?: string;
    detail?: string;
    next_step?: string;
    progress?: number;
    due_at?: number | null;
    note?: string;
    status?: string;
  } = {},
): Promise<FirmianaGoalEvent["result"]> {
  const reply = await requestFrame<FirmianaGoalEvent>(
    { type: "firmiana_goal", op, ...payload } as ClientMessage,
    "encre-firmiana-goal",
  );
  if (reply?.result?.ok) void loadFirmianaStatus();
  return reply?.result ?? null;
}

/** List, pause, resume or cancel one of Firmiana's scheduled tasks. */
export async function taskAction(
  op: "list" | "pause" | "resume" | "cancel",
  jobId = "",
): Promise<FirmianaTaskEvent["result"]> {
  const reply = await requestFrame<FirmianaTaskEvent>(
    { type: "firmiana_task", op, job_id: jobId } as ClientMessage,
    "encre-firmiana-task",
  );
  if (reply?.result?.ok) void loadFirmianaStatus();
  return reply?.result ?? null;
}

/** List templates/watchers or manage one of Firmiana's content subscriptions. */
export async function watchAction(
  op: "list" | "templates" | "add" | "remove" | "check" | "updates",
  payload: {
    watcher_id?: string;
    template_id?: string;
    kind?: string;
    target?: string;
    category?: string;
    name?: string;
    params?: Record<string, unknown>;
    interval?: number | string | null;
    notify_policy?: string;
    limit?: number | string | null;
  } = {},
): Promise<FirmianaWatchEvent["result"]> {
  const reply = await requestFrame<FirmianaWatchEvent>(
    { type: "firmiana_watch", op, ...payload } as ClientMessage,
    "encre-firmiana-watch",
  );
  if (
    reply?.result?.ok &&
    op !== "templates" &&
    op !== "list" &&
    op !== "updates"
  ) {
    void loadFirmianaStatus();
  }
  return reply?.result ?? null;
}
