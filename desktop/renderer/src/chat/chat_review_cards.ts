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
import { getFileIcon } from "../features/files.js";
import { modelTableCell } from "../ui/primitives.js";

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
