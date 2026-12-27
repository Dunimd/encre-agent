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

// @ts-nocheck -- methods relocated from the Chat class in chat.ts; private
// members are reached through the instance (`self`). Runtime semantics match
// the in-class Chat methods they mirror.
import type { Chat } from "./chat.js";
import type { TimelineItem } from "./timeline.js";
import type { ToolCallState } from "../core/types.js";
import { getState } from "../core/state.js";
import { t } from "../features/i18n.js";
import { escapeHtml } from "./chat_markdown.js";
import { stripToolResultEnvelopes } from "../core/tool_result_display.js";
import { getFileIcon } from "../features/files.js";
import { modelTableCell, statusDot, lucideIcon, spinnerHtml, emptyState, emptyStateWithSub } from "../ui/primitives.js";

export function renderSpecCardImpl(self: Chat, item: Extract<TimelineItem, { kind: "spec_card" }>): string {
  const spec = item.spec;
  const status = spec.status;
  const isApproved = status === "approved";
  const isRejected = status === "rejected";
  const isReview = status === "review" || status === "draft";
  const sessionId = getState().sessionId;
  const cardId = `spec-card-${sessionId}`;

  // Section list as expandable file rows
  const sectionsHtml = spec.sections.map((s, i) => {
    const sid = `spec-sec-${i}`;
    const open = self.expandedItems.has(sid);
    return `<div class="review-file${open ? " expanded" : ""}" data-review-toggle="${sid}">
      <div class="review-file-row">
        <span class="review-file-icon"><i data-lucide="file-text"></i></span>
        <span class="review-file-name">${escapeHtml(s.title)}</span>
        <i data-lucide="chevron-down" class="review-file-arrow"></i>
      </div>
      <div class="review-file-body">${escapeHtml(s.content)}</div>
    </div>`;
  }).join("");

  const feedbackHtml = spec.feedback ? `<div class="review-feedback"><strong>Feedback:</strong> ${escapeHtml(spec.feedback)}</div>` : "";

  let bodyHtml: string;
  if (isReview) {
    bodyHtml = `<div class="question-card-body">
      <div class="q-step">${escapeHtml(t("chat.reviewSpecSub") || "If it does not match your intent, review and edit the files, or enter guidance in the input box.")}</div>
      <div class="q-field">
        <div class="q-field-label">${t("chat.reviewArtifact") || "Files"}</div>
        <div class="q-field-text">${sectionsHtml}</div>
      </div>
      ${feedbackHtml}
      <div class="q-actions">
        <button class="q-action-btn q-action-btn--ghost" data-spec-reject="${sessionId}">${t("chat.reviewCancel") || "Cancel"}</button>
        <button class="q-action-btn q-action-btn--primary" data-spec-approve="${sessionId}">${t("chat.reviewExecute") || "Execute"}</button>
      </div>
    </div>`;
  } else if (isApproved) {
    bodyHtml = `<div class="question-card-body">
      <div class="q-step">${escapeHtml(t("chat.reviewSpecMain") || "The specification has been generated.")}</div>
      <div class="q-field">
        <div class="q-field-label">${t("chat.specDocument")}</div>
        <div class="q-field-text">${sectionsHtml}</div>
      </div>
      ${feedbackHtml}
      <div class="badge badge-success"><i data-lucide="check-circle"></i> ${t("chat.reviewExecuted") || "Executed"}</div>
    </div>`;
  } else if (isRejected) {
    bodyHtml = `<div class="question-card-body">
      <div class="q-step">${escapeHtml(t("chat.reviewSpecMain") || "The specification has been generated.")}</div>
      <div class="q-field">
        <div class="q-field-label">${t("chat.specDocument")}</div>
        <div class="q-field-text">${sectionsHtml}</div>
      </div>
      ${feedbackHtml}
      <div class="badge badge-error"><i data-lucide="x-circle"></i> ${t("chat.reviewCancelled") || "Cancelled"}</div>
    </div>`;
  } else {
    bodyHtml = `<div class="question-card-body">${sectionsHtml}</div>`;
  }

  // Header mirrors the question card: icon + fixed tool name. The long
  // status copy lives in the body (q-step), not in the header.
  return `<div class="question-card" id="${cardId}">
    <div class="question-card-header">
      <i data-lucide="file-text" class="question-card-icon"></i>
      <span class="question-card-title">Spec Review</span>
    </div>
    ${bodyHtml}
  </div>`;
}

export function renderReviewCardImpl(self: Chat, item: Extract<TimelineItem, { kind: "review_card" }>): string {
  const review = item.review;
  const status = review.status === "approved" || review.status === "rejected" || review.status === "cancelled"
    ? review.status
    : "review";
  const rid = review.review_id || "";
  // One-shot card: it exists only while the decision is owed. `review`
  // clears the slot on every terminal status, and `session_ready` only
  // replays pending ones, so a decided record never renders a card.
  if (status !== "review") return "";
  const cardId = `review-card-${rid}`;
  const title = t("chat.reviewSpecMain");

  // Artifact rows come from the model's submit_review call.  Records
  // persisted before that flow only carry the three fixed section names,
  // which still resolve against the stored review directory.
  let files: { path: string; label: string }[];
  if (review.files && review.files.length) {
    files = review.files;
  } else {
    const dir = (review.dir_path || "").replace(/[/\\]+$/, "");
    files = ["plan.md", "steps.md", "checklist.md"].map(n => ({
      path: dir ? `${dir}/${n}` : "", label: n,
    }));
  }

  // Artifact cards: the file's own name is the title (the model's free-form
  // label is not shown -- it decorated the row with things like "(one page)"),
  // and the full path rides on the tooltip.
  const filesHtml = `<div class="model-table">${files.map(f => {
    const path = f.path || "";
    const name = path ? (path.split(/[/\\]/).pop() || f.label) : f.label;
    return `
    <div class="model-table-row model-table-row--file"${path ? ` data-md-path="${escapeHtml(path)}" title="${escapeHtml(path)}"` : ""}>
      ${modelTableCell("name")}
        <span class="review-file-icon"><img src="${getFileIcon(path || name)}" alt=""></span>
        <span class="model-name-text">${escapeHtml(name)}</span>
      </div>
      <i data-lucide="arrow-up-right" class="lucide review-file-open"></i>
    </div>`;
  }).join("")}
  </div>`;

  const actionsHtml = `<div class="q-actions">
        <button class="q-action-btn q-action-btn--ghost" onclick="event.stopPropagation();window.__reviewDecision('reject','${escapeHtml(rid)}')">${t("chat.reviewCancel")}</button>
        <button class="q-action-btn q-action-btn--primary" onclick="event.stopPropagation();window.__reviewDecision('approve','${escapeHtml(rid)}')">${t("chat.reviewExecute")}</button>
      </div>`;

  // Header mirrors the question card: icon + fixed tool name in plain
  // English (same convention as "Question"), not translated. The long
  // status copy belongs to the body.
  const headerTitle = "Spec Review";

  return `<div class="question-card review-card" id="${cardId}" data-review-id="${escapeHtml(rid)}">
    <div class="question-card-header">
      <i data-lucide="file-text" class="question-card-icon"></i>
      <span class="question-card-title">${escapeHtml(headerTitle)}</span>
    </div>
    <div class="question-card-body">
      <div class="q-step">${escapeHtml(title)}</div>
      ${filesHtml}
      ${actionsHtml}
    </div>
  </div>`;
}

type OrchestrationTask = {
  name: string;
  status: "completed" | "failed" | "running";
  detail: string;
};

/** Parse the plain-text workflow/team result written by the agent plugin into
 *  the same compact task rows the live progress card uses. This is the only
 *  structured trace left for a completed workflow/team call, so the breadcrumb
 *  view can render an interface instead of a raw Markdown dump. */
function parseOrchestrationResult(mode: "workflow" | "team", raw: string): {
  goal: string;
  summary: string;
  tasks: OrchestrationTask[];
  counts: { done: number; total: number; failed: number; skipped: number };
  consensus: string;
  elapsed: string;
} {
  const tasks: OrchestrationTask[] = [];
  let goal = "";
  let summary = "";
  let consensus = "";
  let elapsed = "";
  let counts = { done: 0, total: 0, failed: 0, skipped: 0 };
  const lines = raw.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  if (mode === "team") {
    const tasksMatch = raw.match(/Tasks:\s*(\d+)\/(\d+)\s*succeeded,\s*(\d+)\s*failed(?:\s*in\s*([\d.]+)s)?/);
    if (tasksMatch) {
      const succeeded = Number(tasksMatch[1]) || 0;
      const total = Number(tasksMatch[2]) || 0;
      const failed = Number(tasksMatch[3]) || 0;
      counts = { done: succeeded, total, failed, skipped: Math.max(0, total - succeeded - failed) };
      summary = `${succeeded}/${total}`;
      elapsed = tasksMatch[4] ? `${tasksMatch[4]}s` : "";
    }
    for (const line of lines) {
      const heading = line.match(/^##\s+Workflow Result \(team mode\):\s*(.*)$/);
      if (heading) { goal = heading[1]; continue; }
      const result = line.match(/^[-•]\s*\[([^\]]+)\]\s*(.*)$/);
      if (result) {
        const detail = result[2];
        const looksFailed = /error|fail|exception|outside writable|timed out|not found|denied/i.test(detail);
        tasks.push({ name: result[1], status: looksFailed ? "failed" : "completed", detail });
      }
      const consensusHeading = line.match(/^###\s+Consensus:\s*(.*)$/);
      if (consensusHeading) consensus = consensusHeading[1];
      const votes = line.match(/^Votes:\s*(.*)$/);
      if (votes && consensus) consensus += ` · ${votes[1]}`;
    }
  } else {
    for (const line of lines) {
      const heading = line.match(/^##\s+(?:Workflow Results|Workflow timed out|Workflow interrupted):\s*(.*)$/);
      if (heading) { goal = heading[1]; continue; }
      const row = line.match(/^[-•]\s*\[(x|!|>)\]\s*\*\*(.+?)\*\*:\s*(.*)$/);
      if (row) {
        const status = row[1] === "x" ? "completed" : row[1] === "!" ? "failed" : "running";
        tasks.push({ name: row[2], status, detail: row[3] });
      }
    }
    counts = {
      done: tasks.filter(task => task.status === "completed").length,
      total: tasks.length,
      failed: tasks.filter(task => task.status === "failed").length,
      skipped: 0,
    };
    summary = counts.total > 0 ? `${counts.done}/${counts.total}` : "";
  }
  return { goal, summary, tasks, counts, consensus, elapsed };
}

/** Split raw task errors into a human sentence plus an optional path/code
 *  fragment, so breadcrumb/sidebar pages never show a wall of raw filesystem text. */
function formatOrchestrationDetail(detail: string): { headline: string; code: string } {
  const trimmed = detail.trim();
  const pathMatch = trimmed.match(/^path outside writable roots:\s*(.+)$/i);
  if (pathMatch) {
    return {
      headline: t("chat.orchestrationPathOutside") || "Path is outside the writable workspace",
      code: pathMatch[1],
    };
  }
  const errorMatch = trimmed.match(/^error:\s*(.+)$/i);
  if (errorMatch) return { headline: errorMatch[1], code: "" };
  return { headline: trimmed, code: "" };
}

export interface OrchestrationRowModel {
  name: string;
  displayName: string;
  isHashId: boolean;
  status: "completed" | "failed" | "running";
  statusLabel: string;
  headline: string;
  code: string;
  rawDetail: string;
}

export interface OrchestrationModel {
  mode: "workflow" | "team";
  modeLabel: string;
  goal: string;
  goalTitle: string;
  status: "completed" | "failed" | "running";
  statusLabel: string;
  statusCls: string;
  metaBits: string[];
  rows: OrchestrationRowModel[];
  skippedNote: string;
  consensus: string;
  isEmpty: boolean;
}

/** Shared model for a workflow/team agent call. Both the transcript fallback
 *  and the right-hand sidebar tab read this so counts, labels and error text
 *  never diverge between surfaces. */
export function buildOrchestrationModel(tc: ToolCallState, isStreaming: boolean): OrchestrationModel {
  const params = (tc.params || {}) as Record<string, unknown>;
  const rawMode = String(params.mode || "").toLowerCase();
  const mode: "workflow" | "team" = rawMode === "team" ? "team" : "workflow";
  const rawResult = typeof tc.result === "string" ? stripToolResultEnvelopes(tc.result).trim() : "";
  const parsed = parseOrchestrationResult(mode, rawResult);
  const live = getState().workflowState;
  const liveMatches = !!live && live.active && (mode === "team") === live.workflowId.startsWith("swarm_");
  let tasks: OrchestrationTask[] = parsed.tasks;
  let counts = parsed.counts;
  if (tasks.length === 0 && liveMatches) {
    tasks = live.tasks.map(task => ({
      name: task.taskName || task.taskId,
      status: task.status === "completed" ? "completed" : task.status === "failed" ? "failed" : "running",
      detail: "",
    }));
    const done = tasks.filter(task => task.status === "completed").length;
    const failed = tasks.filter(task => task.status === "failed").length;
    counts = { done, total: Math.max(live.totalTasks, tasks.length), failed, skipped: 0 };
  }
  const prompt = typeof params.prompt === "string" ? params.prompt.trim() : "";
  const goal = (prompt || parsed.goal || (t("chat.subAgent") || "Agent"))
    .replace(/^goal:\s*/i, "")
    .split(/\r?\n/)[0];
  const total = Math.max(counts.total, tasks.length);
  const successCount = counts.done;
  const failedCount = counts.failed;
  const skippedCount = counts.skipped;
  const failed = failedCount > 0 || tasks.some(task => task.status === "failed");
  const status: "completed" | "failed" | "running" = isStreaming ? "running" : (tc.isError || failed ? "failed" : "completed");
  const statusLabel = status === "running"
    ? (t("chat.workflowRunning") || "Running")
    : status === "completed"
      ? (t("chat.workflowDone") || "Completed")
      : (t("chat.workflowFailed") || "Failed");
  const modeLabel = mode === "team"
    ? (t("chat.workflowModeTeam") || "Team")
    : (t("chat.workflowModeWorkflow") || "Workflow");
  const metaBits = [modeLabel, statusLabel];
  if (total > 0 || successCount > 0) {
    metaBits.push(`${successCount}/${total} ${t("chat.orchestrationSucceeded") || "Succeeded"}`);
  }
  if (failedCount > 0) metaBits.push(`${failedCount} ${t("chat.workflowFailed") || "Failed"}`);
  if (skippedCount > 0) metaBits.push(`${skippedCount} ${t("chat.taskSkipped") || "Skipped"}`);
  if (parsed.elapsed) metaBits.push(parsed.elapsed);
  const taskStatusLabel: Record<string, string> = {
    completed: t("chat.workflowDone") || "Completed",
    failed: t("chat.workflowFailed") || "Failed",
    running: t("chat.workflowRunning") || "Running",
  };
  const rows: OrchestrationRowModel[] = tasks.map((task, idx) => {
    const isHashId = /^[0-9a-f]{6,}$/i.test(task.name.trim());
    const parsedDetail = task.detail ? formatOrchestrationDetail(task.detail) : null;
    return {
      name: task.name,
      displayName: isHashId ? `${t("chat.orchestrationTasks") || "Tasks"} ${idx + 1}` : task.name,
      isHashId,
      status: task.status,
      statusLabel: taskStatusLabel[task.status] || task.status,
      headline: parsedDetail?.headline || "",
      code: parsedDetail?.code || "",
      rawDetail: task.detail || "",
    };
  });
  const skippedRemainder = Math.max(0, Math.min(skippedCount, total - tasks.length));
  const skippedNote = skippedRemainder > 0
    ? (t("chat.orchestrationSkippedNote") || "{n} more tasks skipped").replace("{n}", String(skippedRemainder))
    : "";
  return {
    mode,
    modeLabel,
    goal,
    goalTitle: prompt || parsed.goal || goal,
    status,
    statusLabel,
    statusCls: status === "running" ? "running" : status === "completed" ? "success" : "error",
    metaBits,
    rows,
    skippedNote,
    consensus: parsed.consensus,
    isEmpty: !rawResult && rows.length === 0 && status !== "running",
  };
}

/** Row icon shared by the history-style list and its task detail page. */
function orchestrationRowIcon(row: OrchestrationRowModel): string {
  const iconCls = row.status === "completed" ? "success" : row.status === "failed" ? "error" : "running";
  const icon = row.status === "running"
    ? spinnerHtml()
    : lucideIcon(row.status === "completed" ? "check" : "x");
  return `<div class="history-timeline-icon history-timeline-icon--${iconCls}">${icon}</div>`;
}

function orchestrationGoalRow(m: OrchestrationModel): string {
  const statusIconHtml = m.status === "running"
    ? spinnerHtml()
    : lucideIcon(m.status === "completed" ? "check" : "x");
  return `<div class="history-timeline-item">
    <div class="history-timeline-icon history-timeline-icon--${m.statusCls}">${statusIconHtml}</div>
    <div class="history-timeline-content">
      <div class="history-timeline-header">
        <span class="history-timeline-name" title="${escapeHtml(m.goalTitle)}">${escapeHtml(m.goal)}</span>
      </div>
      <div class="history-timeline-meta">${escapeHtml(m.metaBits.join(" · "))}</div>
    </div>
  </div>`;
}

/** Automation-history style list for a workflow/team run. Every task row is
 *  clickable (completed, failed, running) and opens its detail page. */
export function renderOrchestrationOverviewHtmlImpl(tc: ToolCallState, isStreaming: boolean, showIndexBack = false): string {
  const m = buildOrchestrationModel(tc, isStreaming);
  const rows = m.rows.map((row, idx) => `<div class="history-timeline-item orchestration-clickable-row" role="button" tabindex="0" data-orchestration-task="${idx}" data-task-status="${row.status}">
    ${orchestrationRowIcon(row)}
    <div class="history-timeline-content">
      <div class="history-timeline-header">
        <span class="history-timeline-name">${escapeHtml(row.displayName)}</span>
        ${row.isHashId ? `<span class="orchestration-task-id" dir="ltr">${escapeHtml(row.name)}</span>` : ""}
      </div>
      <div class="history-timeline-meta">${escapeHtml(row.statusLabel)}</div>
      ${row.headline ? `<div class="history-timeline-preview">${escapeHtml(row.headline)}</div>` : ""}
      ${row.code ? `<div class="history-timeline-meta" dir="ltr" title="${escapeHtml(row.code)}">${escapeHtml(row.code)}</div>` : ""}
    </div>
  </div>`).join("");
  const skippedRow = m.skippedNote
    ? `<div class="history-timeline-item">
        <div class="history-timeline-icon history-timeline-icon--pending">${lucideIcon("minus-circle")}</div>
        <div class="history-timeline-content"><div class="history-timeline-meta">${escapeHtml(m.skippedNote)}</div></div>
      </div>`
    : "";
  const runningRow = !rows && m.status === "running"
    ? `<div class="history-timeline-item">
        <div class="history-timeline-icon history-timeline-icon--running">${spinnerHtml()}</div>
        <div class="history-timeline-content"><div class="history-timeline-name">${escapeHtml(t("chat.workflowRunning") || "Running")}</div></div>
      </div>`
    : "";
  const emptyRow = m.isEmpty
    ? `<div class="history-timeline-item"><div class="history-timeline-content"><div class="history-timeline-meta">${escapeHtml(t("chat.noSubAgentOutput"))}</div></div></div>`
    : "";
  const consensusRow = m.consensus
    ? `<div class="history-timeline-item">
        <div class="history-timeline-icon history-timeline-icon--success">${lucideIcon("message-square")}</div>
        <div class="history-timeline-content"><div class="history-timeline-preview">${escapeHtml(m.consensus)}</div></div>
      </div>`
    : "";
  return `${showIndexBack ? `<button type="button" class="orchestration-back" data-orchestration-back-index>${lucideIcon("chevron-left", "lucide")}<span>${escapeHtml(t("sessionInner.fromSubAgents") || "Sub-agents in this session")}</span></button>` : ""}<div class="orchestration-view" data-orchestration-mode="${m.mode}">
    <div class="history-date-group">
      <div class="history-date-title">${escapeHtml(m.modeLabel)}</div>
      ${orchestrationGoalRow(m)}${rows}${runningRow}${skippedRow}${emptyRow}${consensusRow}
    </div>
  </div>`;
}

/** Detail page for one task row. Failed rows use the same empty-state error
 *  presentation as a failed sub-agent, with the full raw error readable. */
export function renderOrchestrationTaskDetailHtmlImpl(tc: ToolCallState, isStreaming: boolean, taskIndex: number): string {
  const m = buildOrchestrationModel(tc, isStreaming);
  const row = m.rows[taskIndex];
  const back = `<button type="button" class="orchestration-back" data-orchestration-back>${lucideIcon("chevron-left", "lucide")}<span>${escapeHtml(t("sessionInner.orchestrationBack") || "Back")}</span></button>`;
  if (!row) return `${back}<div class="orchestration-empty">${escapeHtml(t("chat.noSubAgentOutput"))}</div>`;
  let body = "";
  if (row.status === "failed") {
    body = `<div class="orchestration-detail-error">${emptyStateWithSub(
      "ban",
      escapeHtml(t("automation.executionFailed") || "Execution failed"),
      escapeHtml(row.rawDetail || row.headline || row.statusLabel),
    )}</div>`;
  } else if (row.rawDetail) {
    body = `<div class="orchestration-detail-body" dir="auto">${escapeHtml(row.rawDetail)}</div>`;
  } else if (row.status === "running") {
    body = `<div class="orchestration-detail-body">${spinnerHtml()}</div>`;
  } else {
    body = `<div class="orchestration-detail-body">${escapeHtml(row.statusLabel)}</div>`;
  }
  return `<div class="orchestration-view orchestration-detail-view">
    ${back}
    <div class="history-date-group">
      <div class="history-date-title">${escapeHtml(m.modeLabel)}</div>
      <div class="history-timeline-item">
        ${orchestrationRowIcon(row)}
        <div class="history-timeline-content">
          <div class="history-timeline-header">
            <span class="history-timeline-name">${escapeHtml(row.displayName)}</span>
            ${row.isHashId ? `<span class="orchestration-task-id" dir="ltr">${escapeHtml(row.name)}</span>` : ""}
          </div>
          <div class="history-timeline-meta">${escapeHtml(row.statusLabel)}</div>
        </div>
      </div>
      ${body}
    </div>
  </div>`;
}

/** Sidebar index of every workflow/team run in the current session. */
export function renderOrchestrationIndexHtmlImpl(calls: ToolCallState[]): string {
  if (calls.length === 0) {
    return `<div class="orchestration-view">${emptyState("workflow", t("sessionInner.noSubAgentRuns") || "No workflow or team runs in this session")}</div>`;
  }
  const rows = calls.map((tc) => {
    const m = buildOrchestrationModel(tc, tc.status === "running" || tc.status === "pending");
    return `<div class="history-timeline-item orchestration-clickable-row" role="button" tabindex="0" data-orchestration-call="${escapeHtml(tc.id)}">
      <div class="history-timeline-icon history-timeline-icon--${m.statusCls}">${m.status === "running" ? spinnerHtml() : lucideIcon(m.mode === "team" ? "users" : "workflow")}</div>
      <div class="history-timeline-content">
        <div class="history-timeline-header">
          <span class="history-timeline-name" title="${escapeHtml(m.goalTitle)}">${escapeHtml(m.goal)}</span>
        </div>
        <div class="history-timeline-meta">${escapeHtml(m.metaBits.join(" · "))}</div>
      </div>
    </div>`;
  }).join("");
  return `<div class="orchestration-view">
    <div class="history-date-group">
      <div class="history-date-title">${escapeHtml(t("sessionInner.fromSubAgents") || "Sub-agents in this session")}</div>
      ${rows}
    </div>
  </div>`;
}

/** Breadcrumb-page fallback kept for any view that still renders an
 *  orchestration call outside the sidebar. */
export function renderSubAgentOrchestrationImpl(tc: ToolCallState, isStreaming: boolean): string {
  return renderOrchestrationOverviewHtmlImpl(tc, isStreaming);
}
