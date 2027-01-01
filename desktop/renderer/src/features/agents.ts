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
 * Agents view module.
 *
 * Renders the live "active agents" task center of the Encre Agent Desktop
 * client from server-projected sub-agent sessions and Team tasks.
 */

import { t, onLocaleChange } from "./i18n.js";
import { send } from "../core/ws.js";
import { subscribe } from "../core/state.js";
import { escapeHtml } from "../core/text.js";
import type { AgentTaskAgent, AgentTaskItem, AgentTasksEvent } from "../core/types.js";
import { hideViewAnimated, showViewAnimated } from "../ui/animate.js";
import {
  emptyCenter,
  emptyTitle,
  emptySubSpan,
  lucideIcon,
  subagentGlyph,
} from "../ui/primitives.js";

const ACTIVE_STATUSES = new Set(["running", "active", "awaiting_approval", "permission", "in_progress"]);
const STATUS_KEYS: Record<string, string> = {
  running: "agents.statusRunning",
  active: "agents.statusRunning",
  idle: "agents.statusIdle",
  awaiting_approval: "agents.statusAwaiting",
  permission: "agents.statusAwaiting",
  done: "agents.statusCompleted",
  completed: "agents.statusCompleted",
  pending: "agents.statusPending",
  in_progress: "agents.statusInProgress",
  blocked: "agents.statusBlocked",
  failed: "agents.statusFailed",
  cancelled: "agents.statusCancelled",
};
const KIND_KEYS: Record<AgentTaskAgent["kind"], string> = {
  leader: "agents.kindLeader",
  member: "agents.kindMember",
  subagent: "agents.kindSubagent",
};

function statusLabel(status: string): string {
  const key = STATUS_KEYS[status];
  return key ? t(key) : status.replace(/_/g, " ");
}

/**
 * Cross-session Agent task center.
 *
 * Renders live data pushed by the `get_agent_tasks` plane, which projects the
 * existing session manager and Team records. The view owns no data store of
 * its own: it re-requests a snapshot when opened and whenever Team or session
 * state changes while visible.
 */
export class Agents {
  private el: HTMLElement;
  private active = false;
  private agents: AgentTaskAgent[] = [];
  private tasks: AgentTaskItem[] = [];
  private refreshQueued = false;

  constructor() {
    this.el = document.getElementById("agents-view")!;
    this.el.addEventListener("click", (e) => {
      if ((e.target as HTMLElement).closest(".agents-close")) this.close();
    });
    window.addEventListener("encre:agent-tasks", (e) => {
      const detail = (e as CustomEvent).detail as AgentTasksEvent | undefined;
      if (!detail || !Array.isArray(detail.agents) || !Array.isArray(detail.tasks)) return;
      this.agents = detail.agents;
      this.tasks = detail.tasks;
      if (this.active) this.render();
    });
    window.addEventListener("encre:team-state", () => {
      if (this.active) this.scheduleRefresh();
    });
    subscribe(() => {
      if (this.active) this.scheduleRefresh();
    }, ["allSessions", "sessionsList"]);
    onLocaleChange(() => {
      if (this.active) this.render();
    });
    this.render();
  }

  /** True while the task center covers the content area. */
  isOpen(): boolean {
    return this.active;
  }

  /** Toggle the task center from the sidebar entry. */
  toggle(): void {
    if (this.active) this.close();
    else this.open();
  }

  /** Show the task center and request a fresh snapshot. */
  open(): void {
    if (this.active) return;
    this.active = true;
    document.getElementById("main-content")?.classList.add("agents-mode");
    document.getElementById("btn-sidebar-agents")?.classList.add("active");
    this.render();
    showViewAnimated(this.el);
    this.refresh();
  }

  /** Hide the task center and restore the chat surface. `immediate` is the
   *  content-reset hand-off: snap the view away without its exit fade. */
  close(immediate = false): void {
    if (!this.active && !immediate) return;
    this.active = false;
    document.getElementById("btn-sidebar-agents")?.classList.remove("active");
    hideViewAnimated(this.el, {
      immediate,
      force: immediate,
      onHidden: () => {
        document.getElementById("main-content")?.classList.remove("agents-mode");
      },
    });
  }

  /** Ask the backend for the latest cross-session projection. */
  refresh(): void {
    send({ type: "get_agent_tasks" });
  }

  private scheduleRefresh(): void {
    if (this.refreshQueued) return;
    this.refreshQueued = true;
    window.setTimeout(() => {
      this.refreshQueued = false;
      if (this.active) this.refresh();
    }, 120);
  }

  private render(): void {
    const activeCount = this.agents.filter((a) => ACTIVE_STATUSES.has(a.status)).length;
    const agentsHtml = this.agents.length
      ? this.agents.map((a) => this.renderAgent(a)).join("")
      : emptyCenter(
          subagentGlyph() +
            emptyTitle(t("agents.noActiveAgents")) +
            emptySubSpan(t("agents.agentsHint")),
        );
    const tasksHtml = this.tasks.length
      ? this.tasks.map((task) => this.renderTask(task)).join("")
      : emptyCenter(emptyTitle(t("agents.noTasks")));
    this.el.innerHTML = `
      <div class="agents-container">
        <div class="agents-header">
          <h2>${escapeHtml(t("agents.title"))}</h2>
          <div class="agents-header-actions">
            <span class="agents-count">${escapeHtml(t("agents.activeCount", { count: activeCount }))}</span>
            <button type="button" class="btn-icon btn-icon--sm btn-icon--ghost agents-close" title="${escapeHtml(t("agents.close"))}" aria-label="${escapeHtml(t("agents.close"))}">${lucideIcon("x")}</button>
          </div>
        </div>
        <div class="agents-body">
          <section class="agents-section">
            <h3 class="agents-section-title">${escapeHtml(t("agents.allAgents", { count: this.agents.length }))}</h3>
            <div class="agents-list">${agentsHtml}</div>
          </section>
          <section class="agents-section">
            <h3 class="agents-section-title">${escapeHtml(t("agents.tasksCount", { count: this.tasks.length }))}</h3>
            <div class="agents-list">${tasksHtml}</div>
          </section>
        </div>
      </div>
    `;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: this.el });
    }
  }

  private renderAgent(a: AgentTaskAgent): string {
    const active = ACTIVE_STATUSES.has(a.status);
    const kind = KIND_KEYS[a.kind] ? t(KIND_KEYS[a.kind]) : "";
    const meta = [a.role && a.role !== a.name ? a.role : "", a.workspace].filter(Boolean).join(" · ");
    return `
      <div class="agents-row${active ? " is-active" : ""}">
        <span class="agents-row-glyph">${subagentGlyph()}</span>
        <div class="agents-row-main">
          <div class="agents-row-title">
            <span class="agents-row-name">${escapeHtml(a.name || a.session_id)}</span>
            ${kind ? `<span class="agents-kind">${escapeHtml(kind)}</span>` : ""}
          </div>
          ${meta ? `<div class="agents-row-meta">${escapeHtml(meta)}</div>` : ""}
        </div>
        <span class="agents-status" data-status="${escapeHtml(a.status)}">${escapeHtml(statusLabel(a.status))}</span>
      </div>
    `;
  }

  private renderTask(task: AgentTaskItem): string {
    const active = ACTIVE_STATUSES.has(task.status);
    const assignee = task.assignee || t("agents.unassigned");
    const meta = [assignee, task.description].filter(Boolean).join(" · ");
    return `
      <div class="agents-row agents-task-row${active ? " is-active" : ""}">
        <div class="agents-row-main">
          <div class="agents-row-title">
            <span class="agents-row-name">${escapeHtml(task.subject)}</span>
          </div>
          ${meta ? `<div class="agents-row-meta">${escapeHtml(meta)}</div>` : ""}
        </div>
        <span class="agents-status" data-status="${escapeHtml(task.status)}">${escapeHtml(statusLabel(task.status))}</span>
      </div>
    `;
  }
}
