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
 * Timeline construction for the Chat view.
 *
 * Converts raw session messages into the ordered `TimelineItem` list that
 * the chat renderer displays, including sub-agent timelines, status cards
 * and structural render keys used for incremental updates.
 */

import type { Message, ToolCallState, BranchMeta } from "../core/types.js";
import { getState, toolCallMatchesId } from "../core/state.js";
import { isToolHidden, metaFor } from "./tool_meta.js";
import { isOrchestrationToolCall } from "./chat_tool_display.js";
import { formatFirmianaTime, formatFirmianaTimeFull, isFirmianaMode, needsTimeSeparator } from "./firmiana_profile.js";
import { fmtSize, formatConfiguredTime, formatConfiguredDateTime } from "../core/format.js";

/** Per-fork-point branch switcher payload: the sibling branch ids that
 *  alternate at one fork point, and the active branch's index among them. */
export interface BranchSwitcherGroup {
  ids: string[];
  activeIdx: number;
}

/**
 * Group a flat parallel sub-agent transcript by its persisted task index.
 * Task dividers are structural markers; each group keeps its divider plus the
 * messages that follow it until the next divider.
 */
function groupSubAgentTasks(msgs: Message[]): Map<number, { divider: Message; body: Message[] }> {
  const groups = new Map<number, { divider: Message; body: Message[] }>();
  let fallbackIndex = 0;
  let current: { divider: Message; body: Message[] } | null = null;
  for (const m of msgs) {
    if (m.mode === "task_divider") {
      const index = Number.isInteger(m.taskIndex) ? m.taskIndex! : fallbackIndex;
      fallbackIndex = Math.max(fallbackIndex, index + 1);
      current = { divider: m, body: [] };
      groups.set(index, current);
    } else if (current) {
      current.body.push(m);
    }
  }
  return groups;
}

/** Ordered task metadata extracted from ``task_divider`` markers. */
export function subAgentTaskDividers(
  msgs: Message[],
): Array<{ index: number; name: string; status?: string }> {
  return [...groupSubAgentTasks(msgs).entries()]
    .sort(([left], [right]) => left - right)
    .map(([index, group]) => ({
      index,
      name: group.divider.taskName || "",
      status: group.divider.taskStatus,
    }));
}

/**
 * Resolve which task a focused sub-agent view should show.
 *
 * A multi-task ``agent`` call has no single combined view anymore: when no
 * task was explicitly selected, focus the first task instead of flattening
 * every task into one serially-rendered column. Single sub-agents without
 * task dividers keep ``undefined`` and render their transcript as-is.
 */
export function resolveSubAgentTaskIndex(msgs: Message[], taskIndex?: number): number | undefined {
  if (taskIndex !== undefined) return taskIndex;
  const dividers = subAgentTaskDividers(msgs);
  return dividers.length > 0 ? dividers[0].index : undefined;
}

/**
 * Select the messages that belong to a single parallel task.
 * When ``taskIndex`` is provided, the flat ``sub_agent_messages`` list is
 * split at ``task_divider`` markers and only the chosen task's body is
 * returned. Otherwise the full list is returned unchanged.
 */
export function selectSubAgentTaskMessages(msgs: Message[], taskIndex?: number): Message[] {
  if (taskIndex === undefined) return msgs;
  return groupSubAgentTasks(msgs).get(taskIndex)?.body ?? [];
}

export function buildSubAgentTimeline(msgs: Message[], isRunning?: boolean): TimelineItem[] {
  // task_divider markers are only structural metadata used to split parallel
  // runs in the parent transcript; they should never render inside a sub-agent
  // view.
  const clean = msgs.filter((m) => m.mode !== "task_divider");
  const timeline = buildTimeline(clean);
  // When the sub-agent view is running, suppress action buttons (copy, retry)
  // on all messages so they only appear after the turn is truly finished.
  const subView = getState().subAgentView;
  const subRunning = isRunning ?? !!(subView && (subView.status === "running" || subView.status === "pending"));
  if (subRunning) {
    for (const item of timeline) {
      (item as any).showActions = false;
    }
  }
  // Sub-agent views render a single focused turn inline. The ai_header
  // ("Encre Agent") shows at the top so the user knows which agent is
  // producing the output -- only one header exists per task.
  return timeline;
}

/** How the assistant's execution run (thinking + tool cards) is presented. */
export type ToolTimelineMode = "folded" | "full";

/**
 * Two real modes: `folded` wraps a consecutive run of thinking/tool cards in a
 * single collapsible segment, `full` leaves every card in place, expanded.
 * The old `concise` / `standard` / `detailed` values all rendered exactly like
 * `folded`, so they normalize to it.
 */
export function normalizeToolTimelineMode(raw: unknown): ToolTimelineMode {
  return raw === "full" ? "full" : "folded";
}

/**
 * A consecutive run of thinking/tool items with no assistant text between
 * them. The group is a PRESENTATION wrapper: the original tool/thinking items
 * stay intact inside `items`, so incremental updates can still find each card
 * by its own data-id.
 */
export interface ToolTimelineGroup {
  kind: "tool_timeline";
  id: string;
  items: TimelineItem[];
  toolCount: number;
  /** Steps that changed a file (declared `body: "diff"` in the UI catalog). */
  editCount: number;
  /** Steps that ran a shell command (declared `body: "terminal"`). */
  commandCount: number;
  /** Every other tool call. */
  otherCount: number;
  /** True once assistant text, a status card or the end of a finished turn
   *  closes this segment. */
  finished: boolean;
  messageId?: string;
  showActions?: boolean;
  showBranchSwitcher?: boolean;
  branchSwitcher?: BranchSwitcherGroup;
}

export type TimelineItem =
  | { kind: "user"; id: string; content: string; index: number; showBranchSwitcher?: boolean; timeLabel?: string; timeFull?: string; mode?: string; fileRefs?: { name: string; size: number; icon: string; path?: string; mime_type?: string }[] }
  | { kind: "ai_header"; id: string; time: string; timeFull?: string }
  | { kind: "thinking"; id: string; text: string; elapsed?: number; messageId?: string; segIndex?: number }
  | { kind: "tool"; id: string; tc: ToolCallState; messageId?: string; segIndex?: number; showActions?: boolean; showBranchSwitcher?: boolean; branchSwitcher?: BranchSwitcherGroup }
  | ToolTimelineGroup
  | { kind: "assistant_text"; id: string; content: string; isStreaming: boolean; hasError?: boolean; messageId?: string; segIndex?: number; showActions?: boolean; showBranchSwitcher?: boolean; branchSwitcher?: BranchSwitcherGroup }
  | { kind: "error_card"; id: string; messageId: string; errorMessage: string; errorCode: string; errorCategory?: string; showActions?: boolean; showBranchSwitcher?: boolean; branchSwitcher?: BranchSwitcherGroup }
  | { kind: "warning_card"; id: string; messageId: string; interruptedReason: string; showContinue?: boolean; showActions?: boolean; showBranchSwitcher?: boolean; branchSwitcher?: BranchSwitcherGroup }
  | { kind: "inline_success"; id: string; messageId: string; turnStatusText: string; showActions?: boolean; showBranchSwitcher?: boolean; branchSwitcher?: BranchSwitcherGroup }
  | { kind: "inline_cancelled"; id: string; messageId: string; text: string; showActions?: boolean; showBranchSwitcher?: boolean; branchSwitcher?: BranchSwitcherGroup }
  | { kind: "compact"; id: string; starting?: boolean }
  | { kind: "retry_notice"; id: string; scope: string; attempt: number; maxAttempts: number; deadline: number; message: string }
  | { kind: "system_message"; id: string; content: string; kindTag: string }
  | { kind: "spec_card"; id: string; spec: import("../core/types.js").SpecData }
  | { kind: "review_card"; id: string; review: import("../core/types.js").ReviewData };

function buildStatusCards(msg: Message): TimelineItem[] {
  const cards: TimelineItem[] = [];
  if (msg.errorMessage) {
    cards.push({ kind: "error_card", id: `ec-${msg.id}`, messageId: msg.id, errorMessage: msg.errorMessage, errorCode: msg.errorCode || "", errorCategory: (msg as any).errorCategory || "" });
  } else if (msg.interruptedReason) {
    cards.push({ kind: "warning_card", id: `wc-${msg.id}`, messageId: msg.id, interruptedReason: msg.interruptedReason });
  }
  if (msg.turnStatusText) {
    cards.push({ kind: "inline_success", id: `is-${msg.id}`, messageId: msg.id, turnStatusText: msg.turnStatusText });
  }
  if (msg.cancelledText) {
    cards.push({ kind: "inline_cancelled", id: `ic-${msg.id}`, messageId: msg.id, text: msg.cancelledText });
  }
  return cards;
}

function _advancePastCompact(items: TimelineItem[], idx: number): number {
  while (idx < items.length && items[idx].kind === "compact") idx++;
  return idx;
}

/**
 * Insertion index for a compaction strip (completed notice or live starting
 * indicator). Prefers the exact intra-message segment boundary recorded when
 * compaction fired: backend compaction merges post-compact continuation into
 * the SAME assistant message, so the notice must splice between the assistant's
 * pre-compact segments and the post-compact segments — not after the whole
 * merged message (which reads as "bottom of the turn").
 *
 * Fallback: right after the anchored standalone message / tool-result message.
 * Returns -1 when the anchor is not present so the caller chooses the live edge.
 */
function _compactInsertIndex(
  items: TimelineItem[],
  anchorId: string,
  anchorMessageId = "",
  anchorSegmentIndex = -1,
): number {
  const anchorMsgId = anchorMessageId ? `m:${anchorMessageId}` : "";
  if (anchorMsgId && Number.isInteger(anchorSegmentIndex) && anchorSegmentIndex >= 0) {
    let lastIdx = -1;
    for (let i = 0; i < items.length; i++) {
      const it = items[i] as { messageId?: string; segIndex?: number };
      if (it.messageId !== anchorMsgId) continue;
      lastIdx = i;
      if (typeof it.segIndex === "number" && it.segIndex >= anchorSegmentIndex) {
        return i;
      }
    }
    if (lastIdx >= 0) return _advancePastCompact(items, lastIdx + 1);
  }
  if (anchorId) {
    const mid = `m:${anchorId}`;
    let lastIdx = -1;
    for (let i = 0; i < items.length; i++) {
      const it = items[i] as { id?: string; messageId?: string; kind?: string; tc?: ToolCallState };
      if (it.id === `u-${mid}` || it.messageId === mid) lastIdx = i;
      else if (it.kind === "tool" && it.tc?.resultMessageId === anchorId) lastIdx = i;
    }
    if (lastIdx >= 0) return _advancePastCompact(items, lastIdx + 1);
  }
  return -1;
}

/** Previous conversation record, treating inline compaction notices as
 *  transparent. Compaction happens INSIDE the current turn; it never starts a
 *  new assistant group or user round. */
function prevTurnRecordIndex(msgs: Message[], from: number): number {
  for (let i = from - 1; i >= 0; i--) {
    if (msgs[i].role !== "notice") return i;
  }
  return -1;
}

/** Next conversation record, ignoring inline compaction notices. */
function nextTurnRecordIndex(msgs: Message[], from: number): number {
  for (let i = from + 1; i < msgs.length; i++) {
    if (msgs[i].role !== "notice") return i;
  }
  return -1;
}

/** Last assistant message of the continuous assistant group starting at
 *  *from*, skipping compaction notices that sit inside the same turn. */
function assistantGroupEndIndex(msgs: Message[], from: number): number {
  let end = from;
  for (let j = nextTurnRecordIndex(msgs, end); j >= 0 && msgs[j].role === "assistant"; j = nextTurnRecordIndex(msgs, end)) {
    end = j;
  }
  return end;
}

export function buildTimeline(msgs: Message[]): TimelineItem[] {
  let items: TimelineItem[] = [];
  let userIndex = 0;
  // Status cards from consecutive assistant messages are deferred and
  // flushed at the end of the group so the error/success banner always
  // sits below every text block, thinking strip, and tool card in the
  // visible turn — even when the backend split the turn into multiple
  // assistant messages.
  let pendingStatusCards: TimelineItem[] = [];

  const st = getState();
  // NOTE: compact strips are rendered INLINE at their compaction position
  // (from canonical ``notice`` records). The live "compressing" indicator is
  // anchored right after the last compacted message, so it flips in place
  // into the completed notice when the compaction finishes; neither opens a
  // new turn or repeats the assistant header.

  for (let si = 0; si < (st.systemMessages || []).length; si++) {
    const sm = st.systemMessages[si];
    items.push({ kind: "system_message", id: `sysmsg-${si}`, content: sm.content, kindTag: sm.kind });
  }

  // The spec/review cards are pushed at the bottom of the message
  // loop (see below) so they land right after the assistant that triggered
  // the review, instead of at the top of the timeline.

  // Workflow / team runs render only as their ordinary agent strip in the
  // transcript; details open in the right-hand sidebar tab.

  // Branch switchers are PER FORK POINT (git-like). Each fork point groups
  // the parent branch (holding the original version) with every branch that
  // forked at that same message; the switcher on that turn lists only its own
  // sibling set. A session-global list instead showed unrelated branches on
  // the active branch's fork turn ("2/2" on the wrong turn) and let one click
  // jump the whole conversation to an unrelated tail.
  const switcherAnchors = new Map<number, BranchSwitcherGroup>();
  if (st.branches.length > 1) {
    const byFp = new Map<string, BranchMeta[]>();
    for (const b of st.branches) {
      if (!b.fork_point_message_id) continue;
      const list = byFp.get(b.fork_point_message_id) || [];
      list.push(b);
      byFp.set(b.fork_point_message_id, list);
    }
    for (const [fpId, children] of byFp) {
      // Sibling set = parent branch first (it carries the original turn),
      // then the children in creation order.
      const ids: string[] = [];
      const parentId = children[0]?.parent_branch_id || "";
      if (parentId) ids.push(parentId);
      for (const c of [...children].sort((a, b) => (a.created_at || 0) - (b.created_at || 0))) {
        if (!ids.includes(c.id)) ids.push(c.id);
      }
      if (ids.length < 2) continue;
      const activeIdx = ids.indexOf(st.activeBranchId);
      if (activeIdx < 0) continue;
      // Anchor on the LAST assistant message of the turn that follows the
      // fork point -- the turn whose reply the sibling set alternates.
      const fpIdx = msgs.findIndex(m => m.serverId === fpId);
      if (fpIdx < 0) continue;
      let anchor = -1;
      for (let i = fpIdx + 1; i < msgs.length; i++) {
        if (msgs[i].role === "assistant") { anchor = i; break; }
      }
      if (anchor < 0) continue;
      anchor = assistantGroupEndIndex(msgs, anchor);
      switcherAnchors.set(anchor, { ids, activeIdx });
    }
  }

  // A review card exists only while a live turn is blocked on it, so it is
  // anchored on the submit_review call that opened it: no matching call in
  // this transcript means no card -- that is what keeps a stale "review"
  // record from popping up at the top of a fresh turn whose model has not
  // written or submitted anything yet. The card is pushed once, at the end of
  // the owning assistant group.
  let reviewAnchorIdx = -1;
  if (st.running && (st.reviewCard || st.spec)) {
    const cid = st.reviewCard?.call_id || "";
    if (cid) {
      for (let k = msgs.length - 1; k >= 0; k--) {
        if (msgs[k].role !== "assistant") continue;
        // The call must still be open: a `done` submit_review means the turn
        // already resolved (approved, rejected, cancelled, or tombstoned), so
        // the decision it asked for is no longer owed.
        const owner = (msgs[k].toolCalls || []).find(tc => tc.id === cid);
        if (owner && owner.status !== "done") { reviewAnchorIdx = k; break; }
      }
    } else if (st.spec) {
      for (let k = msgs.length - 1; k >= 0; k--) {
        if (msgs[k].role === "assistant") { reviewAnchorIdx = k; break; }
      }
    }
    if (reviewAnchorIdx >= 0) reviewAnchorIdx = assistantGroupEndIndex(msgs, reviewAnchorIdx);
  }
  if (st.reviewCard && reviewAnchorIdx < 0) {
    console.log("[review] card suppressed: call=", st.reviewCard.call_id,
      "running=", st.running, "msgs=", msgs.length);
  }

  for (let i = 0; i < msgs.length; i++) {
    const msg = msgs[i];
    if (msg.role === "notice") {
      // Compaction is an in-turn event: it renders inline inside the owning
      // turn at the recorded segment boundary of the assistant message it
      // consumed (post-compact continuation is merged into that same message).
      const compactItem: TimelineItem = { kind: "compact", id: `cp-${msg.id}` };
      const at = _compactInsertIndex(
        items,
        msg.anchorId || "",
        msg.anchorMessageId || "",
        typeof msg.anchorSegmentIndex === "number" ? msg.anchorSegmentIndex : -1,
      );
      if (at >= 0) items.splice(at, 0, compactItem);
      else items.push(compactItem);
      continue;
    }
    if (msg.role === "user") {
      const msgTs = Number(msg.timestamp) || 0;
      const prevTs = Number(msgs[prevTurnRecordIndex(msgs, i)]?.timestamp) || 0;
      items.push({
        kind: "user",
        id: `u-${msg.id}`,
        content: msg.content,
        index: userIndex++,
        mode: msg.mode,
        fileRefs: msg.fileRefs,
        // Firmiana reads like a messenger: a time divider marks a long silence, the
        // same rule WeChat uses (gap >= 5 minutes).
        timeLabel: isFirmianaMode() && needsTimeSeparator(msgTs, prevTs) ? formatFirmianaTime(msgTs) : undefined,
        timeFull: isFirmianaMode() && needsTimeSeparator(msgTs, prevTs) ? formatFirmianaTimeFull(msgTs) : undefined,
      });
    } else if (msg.role === "assistant") {
      const prevIdx = prevTurnRecordIndex(msgs, i);
      const prevIsAssistant = prevIdx >= 0 && msgs[prevIdx].role === "assistant";
      if (!prevIsAssistant) {
        // Default to the clock; the full date rides in `timeFull` so a click on
        // the header time can swap formats in place (mirrors Firmiana's divider).
        const msgTs = msg.timestamp || Date.now();
        items.push({
          kind: "ai_header",
          id: `ah-${msg.id}`,
          time: formatConfiguredTime(msgTs),
          timeFull: formatConfiguredDateTime(msgTs),
        });
      }
      // Use segments ordering to preserve thinking/text/tool interleaving
      // as the model outputs them. Each kind is rendered at its segment
      // position in the exact order they were streamed.
      // Status cards (error/warning/success/cancelled) are intentionally
      // pushed AFTER all segments so they always sit at the bottom of the
      // turn, below any tool calls that arrived later in the stream.
      const assistantStartIdx = items.length;
      // Compaction boundaries recorded against this assistant message: a
      // text-merge across a hidden tool must not swallow the boundary (the
      // notice has to land between the pre- and post-compact output).
      const compactBoundaries: number[] = [];
      for (const n of msgs) {
        if (n.role !== "notice" || !n.anchorMessageId) continue;
        if (`m:${n.anchorMessageId}` !== msg.id) continue;
        if (typeof n.anchorSegmentIndex === "number" && n.anchorSegmentIndex >= 0) {
          compactBoundaries.push(n.anchorSegmentIndex);
        }
      }
      const crossesCompactBoundary = (from: number, to: number): boolean =>
        compactBoundaries.some(b => b > from && b <= to);
      if (msg.segments && msg.segments.length > 0) {
        let lastTextSegIndex = -1;
        {
          let segCount = 0;
          for (let si = 0; si < msg.segments.length; si++) {
            if (msg.segments[si].kind === "text") {
              lastTextSegIndex = segCount;
              segCount++;
            }
          }
        }
        let textSegIndex = 0;
        // Thinking segments whose `text` is empty (partially persisted
        // history) must still render, otherwise switching back to a
        // session silently drops every reasoning block but the first one.
        // `msg.thinking` is the concatenation of all of them, so hand each
        // empty segment the slice that belongs to it: the gap from the end of
        // the previous segment's text to the start of the next one that
        // carries text. Falls back to "everything not yet consumed" for the
        // trailing segment.
        let thinkingCursor = 0;
        for (let si = 0; si < msg.segments.length; si++) {
          const seg = msg.segments[si];
          if (seg.kind === "thinking") {
            // Each thinking segment renders at its actual position with its own text.
            let thinkingText = seg.text || "";
            if (!thinkingText && msg.thinking) {
              // Find the next non-empty thinking segment to bound this slice.
              let nextIdx = -1;
              let nextOffset = -1;
              for (let k = si + 1; k < msg.segments.length; k++) {
                const t = (msg.segments[k] as { kind: string; text?: string }).text || "";
                if (msg.segments[k].kind === "thinking" && t) {
                  nextIdx = k;
                  nextOffset = msg.thinking.indexOf(t, thinkingCursor);
                  if (nextOffset >= 0) break;
                  nextOffset = -1;
                }
              }
              if (nextIdx >= 0 && nextOffset >= 0) {
                thinkingText = msg.thinking.slice(thinkingCursor, nextOffset);
                thinkingCursor = nextOffset;
              } else {
                thinkingText = msg.thinking.slice(thinkingCursor);
                thinkingCursor = msg.thinking.length;
              }
            } else if (thinkingText && msg.thinking) {
              // Keep the cursor aligned so a later empty segment does not
              // re-consume text this one already rendered.
              const at = msg.thinking.indexOf(thinkingText, thinkingCursor);
              if (at >= 0) thinkingCursor = at + thinkingText.length;
            }
            if (thinkingText) {
              items.push({ kind: "thinking", id: `th-${msg.id}-seg-${si}`, text: thinkingText, elapsed: msg.thinkingElapsed, messageId: msg.id, segIndex: si });
            }
          } else if (seg.kind === "text") {
            const segText = (seg.text || "").trim();
            const isLast = textSegIndex === lastTextSegIndex;
            const isErrorOnly = msg.errorMessage && segText.startsWith("[Backend API Error]");
            // An empty text segment only earns a (hidden-anchor) item while
            // the turn is LIVE: the incremental writer needs a node to stream
            // into. On a RESTORED history the flag is just residue — a crash
            // or a rollback checkout leaves `isStreaming` true forever, and
            // the resurrected empty block is pure layout garbage (the blank
            // band users see on rolled-back sessions). Drop it at the source.
            if ((segText.length > 0 || (msg.isStreaming && st.running)) && !isErrorOnly) {
              // A hidden tool between two text pieces leaves no item of its
              // own, so the two pieces would land as sibling text blocks and
              // the turn's flex `gap` would open a blank seam where the tool
              // ran. Re-fold them into the block already on the tape (the
              // segments are the model's own deltas, so plain concatenation
              // restores the exact text flow) and the seam disappears.
              const prev = items[items.length - 1];
              // Firmiana keeps every answer block separate: a turn may hold several
              // assistant replies (text → tool → text), and each one is its own
              // bubble there, never re-folded into the previous one.
              if (!isFirmianaMode()
                && prev
                && prev.kind === "assistant_text"
                && prev.messageId === msg.id
                && !crossesCompactBoundary(
                  typeof (prev as { segIndex?: number }).segIndex === "number"
                    ? (prev as { segIndex: number }).segIndex
                    : -1,
                  si,
                )) {
                prev.content += seg.text || "";
                prev.isStreaming = msg.isStreaming;
              } else {
                items.push({
                  kind: "assistant_text",
                  id: `a-${msg.id}-seg-${textSegIndex}`,
                  content: seg.text || "",
                  isStreaming: msg.isStreaming,
                  hasError: msg.hasError,
                  messageId: msg.id,
                  segIndex: si,
                });
              }
            }
            textSegIndex++;
          } else if (seg.kind === "tool") {
            const tc = seg.toolId ? msg.toolCalls.find(t => toolCallMatchesId(t, seg.toolId)) : undefined;
            // Unnamed tools now RENDER as a generic running strip instead of
            // being skipped. The old skip left the turn with no visible item
            // at all when the model called a tool before emitting any text —
            // the user saw an empty transcript until the name arrived (or,
            // when the backend never carried it, until the session was
            // re-opened). `metaFor("")` falls back to the generic tool meta,
            // and the name arriving later changes the render key, which
            // replaces the strip with the real card. Hidden tools stay out.
            if (tc && !isToolHidden(tc.name) && !isOrchestrationToolCall(tc)) {
              items.push({ kind: "tool", id: `tc-${tc.id}`, tc, messageId: msg.id, segIndex: si });
            }
          }
        }
      } else {
        // Fallback for messages that carry no segment list.
        if (msg.thinking) {
          items.push({ kind: "thinking", id: `th-${msg.id}`, text: msg.thinking, elapsed: msg.thinkingElapsed, messageId: msg.id });
        }
        for (const tc of msg.toolCalls) {
          // Mirror the segment path: hidden tools stay out; unnamed tools
          // render as the generic running strip (see the segments branch).
          if (isToolHidden(tc.name) || isOrchestrationToolCall(tc)) continue;
          items.push({ kind: "tool", id: `tc-${tc.id}`, tc, messageId: msg.id });
        }
        // Same rule as the segments path above: an empty assistant message is
        // only a streaming anchor while the turn is LIVE. Restored histories
        // with residual `isStreaming` drop it entirely — never rendered.
        if (msg.content.trim().length > 0 || (msg.isStreaming && st.running)) {
          items.push({ kind: "assistant_text", id: `a-${msg.id}`, content: msg.content, isStreaming: msg.isStreaming, hasError: msg.hasError, messageId: msg.id });
        }
      }
      // Status cards for this assistant message. If more assistant messages
      // follow consecutively, defer the cards so they all render at the end
      // of the combined turn.
      const statusCards = buildStatusCards(msg);
      const nextIdx = nextTurnRecordIndex(msgs, i);
      const isLastAssistantInGroup = nextIdx < 0 || msgs[nextIdx].role !== "assistant";
      if (isLastAssistantInGroup) {
        if (pendingStatusCards.length > 0) {
          items.push(...pendingStatusCards);
          pendingStatusCards = [];
        }
        items.push(...statusCards);
      } else {
        pendingStatusCards.push(...statusCards);
      }
      // Place copy/retry/branch-switcher actions on the very last rendered
      // item of the *last* assistant message in the current group. That
      // guarantees the action bar sits below every text block, thinking
      // strip, tool card, and status card in the visible turn.
      if (isLastAssistantInGroup && assistantStartIdx < items.length) {
        const lastItem = items[items.length - 1];
        if (!msg.isStreaming && !st.running) {
          (lastItem as any).showActions = true;
        }
      }
      // Branch switcher belongs to the turn anchored by a fork point; it is
      // rendered in the turn's action bar, so attach the flag and the
      // per-fork-point sibling group to this message's last rendered item.
      const swGroup = switcherAnchors.get(i);
      if (swGroup && assistantStartIdx < items.length) {
        const lastItem = items[items.length - 1];
        (lastItem as any).showBranchSwitcher = true;
        (lastItem as any).branchSwitcher = swGroup;
      }
      // Push the review card once, at the end of the turn that asked for the
      // decision (see reviewAnchorIdx above).
      if (i === reviewAnchorIdx) {
        if (st.reviewCard) {
          items.push({ kind: "review_card", id: `review-card-${st.reviewCard.review_id}`, review: st.reviewCard });
        }
        if (st.spec) {
          items.push({ kind: "spec_card", id: `spec-card-${getState().sessionId}`, spec: st.spec });
        }
      }
    }
  }

  // Safety flush: any deferred status cards that weren't flushed inside the
  // loop (should only happen in edge cases) are appended at the very end.
  if (pendingStatusCards.length > 0) {
    items.push(...pendingStatusCards);
    pendingStatusCards = [];
  }

  // "Compressing" indicator: while a context compaction is in progress the
  // line is anchored right after the message the compaction consumed (the
  // same position the completed notice lands at), so the SAME line flips
  // from "Compressing context" to "Context compacted" instead of jumping.  When the
  // anchor is unknown it falls back to the live edge.
  for (const ev of st.compactStartingEvents) {
    const at = _compactInsertIndex(
      items,
      ev.anchorId,
      ev.anchorMessageId || "",
      typeof ev.anchorSegmentIndex === "number" ? ev.anchorSegmentIndex : -1,
    );
    items.splice(at >= 0 ? at : items.length, 0, {
      kind: "compact",
      id: `compact-starting-${ev.noticeId || ev.timestamp}`,
      starting: true,
    });
  }

  // Transient retry indicator: a failed model call is being retried.  Shown
  // at the very bottom (the live edge of the turn) and dropped the moment the
  // retried attempt produces output — `state.clearRetryNotice` runs on the
  // first text/thinking/tool event, which changes the render key and removes
  // this item.
  if (st.retryNotice && st.running) {
    const rn = st.retryNotice;
    items.push({
      kind: "retry_notice",
      id: `retry-notice-${rn.timestamp}-${rn.attempt}`,
      scope: rn.scope,
      attempt: rn.attempt,
      maxAttempts: rn.maxAttempts,
      // Absolute instant the wait is due to end, so the line can tick the
      // remaining seconds down in place. 0 when there is no wait to count
      // (a model switch), which also means "render no countdown".
      deadline: rn.delayMs > 0 ? rn.timestamp + rn.delayMs : 0,
      message: rn.message,
    });
  }

  // Fallback: if there are no assistant messages but a spec is
  // available (e.g. session just loaded), still surface that card at the end.
  // A review card never lands here -- it has to be anchored on the
  // submit_review call that opened it, and this branch means there is none.
  if (st.running && !st.reviewCard && st.spec && items.every(it => it.kind !== "assistant_text" && it.kind !== "ai_header" && it.kind !== "thinking" && it.kind !== "tool")) {
    items.push({ kind: "spec_card", id: `spec-card-${getState().sessionId}`, spec: st.spec });
  }

  // A turn whose only content was a hidden tool call contributes no item of
  // its own, so its `ai_header` would stand alone as a bare "Encre Agent" line
  // floating above the next user bubble — a gap the user reads as the hidden
  // tool taking up space. Drop a header that heads no visible content so a
  // fully-hidden turn occupies nothing. Inline compaction strips do not count
  // as a new turn: skip them when looking for the next turn boundary. The
  // trailing group is the exception: while a turn is live the header is the
  // waiting state the user just triggered, and it must be there before the
  // first token arrives.
  items = items.filter((it, idx) => {
    if (it.kind !== "ai_header") return true;
    for (let j = idx + 1; j < items.length; j++) {
      const next = items[j];
      if (next.kind === "compact") continue;
      return next.kind !== "user" && next.kind !== "ai_header";
    }
    return st.running;
  });

  // The resume affordance on an interrupted turn belongs to the tail alone:
  // the moment anything else lands below it (a new user message, or the
  // resumed turn's own output), the card is no longer last in the transcript
  // and "Continue" must disappear. Only the yellow interrupted card gets it —
  // the red execution-error card never does. Sub-agent threads never get it —
  // resuming there would send the prompt to the main session.
  const tailItem = items[items.length - 1];
  if (tailItem && tailItem.kind === "warning_card" && !st.subAgentView) {
    tailItem.showContinue = true;
  }

  // Firmiana presentation profile: a messenger thread, not a workbench. The agent
  // header, its thinking, its tool cards and every hover/turn action row are
  // removed here — at the source — so every render path that consumes
  // `buildTimeline` (full render, appendTimelineTail, incrementalTextUpdate,
  // buildTimelineHTML) and `buildRenderKey` agree automatically. Errors and
  // interruption/continuation cards stay: they are conversation, not machinery.
  if (isFirmianaMode()) {
    items = items.filter(
      (it) => it.kind !== "ai_header" && it.kind !== "thinking" && it.kind !== "tool",
    );
    for (const item of items) (item as any).showActions = false;
  }

  // Group consecutive thinking/tool items that carry no assistant text between
  // them into one summary segment. The boundary is assistant prose, not a
  // call count: a turn that runs ten tools across several model round-trips
  // without ever answering still collapses to one line. Runs with a single
  // tool call stay untouched -- a summary row for one card is pure loss.
  // Firmiana mode has already removed thinking/tool above, so no group forms there.
  //
  // "Full" means "no segment at all": the steps render exactly as they did
  // before segments existed, so no summary row is emitted.
  const mode = normalizeToolTimelineMode(getState().settings?.tool_timeline_mode);
  if (mode === "full") return items;
  return groupToolSegments(items, st.running);
}

/** Kinds absorbed by a tool timeline segment. */
const TOOL_SEGMENT_KINDS = new Set<TimelineItem["kind"]>(["thinking", "tool"]);

/**
 * Wrap each qualifying run in a `tool_timeline` group.
 *
 * The grouped items are kept VERBATIM inside `group.items`: incremental
 * updates, the scroll-to-tool helper and the per-card toggle all key off the
 * original `data-id`, so wrapping must not rewrite them.
 */
function groupToolSegments(items: TimelineItem[], running: boolean): TimelineItem[] {
  const out: TimelineItem[] = [];
  let run: TimelineItem[] = [];

  const flush = (closedByContent: boolean): void => {
    if (run.length === 0) return;
    const tools: Array<Extract<TimelineItem, { kind: "tool" }>> = [];
    for (const it of run) if (it.kind === "tool") tools.push(it);
    if (tools.length < 2) {
      out.push(...run);
      run = [];
      return;
    }
    let editCount = 0;
    let commandCount = 0;
    let otherCount = 0;
    for (const t of tools) {
      const body = metaFor(t.tc.name).body;
      if (body === "diff") editCount++;
      else if (body === "terminal") commandCount++;
      else otherCount++;
    }
    out.push({
      kind: "tool_timeline",
      id: `tl-${run[0].id}`,
      items: run,
      toolCount: tools.length,
      editCount,
      commandCount,
      otherCount,
      // A segment followed by anything (assistant prose, a status card, the
      // next user message) is complete. The trailing segment is only complete
      // once the turn itself is no longer running.
      finished: closedByContent || !running,
    });
    run = [];
  };

  for (const it of items) {
    if (TOOL_SEGMENT_KINDS.has(it.kind)) {
      run.push(it);
      continue;
    }
    flush(true);
    out.push(it);
  }
  flush(false);
  return out;
}

export function _fmtTokens(n: number): string {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
  if (n >= 1000) return (n / 1000).toFixed(1) + "K";
  return String(n);
}

export { fmtSize };

/**
 * Structural key fragment for one tool call: the agent tool's task-divider
 * count is structural (a restored session rebuilds its sub-agent layout), so
 * it belongs in the render key even though the result body does not.
 */
function toolDividerKey(tc: ToolCallState): string {
  let divs = "";
  if (tc.subAgentMessages) {
    for (let j = 0; j < tc.subAgentMessages.length; j++) {
      const sub = tc.subAgentMessages[j];
      if (sub.mode !== "task_divider") continue;
      const name = sub.taskName || "";
      const status = sub.taskStatus || "";
      divs += (sub.taskIndex ?? j) + "/" + name.length + ":" + name + "/" + status.length + ":" + status + ",";
    }
  }
  return divs;
}

export function buildRenderKey(timeline: TimelineItem[]): string {
  // Key only encodes STRUCTURAL changes. Any per-item content (streaming
  // text, tool params, tool status, tool result body, workflow task
  // progress) is handled by incrementalTextUpdate. Including those here
  // forces a full innerHTML reset on every delta, which makes the chat
  // feel like it is "always rendering" and prevents the user from
  // scrolling up while the model is streaming.
  //
  // Encoded by hand rather than through JSON.stringify: the key is rebuilt
  // on every render frame, so JSON's per-item object allocation plus
  // string-escaping churn compounds over a long conversation. Free-form
  // fields are length-prefixed, so a field value can never be mistaken for
  // a separator.
  // The branch switcher's sibling group is structural too: the same item can
  // keep its flag while the group membership or active index changes (e.g.
  // after a new retry fork), and the switcher markup must be rebuilt then.
  const branchGroupKey = (item: TimelineItem): string => {
    const g = (item as { branchSwitcher?: BranchSwitcherGroup }).branchSwitcher;
    return g ? "B" + g.ids.join(",") + "@" + g.activeIdx : "";
  };
  const buf: Array<string | number> = [];
  for (let i = 0; i < timeline.length; i++) {
    const item = timeline[i];
    if (item.kind === "user") {
      // Length + head + tail instead of the full text: user bubbles are
      // immutable (edits truncate and rebuild the list), so any real change
      // necessarily moves the length or the ends. Splicing multi-KB prompt
      // texts into the key string on every render frame was pure churn.
      buf.push("u", item.content.length, ":",
        item.content.slice(0, 64), "…", item.content.slice(-64), ";");
    } else if (item.kind === "ai_header") {
      buf.push("ah", item.time, "|", item.timeFull || "", ";");
    } else if (item.kind === "thinking") {
      buf.push("th", item.id, ";");
    } else if (item.kind === "tool") {
      // Status/params/error changes are incremental; for agent tool calls the
      // task-divider count is structural (a restored session must rebuild the
      // sub-agent layout), so `toolDividerKey` carries it.
      const tc = item.tc;
      // Result presence is intentionally NOT part of the key: when a tool
      // finishes, only that one card changes (body/error/info-card markup) and
      // the stream handler patches it in place. Encoding it here forced a full
      // transcript rebuild — every turn's markdown and highlighting — per tool.
      buf.push(
        "tc", tc.id, ";",
        tc.name.length, ":", tc.name, ";",
        toolDividerKey(tc), ";",
        item.showActions ? "1" : "0", item.showBranchSwitcher ? "1" : "0", branchGroupKey(item), ";",
      );
    } else if (item.kind === "tool_timeline") {
      // The segment's own shape (which cards it holds, whether it is still
      // live) is structural; the cards inside patch themselves by their ids.
      buf.push(
        "tl", item.id, ";", item.finished ? "1" : "0", ";",
        item.toolCount, "/", item.editCount, "/", item.commandCount,
        "/", item.otherCount, ";",
      );
      for (const child of item.items) {
        if (child.kind === "thinking") {
          buf.push("th", child.id, ";");
        } else if (child.kind === "tool") {
          buf.push("tc", child.tc.id, ";", child.tc.name.length, ":", child.tc.name, ";", toolDividerKey(child.tc), ";");
        }
      }
    } else if (item.kind === "compact") {
      buf.push("cp", item.id, item.starting ? "1" : "0", ";");
    } else if (item.kind === "retry_notice") {
      // Only the identity and the static fields belong here: the countdown
      // itself ticks in place (see syncRetryCountdown), so encoding a
      // per-second value would force a full transcript re-render every second.
      buf.push("rn", item.id, "/", item.deadline, "/", item.scope, ";");
    } else if (item.kind === "review_card") {
      // The review record is session state, not message state, so its
      // transitions (review -> approved / rejected / cancelled, and the
      // feedback the user attached) must be part of the key or the card
      // keeps rendering the decision the user already made.
      const rv = item.review;
      buf.push(
        "pc", rv.review_id, ";", rv.call_id || "", ";", rv.status, ";", rv.mode, ";",
        (rv.content || "").length, ";", (rv.feedback || "").length, ";",
        (rv.files || []).length, ";",
      );
    } else if (item.kind === "spec_card") {
      const sp = item.spec;
      buf.push("sc", ";", sp.status, ";", (sp.sections || []).length, ";");
    } else if (item.kind === "assistant_text") {
      // Streaming/finished transition is structural (turn actions appear,
      // streaming class toggles). Content stays incremental.
      buf.push("a", item.id, ";", item.isStreaming ? "1" : "0", item.showActions ? "1" : "0", item.showBranchSwitcher ? "1" : "0", branchGroupKey(item), ";");
    } else if (item.kind === "error_card") {
      buf.push("ec", item.id, ";", item.showActions ? "1" : "0", item.showBranchSwitcher ? "1" : "0", branchGroupKey(item), ";");
    } else if (item.kind === "warning_card") {
      buf.push("wc", item.id, ";", item.showContinue ? "1" : "0", item.showActions ? "1" : "0", item.showBranchSwitcher ? "1" : "0", branchGroupKey(item), ";");
    } else if (item.kind === "inline_success") {
      buf.push("is", item.id, ";", item.showActions ? "1" : "0", item.showBranchSwitcher ? "1" : "0", branchGroupKey(item), ";");
    } else if (item.kind === "inline_cancelled") {
      buf.push("ic", item.id, ";", item.showActions ? "1" : "0", item.showBranchSwitcher ? "1" : "0", branchGroupKey(item), ";");
    } else {
      // All TimelineItem kinds handled above — this fallback keeps TS happy.
      buf.push(";");
    }
  }
  return buf.join("");
}

export interface StatusQuote {
  textKey: string;
}

const STATUS_QUOTES: StatusQuote[] = [
  { textKey: "statusQuoteWaves" },
  { textKey: "statusQuoteCpu" },
  { textKey: "statusQuoteBrain" },
  { textKey: "statusQuoteZap" },
  { textKey: "statusQuoteDices" },
  { textKey: "statusQuoteNetwork" },
  { textKey: "statusQuoteRocket" },
  { textKey: "statusQuoteTarget" },
  { textKey: "statusQuotePuzzle" },
  { textKey: "statusQuoteCrystalBall" },
  { textKey: "statusQuotePalette" },
  { textKey: "statusQuoteEgg" },
  { textKey: "statusQuoteGuitar" },
  { textKey: "statusQuoteBinary" },
  { textKey: "statusQuoteBattery" },
  { textKey: "statusQuoteBrush" },
  { textKey: "statusQuoteFlask" },
];

export function pickRandomQuote(): StatusQuote {
  return STATUS_QUOTES[Math.floor(Math.random() * STATUS_QUOTES.length)];
}
