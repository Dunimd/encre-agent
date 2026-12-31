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
 * Render pipeline for the Chat view (full / focused sub-agent / incremental).
 *
 * Each pipeline stage was extracted from the `Chat` class and is invoked
 * with `impl.call(this, ...)` from a thin class delegate, so `this` still
 * refers to the owning `Chat` instance and every private member stays
 * reachable.
 */

// @ts-nocheck -- pipeline stages relocated from the Chat class; called via
// `XImpl.call(this, ...)` so the instance context is preserved.

import type { Chat } from "./chat.js";
import type { Message, ToolCallState } from "../core/types.js";
import type { TimelineItem, BranchSwitcherGroup, ToolTimelineMode } from "./timeline.js";
import { scheduleRender, scheduleBranch, runRenderPhase, cancelScheduledRender, runScheduledRenderNow, RENDER_PRIORITY } from "../core/render_scheduler.js";
import { guardHtml, reportUiFault } from "../core/ui_boundary.js";
import { getState, setSubAgentView, isEnabled, toolCallMatchesId, getMutationRev, viewScrollKey } from "../core/state.js";
import { getSessionLoadPhase } from "../core/stream.js";
import { t, getLocale } from "../features/i18n.js";
import { EALoader } from "../features/ealoader.js";
import { emptyState, emptyStateWithSub, lucideIcon } from "../ui/primitives.js";
import { renderMarkdown, escapeHtml } from "./chat_markdown.js";
import { stripToolResultEnvelopes } from "../core/tool_result_display.js";
import { getToolSummary, getToolInlineSummary, getToolBodyText, toolFileLinkTarget, createLucideIcons, saveVideoPlayback, restoreVideoPlayback } from "./chat_tool_display.js";
import { metaFor } from "./tool_meta.js";
import { buildTimeline, buildRenderKey, buildSubAgentTimeline, resolveSubAgentTaskIndex, selectSubAgentTaskMessages, normalizeToolTimelineMode } from "./timeline.js";
import { playEnterAnim, setRunningMotion } from "../core/motion.js";

  // === Tail-following card bodies ==========================================
  //
  // Every expandable card body that clips its content (thinking, tool result,
  // terminal output) shows its NEWEST lines, not its first ones: the scrolling
  // window sits on the bottom and content growing below it pushes the window
  // down with it. The marker class lives on the body so the behaviour is
  // scoped to the cards the user asked for and cannot leak onto a review or
  // spec document, which is read from the top. A diff nests its own scroller,
  // so the inner `.diff-body` is tracked alongside the body that wraps it.
  const TAIL_BODY_SELECTOR = ".tail-follow, .tail-follow .diff-body";
  const TAIL_SLACK = 4;

  /**
   * Bodies the user scrolled away from their bottom. They are left where the
   * user put them until scrolled back down. Keyed by element identity: a
   * re-render builds fresh nodes, so a body re-arms for tailing on its own.
   */
  const _detachedBodies = new WeakSet<HTMLElement>();

  function isBodyAtBottom(el: HTMLElement): boolean {
    return el.scrollHeight - el.scrollTop - el.clientHeight <= TAIL_SLACK;
  }

  /** Tracks a transcript scroll event's target; wired to the capture phase
   *  because scroll events do not bubble out of the body that fired them. */
  export function noteBodyScroll(target: EventTarget | null): void {
    const el = target as HTMLElement | null;
    if (!el || !el.classList || !el.matches?.(TAIL_BODY_SELECTOR)) return;
    if (isBodyAtBottom(el)) _detachedBodies.delete(el);
    else _detachedBodies.add(el);
  }

  /** Pins one body to its newest line unless the user scrolled it away. A
   *  body that does not overflow is left alone (nothing to scroll). */
  export function pinBodyTail(el: HTMLElement | null): void {
    if (!el || _detachedBodies.has(el)) return;
    if (el.scrollHeight > el.clientHeight) el.scrollTop = el.scrollHeight;
  }

  /** Pins every tail-following body under `root` — the full-render pass.
   *  Measured first, moved second: interleaving `scrollTop` writes with
   *  `scrollHeight` reads would force a layout per card (layout thrashing). */
  export function pinBodyTails(root: ParentNode): void {
    const pending: Array<{ el: HTMLElement; top: number }> = [];
    root.querySelectorAll<HTMLElement>(TAIL_BODY_SELECTOR).forEach((el) => {
      if (_detachedBodies.has(el)) return;
      // A collapsed card hides its body: it has nothing to scroll, and
      // measuring it would force a full-transcript layout for no benefit.
      // Only expanded cards need their body pinned to the newest line.
      if (!el.closest(".expanded")) return;
      if (el.scrollHeight > el.clientHeight) pending.push({ el, top: el.scrollHeight });
    });
    for (const { el, top } of pending) el.scrollTop = top;
  }

  /**
   * Live countdown for the transient retry line ("retry in 3s" -> 2 -> 1).
   *
   * The remaining seconds deliberately are NOT part of the render key: a value
   * that changes every second would force a full transcript re-render every
   * second.  Instead the number is ticked in place.  The line carries
   * `data-retry-deadline` (epoch ms), re-read from the DOM on every tick, so a
   * re-render that replaces the node is picked up automatically.  The tick
   * stops itself the moment the countdown is over or the line is gone, so a
   * stale interval can never outlive its notice.
   */
  let _retryCountdownTimer: number | null = null;

  function _stopRetryCountdown(): void {
    if (_retryCountdownTimer !== null) {
      window.clearInterval(_retryCountdownTimer);
      _retryCountdownTimer = null;
    }
  }

  function _paintRetryCountdown(ml: HTMLElement | null): void {
    const span = ml?.querySelector("[data-retry-deadline] .turn-line__countdown") as HTMLElement | null;
    if (!span) {
      _stopRetryCountdown();
      return;
    }
    const line = span.closest("[data-retry-deadline]") as HTMLElement | null;
    const deadline = Number(line?.getAttribute("data-retry-deadline")) || 0;
    const remaining = Math.ceil((deadline - Date.now()) / 1000);
    if (remaining <= 0) {
      // The wait is over and the retried request is in flight; a frozen "0"
      // would be a lie, so drop the countdown clause entirely.
      if (span.textContent) span.textContent = "";
      _stopRetryCountdown();
      return;
    }
    const text = t("chat.retryCountdown", { seconds: remaining });
    if (span.textContent !== text) span.textContent = text;
  }

  function syncRetryCountdown(ml: HTMLElement | null): void {
    _paintRetryCountdown(ml);
    if (
      _retryCountdownTimer === null &&
      ml?.querySelector("[data-retry-deadline] .turn-line__countdown")
    ) {
      _retryCountdownTimer = window.setInterval(() => _paintRetryCountdown(ml), 1000);
    }
  }

  export function requestRenderImpl(this: Chat): void {
    // Keyed scheduler: any number of state writes in one tick produce a
    // single chat paint, ordered before the sidebar and side panels.
    // ≈30fps cap: streaming bursts (text deltas, tool progress, telemetry)
    // can schedule a paint on every animation frame; repainting at the full
    // display rate doubled the main-thread cost without any visible gain —
    // 33ms between paints is beyond what the eye resolves for streaming
    // text. `renderForce` bypasses this (user interactions must be instant).
    scheduleRender("chat", () => {
      const now = performance.now();
      if (now - this._lastPaintAt < 32) {
        scheduleRender("chat", () => this.render(), RENDER_PRIORITY.chat);
        return;
      }
      this._lastPaintAt = now;
      this.render();
    }, RENDER_PRIORITY.chat);
  }

  export function renderForceImpl(this: Chat): void {
    // A forced paint renders current state now through the scheduler's
    // immediate mode; a queued paint would be a duplicate of the same state.
    cancelScheduledRender("chat");
    this.renderedKey = "";
    this._inRenderForce = true;
    const paintNow = () =>
      runScheduledRenderNow("chat", () => this.render(), RENDER_PRIORITY.chat);
    try {
      const st = getState();
      const subTc = st.subAgentView;
      const isSubAgentStreaming = !!subTc &&
        (subTc.status === "running" || subTc.status === "pending");
      if (!isSubAgentStreaming) {
        paintNow();
        return;
      }
      // Throttle sub-agent streaming renders (single AND parallel) so the
      // main thread stays responsive enough for scrolling and window
      // dragging.  Without this, every tool_progress frame triggers a full
      // transcript re-render, which freezes the UI while a sub-agent runs.
      this._pendingParallelRender = true;
      if (this._parallelRenderTimer === null) {
        paintNow();
        this._parallelRenderTimer = window.setTimeout(() => {
          this._parallelRenderTimer = null;
          if (this._pendingParallelRender) {
            this._pendingParallelRender = false;
            paintNow();
          }
        }, 100);
      }
    } finally {
      this._inRenderForce = false;
    }
  }

  /** Re-renders the message list from current state (RAF-throttled). */
  export function renderImpl(this: Chat): void {
    if (this.liveLoader) {
      this.liveLoader.destroy();
      this.liveLoader = null;
    }
    const state = getState();
    // Only an uncached, unanswered resume blanks the tape behind the app-level
    // #content-loading overlay. Cached sessions and just-loaded transcripts
    // (`refreshing`) render normally; the overlay itself is owned by App.syncContentLoading.
    const transcriptLoading = !state.subAgentView && getSessionLoadPhase(state.sessionId) === "loading";
    // One animation gate for the whole app: while a turn is streaming the
    // `streaming` class on <html> pauses the chat's decorative loops (CSS
    // side). Cheap: the class only flips on an actual running↔idle change.
    setRunningMotion(state.running);
    // Breadcrumb restoration: if the user navigated back to an ancestor
    // session via the breadcrumb, the sub-agent view may have been cleared
    // while waiting for the parent session to load. Once the parent session
    // arrives, automatically reopen the sub-agent view that corresponds to
    // the last breadcrumb entry so the UI lands on the right level.
    if (!state.subAgentView && state.subAgentBreadcrumb.length > 0) {
      runRenderPhase("chat", "breadcrumb-restore", () => {
        const crumb = state.subAgentBreadcrumb[state.subAgentBreadcrumb.length - 1];
        if (crumb.sessionId === state.sessionId) {
          for (const msg of state.messages) {
            for (const tc of msg.toolCalls) {
              if (toolCallMatchesId(tc, crumb.toolCallId)) {
                setSubAgentView({ ...tc, taskIndex: crumb.taskIndex });
                break;
              }
            }
            if (state.subAgentView) break;
          }
        }
      });
    }
    if (state.subAgentView) {
      this.toggleWelcome(false);
      const subTc = state.subAgentView;
      // A session-backed sub-agent streams directly into the active session
      // snapshot after its transcript has been resumed. Inline sub-agents use
      // the tool-call snapshot instead.
      const sessionBacked = (window as any).__activeSubAgentSessionId === state.sessionId;
      // Prefer the live session snapshot while session-backed — the sub-agent
      // session streams every text/thinking/tool delta into `state.messages`,
      // so rendering from it makes the sub-agent view update incrementally
      // instead of showing one frozen tool-call snapshot and then the whole
      // transcript at once. Fall back to the inline snapshot when no session
      // has been resumed (e.g. plain inline sub-agent, automation detail).
      let subMsgs: Message[];
      if (sessionBacked) {
        subMsgs = state.messages.length > 0
          ? state.messages
          : (subTc.subAgentMessages ?? []);
      } else {
        subMsgs = subTc.subAgentMessages?.length
          ? subTc.subAgentMessages
          : [];
      }

      // A multi-task agent run always focuses one task (clicking a task
      // strip selects it explicitly; the default is the first task).
      const effectiveTaskIndex = resolveSubAgentTaskIndex(subMsgs, subTc.taskIndex);
      const selectedMsgs = selectSubAgentTaskMessages(subMsgs, effectiveTaskIndex);
      const hasInlineData = selectedMsgs.length > 0;
      const isStreaming = sessionBacked
        ? state.running
        : (subTc.status === "running" || subTc.status === "pending");
      this.renderedKey = "__subagent__";
      const orchestrationMode = subTc.name === "agent"
        ? String((subTc.params as Record<string, unknown> | undefined)?.mode || "").toLowerCase()
        : "";
      // Workflow / team breadcrumb view is intentionally empty while the
      // team suite is being rebuilt from scratch.
      if (orchestrationMode === "workflow" || orchestrationMode === "team") {
        this.ml.innerHTML = "";
        createLucideIcons(this.ml);
        this._updateStatusBar(false);
        this.autoScroll();
        return;
      }
      if (hasInlineData) {
        // Sub-agent snapshot arrived: render the real user + assistant
        // bubbles together.  The loader was already torn down at the
        // top of render(), so the message area is clean by now.
        const timeline = buildSubAgentTimeline(selectedMsgs, isStreaming);
        this.fullRender(timeline, selectedMsgs);
      } else if (isStreaming) {
        // Still waiting for the first snapshot: show the delegated task
        // prompt as a plain user bubble right away (same bubble as the main
        // chat) instead of a bare centered loader. Only fall back to the
        // loader when no prompt text is available yet.
        const promptBubble = this.buildDelegatedPromptBubble(subTc);
        if (promptBubble) {
          this.ml.innerHTML = promptBubble;
        } else {
          this.ml.innerHTML = "";
          this.liveLoader = new EALoader(this.ml);
        }
      } else if (subTc.isError) {
        // Map the raw tool result into something the user can act on:
        // bare sandbox exit codes (-1 timeout / -2 Docker missing) get a
        // readable label, "Error: …" text is shown verbatim instead of
        // being used as a cryptic error code.
        const rawResult = typeof subTc.result === "string" ? stripToolResultEnvelopes(subTc.result).trim() : "";
        let errorCode = String(rawResult || "AUTOMATION_EXECUTION_FAILED");
        if (rawResult === "-1") {
          errorCode = t("automation.errorBashTimeout") || "Command timed out (-1)";
        } else if (rawResult === "-2") {
          errorCode = t("automation.errorDockerMissing") || "Sandbox unavailable: Docker not installed (-2)";
        } else if (rawResult.startsWith("Error:") && rawResult.length > 6) {
          errorCode = rawResult.length > 500 ? rawResult.slice(0, 500) + "…" : rawResult;
        }
        this.ml.innerHTML = emptyStateWithSub("ban", t("automation.executionFailed") || "Automation execution error", escapeHtml(errorCode));
      } else {
        // No inline transcript survived (e.g. reopened after switching
        // sessions before the snapshot was persisted). Fall back to the
        // aggregated tool result text so the user still sees the real
        // output instead of a bare "no output" placeholder.
        const resultText = typeof subTc.result === "string" ? stripToolResultEnvelopes(subTc.result).trim() : "";
        if (resultText) {
          this.ml.innerHTML = `<div class="sub-agent-result-fallback">${renderMarkdown(resultText)}</div>`;
        } else {
          // Finished (or never started) without producing any output.
          this.ml.innerHTML = emptyState("bot", t("chat.noSubAgentOutput"));
        }
      }
      createLucideIcons(this.ml);
      this._updateStatusBar(false);
      this.autoScroll();
      return;
    }
     if (transcriptLoading) {
       // The incoming session's transcript has not landed yet. Never keep
       // the outgoing conversation (or any stale/cached notice) painted
       // meanwhile — it would be read as this session's own transcript (e.g.
       // an ordinary chat repainted with Firmiana's messenger skin). The
       // app-level #content-loading overlay already covers the whole content
       // area with the unified ring; this only clears the stale transcript
       // behind it.
       this.ml.innerHTML = "";
       this.renderedKey = "";
       this.renderedItemCount = 0;
       this.incrementalSigs.clear();
       this.itemEls.clear();
       this.assistantHtmlCache.clear();
       this.toggleWelcome(false);
       this.syncScrollButton();
       return;
     }
     const msgs = state.messages;
     if (msgs.length === 0) {
       this.toggleWelcome(true);
       this.ml.innerHTML = "";
       this.renderedKey = "";
       this.renderedItemCount = 0;
       this.syncScrollButton();
       return;
     } else {
       this.toggleWelcome(false);
     }
    // Timeline/key cache keyed on the state mutation stamp: a render tick
    // scheduled by a NON-message event (config_data, sessions_list, workspaces
    // refresh, telemetry, ...) reuses the previously built timeline instead of
    // rebuilding every item and re-splicing the render key string. On long
    // sessions the rebuild was several ms per tick, which compounded with the
    // scheduler's high-frequency non-chat events into visible stream lag.
    const rev = getMutationRev();
    let timeline: TimelineItem[];
    let key: string;
    if (rev === this._tlRev && this._tlCache && this._tlKeyCache) {
      timeline = this._tlCache;
      key = this._tlKeyCache;
    } else {
      try {
        timeline = buildTimeline(msgs);
        key = buildRenderKey(timeline);
      } catch (e) {
        reportUiFault("render:chat", "build-timeline", e);
        return;
      }
      this._tlCache = timeline;
      this._tlKeyCache = key;
      this._tlRev = rev;
    }
    const wasRunning = this._lastRunning;
    this._lastRunning = state.running;
    // Force full render when streaming completes so auto-expand/collapse
    // logic in fullRender is applied correctly (the render key may not
    // change when running transitions from true to false).
    if (key !== this.renderedKey || (wasRunning && !state.running)) {
      // Streaming fast path: when the key only grew by whole tail segments
      // (a new tool card / text block appended mid-run), patch just the tail
      // in place. A full innerHTML swap here is what made streaming feel
      // like the whole page refreshing and restarted every CSS animation.
      runRenderPhase("chat", "structural-paint", () => {
        // A step landing inside the live execution segment grows the segment
        // without changing the item count, so the key is not a prefix of the
        // last one; the append pass handles that shape by rebuilding the tail
        // segment node.
        const sameCount = timeline.length === this.renderedItemCount;
        const tailOk = wasRunning && state.running
          && this.renderedKey !== ""
          && (sameCount || key.startsWith(this.renderedKey))
          && this.appendTimelineTail(timeline, this.renderedItemCount);
        if (tailOk) {
          this.autoScroll();
        } else {
          // History backfill prepends older pages above the painted tail. When
          // the old structural key is an exact suffix of the new one, only the
          // new head items need DOM nodes — existing turns/markdown/video stay
          // untouched (same incremental idea as the plugin market grid).
          let prepended = false;
          if (
            this.renderedKey !== ""
            && this._lastRenderedSessionId === state.sessionId
            && key.length > this.renderedKey.length
            && key.endsWith(this.renderedKey)
          ) {
            const boundary = timeline.length - this.renderedItemCount;
            if (
              boundary > 0
              && boundary < timeline.length
              && buildRenderKey(timeline.slice(boundary)) === this.renderedKey
            ) {
              prepended = this.prependTimelineHistory(timeline, boundary, msgs);
            }
          }
          if (!prepended) this.fullRender(timeline, msgs);
        }
      });
      this.renderedKey = key;
      this.renderedItemCount = timeline.length;
    } else {
      // Incremental streaming updates are their own branch: they run after
      // the sidebar/panel branches, so one long markdown parse can never
      // starve the rest of the UI. The scheduler coalesces repeated requests
      // (latest timeline wins) and isolates a failure to this branch.
      scheduleBranch("stream", () => this.incrementalTextUpdate(timeline));
    }
    // Keep the retry line's seconds ticking (or tear the ticker down once the
    // notice is gone).  Runs after the DOM update above so it sees the node
    // the current frame actually produced.
    runRenderPhase("chat", "retry-countdown", () => syncRetryCountdown(this.ml));
    runRenderPhase("chat", "status-bar", () => this._updateStatusBar(state.running));
    // Auto-open HTML info cards only when the model just finished
    if (wasRunning && !state.running) {
      // Scoped to the main chat container so the pass never reaches into the
      // automation detail (which can hold the same tc-* card ids).
      runRenderPhase("chat", "info-cards", () => window.__openInfoHtmlCards?.(this.ml));
    }

  }

  /**
   * Build the timeline HTML for sub-agent messages and render it into
   * an arbitrary container element. Reuses the same rendering pipeline
   * as the main chat's fullRender, so the result looks identical to the
   * chat sub-agent view.
   *
   * Used by the automation panel to render execution results inside
   * #automation-detail-content without switching to chat mode.
   */
  /**
   * Builds the delegated task prompt as a plain user bubble, identical to
   * the main chat's user bubble. Reads the prompt from the agent tool call
   * params (`prompt` / `description`). Used from the sub-agent view before
   * the first transcript snapshot lands so the prompt is visible
   * immediately instead of a bare centered loader.
   */
  export function buildDelegatedPromptBubbleImpl(this: Chat, tc: ToolCallState): string {
    let prompt =
      (typeof tc.params.prompt === "string" && tc.params.prompt.trim()) ||
      (typeof tc.params.task === "string" && tc.params.task.trim()) ||
      (typeof tc.params.description === "string" && tc.params.description.trim()) ||
      "";
    if (!prompt && Array.isArray(tc.params.tasks)) {
      const tasks = tc.params.tasks as unknown[];
      const index = typeof tc.taskIndex === "number" ? tc.taskIndex : 0;
      const selected = tasks[index];
      if (selected && typeof selected === "object") {
        const taskPrompt = (selected as { prompt?: unknown }).prompt;
        if (typeof taskPrompt === "string") prompt = taskPrompt.trim();
      }
    }
    if (!prompt) return "";
    return `<div class="user-item" data-user-idx="0">
      <div class="user-bubble">${escapeHtml(prompt as string)}</div>
    </div>`;
  }

  export function renderSubAgentIntoImpl(this: Chat, container: HTMLElement, messages: Message[], isRunning: boolean): void {
    const timeline = buildSubAgentTimeline(messages, isRunning);
    const st = getState();
    const autoExpand = isEnabled(st.settings.auto_expand);
    this.applyAutoExpand(timeline, autoExpand, isRunning);
    // Treat the automation detail exactly like the tape's sub-agent view:
    // user bubbles belong to the current turn (in-turn), not standalone
    // blocks. Pass treatAsSubAgent=true so buildTimelineHTML matches what
    // chat.render() produces when state.subAgentView is set.
    this._subAgentRender = true;
    let html: string;
    try {
      html = this.buildTimelineHTML(timeline, messages, true);
    } finally {
      this._subAgentRender = false;
    }
    const _vs = saveVideoPlayback(container);
    window.__stopAllMedia?.();
    container.innerHTML = html;
    createLucideIcons(container);
    window.__initMediaCards?.(container);
    restoreVideoPlayback(_vs, container);
    // Fresh nodes start with scrollTop 0; an expanded card must still open on
    // its newest lines, so the tail pin runs after the rebuild.
    pinBodyTails(container);
    if (!container.dataset.subAgentClickBound) {
      container.addEventListener("click", (e) => this.handleDelegateClick(e));
      container.dataset.subAgentClickBound = "true";
    }
  }

  /**
   * Single source of truth for whether a timeline item should be expanded.
   * Honors explicit user overrides, then the special "thinking" rule, then
   * the auto-expand setting.
   *
   * Rules:
   *  - Thinking, while the model is still actively reasoning
   *    (thinkingActive): ALWAYS expanded so the user can watch the reasoning
   *    stream, regardless of the auto-expand setting (a user may still
   *    explicitly collapse it).
   *  - Otherwise: a manual collapse/expand wins; when the user hasn't touched
   *    it, follow the auto-expand setting. This applies uniformly to thinking
   *    (after it finishes) and to every expandable tool card, so the automation
   *    detail behaves exactly like the main chat.
   */
  export function computeExpandedImpl(this: Chat, kind: string, id: string, autoExpand: boolean, thinkingActive: boolean): boolean {
    const userCollapsed = this.userCollapsedItems.has(id);
    if (kind === "thinking" && thinkingActive) {
      return !userCollapsed;
    }
    if (userCollapsed) return false;
    if (this.userExpandedItems.has(id)) return true;
    return autoExpand;
  }

  /**
   * Identify the thinking segment the model is *actively* generating.
   *
   * "Still thinking" means the reasoning is the last content the model has
   * produced so far — the moment any text or tool segment appears after it,
   * the thinking is finished even though the overall turn keeps running (e.g.
   * while a tool executes). Only the actively-streaming thinking strip is
   * force-expanded; finished ones fall back to the auto-expand setting.
   */
  export function activeThinkingIdImpl(this: Chat, timeline: TimelineItem[], isRunning: boolean): string | null {
    if (!isRunning) return null;
    const scan = (list: TimelineItem[]): string | null => {
      for (let i = list.length - 1; i >= 0; i--) {
        const it = list[i];
        if (it.kind === "thinking") return it.id;
        if (it.kind === "tool" || it.kind === "assistant_text") return null;
        if (it.kind === "tool_timeline") return scan(it.items);
      }
      return null;
    };
    return scan(timeline);
  }

  /**
   * Default expanded state of one execution segment.
   *
   *  - folded: one summary line while the turn runs, folded once it finishes.
   *  - full:   never reaches here -- `full` emits no segment at all, every
   *            step card stays in place.
   */
  const TIMELINE_SEGMENT_EXPANDED: Record<ToolTimelineMode, boolean> = {
    folded: false,
    full: false,
  };

  /**
   * Shared auto-expand pass used by both fullRender and renderSubAgentInto
   * so the two never drift. Auto-expands thinking strips and every expandable
   * tool card unless the user manually collapsed them.
   *
   * Tool/thinking items now live inside `tool_timeline` segments, so the pass
   * walks the segment first (its own fold state) and then its children.
   */
  export function applyAutoExpandImpl(this: Chat, timeline: TimelineItem[], autoExpand: boolean, isRunning = false): void {
    const activeThinkingId = this.activeThinkingId(timeline, isRunning);
    const mode = normalizeToolTimelineMode(getState().settings?.tool_timeline_mode);
    const applyChild = (item: TimelineItem, auto: boolean): void => {
      if (item.kind !== "thinking" && item.kind !== "tool") return;
      const id = item.id;
      const thinkingActive = item.kind === "thinking" && id === activeThinkingId;
      if (this.computeExpanded(item.kind, id, auto, thinkingActive)) {
        this.expandedItems.add(id);
      } else {
        this.expandedItems.delete(id);
      }
    };
    for (const item of timeline) {
      if (item.kind === "tool_timeline") {
        // A live segment is open so the user watches the steps the turn is
        // running right now; it folds once it has finished.
        const def = item.finished ? TIMELINE_SEGMENT_EXPANDED[mode] : true;
        if (this.computeExpanded("tool_timeline", item.id, def, false)) {
          this.expandedItems.add(item.id);
        } else {
          this.expandedItems.delete(item.id);
        }
        // Inside a segment the steps start folded: the segment row is the
        // summary, so auto-opening every step body here is exactly the wall of
        // output the segment exists to hide (and, with a transparent collapsed
        // body, the blank band it used to leave). A manual expand still wins
        // through `computeExpanded`.
        for (const child of item.items) applyChild(child, false);
        continue;
      }
      applyChild(item, autoExpand);
    }
  }

  /**
   * Build the timeline's inner HTML (turns + standalone cards) - the shared
   * body of fullRender. Extracted so renderSubAgentInto produces byte-identical
   * markup to the main chat's sub-agent view instead of a parallel copy.
   *
   * @param treatAsSubAgent When true, user bubbles are folded into the
   *   current turn (matching chat.render()'s sub-agent path). When false,
   *   the live subAgentView/__parentSessionId flags decide - the normal
   *   chat behaviour.
   */
  export function buildTimelineHTMLImpl(this: Chat, timeline: TimelineItem[], allMsgs?: Message[], treatAsSubAgent = false, deferAllMarkdown = false): string {
    let html = "";
    let turnMid = ""; // buffered items inside current turn
    /** False while a turn holds only empty assistant blocks (resurrected
     *  rollback placeholders). Such a turn must not emit the always-laid-out
     *  `.assistant-actions` row — that row is the blank band users see on
     *  rolled-back sessions. */
    let turnHasVisible = false;
    /** True once the buffered turn holds a standalone/assistant item (not only
     *  inline compaction strips). Used only to preserve the old separation of
     *  leading system notices from the first assistant header. */
    let turnHasNonCompact = false;
    let turnActions = false;
    let turnMessageId = "";
    let turnHasError = false;
    let turnRetry = false;
    let turnBranchSwitcher = false;
    let turnBranchSwitcherGroup: BranchSwitcherGroup | undefined;
    const _this = this;
    // The newest few answers are what the reader is looking at. Render those
    // as markdown on the first pass and defer only older history, so the
    // visible text never reformats (raw → markdown) a moment after paint.
    const tailAssistantIds = new Set<string>();
    if (!deferAllMarkdown) {
      for (let i = timeline.length - 1; i >= 0 && tailAssistantIds.size < 6; i--) {
        if (timeline[i].kind === "assistant_text") tailAssistantIds.add(timeline[i].id);
      }
    }
    // The newest assistant block of a LIVE run is still being written even if
    // its message flag says otherwise (Firmiana flushes blocks into an already
    // finished message; queued rounds reuse it). It must never take the
    // deferred raw-text path, otherwise headings/lists stream as literal `##`
    // markup until the next full render.
    let liveTailAssistantId = "";
    if (!deferAllMarkdown && getState().running) {
      for (let i = timeline.length - 1; i >= 0; i--) {
        if (timeline[i].kind === "assistant_text") {
          liveTailAssistantId = timeline[i].id;
          break;
        }
      }
    }

    // Isolation boundary for the timeline loop: one broken item renderer is
    // logged and skipped, it never aborts the whole transcript render. Arrow
    // form on purpose - it is called bare below, so a plain `function` would
    // see `this === undefined` and lose the Chat instance.
    const renderItemSafe = (item: TimelineItem): string => guardHtml(
      "chat-item",
      (item as { id?: string }).id || (item as { kind?: string }).kind || "item",
      () => {
        if (item.kind === "assistant_text") {
          // Markdown + syntax highlighting is the expensive part of a full
          // render. Reuse the previous HTML when the block's inputs are
          // unchanged; only the streaming block fails this check and is
          // re-parsed. Each item is independent, so one changing block never
          // forces its neighbours back through markdown-it.
          //
          // While boot deferral is active, historical blocks render as escaped
          // text (nearly free) and are upgraded to markdown in idle slices.
          // An already-upgraded block stays markdown even if deferral is on.
          const cache = _this.assistantHtmlCache;
          const locale = getLocale();
          const deferred =
            _this.deferMarkdown &&
            !treatAsSubAgent &&
            !item.isStreaming &&
            item.id !== liveTailAssistantId &&
            !tailAssistantIds.has(item.id);
          const cached = cache.get(item.id);
          if (
            cached &&
            cached.content === item.content &&
            cached.isStreaming === item.isStreaming &&
            cached.hasError === item.hasError &&
            cached.messageId === item.messageId &&
            cached.locale === locale &&
            (!cached.deferred || deferred)
          ) {
            return cached.html;
          }
          const html = deferred
            ? _this.renderAssistantTextRaw(item)
            : _this.renderItemHTML(item);
          _this.cacheAssistantHtml(item.id, {
            content: item.content,
            isStreaming: item.isStreaming,
            hasError: item.hasError,
            messageId: item.messageId,
            locale,
            html,
            deferred,
          });
          return html;
        }
        return _this.renderItemHTML(item);
      },
      "",
    );

    function closeTurn() {
      if (!turnMid) return;
      // A rolled-back turn can come back from the backend with only an EMPTY
      // assistant message (the resurrected streaming placeholder that the
      // rollback never deleted). `renderAssistantTextImpl` hides that block
      // with `data-empty`, but its markup still made turnMid non-empty — so
      // the .turn wrapper and, worse, the always-laid-out `.assistant-actions`
      // row were emitted anyway, leaving a blank band with a phantom button
      // row. Suppress the actions for a turn with no visible content. The
      // hidden anchor div is kept so an incoming first token still has a
      // stable node to write into via the incremental path.
      // `turnHasVisible` is maintained by the loop below from the ITEM data,
      // not by scanning the emitted HTML — an empty assistant_text is the
      // only item whose HTML is hidden, and the timeline already knows it.
      html += `<div class="turn">${turnMid}`;
      if (turnActions && turnHasVisible) {
        const _fbMsg = turnMessageId
          ? getState().messages.find((m) => m.id === turnMessageId)
          : undefined;
        const _fb = _fbMsg?.feedback || "";
        html += `<div class="assistant-actions turn-actions">`;
        html += `<button class="btn-icon btn-icon--msg assistant-copy-btn" data-tooltip="${t("chat.copy")}">
          ${lucideIcon("copy")}
        </button>`;
        if (turnHasError) {
          const _errMsg = turnMessageId
            ? getState().messages.find((m) => m.id === turnMessageId)
            : undefined;
          const _errSid = _errMsg?.serverId || "";
          if (_errSid) {
            html += `<button class="btn-icon btn-icon--msg msg-delete-error-btn btn-icon--danger" data-message-id="${escapeHtml(_errSid)}" data-tooltip="${t("chat.delete")}">
              ${lucideIcon("trash-2")}
            </button>`;
          }
        }
        if (turnRetry) {
          html += `<button class="btn-icon btn-icon--msg assistant-retry-btn" data-tooltip="${t("chat.retry")}">
            ${lucideIcon("refresh-cw")}
          </button>`;
        }
        html += `<button class="btn-icon btn-icon--msg assistant-feedback-btn assistant-like-btn${_fb === "up" ? " is-active" : ""}" data-rating="up" data-message-id="${escapeHtml(turnMessageId)}" data-tooltip="${t("chat.rateGood")}" aria-label="${t("chat.rateGood")}" aria-pressed="${_fb === "up" ? "true" : "false"}">
          ${lucideIcon("thumbs-up")}
        </button>`;
        html += `<button class="btn-icon btn-icon--msg assistant-feedback-btn assistant-dislike-btn${_fb === "down" ? " is-active" : ""}" data-rating="down" data-message-id="${escapeHtml(turnMessageId)}" data-tooltip="${t("chat.rateBad")}" aria-label="${t("chat.rateBad")}" aria-pressed="${_fb === "down" ? "true" : "false"}">
          ${lucideIcon("thumbs-down")}
        </button>`;
        if (turnBranchSwitcher) {
          try {
            html += _this.renderBranchSwitcher(turnBranchSwitcherGroup);
          } catch (e) {
            reportUiFault("chat-turn", "branch-switcher", e);
          }
        }
        html += `</div>`;
      }
      html += `</div>`;
      turnMid = "";
      turnHasVisible = false;
      turnHasNonCompact = false;
      turnActions = false;
      turnMessageId = "";
      turnHasError = false;
      turnRetry = false;
      turnBranchSwitcher = false;
      turnBranchSwitcherGroup = undefined;
    }

    const inSubAgent = treatAsSubAgent || !!getState().subAgentView || !!(window as any).__parentSessionId;
    for (let i = 0; i < timeline.length; i++) {
      const item = timeline[i];

      if (item.kind === "user" && !inSubAgent) {
        // Only a real user message opens a new round.
        closeTurn.call(_this);
        html += renderItemSafe(item);
      } else if (item.kind === "compact") {
        // Compaction is an in-turn event: keep it inside the owning turn so
        // the continuation after it shares the same header and action row.
        turnHasVisible = true;
        turnMid += renderItemSafe(item);
      } else if (item.kind === "ai_header") {
        // A header opens the assistant section of the current round. Compact
        // strips buffered before it (pre-model compaction) belong to the same
        // turn, so only a preceding standalone block closes here.
        if (turnHasNonCompact) closeTurn.call(_this);
        turnHasVisible = true;
        turnHasNonCompact = true;
        turnMid += renderItemSafe(item);
      } else {
        // thinking / assistant_text / tool / status cards all belong to the current turn
        turnHasNonCompact = true;
        if ((item as any).showBranchSwitcher) {
          turnBranchSwitcher = true;
          turnBranchSwitcherGroup = (item as any).branchSwitcher;
        }
        if ((item as any).showActions) {
          // Every completed turn gets a copy button plus thumbs feedback
          turnActions = true;
          turnMessageId = String((item as any).messageId || turnMessageId);
          // No retry button in sub-agent view
          if (!inSubAgent) {
            // Only show retry on the very last assistant message in the conversation
            if (allMsgs) {
              for (let mi = allMsgs.length - 1; mi >= 0; mi--) {
                if (allMsgs[mi].role === "assistant") {
                  if ((item as any).messageId === allMsgs[mi].id) turnRetry = true;
                  break;
                }
              }
            } else {
              turnRetry = true;
            }
          }
        }
        if (item.kind === "error_card" || (item as any).hasError) {
          // A failed turn still gets the action row even when the backend did
          // not mark it as the transcript tail, so its delete action is
          // always reachable and can remove the broken assistant message.
          turnActions = true;
          turnHasError = true;
          turnMessageId = String((item as any).messageId || turnMessageId);
        }
        // Mirror renderAssistantTextImpl's `empty` condition EXACTLY (it hides
        // any block whose content trims empty, regardless of streaming/error
        // flags — a crashed session restores with isStreaming still true, and
        // that resurrected empty block must not arm the actions row).
        const invisible = item.kind === "assistant_text"
          && !item.content.trim();
        if (!invisible) turnHasVisible = true;
        turnMid += renderItemSafe(item);
      }
    }
    closeTurn.call(_this);
    return html;
  }

  /**
   * Re-render one tool card in place. A finished tool result only changes
   * that card's own markup (body, error state, info-card source); replacing
   * it avoids rebuilding every earlier turn's markdown and DOM. Returns
   * false when the card or its timeline item cannot be found, so the caller
   * can fall back to a full render.
   */
  /** Replace one tool card's DOM with fresh markup. No scroll handling. */
  function _replaceToolCard(this: Chat, item: Extract<TimelineItem, { kind: "tool" }>): boolean {
    // A multi-task agent card renders one sibling strip per task, all sharing
    // the same data-id. Anchor on the first and drop the rest, or replacing
    // one would leave duplicated siblings behind.
    const existing = Array.from(
      this.ml.querySelectorAll(`[data-id="tc-${item.tc.id}"]`)
    ) as HTMLElement[];
    const el = existing[0];
    if (!el) return false;
    let html = "";
    try {
      html = this.renderItemHTML(item).trim();
    } catch (e) {
      console.warn("[chat] tool item patch failed:", e);
      return false;
    }
    if (!html) return false;
    const tmp = document.createElement("template");
    tmp.innerHTML = html;
    const nodes = Array.from(tmp.content.children) as HTMLElement[];
    if (nodes.length === 0) return false;
    el.replaceWith(...nodes);
    for (const extra of existing.slice(1)) extra.remove();
    for (const node of nodes) {
      createLucideIcons(node);
      runRenderPhase("media", "tool-patch", () => window.__initMediaCards?.(node));
      runRenderPhase("scroll", "tool-patch-pin", () => pinBodyTails(node));
    }
    return true;
  }

  export function patchToolItemImpl(this: Chat, tcId: string): boolean {
    const timeline = flattenTimelineItems(buildTimeline(getState().messages));
    let item: Extract<TimelineItem, { kind: "tool" }> | undefined;
    for (const candidate of timeline) {
      if (candidate.kind === "tool" && candidate.tc.id === tcId) {
        item = candidate;
        break;
      }
    }
    if (!item) return false;
    // Replacing the card changes its height; keep the reader's anchor stable
    // instead of letting the viewport drift under them.
    const container = this.container;
    const prevTop = container.scrollTop;
    const prevHeight = container.scrollHeight;
    if (!_replaceToolCard.call(this, item)) return false;
    if (this.userScrolledUp) {
      const delta = container.scrollHeight - prevHeight;
      if (delta) container.scrollTop = prevTop + delta;
    } else {
      this.autoScroll();
    }
    return true;
  }

  /**
   * Re-render every tool card in place. Used when the tool-UI catalog
   * changes (plugin metadata arriving after boot): cards derive their shape,
   * icon and labels from it, while assistant text does not. This replaces
   * only the cards instead of rebuilding the whole transcript, so the answer
   * text never visually refreshes.
   */
  export function refreshToolCardsImpl(this: Chat): void {
    const timeline = flattenTimelineItems(buildTimeline(getState().messages));
    const container = this.container;
    const prevTop = container.scrollTop;
    const prevHeight = container.scrollHeight;
    let changed = false;
    for (const item of timeline) {
      if (item.kind !== "tool") continue;
      if (_replaceToolCard.call(this, item)) changed = true;
    }
    if (!changed) return;
    if (this.userScrolledUp) {
      const delta = container.scrollHeight - prevHeight;
      if (delta) container.scrollTop = prevTop + delta;
    } else {
      this.autoScroll();
    }
  }

  /**
   * Streaming fast path: the render key only GREW by whole segments — the
   * existing transcript prefix is byte-identical, so only the newly arrived
   * timeline items need DOM nodes. Appending them in place avoids the full
   * innerHTML swap that re-created every icon and replayed every CSS
   * animation on the page each time a tool card or text block appeared.
   * Returns false when the change is structural (unknown/new kind of item,
   * no viable insertion point) and the caller must fullRender instead.
   */
  export function appendTimelineTailImpl(this: Chat, timeline: TimelineItem[], prevCount: number): boolean {
    // Index a freshly created subtree and seed the incremental signatures for
    // the items it represents. The full render does the same for the whole
    // transcript; the tail path must do it for what it just inserted, or
    // `incrementalTextUpdate` looks up stale/absent nodes and the card stays
    // frozen until the next full render.
    const indexNodes = (roots: HTMLElement[]): void => {
      for (const root of roots) {
        if (root.dataset.id) this.itemEls.set(root.dataset.id, root);
        root.querySelectorAll<HTMLElement>("[data-id]").forEach((el) => {
          const id = el.dataset.id;
          if (id) this.itemEls.set(id, el);
        });
      }
    };
    const seedItemSigs = (items: TimelineItem[]): void => {
      const activeThinkingId = this.activeThinkingId(timeline, getState().running);
      for (const item of items) {
        if (item.kind === "thinking") {
          this.incrementalSigs.set(
            item.id,
            `${item.id}|${item.text.length}|${item.id === activeThinkingId ? 1 : 0}|${this.expandedItems.has(item.id) ? 1 : 0}`,
          );
        } else if (item.kind === "tool") {
          const tc = item.tc;
          const subs = tc.subAgentMessages;
          const subSig = subs && subs.length
            ? `${subs.length}:${subs[subs.length - 1]?.content?.length ?? 0}`
            : "0";
          this.incrementalSigs.set(
            item.id,
            `${item.id}|${tc.status}|${(tc.result || "").length}|${tc.isError ? 1 : 0}|${this.expandedItems.has(item.id) ? 1 : 0}|${subSig}|${String(tc.params?.arguments || "").length}`,
          );
        }
      }
    };
    // A growing execution segment keeps the same item count: the next step is
    // absorbed by the tail segment instead of appending a new top-level item.
    // Rebuild just that one node so the step shows up without a full swap.
    if (prevCount === timeline.length && timeline.length > 0) {
      const last = timeline[timeline.length - 1];
      if (!last || last.kind !== "tool_timeline") return false;
      const node = this.ml.querySelector(`.tool-timeline[data-id="${last.id}"]`) as HTMLElement | null;
      const body = node ? (node.querySelector(":scope > .tool-timeline-body") as HTMLElement | null) : null;
      if (!node || !body || body.children.length === last.items.length) return false;
      // A live segment is open; the user is watching the step that just ran.
      if (!last.finished) this.expandedItems.add(last.id);
      const html = this.renderItemHTML(last).trim();
      if (!html) return false;
      const tmp = document.createElement("template");
      tmp.innerHTML = html;
      const fresh = tmp.content.firstElementChild as HTMLElement | null;
      if (!fresh) return false;
      // The replaced node and every card inside it leave the DOM; drop their
      // entries so the fresh subtree is the only owner of those ids.
      const oldIds = Array.from(node.querySelectorAll<HTMLElement>("[data-id]"))
        .map((el) => el.dataset.id)
        .filter((id): id is string => !!id);
      if (node.dataset.id) oldIds.push(node.dataset.id);
      for (const id of oldIds) {
        this.itemEls.delete(id);
        this.incrementalSigs.delete(id);
      }
      node.replaceWith(fresh);
      indexNodes([fresh]);
      seedItemSigs(last.items);
      createLucideIcons(fresh);
      runRenderPhase("media", "chat-append", () => window.__initMediaCards?.(fresh));
      runRenderPhase("scroll", "chat-append-pin", () => pinBodyTails(fresh));
      return true;
    }
    // Only content items that stream mid-turn may be appended; turn
    // boundaries (user bubble, Encre Agent header) and session-level cards
    // start a new turn in the full render. Inserting them into
    // `.turn:last-of-type` would nest them under the previous answer (and the
    // header would look misplaced until the next full render). Rebuild those.
    const appendable = new Set(["thinking", "tool", "assistant_text", "error_card", "warning_card", "inline_success", "inline_cancelled"]);
    for (let i = prevCount; i < timeline.length; i++) {
      if (!appendable.has(timeline[i].kind)) return false;
    }
    const appended: HTMLElement[] = [];
    for (let i = prevCount; i < timeline.length; i++) {
      const item = timeline[i];
      let html = "";
      try {
        html = this.renderItemHTML(item).trim();
      } catch (e) {
        console.warn(`[chat] tail append aborted kind=${item.kind}:`, e);
        return false;
      }
      if (!html) continue;
      const tmp = document.createElement("template");
      tmp.innerHTML = html;
      // A multi-task agent card renders one sibling strip per task. Insert
      // every top-level node, not just the first, or the remaining task cards
      // silently vanish from the tape.
      const nodes = Array.from(tmp.content.children) as HTMLElement[];
      if (nodes.length === 0) continue;
      // Streaming items always belong to the LAST turn in the DOM. The
      // action bar (copy / retry) sits at the very end of a closed turn, so
      // new items must slot in before it.
      const turn = this.ml.querySelector(".turn:last-of-type") as HTMLElement | null;
      if (turn) {
        const actions = turn.querySelector(":scope > .assistant-actions");
        for (const node of nodes) {
          if (actions) turn.insertBefore(node, actions);
          else turn.appendChild(node);
          appended.push(node);
        }
      } else {
        for (const node of nodes) {
          this.ml.appendChild(node);
          appended.push(node);
        }
      }
    }
    // Hydrate only the nodes that were just appended. A document/tape-wide
    // lucide pass replaces every existing icon node, which is O(history) per
    // appended card and can swap an icon out from under a click.
    for (const node of appended) {
      createLucideIcons(node);
      runRenderPhase("media", "chat-append", () => window.__initMediaCards?.(node));
      runRenderPhase("scroll", "chat-append-pin", () => pinBodyTails(node));
    }
    indexNodes(appended);
    seedItemSigs(timeline.slice(prevCount));
    return true;
  }

  /**
   * History fast path: prepend only the newly arrived older timeline head
   * (`timeline.slice(0, boundary)`) in front of the already-painted turns.
   * Existing DOM nodes keep their state (markdown, expanded cards, media
   * playback, scroll); only the new page is rendered, hydrated and indexed.
   * The viewport anchor is preserved by adding the inserted height to
   * scrollTop, which keeps both a scrolled-up reader and a bottom-pinned view
   * visually stable while history grows above.
   */
  export function prependTimelineHistoryImpl(
    this: Chat,
    timeline: TimelineItem[],
    boundary: number,
    allMsgs?: Message[],
  ): boolean {
    const head = timeline.slice(0, boundary);
    if (head.length === 0 || !this.ml) return false;
    const st = getState();
    this.applyAutoExpand(head, isEnabled(st.settings.auto_expand), st.running);
    let html = "";
    try {
      html = buildTimelineHTMLImpl.call(this, head, allMsgs, false, true);
    } catch (e) {
      reportUiFault("render:chat", "build-prepend-html", e);
      return false;
    }
    if (!html.trim()) return false;
    const tmp = document.createElement("template");
    tmp.innerHTML = html;
    const nodes = Array.from(tmp.content.children) as HTMLElement[];
    if (nodes.length === 0) return false;

    const container = this.container;
    const prevHeight = container.scrollHeight;
    const prevTop = container.scrollTop;
    // Full-timeline user ordinals for the existing suffix shift by the number
    // of real user bubbles in the prepended head; update their attributes so
    // actions/scroll markers keep addressing the same (now later) turns.
    const newUserCount = head.reduce((n, item) => n + (item.kind === "user" ? 1 : 0), 0);
    if (newUserCount > 0) {
      this.ml.querySelectorAll<HTMLElement>(".user-item[data-user-idx]").forEach((el) => {
        const cur = Number(el.getAttribute("data-user-idx"));
        if (Number.isFinite(cur)) el.setAttribute("data-user-idx", String(cur + newUserCount));
      });
    }
    const firstExisting = this.ml.firstChild;
    const fragment = document.createDocumentFragment();
    for (const node of nodes) fragment.appendChild(node);
    this.ml.insertBefore(fragment, firstExisting);

    for (const node of nodes) {
      createLucideIcons(node);
      runRenderPhase("media", "chat-prepend", () => window.__initMediaCards?.(node));
      runRenderPhase("scroll", "chat-prepend-pin", () => pinBodyTails(node));
    }
    // Index and seed signatures only for the new head; existing nodes stay.
    const indexRoot = (root: HTMLElement): void => {
      if (root.dataset.id) this.itemEls.set(root.dataset.id, root);
      root.querySelectorAll<HTMLElement>("[data-id]").forEach((el) => {
        const id = el.dataset.id;
        if (id) this.itemEls.set(id, el);
      });
    };
    for (const node of nodes) indexRoot(node);
    const activeThinkingId = this.activeThinkingId(timeline, st.running);
    for (const item of flattenTimelineItems(head)) {
      if (item.kind === "thinking") {
        this.incrementalSigs.set(
          item.id,
          `${item.id}|${item.text.length}|${item.id === activeThinkingId ? 1 : 0}|${this.expandedItems.has(item.id) ? 1 : 0}`,
        );
      } else if (item.kind === "tool") {
        const tc = item.tc;
        const subs = tc.subAgentMessages;
        const subSig = subs && subs.length
          ? `${subs.length}:${subs[subs.length - 1]?.content?.length ?? 0}`
          : "0";
        this.incrementalSigs.set(
          item.id,
          `${item.id}|${tc.status}|${(tc.result || "").length}|${tc.isError ? 1 : 0}|${this.expandedItems.has(item.id) ? 1 : 0}|${subSig}|${String(tc.params?.arguments || "").length}`,
        );
      }
    }
    const delta = container.scrollHeight - prevHeight;
    if (delta) container.scrollTop = prevTop + delta;
    return true;
  }

  let _fullRenderCount = 0;

  /**
   * Stable split boundary for a streaming markdown text: everything before
   * it can no longer change how it renders, so it is parsed once and cached.
   *
   * An open fenced code block makes everything from its opening line unstable
   * (every new line grows the block). Otherwise the last blank line separates
   * the stable block sequence from the growing tail — blank lines end
   * paragraphs/headings/quotes, so rendering the two sides independently
   * produces the same blocks the final full parse produces. Tables are the
   * one structure a blank line does not end, so the boundary walks back while
   * both sides still look like rows of the same table.
   */
  function findStreamingSplit(text: string): number {
    let openFenceStart = -1;
    let fenceChar = "";
    let fenceLen = 0;
    let lineStart = 0;
    const n = text.length;
    while (lineStart < n) {
      let lineEnd = text.indexOf("\n", lineStart);
      if (lineEnd === -1) lineEnd = n;
      const trimmed = text.slice(lineStart, lineEnd).trimStart();
      const m = /^(`{3,}|~{3,})/.exec(trimmed);
      if (m) {
        const ch = m[1][0];
        if (openFenceStart < 0) {
          openFenceStart = lineStart;
          fenceChar = ch;
          fenceLen = m[1].length;
        } else if (ch === fenceChar && m[1].length >= fenceLen) {
          openFenceStart = -1;
        }
      }
      lineStart = lineEnd + 1;
    }
    if (openFenceStart >= 0) return openFenceStart;
    const blank = text.lastIndexOf("\n\n");
    if (blank < 0) return 0;
    let split = blank + 2;
    for (let tries = 0; tries < 3; tries++) {
      const tail = text.slice(split);
      const nl = tail.indexOf("\n");
      const firstLine = tail.slice(0, nl === -1 ? tail.length : nl);
      const prefix = text.slice(0, split);
      const prefixNl = prefix.lastIndexOf("\n", prefix.length - 3);
      const lastLine = prefix.slice(prefixNl + 1, prefix.length - 2);
      if (firstLine.trimStart().startsWith("|") && lastLine.includes("|")) {
        const prev = text.lastIndexOf("\n\n", split - 3);
        if (prev < 0) break;
        split = prev + 2;
      } else {
        break;
      }
    }
    return split;
  }

  /**
   * Incremental streaming markdown: the stable prefix is cached block-by-block
   * and each tick parses only the unstable tail.
   *
   * Re-parsing the whole growing answer every tick is what produced the
   * long-task storms on long answers (tens of ms per tick at a 90ms cadence —
   * a saturated main thread for the entire run). With the split cache a
   * typical tick parses a paragraph or less; the expensive full parse happens
   * exactly once, when the turn ends and the final render runs.
   */
  function renderStreamingMarkdownImpl(this: Chat, itemId: string, text: string): string {
    const started = performance.now();
    if (itemId !== this._streamMdItem || !text.startsWith(this._streamMdText)) {
      // Different block, or the content was rewritten (rollback/edit).
      this._streamMdItem = itemId;
      this._streamMdText = "";
      this._streamMdPrefixLen = 0;
      this._streamMdPrefixHtml = "";
    }
    const split = findStreamingSplit(text);
    if (split < this._streamMdPrefixLen) {
      this._streamMdPrefixLen = 0;
      this._streamMdPrefixHtml = "";
    }
    if (split > this._streamMdPrefixLen) {
      const segment = text.slice(this._streamMdPrefixLen, split);
      if (segment.trim()) this._streamMdPrefixHtml += renderMarkdown(segment);
      this._streamMdPrefixLen = split;
    }
    const tail = text.slice(split);
    const html = this._streamMdPrefixHtml + (tail.trim() ? renderMarkdown(tail) : "");
    this._streamMdText = text;
    this._streamMdParseMs = performance.now() - started;
    return html;
  }

  export function fullRenderImpl(this: Chat, timeline: TimelineItem[], allMsgs?: Message[]): void {
    const _renderStarted = performance.now();
    const st = getState();
    const autoExpand = isEnabled(st.settings.auto_expand);

    // Auto-expand based on setting (unless user manually collapsed).
    // During streaming, thinking is always expanded so the user sees the
    // reasoning process in real time. After streaming, follow the setting.
    // Delegated to the shared applyAutoExpand pass so fullRender, the
    // streaming incremental path and the automation detail never drift.
    const isRunning = st.running;
    this.applyAutoExpand(timeline, autoExpand, isRunning);

    // Reuse the shared turn-builder so fullRender and renderSubAgentInto
    // (and the automation detail) produce byte-identical markup.
    let html: string;
    try {
      html = buildTimelineHTMLImpl.call(this, timeline, allMsgs, false);
    } catch (e) {
      // Keep the previous frame on screen: a half-built transcript swap is
      // worse than a one-frame-stale one, and the fault is attributed.
      reportUiFault("render:chat", "build-html", e);
      return;
    }

    // Capture the scroll snapshot BEFORE innerHTML resets, then restore
    // the visual anchor AFTER. Without this, a full re-render during
    // streaming collapses the user's scroll position and makes the
    // chat feel like it is "always rendering", preventing them from
    // scrolling up to inspect earlier turns.
    const container = this.container;
    // A session switch is a fresh navigation: the stale userScrolledUp flag
    // from the outgoing session (or from scroll events fired while the
    // DOM was being swapped) must not preserve a stale scroll offset — the
    // user expects to land on the last turn of the newly opened session.
    // The same applies to rollback / branch switches (one-shot flag): the
    // conversation just got truncated, so preserving the pre-rollback
    // scroll offset would leave the view stranded above the new bottom.
    const sessionChanged = this._lastRenderedSessionId !== st.sessionId;
    this._lastRenderedSessionId = st.sessionId;
    // Per-view scroll memory: before swapping the DOM, keep the outgoing
    // view's real offset so navigating back (sub-agent → parent) can restore
    // it instead of pinning to the bottom.
    const viewKey = viewScrollKey(st);
    const prevViewKey = this._lastRenderedViewKey;
    if (prevViewKey && prevViewKey !== viewKey && !sessionChanged) {
      this._viewScrollTops.set(prevViewKey, container.scrollTop);
    }
    this._lastRenderedViewKey = viewKey;
    const pendingRestore = this._pendingScrollRestore;
    let restoreTop: number | null = null;
    if (pendingRestore && pendingRestore.key === viewKey) {
      restoreTop = pendingRestore.top;
      this._pendingScrollRestore = null;
    } else if (sessionChanged && pendingRestore) {
      this._pendingScrollRestore = null;
    }
    // Entering a sub-agent view starts at its tail; returning to a saved view
    // keeps that view's own offset and must not be force-pinned.
    const viewChanged = !!prevViewKey && prevViewKey !== viewKey;
    // Leaving a view (or switching sessions) invalidates any pin loop still
    // running from the outgoing render.
    if (viewChanged || sessionChanged) this._pinToken = (this._pinToken || 0) + 1;
    const forcePin = sessionChanged || this._forcePinNextRender || (viewChanged && restoreTop === null);
    this._forcePinNextRender = false;
    // Fresh navigation: clear real-user scroll intent so the streaming
    // follow is armed again on the new transcript.
    if (forcePin) { this.userScrolledUp = false; this.userScrolledAway = false; }
    const wasScrolledUp = this.userScrolledUp && !forcePin;
    const prevScrollTop = container.scrollTop;
    const prevScrollHeight = container.scrollHeight;
    const _vs = saveVideoPlayback(this.ml);
    runRenderPhase("chat", "swap-media-stop", () => window.__stopAllMedia?.());
    this.ml.innerHTML = html;
    // Index the freshly built nodes once so the per-frame incremental pass
    // never has to querySelector the whole transcript for every item.
    runRenderPhase("chat", "item-index", () => {
      this.itemEls.clear();
      this.ml.querySelectorAll<HTMLElement>("[data-id]").forEach((el) => {
        const id = el.dataset.id;
        if (id) this.itemEls.set(id, el);
      });
    });
    // The rebuild already reflects current state, so seed the incremental
    // signature cache from what we just painted instead of clearing it. A
    // clear() made the next incremental pass treat every item as stale: it
    // re-queried every card in the DOM and re-wrote every tool result body,
    // which on a resumed 434-message transcript spent ~3s on the main thread
    // right after paint (the "data filling is slow" freeze). Only items whose
    // state actually changes after this point miss the cache and get patched.
    runRenderPhase("chat", "seed-incremental-sigs", () => {
      const seedThinkingActive = this.activeThinkingId(timeline, isRunning);
      for (const it of flattenTimelineItems(timeline)) {
        if (it.kind === "thinking") {
          this.incrementalSigs.set(
            it.id,
            `${it.id}|${it.text.length}|${it.id === seedThinkingActive ? 1 : 0}|${this.expandedItems.has(it.id) ? 1 : 0}`,
          );
        } else if (it.kind === "tool") {
          const tc = it.tc;
          const subs = tc.subAgentMessages;
          const subSig = subs && subs.length
            ? `${subs.length}:${subs[subs.length - 1]?.content?.length ?? 0}`
            : "0";
          this.incrementalSigs.set(
            it.id,
            `${it.id}|${tc.status}|${(tc.result || "").length}|${tc.isError ? 1 : 0}|${this.expandedItems.has(it.id) ? 1 : 0}|${subSig}|${String(tc.params?.arguments || "").length}`,
          );
        }
      }
    });
    // Post-swap decoration is individually bounded: one broken image/video/
    // icon must not leave the transcript without scroll restoration.
    runRenderPhase("chat", "icons", () => createLucideIcons(this.ml));
    runRenderPhase("chat", "media-init", () => window.__initMediaCards?.(this.ml));
    runRenderPhase("chat", "video-restore", () => restoreVideoPlayback(_vs, this.ml));
    // The innerHTML rebuild dropped the status bar node — put it back so the
    // running turn's status line stays pinned under the latest output.
    runRenderPhase("chat", "status-bar-mount", () => this.mountStatusBar());
    // Rebuilt bodies come back at scrollTop 0; re-pin each one to its newest
    // line so an expanded card never flashes its first lines before tailing.
    runRenderPhase("chat", "body-pin", () => pinBodyTails(this.ml));

    runRenderPhase("chat", "scroll-restore", () => {
      if (restoreTop !== null) {
        // Returning from a sub-agent: land on the parent view's saved offset.
        const maxTop = Math.max(0, container.scrollHeight - container.clientHeight);
        const top = Math.min(Math.max(0, restoreTop), maxTop);
        container.scrollTop = top;
        const dist = container.scrollHeight - top - container.clientHeight;
        this.userScrolledUp = dist > 8;
        this.userScrolledAway = dist > 8;
      } else if (wasScrolledUp) {
        // Preserve the user's visual position: when new content is appended
        // below, the previous bottom offset should still point at the same
        // pixel anchor in the re-rendered DOM.
        const newScrollHeight = container.scrollHeight;
        const delta = newScrollHeight - prevScrollHeight;
        container.scrollTop = prevScrollTop + delta;
        // Refresh the "scrolled up" flag — if the delta restored the user
        // to the bottom, treat them as pinned again.
        const dist = newScrollHeight - container.scrollTop - container.clientHeight;
        this.userScrolledUp = dist > 8;
      } else {
        // New render: always pin to the bottom so the latest message is
        // visible. This covers both streaming and static sessions -- when
        // the user opens a session, we want to land on the last turn,
        // not the middle of the history. Session switches and rollbacks
        // force the pin so the stale flag cannot block it.
        this.scrollToBottomAfterMedia(forcePin);
      }
    });
    runRenderPhase("chat", "scroll-indicator", () => updateScrollIndicatorImpl.call(this));
    runRenderPhase("chat", "scroll-button", () => this.syncScrollButton());
    // The scroll anchor above must measure layout before anything transforms
    // the tape, so the enter motion is replayed last: switching sessions
    // fades and settles onto the new transcript instead of snapping to it.
    const _renderMs = performance.now() - _renderStarted;
    if (_renderMs >= 60 || _fullRenderCount < 3) {
      _fullRenderCount++;
      console.log(
        `[perf] fullRender ${Math.round(_renderMs)}ms items=${timeline.length} deferred=${!!this.deferMarkdown}`,
      );
    }
    if (sessionChanged) playEnterAnim(this.ml);
  }

  /** Keeps the scroll indicator in sync with the current user-turn set.
   *
   *  The signature is allocation-free (turn count + total user text
   *  length), so it is safe to compute every render frame. The tick texts
   *  themselves are only materialised when the signature actually changes,
   *  which was not the case before: a full `filter` + `map` + `join` of
   *  every user message's content ran per frame, copying the whole
   *  conversation's prompt text into one string just to detect a change.
   */
  export function updateScrollIndicatorImpl(this: Chat): void {
    const msgs = getState().messages;
    let turns = 0;
    let total = 0;
    for (let i = 0; i < msgs.length; i++) {
      if (msgs[i].role === "user") {
        turns++;
        total += msgs[i].content.length;
      }
    }
    const sig = `${turns}:${total}`;
    if (sig === this._scrollSig) {
      this.scrollIndicator.update();
      return;
    }
    this._scrollSig = sig;
    const texts: string[] = [];
    for (let i = 0; i < msgs.length; i++) {
      if (msgs[i].role === "user") texts.push(msgs[i].content);
    }
    this.scrollIndicator.update(turns, texts);
  }

  /**
   * Flatten execution segments for the passes that address one card at a
   * time. Segments are a display wrapper; their thinking/tool children are
   * still individual cards with their own ids in the DOM.
   */
  function flattenTimelineItems(timeline: TimelineItem[]): TimelineItem[] {
    const out: TimelineItem[] = [];
    for (const item of timeline) {
      if (item.kind === "tool_timeline") out.push(...item.items);
      else out.push(item);
    }
    return out;
  }

  export function incrementalTextUpdateImpl(this: Chat, timeline: TimelineItem[]): void {
    // Execution steps live inside `tool_timeline` wrappers now. The incremental
    // passes below address each card by its own `data-id`, so they walk the
    // flattened list: a card must stream and patch whether or not its segment
    // is expanded (a collapsed segment still has its nodes in the DOM).
    const flat = flattenTimelineItems(timeline);
    // Find the last assistant message block in timeline.  This anchor is
    // only needed for the assistant-text delta updates below; the thinking,
    // tool, and workflow updates must still run during the pre-text thinking
    // phase (i.e. when only `thinking_delta` events have arrived so far) so
    // the user sees the reasoning stream in real time instead of having the
    // card freeze on the first delta and then jump to the full text when
    // the first text_delta triggers a fullRender.
    let lastAssistantIndex = -1;
    for (let i = timeline.length - 1; i >= 0; i--) {
      if (timeline[i].kind === "assistant_text") {
        lastAssistantIndex = i;
        break;
      }
    }

    if (lastAssistantIndex >= 0) {
      const assistantItem = timeline[lastAssistantIndex] as Extract<TimelineItem, { kind: "assistant_text" }>;

      // Detect new assistant message round — reset userCollapsedItems
      const currentAssistantMsgId = assistantItem.id;
      if (currentAssistantMsgId !== this.lastAssistantMsgId) {
        this.lastAssistantMsgId = currentAssistantMsgId;
      }
    }

    // Update thinking text if present.  This runs on every render frame
    // (including frames where only a thinking_delta arrived) so the thought
    // card streams in real time just like the assistant text card.
    const activeThinkingId = this.activeThinkingId(timeline, getState().running);
    for (const item of flat) {
      if (item.kind === "thinking") {
        // Unchanged reasoning blocks must not cost a DOM query per frame.
        const sig = `${item.id}|${item.text.length}|${item.id === activeThinkingId ? 1 : 0}|${this.expandedItems.has(item.id) ? 1 : 0}`;
        if (this.incrementalSigs.get(item.id) === sig) continue;
        this.incrementalSigs.set(item.id, sig);
        const el = this.itemEls.get(item.id) ?? null;
        if (el) {
          const bodyEl = el.querySelector(".thought-body") as HTMLElement | null;
          if (bodyEl && bodyEl.textContent !== item.text) {
            bodyEl.textContent = item.text;
            // The thought grows past its window one token at a time; keep the
            // visible slice on the newest line instead of leaving it parked at
            // the top of the very first tokens.
            pinBodyTail(bodyEl);
          }
          // Auto-expand thinking: while the model is ACTIVELY thinking (this is
          // the last content it has produced) always expand unless the user
          // manually collapsed it. Once thinking finishes, follow the
          // auto-expand setting. User manual toggle is respected via
          // userCollapsedItems/userExpandedItems.
          const shouldExpand = isEnabled(getState().settings.auto_expand);
          const thinkingActive = item.id === activeThinkingId;
          const wantExpanded = this.computeExpanded("thinking", item.id, shouldExpand, thinkingActive);
          const isExpanded = el.classList.contains("expanded");
          if (wantExpanded && !isExpanded) {
            el.classList.add("expanded");
            this.expandedItems.add(item.id);
            if (bodyEl) pinBodyTail(bodyEl);
          } else if (!wantExpanded && isExpanded) {
            el.classList.remove("expanded");
            this.expandedItems.delete(item.id);
          }
        }
      }
    }

    // Update tool items incrementally. Covers: streaming params (summary
    // text), status transitions (spinner show/hide), result body, file
    // card diff badge / view button, and agent card preview.
    for (const toolItem of flat) {
      if (toolItem.kind !== "tool") continue;
      // Cheap signature covering everything this pass writes: status, result
      // growth, error state, expansion, streamed arguments and sub-agent
      // progress. Unchanged cards skip the DOM sweep entirely.
      const tcState = toolItem.tc;
      const subs = tcState.subAgentMessages;
      const subSig = subs && subs.length
        ? `${subs.length}:${subs[subs.length - 1]?.content?.length ?? 0}`
        : "0";
      const sig = `${toolItem.id}|${tcState.status}|${(tcState.result || "").length}|${tcState.isError ? 1 : 0}|${this.expandedItems.has(toolItem.id) ? 1 : 0}|${subSig}|${String(tcState.params?.arguments || "").length}`;
      if (this.incrementalSigs.get(toolItem.id) === sig) continue;
      this.incrementalSigs.set(toolItem.id, sig);
      // timeline item id is already `tc-${tc.id}`; do NOT prefix again
      // (a double prefix would emit `data-id="tc-tc-..."`, which never matches).
      const el = this.itemEls.get(toolItem.id) ?? null;
      if (!el) continue;

      // Keep the card's execution state current for icon/stop-button styling.
      el.setAttribute("data-tool-state", tcState.status);

      // 1) Stop button (terminal tools) — toggle visibility on status change.
      const strip = el.querySelector(".strip") as HTMLElement | null;
      if (strip) {
        const btn = strip.querySelector(".strip-stop-btn");
        if (btn) {
          const wantRunning = toolItem.tc.status === "running" && metaFor(toolItem.tc.name).body === "terminal";
          btn.setAttribute("data-running", wantRunning ? "true" : "false");
        }
      }

      // 2) Summary text (strip-summary) — pick the right summary function
      //    per layout (inline vs expandable).
      const summaryEl = el.querySelector(".strip-summary") as HTMLElement | null;
      if (summaryEl) {
        const isExpandable = el.classList.contains("strip-item") || el.classList.contains("terminal-card");
        const newSummary = isExpandable ? getToolSummary(toolItem.tc) : getToolInlineSummary(toolItem.tc);
        const link = isExpandable ? "" : toolFileLinkTarget(toolItem.tc);
        const wantLink = !!link && !!newSummary;
        const currentLink = el.getAttribute("data-file-path") || "";
        if (summaryEl.textContent !== newSummary || currentLink !== (wantLink ? link : "")) {
          if (wantLink) {
            summaryEl.innerHTML = `<a class="tool-file-link" href="${escapeHtml(link)}" title="${escapeHtml(link)}">${escapeHtml(newSummary)}</a>`;
            el.setAttribute("data-file-path", link);
            el.classList.add("tool-item--file-link");
          } else {
            summaryEl.textContent = newSummary;
            el.removeAttribute("data-file-path");
            el.classList.remove("tool-item--file-link");
          }
        }
      }

      // 3) Result body slot (expandable strip + terminal card). Filled here
      //    both when tc.result first arrives (tool_result patches the card, and
      //    streamed progress appends) because result presence is not part of
      //    the render key.
      const bodySlot = el.querySelector(":scope > .strip-body-slot, :scope > .terminal-body-slot") as HTMLElement | null;
      if (bodySlot) {
        const hasBody = !!toolItem.tc.result;
        const cur = bodySlot.getAttribute("data-has-body") === "1";
        // Streamed progress keeps appending to tc.result without a structural
        // key change; compare lengths so the body follows the output instead
        // of freezing on its first chunk.
        const resultLen = String((toolItem.tc.result || "").length);
        const curLen = bodySlot.getAttribute("data-result-len") || "";
        if (hasBody !== cur || (hasBody && resultLen !== curLen)) {
          // While the call is still running the result grows with every
          // progress chunk, and each rebuild re-serialises the WHOLE result
          // (escape/markdown/diff parse). On a long output that is O(n^2) over
          // the run and is what made streaming tool cards hitch. Throttle the
          // live body and always paint the final result once the call ends.
          const runningTool = tcState.status === "running";
          const nowMs = performance.now();
          const lastAt = this.toolBodyAt.get(toolItem.id) ?? 0;
          const throttled = hasBody && runningTool && cur && nowMs - lastAt < 150;
          if (!throttled) {
            if (hasBody) this.toolBodyAt.set(toolItem.id, nowMs);
            bodySlot.setAttribute("data-has-body", hasBody ? "1" : "0");
            bodySlot.setAttribute("data-result-len", resultLen);
            if (hasBody) {
              bodySlot.innerHTML = `<div class="${el.classList.contains("terminal-card") ? "terminal-body" : "strip-body"} tail-follow">${getToolBodyText(toolItem.tc)}</div>`;
              // A result arriving fills the body for the first time; land on its
              // tail so a long output reads from its last line, like the run that
              // produced it.
              pinBodyTails(bodySlot);
            } else {
              bodySlot.innerHTML = "";
            }
          }
        }
      }

      // 4) Auto-expand based on setting (unless user manually collapsed).
      //    Applies to all expandable tool cards. Mirrors the thinking-strip
      //    handling above so toggling auto_expand takes effect on already-
      //    rendered tool cards without a full re-render.
      const shouldExpandTool = isEnabled(getState().settings.auto_expand);
      const wantExpandedTool = this.computeExpanded("tool", toolItem.id, shouldExpandTool, false);
      const isExpandedTool = el.classList.contains("expanded");
      if (wantExpandedTool && !isExpandedTool) {
        el.classList.add("expanded");
        this.expandedItems.add(toolItem.id);
      } else if (!wantExpandedTool && isExpandedTool) {
        el.classList.remove("expanded");
        this.expandedItems.delete(toolItem.id);
      }
      
    }

    // Update assistant text content.
    // The whole accumulated answer is re-parsed (and every fenced block
    // re-highlighted) here, so while streaming this is rate-limited instead of
    // running on every animation frame. The final markdown is written by the
    // full render that runs when the turn ends.
    if (lastAssistantIndex >= 0) {
      const assistantItem = timeline[lastAssistantIndex] as Extract<TimelineItem, { kind: "assistant_text" }>;
      const newText = assistantItem.content;
      const el = this.ml.querySelector(`[data-id="${assistantItem.id}"]`) as HTMLElement | null;
      if (!el) {
        // DOM and state are out of sync (e.g. the assistant message was
        // created for a tool call before any text segment existed). Force a
        // full render so the produced content actually appears.
        // Guard against re-entrancy: if we're already inside a renderForce
        // (which is what got us here), don't recurse infinitely.
        if (!this._inRenderForce) {
          this.renderForce();
        }
        return;
      }
      if (newText.trim().length > 0) {
        const contentEl = el.querySelector(".msg-text") as HTMLElement | null;
        if (contentEl) {
          const running = getState().running;
          const sameItem = this._streamMarkdownId === assistantItem.id;
          if (!sameItem || newText !== this._streamMarkdownText) {
            const now = performance.now();
            // markdown-it re-parses the entire message and highlight.js
            // re-highlights every fenced block, so an unchecked cadence
            // starves the WebSocket reader. The interval adapts to what the
            // last incremental parse actually cost (an open fence is slower
            // still because partial code re-highlights yield no stable
            // cache), targeting a ~25% duty cycle instead of a fixed 90ms
            // that a 50ms parse turns into a saturated thread.
            const fenceCount = (newText.match(/```/g) || []).length;
            const base = fenceCount % 2 === 1 ? 160 : 90;
            const interval = Math.min(400, Math.max(base, this._streamMdParseMs * 4));
            // While the user has scrolled up to read history, the streaming
            // block is offscreen: skip the parse so scrolling stays smooth.
            const offscreen = running && this.userScrolledUp;
            if (!offscreen && (!running || !sameItem || now - this._streamMarkdownAt >= interval)) {
              let newHtml: string;
              let usedRawFallback = false;
              try {
                newHtml = renderStreamingMarkdownImpl.call(this, assistantItem.id, newText);
              } catch (e) {
                // One malformed markdown block must not abort the frame: fall
                // back to escaped text for this tick (the final full parse at
                // turn end still produces the real markup) and keep streaming.
                reportUiFault("render:stream", "markdown", e);
                newHtml = escapeHtml(newText);
                usedRawFallback = true;
                // A partial parse that threw must not leave its half-built
                // prefix in the split cache: reset so the next tick rebuilds
                // cleanly from scratch instead of reusing a broken prefix.
                this._streamMdItem = "";
                this._streamMdText = "";
                this._streamMdPrefixLen = 0;
                this._streamMdPrefixHtml = "";
              }
              // Compare against the cached string, not innerHTML: reading
              // innerHTML serialises the whole subtree on every frame.
              if (!sameItem || newHtml !== this._streamMarkdownHtml) {
                // The raw-text class belongs ONLY to the escaped fallback of
                // this tick. A successful markdown render must clear it --
                // previously an inverted check left it stuck forever after a
                // single failed tick, so the live answer kept showing literal
                // `##` headings for the rest of the stream.
                contentEl.classList.toggle("msg-text--raw", usedRawFallback);
                contentEl.innerHTML = newHtml;
                // First real token for this block: it was painted hidden by
                // renderAssistantTextImpl because the message existed before
                // its content did. Put it back into layout only when this
                // write actually carries content — an empty write (whitespace
                // delta) must keep the hidden wrapper hidden.
                if (newHtml.trim() && el.hasAttribute("data-empty")) {
                  el.removeAttribute("data-empty");
                  el.style.removeProperty("display");
                }
                // Re-hydrate the code-block copy icons this write replaced
                // (scoped to this block only -- a document-wide pass would
                // churn every icon in the app on every stream tick).
                if (newHtml.includes("data-lucide=")) {
                  runRenderPhase("stream", "icons", () => createLucideIcons(contentEl));
                }
              }
              this._streamMarkdownId = assistantItem.id;
              this._streamMarkdownText = newText;
              this._streamMarkdownHtml = newHtml;
              this._streamMarkdownAt = now;
            }
          }
        }
      }
    }

    // Trailing scroll/UI phases always run, even if a markdown write above
    // failed: each is its own isolated step inside the stream branch.
    runRenderPhase("stream", "autoscroll", () => this.autoScroll());
    runRenderPhase("stream", "scroll-indicator", () => updateScrollIndicatorImpl.call(this));
    runRenderPhase("stream", "scroll-button", () => this.syncScrollButton());
    runRenderPhase("stream", "status-bar", () => this.syncStatusBarPosition());
  }

