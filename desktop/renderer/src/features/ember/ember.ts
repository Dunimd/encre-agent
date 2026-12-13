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
 * The desktop Ember console: identity, liveness, duties, veto, work log.
 *
 * All state lives in the shared evolution engine
 * (`core/encre/protocol/handlers/ember.py`); this module is a thin renderer
 * shell. Every request is a fire-and-forget `send` whose reply arrives as
 * the `encre-ember-*` DOM signal (dispatched by `stream.ts`), the same pattern
 * the data-center page uses. `renderEmberCard` paints the snapshot into a host
 * element: the brand mark (theme-aware SVG), liveness,
 * long-term/buffer/pending counters, the queued duties plus pending
 * arbitration tasks (each with a veto button), and the tail of the work log.
 *
 * Tool availability is deliberately absent here: Ember uses exactly the tools
 * the plugin system exposes, under the same permission verdicts as any other
 * turn, so there is nothing per-Ember to configure.
 */

import { send } from "../../core/ws.js";
import { t } from "../i18n.js";
import type {
  ClientMessage,
  EmberPendingTask,
  EmberRunRecord,
  EmberStatusEvent,
  EmberVetoEvent,
} from "../../core/types.js";

/** How long one request may stay unanswered before the card shows its
 *  failure state. The snapshot is an in-memory read; generous anyway. */
const REQUEST_TIMEOUT_MS = 15_000;

/** The latest status snapshot, kept for instant repaints. */
let lastStatus: EmberStatusEvent["status"] = null;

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
export async function loadEmberStatus(): Promise<EmberStatusEvent["status"]> {
  const reply = await requestFrame<EmberStatusEvent>(
    { type: "ember_status" } as ClientMessage,
    "encre-ember-status",
  );
  if (!reply || reply.error || !reply.status) return lastStatus;
  lastStatus = reply.status;
  return lastStatus;
}

/** Apply the user's veto over one evolution decision. */
export async function vetoEmberTask(
  taskId: string,
  reason: string,
): Promise<EmberVetoEvent["result"]> {
  const reply = await requestFrame<EmberVetoEvent>(
    { type: "ember_veto", task_id: taskId, reason } as ClientMessage,
    "encre-ember-veto",
  );
  if (reply?.result?.ok) {
    // The veto changed the graph: refresh the snapshot before repaint.
    void loadEmberStatus();
  }
  return reply?.result ?? null;
}

/** Escape one string for inline HTML interpolation. */
function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] || c
  ));
}

/** One arbitration task's human-readable subject. */
function taskSummary(task: EmberPendingTask): string {
  const subject = (task.subject ?? {}) as Record<string, unknown>;
  for (const key of ["title", "content", "hint", "query", "summary"]) {
    const value = subject[key];
    if (typeof value === "string" && value.trim()) return value.trim().slice(0, 120);
  }
  const text = JSON.stringify(subject);
  return text === "{}" ? "" : text.slice(0, 120);
}

/** One pending arbitration task rendered as a row with a veto button. */
function pendingTaskRow(task: EmberPendingTask): string {
  const kind = esc(String(task.kind || "").replace(/_/g, " "));
  return `
    <div class="ember-task-row" data-task-id="${esc(task.task_id)}">
      <span class="ember-task-kind">${kind}</span>
      <span class="ember-task-subject" title="${esc(taskSummary(task))}">${esc(taskSummary(task))}</span>
      <button class="btn-icon ember-veto-btn" data-task-id="${esc(task.task_id)}"
        data-tooltip="${t("ember.veto")}">${t("ember.veto")}</button>
    </div>`;
}

/** One queued Ember duty (reflect / verify) rendered as a read-only row. */
function dutyRow(request: Record<string, unknown>): string {
  const kind = String(request.kind || "");
  const label = kind === "verify"
    ? `${t("ember.dutyVerify")} ${String(request.skill_id || "")}`
    : t("ember.dutyReflect");
  const reason = String(request.reason || "");
  return `
    <div class="ember-duty-row">
      <span class="ember-duty-kind">${esc(label)}</span>
      <span class="ember-duty-reason" title="${esc(reason)}">${esc(reason)}</span>
    </div>`;
}

/** One work-log row: when, what kind of duty, and how it ended. */
function runRow(run: EmberRunRecord): string {
  const time = run.at
    ? new Date(run.at * 1000).toLocaleTimeString(undefined, {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "";
  const kind = String(run.kind || "");
  const label = kind === "memory_groom"
    ? t("ember.runGroom")
    : kind === "verify"
      ? t("ember.runVerify")
      : kind === "commitment"
        ? t("ember.runCommitment")
        : kind;
  return `
    <div class="ember-run-row">
      <span class="ember-run-time">${esc(time)}</span>
      <span class="ember-run-kind">${esc(label)}</span>
      <span class="ember-run-status">${esc(run.status || "")}</span>
    </div>`;
}

/** Render the Ember console into `host` and wire its interactions. */
export function renderEmberCard(host: HTMLElement): void {
  const paint = (status: EmberStatusEvent["status"]): void => {
    if (!status) {
      host.innerHTML = `
        <div class="ember-console ember-console--idle">
          <div class="ember-identity">
            <img class="ember-identity-mark theme-mark--dark" src="assets/Encre-dm.svg" alt="" />
            <img class="ember-identity-mark theme-mark--light" src="assets/Encre-lm.svg" alt="" />
            <div class="ember-identity-text">
              <div class="ember-identity-name">Ember</div>
              <div class="ember-identity-sub">${t("ember.unavailable")}</div>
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
      `<div class="ember-stat"><b>${value}</b><span>${label}</span></div>`;
    host.innerHTML = `
      <div class="ember-console">
        <div class="ember-identity">
          <img class="ember-identity-mark theme-mark--dark" src="assets/Encre-dm.svg" alt="" />
          <img class="ember-identity-mark theme-mark--light" src="assets/Encre-lm.svg" alt="" />
          <div class="ember-identity-text">
            <div class="ember-identity-name">Ember</div>
            <div class="ember-identity-sub">${running ? t("ember.subtitleActive") : t("ember.subtitleIdle")}</div>
          </div>
          <span class="ember-badge ${running ? "ember-badge--on" : ""}">${running ? t("ember.running") : t("ember.idle")}</span>
        </div>
        <div class="ember-stats">
          ${stat(num(engine.long_term), t("ember.statLongTerm"))}
          ${stat(num(engine.buffer), t("ember.statBuffer"))}
          ${stat(String(pending.length || Number(engine.arbitration_pending) || 0), t("ember.statPending"))}
        </div>
        <div class="ember-block-title">${t("ember.dutiesTitle")}</div>
        <div class="ember-tasks">
          ${duties.map(dutyRow).join("")}
          ${pending.map(pendingTaskRow).join("")}
          ${duties.length + pending.length === 0 ? `<div class="ember-muted">${t("ember.noDuties")}</div>` : ""}
        </div>
        <div class="ember-block-title">${t("ember.runsTitle")}</div>
        <div class="ember-runs">
          ${runs.length
            ? runs.slice(-6).reverse().map(runRow).join("")
            : `<div class="ember-muted">${t("ember.noRuns")}</div>`}
        </div>
      </div>`;
  };

  paint(lastStatus);
  void loadEmberStatus().then(paint);

  host.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;
    const vetoBtn = target.closest<HTMLButtonElement>(".ember-veto-btn");
    if (vetoBtn) {
      vetoBtn.disabled = true;
      const result = await vetoEmberTask(vetoBtn.dataset.taskId || "", "user veto (Ember card)");
      host.dispatchEvent(new CustomEvent("encre-ember-card-result", {
        detail: { ok: !!result?.ok, detail: result?.detail || "" },
        bubbles: true,
      }));
      paint(await loadEmberStatus());
      return;
    }
  });
}
