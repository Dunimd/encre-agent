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
 * Background terminals spawned by the terminal tool as an execution-dock source.
 *
 * Only running shells tracked by the harness `BackgroundShellManager` for the
 * active session match. Sidebar terminal tabs are UI PTYs and never enter
 * this list.
 */

import { getState, setBackgroundShells, subscribe } from "../core/state.js";
import { send } from "../core/ws.js";
import { t } from "../features/i18n.js";
import { registerDockSource, type PendingRow } from "../features/pending-dock.js";

const POLL_MS = 1200;
let registered = false;
let pollTimer: ReturnType<typeof setInterval> | null = null;
let lastSessionId = "";

function requestShells(): void {
  const st = getState();
  if (!st.connected) return;
  send({ type: "background_shells_list", session_id: st.sessionId });
}

function syncPolling(): void {
  const st = getState();
  const needsPoll = st.connected && (st.running || st.backgroundShells.length > 0);
  if (needsPoll && pollTimer === null) {
    pollTimer = setInterval(requestShells, POLL_MS);
  } else if (!needsPoll && pollTimer !== null) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

/** Registers the background-terminal source on the execution dock. */
export function registerBackgroundTerminalSource(): void {
  if (registered) return;
  registered = true;

  registerDockSource("exec", {
    id: "terminal",
    icon: "square-terminal",
    rowIcon: "square-terminal",
    name: () => t("dock.terminalTitle"),
    status: (count: number) =>
      count > 0 ? `${t("dock.terminalStatus")} · ${count}` : t("dock.terminalStatus"),
    watch: ["backgroundShells", "sessionId"],
    rows: (): PendingRow[] => {
      const st = getState();
      const sid = st.sessionId;
      return st.backgroundShells
        .filter((shell) => shell.running && (!sid || shell.session_id === sid))
        .map((shell) => ({
          text: shell.command || shell.id,
          tooltip: `${shell.id} — ${shell.command || ""}`,
          key: `${shell.id}:${shell.started_at ?? ""}`,
        }));
    },
  });

  lastSessionId = getState().sessionId;
  subscribe(() => {
    const sid = getState().sessionId;
    if (sid === lastSessionId) return;
    lastSessionId = sid;
    if (getState().backgroundShells.length > 0) setBackgroundShells([]);
    requestShells();
    syncPolling();
  }, ["sessionId"]);

  subscribe(() => {
    requestShells();
    syncPolling();
  }, ["running", "connected"]);

  subscribe(() => {
    syncPolling();
  }, ["backgroundShells"]);

  requestShells();
  syncPolling();
}
