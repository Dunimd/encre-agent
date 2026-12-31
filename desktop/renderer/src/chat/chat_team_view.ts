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
 * Team member roster for the right-hand Sub-agents tab.
 *
 * The Team runtime owns the session's single Team record (`team.json`, next to
 * the session's `files/` directory). The renderer reads it through the
 * `get_team` / `team_state` round trip so the roster is live while the Team
 * Leader is still running, instead of waiting for the final tool result.
 * Opening a row calls the sidebar's `onOpen(sessionId, name)` callback to show
 * that member's transcript inside the Sub-agents tab. Ordinary sub-agents keep
 * using the conversation breadcrumb; Team members never enter it.
 */
import type { Message, TeamRecord, ToolCallState } from "../core/types.js";
import { t } from "../features/i18n.js";
import { escapeHtml } from "./chat_markdown.js";
import { createLucideIcons, formatAgentLabel, isOrchestrationToolCall } from "./chat_tool_display.js";
import { emptyState, lucideIcon, statusDot, subagentGlyph } from "../ui/primitives.js";

export type TeamMemberStatus = "idle" | "running" | "completed" | "failed";

export interface TeamMemberRun {
  id: string;
  sessionId: string;
  name: string;
  isLeader: boolean;
  status: TeamMemberStatus;
  prompt: string;
  result: string;
}

function latestTeamCall(messages: Message[]): ToolCallState | null {
  let latest: ToolCallState | null = null;
  for (const msg of messages) {
    for (const tc of msg.toolCalls || []) {
      if (!isOrchestrationToolCall(tc)) continue;
      const mode = String((tc.params as Record<string, unknown> | undefined)?.mode || "").toLowerCase();
      if (mode === "team") latest = tc;
    }
  }
  return latest;
}

function normalizeStatus(raw: unknown): TeamMemberStatus {
  const value = String(raw || "").trim().toLowerCase();
  if (value === "failed" || value === "error" || value === "cancelled") return "failed";
  if (value === "completed" || value === "done" || value === "succeeded") return "completed";
  return "running";
}

function leaderStatus(team: TeamRecord, latest: ToolCallState | null): TeamMemberStatus {
  // Live "running" comes from an in-flight Team tool call; once the call is
  // settled, the persisted Team record (`last_status`) is the single source of
  // truth. A stale tool-result error flag must never override a completed team.
  if (latest && latest.status !== "done") return "running";
  const persisted = String(team.last_status || "").trim();
  if (persisted) return normalizeStatus(persisted);
  return latest?.isError ? "failed" : "completed";
}

/** Build the roster from the canonical Team record plus the latest Team call
 *  (only to tell whether the leader is still running). The leader card is
 *  ALWAYS first, even before the team has a bound leader session. */
export function collectTeamMembers(messages: Message[], team: TeamRecord | null): TeamMemberRun[] {
  const latest = latestTeamCall(messages);
  const leaderSessionId = String(team?.leader_session_id || "");
  const leaderParams = (latest?.params || {}) as Record<string, unknown>;
  const rows: TeamMemberRun[] = [
    {
      id: "team-leader",
      sessionId: leaderSessionId,
      name: formatAgentLabel(String(team?.leader_role || "general")),
      isLeader: true,
      status: leaderSessionId && team ? leaderStatus(team, latest) : "idle",
      prompt: String(leaderParams.prompt || team?.last_task || "").trim(),
      result: "",
    },
  ];
  for (const [idx, member] of (team?.members || []).entries()) {
    const sessionId = String(member.session_id || "");
    rows.push({
      id: sessionId || `team-member-${idx}`,
      sessionId,
      name: formatAgentLabel(String(member.role || "member")),
      isLeader: false,
      status: normalizeStatus(member.status),
      prompt: String(member.prompt || "").trim(),
      result: String(member.result || ""),
    });
  }
  return rows;
}

export function teamStatusLabel(status: TeamMemberStatus): string {
  switch (status) {
    case "idle": return t("sessionInner.teamLeaderIdle");
    case "running": return t("chat.workflowRunning");
    case "failed": return t("chat.workflowFailed");
    default: return t("chat.workflowDone");
  }
}

function shortPrompt(prompt: string): string {
  const flat = prompt.split(/\s+/).filter(Boolean).join(" ");
  return flat.length > 48 ? `${flat.slice(0, 47).trimEnd()}…` : flat;
}

function statusDotClass(status: TeamMemberStatus): string {
  switch (status) {
    case "running":
      return "status-dot--active";
    case "completed":
      return "status-dot--done";
    case "failed":
      return "status-dot--attention";
    default:
      return "";
  }
}

/** Whether the Team record carries any executed task. Distinguishes "no work
 *  assigned yet" from "the leader completed the task without delegating". */
export function teamHasTaskRecord(team: TeamRecord | null): boolean {
  if (!team) return false;
  return Boolean(String(team.last_task || "").trim() || team.started);
}

/** Delegated member work records from the persisted Team record — the one
 *  canonical row renderer, shared by the roster view and the leader profile.
 *  Pre-spawn failures (unknown role, launch failure) appear here too: the
 *  host records them with a session-less failed entry. */
export function renderTeamMemberRecordRows(team: TeamRecord | null): string {
  return (team?.members || [])
    .map((member, idx) => {
      const status = normalizeStatus(member.status);
      const sid = String(member.session_id || "");
      const name = formatAgentLabel(String(member.role || "member"));
      const metaBits = [teamStatusLabel(status)];
      const prompt = shortPrompt(String(member.prompt || ""));
      if (prompt) metaBits.push(prompt);
      const result = String(member.result || "").trim();
      const resultText = result.length > 160 ? `${result.slice(0, 159).trimEnd()}…` : result;
      const resultLine = resultText
        ? `<span class="team-member-result">${escapeHtml(resultText)}</span>`
        : "";
      const icon = `<span class="team-member-icon team-member-icon--${status}">${subagentGlyph()}</span>`;
      const arrow = `<span class="team-member-arrow">${lucideIcon("chevron-right", "lucide")}</span>`;
      const body =
        icon +
        `<span class="team-member-main">` +
          `<span class="team-member-head">` +
            `<span class="team-member-name">${escapeHtml(name)}</span>` +
            `<span class="team-member-tag">${escapeHtml(t("sessionInner.fromSubAgents"))}</span>` +
          `</span>` +
          `<span class="team-member-meta">${escapeHtml(metaBits.join(" · "))}</span>` +
          resultLine +
        `</span>` +
        arrow;
      if (!sid) {
        return `<div class="team-member-row is-static" data-team-static="${idx}">${body}</div>`;
      }
      return `<button type="button" class="team-member-row" data-team-member-record="${escapeHtml(sid)}"` +
        ` data-team-name="${escapeHtml(name)}" data-team-status="${status}">${body}</button>`;
    })
    .join("");
}

/** Leader card: fixed top identity strip — only title + live status dot.
 *  Member rows are rendered by renderTeamMemberRecordRows (shared with the
 *  leader profile). */
function renderMemberCard(member: TeamMemberRun): string {
  const icon = `<span class="team-member-icon team-member-icon--${member.status}">${subagentGlyph()}</span>`;
  const arrow = `<span class="team-member-arrow">${lucideIcon("chevron-right", "lucide")}</span>`;
  const title = escapeHtml(t("chat.orchestrationLeader"));
  const statusText = teamStatusLabel(member.status);
  const dot = statusDot(
    statusDotClass(member.status),
    `role="img" aria-label="${escapeHtml(statusText)}" data-tooltip="${escapeHtml(statusText)}"`,
  );
  return `<button type="button" class="team-member-card team-member-card--leader" data-team-leader="1"` +
    ` data-team-name="${escapeHtml(member.name)}" data-team-status="${member.status}">` +
    `${icon}` +
    `<span class="team-member-main">` +
      `<span class="team-member-head">` +
        `<span class="team-member-name">${title}</span>` +
        `${dot}` +
      `</span>` +
    `</span>` +
    `${arrow}` +
  `</button>`;
}

/** Render the Team roster into the Sub-agents tab root. The leader identity
 *  card is a fixed top slot that never scrolls away; below it, a scrollable
 *  list holds the actual delegated member work records. Clicking a row stays
 *  inside the sidebar tab via ``onOpen`` (never conversation breadcrumb).
 *  ``isLeader`` tells the caller to show the leader identity profile instead
 *  of resuming a member transcript. */
export function renderTeamViewImpl(
  root: HTMLElement,
  messages: Message[],
  team: TeamRecord | null,
  onOpen?: (sessionId: string, name: string, status: TeamMemberStatus, isLeader: boolean) => void,
): void {
  root.classList.remove("team-panel-root--detail");
  root.classList.add("team-panel-root--roster");
  const [leader] = collectTeamMembers(messages, team);
  const memberRows = renderTeamMemberRecordRows(team);
  const memberList = memberRows
    ? `<div class="team-members-list">${memberRows}</div>`
    : `<div class="team-members-empty">${emptyState(
        "layers",
        teamHasTaskRecord(team)
          ? t("sessionInner.teamLeaderHandledDirectly")
          : t("sessionInner.teamNoDelegatedWork"),
      )}</div>`;
  root.innerHTML =
    `<div class="team-leader-slot">${leader ? renderMemberCard(leader) : ""}</div>` +
    `<div class="team-members-scroll">${memberList}</div>`;
  createLucideIcons(root);
  const open = (el: HTMLElement, isLeader: boolean) => {
    const status = (el.dataset.teamStatus || "completed") as TeamMemberStatus;
    const name = el.dataset.teamName || "Agent";
    if (isLeader) {
      onOpen?.(String(el.dataset.teamMember || ""), name, status, true);
      return;
    }
    const sid = el.dataset.teamMemberRecord || el.dataset.teamMember || "";
    if (sid) onOpen?.(sid, name, status, false);
  };
  root.querySelectorAll<HTMLElement>("[data-team-leader]").forEach((el) => {
    el.onclick = () => open(el, true);
  });
  root.querySelectorAll<HTMLElement>("[data-team-member-record]").forEach((el) => {
    el.onclick = () => open(el, false);
  });
}