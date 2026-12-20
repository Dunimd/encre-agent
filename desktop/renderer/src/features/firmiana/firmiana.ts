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
 * The desktop Firmiana console: identity, liveness, duties, veto, work log.
 *
 * All state lives in the shared evolution engine
 * (`core/encre/protocol/handlers/firmiana.py`); this module is a thin renderer
 * shell. Every request is a fire-and-forget `send` whose reply arrives as
 * the `encre-firmiana-*` DOM signal (dispatched by `stream.ts`), the same pattern
 * the data-center page uses. `renderFirmianaCard` paints the snapshot into a host
 * element: the brand mark (theme-aware SVG), liveness,
 * long-term/buffer/pending counters, the queued duties plus pending
 * arbitration tasks (each with a veto button), and the tail of the work log.
 *
 * Tool availability is deliberately absent here: Firmiana uses exactly the tools
 * the plugin system exposes, under the same permission verdicts as any other
 * turn, so there is nothing per-Firmiana to configure.
 */

import { send } from "../../core/ws.js";
import { formatConfiguredTime } from "../../core/format.js";
import { t } from "../i18n.js";
import type {
  ClientMessage,
  FirmianaAuthorizeEvent,
  FirmianaPendingTask,
  FirmianaRunRecord,
  FirmianaStatusEvent,
  FirmianaVetoEvent,
} from "../../core/types.js";

/** How long one request may stay unanswered before the card shows its
 *  failure state. The snapshot is an in-memory read; generous anyway. */
const REQUEST_TIMEOUT_MS = 15_000;

/** The latest status snapshot, kept for instant repaints. */
let lastStatus: FirmianaStatusEvent["status"] = null;

/**
 * Send one client message and await its reply signal (same correlation
 * bridge as the data-center provider: the transport is fire-and-forget,
 * the reply comes back as a `stream.ts`-dispatched DOM signal).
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
  if (!reply || reply.error || !reply.status) return lastStatus;
  lastStatus = reply.status;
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
    // The veto changed the graph: refresh the snapshot before repaint.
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

/** Escape one string for inline HTML interpolation. */
function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] || c
  ));
}

/** One arbitration task's human-readable subject. */
function taskSummary(task: FirmianaPendingTask): string {
  const subject = (task.subject ?? {}) as Record<string, unknown>;
  for (const key of ["title", "content", "hint", "query", "summary"]) {
    const value = subject[key];
    if (typeof value === "string" && value.trim()) return value.trim().slice(0, 120);
  }
  const text = JSON.stringify(subject);
  return text === "{}" ? "" : text.slice(0, 120);
}

/** One pending arbitration task rendered as a row with a veto button. */
function pendingTaskRow(task: FirmianaPendingTask): string {
  const kind = esc(String(task.kind || "").replace(/_/g, " "));
  return `
    <div class="firmiana-task-row" data-task-id="${esc(task.task_id)}">
      <span class="firmiana-task-kind">${kind}</span>
      <span class="firmiana-task-subject" title="${esc(taskSummary(task))}">${esc(taskSummary(task))}</span>
      <button class="btn-icon firmiana-veto-btn" data-task-id="${esc(task.task_id)}"
        data-tooltip="${t("firmiana.veto")}">${t("firmiana.veto")}</button>
    </div>`;
}

/** One queued Firmiana duty (reflect / verify) rendered as a read-only row. */
function dutyRow(request: Record<string, unknown>): string {
  const kind = String(request.kind || "");
  const label = kind === "verify"
    ? `${t("firmiana.dutyVerify")} ${String(request.skill_id || "")}`
    : t("firmiana.dutyReflect");
  const reason = String(request.reason || "");
  return `
    <div class="firmiana-duty-row">
      <span class="firmiana-duty-kind">${esc(label)}</span>
      <span class="firmiana-duty-reason" title="${esc(reason)}">${esc(reason)}</span>
    </div>`;
}

/** One work-log row: when, what kind of duty, and how it ended. */
function runRow(run: FirmianaRunRecord): string {
  const time = run.at ? formatConfiguredTime(run.at * 1000) : "";
  const kind = String(run.kind || "");
  const label = kind === "memory_groom"
    ? t("firmiana.runGroom")
    : kind === "verify"
      ? t("firmiana.runVerify")
      : kind === "commitment"
        ? t("firmiana.runCommitment")
        : kind;
  return `
    <div class="firmiana-run-row">
      <span class="firmiana-run-time">${esc(time)}</span>
      <span class="firmiana-run-kind">${esc(label)}</span>
      <span class="firmiana-run-status">${esc(run.status || "")}</span>
    </div>`;
}

/** Render the Firmiana console into `host` and wire its interactions. */
export function renderFirmianaCard(host: HTMLElement): void {
  const paint = (status: FirmianaStatusEvent["status"]): void => {
    if (!status) {
      host.innerHTML = `
        <div class="firmiana-console firmiana-console--idle">
          <div class="firmiana-identity">
            <img class="firmiana-identity-mark theme-mark--dark" src="assets/Encre-dm.svg" alt="" />
            <img class="firmiana-identity-mark theme-mark--light" src="assets/Encre-lm.svg" alt="" />
            <div class="firmiana-identity-text">
              <div class="firmiana-identity-name">Firmiana</div>
              <div class="firmiana-identity-sub">${t("firmiana.unavailable")}</div>
            </div>
          </div>
        </div>`;
      return;
    }
    const running = !!status.governor?.running;
    const runs = status.governor?.runs ?? [];
    const pending = status.pending_tasks ?? [];
    const duties = status.control_requests ?? [];
    const engine = (status.engine ?? {}) as Record<string, unknown>;
    const num = (v: unknown): string => String(Number(v) || 0);
    const stat = (value: string, label: string): string =>
      `<div class="firmiana-stat"><b>${value}</b><span>${label}</span></div>`;
    host.innerHTML = `
      <div class="firmiana-console">
        <div class="firmiana-identity">
          <img class="firmiana-identity-mark theme-mark--dark" src="assets/Encre-dm.svg" alt="" />
          <img class="firmiana-identity-mark theme-mark--light" src="assets/Encre-lm.svg" alt="" />
          <div class="firmiana-identity-text">
            <div class="firmiana-identity-name">Firmiana</div>
            <div class="firmiana-identity-sub">${running ? t("firmiana.subtitleActive") : t("firmiana.subtitleIdle")}</div>
          </div>
          <span class="firmiana-badge ${running ? "firmiana-badge--on" : ""}">${running ? t("firmiana.running") : t("firmiana.idle")}</span>
        </div>
        <div class="firmiana-stats">
          ${stat(num(engine.long_term), t("firmiana.statLongTerm"))}
          ${stat(num(engine.buffer), t("firmiana.statBuffer"))}
          ${stat(String(pending.length || Number(engine.arbitration_pending) || 0), t("firmiana.statPending"))}
        </div>
        <div class="firmiana-block-title">${t("firmiana.dutiesTitle")}</div>
        <div class="firmiana-tasks">
          ${duties.map(dutyRow).join("")}
          ${pending.map(pendingTaskRow).join("")}
          ${duties.length + pending.length === 0 ? `<div class="firmiana-muted">${t("firmiana.noDuties")}</div>` : ""}
        </div>
        <div class="firmiana-block-title">${t("firmiana.runsTitle")}</div>
        <div class="firmiana-runs">
          ${runs.length
            ? runs.slice(-6).reverse().map(runRow).join("")
            : `<div class="firmiana-muted">${t("firmiana.noRuns")}</div>`}
        </div>
      </div>`;
  };

  paint(lastStatus);
  void loadFirmianaStatus().then(paint);

  host.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;
    const vetoBtn = target.closest<HTMLButtonElement>(".firmiana-veto-btn");
    if (vetoBtn) {
      vetoBtn.disabled = true;
      const result = await vetoFirmianaTask(vetoBtn.dataset.taskId || "", "user veto (Firmiana card)");
      host.dispatchEvent(new CustomEvent("encre-firmiana-card-result", {
        detail: { ok: !!result?.ok, detail: result?.detail || "" },
        bubbles: true,
      }));
      paint(await loadFirmianaStatus());
      return;
    }
  });
}
