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
 * Event delegation, action menus and scroll/status helpers for the Chat view.
 *
 * Each helper was extracted from the `Chat` class and is invoked with
 * `impl.call(this, ...)` from a thin class delegate, so `this` still refers
 * to the owning `Chat` instance and every private member stays reachable.
 */

// @ts-nocheck -- helpers relocated from the Chat class; called via
// `XImpl.call(this, ...)` so the instance context is preserved.

import type { Message, ToolCallState, BranchMeta } from "../core/types.js";
import { getState, showToast, removeBranchMessages, startAssistantMessage, setSessionState, truncateToUserMessage, rememberRollbackEditTarget, restoreInputModeChip, restoreInputCommandChip, openRoutedLink, isNoticeMode, realUserMessages, viewScrollKey } from "../core/state.js";
import { restoreComposerWithChips } from "../features/files.js";
import { send, sendRollback, sendMessageFeedback } from "../core/ws.js";
import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";
import { flashCopyButton } from "./chat_tool_display.js";
import { quoteMessage, quoteAuthorFor } from "../ui/selection-action-bar.js";
import { pickRandomQuote } from "./timeline.js";
import { isFirmianaMode } from "./firmiana_profile.js";
import { pinBodyTails } from "./chat_render_engine.js";
import { handleCodeCopyClick } from "./chat_markdown.js";
import { TransitionHelper } from "../ui/transition-helper.js";
import { hideAnimated, showAnimated } from "../ui/animate.js";

/** Max preview chars shown for a user message in the rollback/delete confirm. */
const MESSAGE_PREVIEW_MAX_CHARS = 60;

/**
 * Builds a compact, single-line preview of a user message's content for the
 * rollback / delete confirmation dialogs, so the user can see exactly which
 * message the action targets (the sidebar already names the session it acts
 * on; message-level actions had no such hint and could hit the wrong turn).
 *
 * The composer chip markers are metadata, not user text, so the whole block
 * is dropped (`<command>`, `<terminal>`, `<mode>`) or the void tag stripped
 * (`<attach .../>`); any remaining markup is removed, whitespace collapsed
 * and the result truncated. Attachment-only messages fall back to file names.
 */
function userMessagePreview(content: string, fileRefs?: { name: string }[]): string {
  let text = (content || "")
    .replace(/<command>[\s\S]*?<\/command>/gi, " ")
    .replace(/<terminal>[\s\S]*?<\/terminal>/gi, " ")
    .replace(/<mode>[\s\S]*?<\/mode>/gi, " ")
    .replace(/<attach\b[^>]*\/?>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!text && fileRefs && fileRefs.length) {
    text = fileRefs.map((f) => f.name).join(", ");
  }
  if (text.length > MESSAGE_PREVIEW_MAX_CHARS) {
    text = `${text.slice(0, MESSAGE_PREVIEW_MAX_CHARS).trimEnd()}…`;
  }
  return text;
}

/**
 * A real, user-visible conversation bubble. Notice records (compact_marker /
 * compact_notice / model_switch), task dividers and system lines are structural
 * and are NOT counted as "messages"; neither is the empty assistant placeholder
 * that `startAssistantMessage()` pushes while a reply is still streaming. These
 * would otherwise inflate the delete/rollback count far past what the user
 * actually sees on screen (the "it says 5 but I only see 1" bug).
 */
function isVisibleTurn(msg: Message): boolean {
  if (msg.role !== "user" && msg.role !== "assistant") return false;
  if (isNoticeMode(msg.mode)) return false;
  if (msg.mode === "task_divider") return false;
  // The streaming placeholder is not a reply yet: empty content, no segments.
  if (msg.role === "assistant" && msg.isStreaming && !msg.content && msg.segments.length === 0) return false;
  return true;
}

/**
 * Number of real conversation bubbles that a delete/rollback of the real user
 * message at the given ordinal will remove, i.e. the target bubble plus every
 * visible reply after it. Ordinals are counted exactly like `buildTimeline`
 * assigns `data-user-idx` (notice modes never consume an ordinal), so this
 * always resolves the same turn the user clicked.
 */
function countVisibleTurnsFromUserOrdinal(messages: readonly Message[], userIdx: number): number {
  let ui = 0;
  for (let i = 0; i < messages.length; i++) {
    const msg = messages[i];
    if (msg.role !== "user" || isNoticeMode(msg.mode)) continue;
    if (ui === userIdx) {
      let count = 0;
      for (let j = i; j < messages.length; j++) {
        if (isVisibleTurn(messages[j])) count++;
      }
      return count;
    }
    ui++;
  }
  return 0;
}

/**
 * Resolves a chat link target to a local filesystem path, or returns null
 * when the target is not a file (web URL, anchor, data URI, ...).
 *
 * Order matters: explicit absolute paths win, then workspace-relative paths,
 * then file:// URLs (written explicitly or produced by the browser resolving
 * a relative anchor against the app's file:// base).
 */
function resolveLocalFileTarget(rawHref: string, resolvedHref: string): string | null {
  const raw = (rawHref || "").trim();
  if (!raw || raw.startsWith("#")) return null;

  // Explicit scheme handling: file:// is local, everything else (http,
  // mailto, data, ...) is not a filesystem target. A single-letter "scheme"
  // like "D:" is a Windows drive, not a scheme.
  const scheme = /^([a-z][a-z0-9+.-]*):/i.exec(raw)?.[1]?.toLowerCase();
  if (scheme && scheme !== "file" && scheme.length > 1) return null;
  if (/^www\./i.test(raw)) return null; // bare "www." link, not a file

  // 1. Absolute local path (Windows drive, UNC share, POSIX absolute).
  if (/^[A-Za-z]:[\\/]/.test(raw) || raw.startsWith("\\\\") || /^\/(?!\/)/.test(raw)) {
    return raw;
  }

  // 2. Workspace-relative path — resolve against the active workspace root
  //    so a model-mentioned "src/foo.ts" lands on the actual file.
  if (!scheme) {
    const ws = (getState().activeWorkspace || "").replace(/[\\/]+$/, "");
    if (ws) {
      let rel = raw.replace(/\\/g, "/");
      try { rel = decodeURIComponent(rel); } catch { /* keep encoded */ }
      rel = rel.replace(/^\.\//, "").replace(/^\/+/, "");
      if (rel) return ws + "/" + rel;
    }
  }

  // 3. Explicit file:// URL (raw or browser-resolved).
  const src = /^file:\/\//i.test(raw) ? raw : (/^file:\/\//i.test(resolvedHref || "") ? resolvedHref : "");
  if (src) {
    let p = src.replace(/^file:\/\/\/?/i, "");
    try { p = decodeURIComponent(p); } catch { /* keep encoded */ }
    p = p.replace(/^\/([A-Za-z]:)/, "$1"); // /D:/... -> D:/...
    if (p.startsWith("//")) p = p.slice(1); // UNC share
    return p || null;
  }
  return null;
}

  export function handleDelegateClickImpl(this: Chat, e: MouseEvent): void {
    const target = e.target as HTMLElement;

    // Stop tool (terminal) — kill the shell only, turn continues.
    const stopBtn = target.closest("[data-tool-stop]") as HTMLElement | null;
    if (stopBtn) {
      e.stopPropagation();
      send({ type: "tool_stop", session_id: getState().sessionId });
      return;
    }

    // "Continue" on an interrupted turn — identical to the user typing the
    // resume prompt and pressing send. The timeline only renders the button
    // while the card is the tail of the transcript.
    const continueBtn = target.closest("[data-turn-continue]") as HTMLElement | null;
    if (continueBtn) {
      e.stopPropagation();
      if (this.onResume) this.onResume();
      return;
    }

    // Expandable strip / terminal card / execution segment toggle (delegated).
    const strip = target.closest(".strip, .terminal-card-header, .tool-timeline-head") as HTMLElement | null;
    if (strip) {
      const item = strip.closest("[data-id]") as HTMLElement | null;
      if (item) {
        const id = item.getAttribute("data-id");
        if (id) {
          this.toggleItem(id, item);
          return;
        }
      }
    }

    // Review card section toggle: clicking a file row expands/collapses
    // that section's body. Uses data-review-toggle on the row.
    const reviewToggle = target.closest("[data-review-toggle]") as HTMLElement | null;
    if (reviewToggle) {
      const tid = reviewToggle.getAttribute("data-review-toggle");
      if (tid) {
        const expanded = this.expandedItems.has(tid);
        if (expanded) {
          this.expandedItems.delete(tid);
          reviewToggle.classList.remove("expanded");
        } else {
          this.expandedItems.add(tid);
          reviewToggle.classList.add("expanded");
        }
        // Scoped to the row that just toggled. A document-wide pass here would
        // replace every icon in the app inside the very click that expanded
        // this section — wiping the section's own state and stealing clicks
        // landing anywhere else on screen.
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: reviewToggle });
        }
        e.stopPropagation();
        return;
      }
    }

    // Link click handling
    const link = target.closest("a");
    if (link) {
      const rawHref = link.getAttribute("href") || "";
      const href = link.href || "";
      // Reference chips carry the kind and the 1-based line they point at.
      const refType = (link.getAttribute("data-ref-type") || "").toLowerCase();
      const lineAttr = link.getAttribute("data-ref-line");
      const parsedLine = lineAttr ? parseInt(lineAttr, 10) : NaN;
      const refLine = Number.isFinite(parsedLine) && parsedLine > 0 ? parsedLine : undefined;
      // Files the model mentioned (absolute / workspace-relative / file://
      // targets) always open in the in-app file viewer — never the Encre Agent Desktop Subwindow (ESD)
      // sub-app or the system browser.
      const localPath = resolveLocalFileTarget(rawHref, href);
      if (localPath) {
        e.preventDefault();
        e.stopPropagation();
        // A directory has nothing to render in the code viewer; reveal it in
        // the OS file manager instead.
        if (refType === "dir") {
          const api = (window as any).electronAPI;
          if (api && typeof api.openFolder === "function") void api.openFolder(localPath);
          return;
        }
        if (this.onOpenFile) this.onOpenFile(localPath, refLine);
        return;
      }
      // Web/mailto URLs go through the shared router
      if (href && /^(https?:\/\/|www\.|mailto:)/i.test(href)) {
        e.preventDefault();
        e.stopPropagation();
        openRoutedLink(href);
        return;
      }
    }

    // Local images inside rendered markdown open in the file viewer too
    const msgImg = target.closest(".msg-text img") as HTMLImageElement | null;
    if (msgImg && msgImg.src && /^file:/i.test(msgImg.src)) {
      e.preventDefault();
      e.stopPropagation();
      let p = msgImg.src.replace(/^file:\/\/\/?/i, "");
      try { p = decodeURIComponent(p); } catch { /* keep encoded */ }
      p = p.replace(/^\/([A-Za-z]:)/, "$1");
      if (p && this.onOpenFile) this.onOpenFile(p);
      return;
    }

    // Fenced code-block copy: the chat transcript renders the SAME markdown
    // `.code-block-wrapper` markup as every other markdown surface, so it
    // uses the one shared copy behaviour (clipboard + flash + toast).
    if (handleCodeCopyClick(e)) return;

    const timeSep = target.closest(".firmiana-time-sep, .ai-time") as HTMLElement | null;
    if (timeSep) {
      // WeChat's divider toggles between the clock and the full date.  Both
      // strings are rendered by the timeline (locale-aware Intl), so the click
      // only swaps the text and never re-formats on the fly.
      const expanded = timeSep.classList.toggle("expanded");
      const full = timeSep.getAttribute("data-full") || "";
      const short = timeSep.getAttribute("data-short") || "";
      timeSep.textContent = expanded ? full : short;
      timeSep.setAttribute("aria-expanded", expanded ? "true" : "false");
      return;
    }

    const replyBtn = target.closest(".msg-reply-btn");
    if (replyBtn) {
      e.stopPropagation();
      // Firmiana's per-bubble action: reuse the selection strip's quote insertion.
      // The text is read from the bubble the button belongs to, so no copy of
      // the message is embedded in the markup.
      const row = replyBtn.closest(".user-item, .assistant-text") as HTMLElement | null;
      const source = row?.querySelector(".user-bubble, .msg-text") as HTMLElement | null;
      quoteMessage(source?.textContent ?? "", quoteAuthorFor(row));
      return;
    }

    const copyBtn = target.closest(".msg-copy-btn");
    if (copyBtn) {
      e.stopPropagation();
      const userItem = copyBtn.closest(".user-item") as HTMLElement | null;
      const idx = userItem ? parseInt(userItem.getAttribute("data-user-idx") ?? "") : NaN;
      const st = getState();
      const userMsgs = realUserMessages(st.messages);
      if (!isNaN(idx) && userMsgs[idx]) {
        navigator.clipboard.writeText(userMsgs[idx].content)
          .then(() => flashCopyButton(copyBtn as HTMLElement))
          .catch(() => showToast(t("chat.copyFailed"), "", "error", "Chat"));
      }
      return;
    }

    const editBtn = target.closest(".msg-rollback-btn");
    if (editBtn) {
      e.stopPropagation();
      const userItem = editBtn.closest(".user-item") as HTMLElement | null;
      const idx = userItem ? parseInt(userItem.getAttribute("data-user-idx") ?? "") : NaN;
      const st = getState();
      // data-user-idx is assigned by buildTimeline AFTER skipping the notice
      // modes (compact_marker / compact_notice / model_switch), so the lookup
      // must skip them too. A bare role === "user" filter counted the notices
      // and resolved one turn EARLIER than the one clicked -- which rolled
      // back the second-to-last turn and pre-filled the composer with the
      // wrong text.
      const userMsgs = realUserMessages(st.messages);
      if (isNaN(idx) || !userMsgs[idx]) return;
      const targetMsg = userMsgs[idx];
      let origContent = targetMsg.content;
      // A message submitted with a command chip and no text is stored as
      // ``<command>name</command>`` — strip it from the restored text and
      // re-render it as a chip instead of raw markup.
      const cmdTagMatch = origContent.match(/^<command>(\w[\w-]*)<\/command>$/s);
      if (origContent.includes("<terminal>") || origContent.includes("<attach ") || origContent.includes("<mode>") || cmdTagMatch) origContent = "";
      // Name the target message in the confirm so the user can verify this is
      // the turn they meant to roll back, and how much the truncation removes.
      const preview = userMessagePreview(targetMsg.content, targetMsg.fileRefs) || t("chat.messageNoText");
      const affected = countVisibleTurnsFromUserOrdinal(st.messages, idx);
      Dialog.confirm(t("chat.rollbackEdit"), t("chat.rollbackEditDesc", { preview, count: affected }), { scope: "session" }).then((confirmed) => {
        if (confirmed) {
          // The dialog was open, so the user may have switched sessions in the
          // meantime. Re-read state and abort unless this is still the session
          // the click happened in -- otherwise the rollback lands in a
          // different conversation.
          const cur = getState();
          if (cur.sessionId !== st.sessionId) return;
          const sid = targetMsg.serverId;
          rememberRollbackEditTarget(targetMsg, idx);
          if (sid && cur.activeBranchId) {
            // session_id is mandatory: the backend binds an omitted one to the
            // connection's LAST session, not to this conversation.
            sendRollback(cur.activeBranchId, sid, cur.sessionId);
          } else {
            // No branch exists yet, so a branch rollback has nothing to roll
            // back against: delete the message outright instead. message_id is
            // the reliable locator -- a frontend-computed index can misalign
            // with the backend's raw list (synthetic loop plumbing, compact
            // markers) and delete the wrong turn.
            send({ type: "delete_message", message_index: idx, message_id: targetMsg.serverId || "", session_id: cur.sessionId });
          }
          // Immediately remove this message and all after from local state.
          // This is optimistic: if the server refuses the request, the error
          // handler in stream.ts re-syncs (resume) and clears the pending-edit
          // marker, so the UI returns to the real backend conversation instead
          // of staying truncated.
          truncateToUserMessage(idx);
          // The conversation just got truncated: pin the re-render to the
          // bottom instead of preserving the pre-rollback scroll offset.
          this.requestPinToBottom();
          this.renderForce();
          // Restore the composer with attachment chips rebuilt at their
          // inline positions (the content carries `<attach n="..." />`
          // placeholders where the chips originally sat).
          const input = document.getElementById("prompt-input") as HTMLElement | null;
          if (input) {
            restoreComposerWithChips(input, origContent, targetMsg.fileRefs);
            input.focus();
          }
          const msgMode = (targetMsg as any).mode;
          if (msgMode) {
            restoreInputModeChip(msgMode);
          }
          // Restore the command chip for ``<command>name</command>`` messages
          // so it renders as a chip, not raw text.
          if (cmdTagMatch) {
            restoreInputCommandChip(cmdTagMatch[1]);
          }
          // (Attachment chips are restored by restoreComposerWithChips above.)
        }
      }).catch((err) => {
        // The confirmation rejected instead of resolving: nothing was sent
        // and nothing was truncated, so the only duty is to keep the
        // rejection from going unhandled. A legitimate rollback in flight
        // keeps its own pending-edit marker.
        console.warn("[chat] rollback confirmation failed", err);
      });
      return;
    }

    const deleteBtn = target.closest(".msg-delete-btn");
    if (deleteBtn) {
      e.stopPropagation();
      const userItem = deleteBtn.closest(".user-item") as HTMLElement | null;
      const idx = userItem ? parseInt(userItem.getAttribute("data-user-idx") ?? "") : NaN;
      const st = getState();
      const userMsgs = realUserMessages(st.messages);
      if (isNaN(idx) || !userMsgs[idx]) return;
      const targetMsg = userMsgs[idx];
      // Name the target message and the affected count so the user can verify
      // exactly what the delete will remove before confirming.
      const preview = userMessagePreview(targetMsg.content, targetMsg.fileRefs) || t("chat.messageNoText");
      const affected = countVisibleTurnsFromUserOrdinal(st.messages, idx);
      Dialog.confirm(t("chat.deleteMessage"), t("chat.deleteMessageDesc", { preview, count: affected }), { scope: "session" }).then((confirmed) => {
        if (!confirmed) return;
        // Re-read after the await: the session may have changed while the
        // dialog was open, and the delete must reach the session that owns
        // the message (an omitted session_id binds to the connection's last
        // session, i.e. a different conversation).
        const cur = getState();
        if (cur.sessionId !== st.sessionId) return;
        send({ type: "delete_message", message_index: idx, message_id: targetMsg.serverId || "", session_id: cur.sessionId });
      });
      return;
    }

    const assistantCopyBtn = target.closest(".assistant-copy-btn");
    if (assistantCopyBtn) {
      e.stopPropagation();
      const turn = assistantCopyBtn.closest(".turn") as HTMLElement | null;
      const assistantItem = turn?.querySelector(".assistant-text") as HTMLElement | null;
      const msgId = assistantItem?.dataset.messageId;
      if (!msgId) return;
      const st = getState();
      const msg = st.messages.find(m => m.id === msgId);
      const btn = assistantCopyBtn as HTMLElement;
      // Markdown is the only copy format — the previous dropdown
      // (plain text vs markdown) was removed by design.
      const text = msg ? msg.content : (assistantItem?.innerText ?? "");
      navigator.clipboard.writeText(text)
        .then(() => flashCopyButton(btn))
        .catch(() => showToast(t("chat.copyFailed"), "", "error", "Chat"));
      return;
    }

    const feedbackBtn = target.closest(".assistant-feedback-btn") as HTMLElement | null;
    if (feedbackBtn) {
      e.stopPropagation();
      const rating: "up" | "down" = feedbackBtn.dataset.rating === "down" ? "down" : "up";
      const turn = feedbackBtn.closest(".turn") as HTMLElement | null;
      const msgId = feedbackBtn.dataset.messageId
        || (turn?.querySelector(".assistant-text") as HTMLElement | null)?.dataset.messageId
        || "";
      if (!msgId) return;
      const st = getState();
      const idx = st.messages.findIndex((m) => m.id === msgId);
      const msg = idx >= 0 ? st.messages[idx] : undefined;
      if (msg && msg.feedback === rating) return;
      if (msg) msg.feedback = rating;
      if (turn) {
        turn.querySelectorAll(".assistant-feedback-btn").forEach((btn) => {
          btn.classList.toggle("is-active", (btn as HTMLElement).dataset.rating === rating);
        });
      }
      let prompt = "";
      for (let i = idx - 1; i >= 0; i--) {
        const prev = st.messages[i];
        if (prev.role === "user" && !isNoticeMode(prev.mode)) {
          prompt = prev.content;
          break;
        }
      }
      const content = msg?.content
        || (turn?.querySelector(".assistant-text .msg-text") as HTMLElement | null)?.textContent
        || "";
      sendMessageFeedback({
        session_id: st.sessionId,
        message_id: msg?.serverId || msgId,
        rating,
        prompt: prompt.slice(0, 8000),
        content: content.slice(0, 8000),
      });
      // The button state is the only feedback; the response frame in stream.ts
      // rolls it back if the ledger write did not happen.
      return;
    }

    const assistantRetryBtn = target.closest(".assistant-retry-btn");
    if (assistantRetryBtn) {
      e.stopPropagation();
      const turn = assistantRetryBtn.closest(".turn") as HTMLElement | null;
      const assistantItem = turn?.querySelector(".assistant-text") as HTMLElement | null;
      const msgId = assistantItem?.dataset.messageId;
      if (!msgId) return;
      // Regenerate runs immediately with the default mode — the detailed /
      // concise dropdown was removed by design.
      this.performRetry(msgId, "normal");
      return;
    }

    const branchPrev = target.closest(".branch-prev");
    if (branchPrev) {
      e.stopPropagation();
      const switcher = branchPrev.closest(".branch-switcher") as HTMLElement;
      if (!switcher) return;
      const ids = switcher.dataset.branchIds?.split(",") || [];
      const idx = parseInt(switcher.dataset.activeIdx || "0");
      const newIdx = idx > 0 ? idx - 1 : ids.length - 1;
      const branchId = ids[newIdx];
      if (branchId && branchId !== getState().activeBranchId) {
        if (typeof (window as any).sendSwitchBranch === "function") {
          (window as any).sendSwitchBranch(branchId);
        }
      }
      return;
    }

    const branchNext = target.closest(".branch-next");
    if (branchNext) {
      e.stopPropagation();
      const switcher = branchNext.closest(".branch-switcher") as HTMLElement;
      if (!switcher) return;
      const ids = switcher.dataset.branchIds?.split(",") || [];
      const idx = parseInt(switcher.dataset.activeIdx || "0");
      const newIdx = idx < ids.length - 1 ? idx + 1 : 0;
      const branchId = ids[newIdx];
      if (branchId && branchId !== getState().activeBranchId) {
        if (typeof (window as any).sendSwitchBranch === "function") {
          (window as any).sendSwitchBranch(branchId);
        }
      }
      return;
    }

    // Spec approve/reject buttons
    const approveBtn = target.closest("[data-spec-approve]") as HTMLElement | null;
    if (approveBtn) {
      e.stopPropagation();
      const sessionId = approveBtn.getAttribute("data-spec-approve") || "";
      send({ type: "spec_approve", session_id: sessionId } as any);
      return;
    }
    const rejectBtn = target.closest("[data-spec-reject]") as HTMLElement | null;
    if (rejectBtn) {
      e.stopPropagation();
      const sessionId = rejectBtn.getAttribute("data-spec-reject") || "";
      const feedback = prompt("Feedback (optional):") || "";
      send({ type: "spec_reject", session_id: sessionId, feedback } as any);
      return;
    }

    // Review file rows: open the artifact in the sidebar markdown tab
    const openMdBtn = target.closest("[data-md-path]") as HTMLElement | null;
    if (openMdBtn) {
      e.stopPropagation();
      const path = openMdBtn.getAttribute("data-md-path") || "";
      if (path) void (window as any).__sessionInner?.openMarkdownPreviewFile?.(path);
      return;
    }

    // Review approve/reject are NOT handled here: the review card binds them
    // inline through `window.__reviewDecision` (see chat.ts), so there is one
    // path instead of a delegate plus an inline handler.
  }

  export function toggleItemImpl(this: Chat, id: string, el: HTMLElement): void {
    // Arm the fold transition for THIS user click only, independent of pointer
    // position. A `:hover` gate loses the transition mid-collapse — the card
    // shrinks out from under the pointer, `:hover` drops, and the rest of the
    // collapse snaps — so expand glided while collapse thunked. Streaming
    // auto-expand/collapse flips the `expanded` class WITHOUT `.anim` and so
    // stays instant (no animation during live output).
    el.classList.add("anim");
    if (this.expandedItems.has(id)) {
      this.expandedItems.delete(id);
      el.classList.remove("expanded");
      this.userCollapsedItems.add(id);
      this.userExpandedItems.delete(id);
    } else {
      this.expandedItems.add(id);
      el.classList.add("expanded");
      this.userCollapsedItems.delete(id);
      this.userExpandedItems.add(id);
      // The class flip reveals a body that was laid out while collapsed, so
      // its scroll window has to be moved to the tail now — nothing else
      // re-renders this card on a manual expand.
      pinBodyTails(el);
    }
    // Retire `.anim` once the fold transition has played so it doesn't linger
    // and animate an unrelated later class flip. `transitionend` may not fire
    // if the card is re-rendered mid-transition, so a timeout backs it up.
    window.setTimeout(() => el.classList.remove("anim"), TransitionHelper.step("--motion-collapse", 320));
  }

  /** Re-generates the assistant reply starting from the preceding user
   *  message, forking the branch with the given retry mode. */
  export function performRetryImpl(this: Chat, msgId: string, mode: string): void {
    const st = getState();
    const assistantIdx = st.messages.findIndex(m => m.id === msgId);
    if (assistantIdx < 0) return;
    // Re-generate from the last REAL user turn before this card: the notice
    // modes (compact_marker / compact_notice / model_switch) ride along as
    // user-role messages but consume no data-user-idx, so they must not be
    // counted here either.
    let userContent = "";
    for (let i = assistantIdx - 1; i >= 0; i--) {
      const m = st.messages[i];
      if (m.role === "user" && !isNoticeMode(m.mode)) {
        userContent = m.content;
        break;
      }
    }
    if (!userContent) return;

    // 0-based among the real user turns, i.e. the same base buildTimeline
    // uses for data-user-idx. The turn found above is the last real one
    // before assistantIdx, so it is index (count - 1) of that prefix.
    const userMsgIdx = realUserMessages(st.messages.slice(0, assistantIdx)).length - 1;

    // Remove old assistant messages after the fork point; the preceding
    // user message stays in place (no duplicate needed).
    const removedIds = new Set<string>();
    for (let i = assistantIdx; i < st.messages.length; i++) {
      removedIds.add(st.messages[i].id);
    }
    removeBranchMessages(removedIds);
    // Create assistant placeholder for new streaming output
    startAssistantMessage();
    setSessionState("running");

    const branchId = st.activeBranchId;
    if (typeof (window as any).sendRetry === "function") {
      (window as any).sendRetry(branchId, userMsgIdx, mode);
    }
  }

  export function autoScrollImpl(this: Chat): void {
    const st = getState();
    if (st.messages.length === 0) return;
    if (st.messages[st.messages.length - 1].role === "user") { this.scrollToBottom(); return; }
    if (!st.running) return;
    // Follow the tail unless the USER actually scrolled away. The old
    // `userScrolledUp` + 120px self-heal here had a dead zone: one content
    // jump (a tool card expanding, a markdown block landing) past 120px put
    // the view permanently above the tail — the follow stopped, the gap grew
    // with every streamed byte, and the transcript read as "a blank band
    // opened in the middle of the chat". `userScrolledAway` is only set by
    // real pointer/wheel input (see the container listeners in chat.ts), so
    // clamp-noise scroll events can never strand the follow.
    if (this.userScrolledAway) return;
    this.scrollToBottom();
  }

  export function toggleWelcomeImpl(this: Chat, show: boolean): void {
    if (show) { showAnimated(this.welcomeScreen); hideAnimated(this.ml); }
    else { hideAnimated(this.welcomeScreen); showAnimated(this.ml); }
  }

  /** Scrolls the message list to the bottom (unless the user scrolled up). */
  export function scrollToBottomImpl(this: Chat): void {
    const c = document.getElementById("chat-container");
    if (c) c.scrollTop = c.scrollHeight;
  }

  /** Scrolls to the bottom and keeps re-pinning until any async media
   *  (images / videos inside the message list) has finished loading.
   *  A plain scrollToBottom() on session entry runs before images resolve,
   *  so the container grows afterwards and leaves unread content below the
   *  fold.  This variant waits for those elements to settle.
   *  Force mode bypasses the userScrolledUp guard: session entry is a fresh
   *  navigation, so a stale "scrolled up" flag from the previous session
   *  (or from scroll events fired mid DOM-swap) must not keep the view
   *  anchored in the middle of the new history. */
  export function scrollToBottomAfterMediaImpl(this: Chat, force = false): void {
    const c = document.getElementById("chat-container");
    if (!c) return;
    // Each pin session owns a generation token. Any later navigation, scroll
    // intent, or new pin invalidates this one so its rAF / observer / timeout
    // callbacks can never write scrollTop after the user has moved on.
    const token = (this._pinToken = (this._pinToken || 0) + 1);
    const alive = () => this._pinToken === token;
    if (force) this.userScrolledAway = false;
    let holdRaf = 0;
    let hold = false;
    let ro: ResizeObserver | null = null;
    let finished = false;
    const atBottom = () => c.scrollHeight - c.scrollTop - c.clientHeight < 120;
    const pin = () => {
      if (finished || !alive()) return;
      if (!force && this.userScrolledUp && !atBottom()) return;
      c.scrollTop = c.scrollHeight;
    };
    pin();
    const stop = (): void => {
      if (finished) return;
      finished = true;
      window.removeEventListener("keydown", interrupt, true);
      if (hold) {
        hold = false;
        cancelAnimationFrame(holdRaf);
      }
      ro?.disconnect();
      ro = null;
    };
    // A user gesture takes over the anchor: invalidate this pin session
    // immediately so no callback or timeout can pull the viewport back.
    const interrupt = (): void => {
      this._pinToken = (this._pinToken || 0) + 1;
      stop();
    };
    if (force) {
      c.addEventListener("wheel", interrupt, { once: true, capture: true, passive: true });
      c.addEventListener("touchstart", interrupt, { once: true, capture: true, passive: true });
      c.addEventListener("pointerdown", interrupt, { once: true, capture: true });
      window.addEventListener("keydown", interrupt, true);
    }
    if (force) {
      let lastHeight = -1;
      let stableFrames = 0;
      const settle = (): void => {
        if (!hold || !alive()) return;
        pin();
        if (c.scrollHeight === lastHeight) stableFrames++;
        else { stableFrames = 0; lastHeight = c.scrollHeight; }
        if (stableFrames < 60) holdRaf = requestAnimationFrame(settle);
        else stop();
      };
      hold = true;
      holdRaf = requestAnimationFrame(settle);
    } else {
      requestAnimationFrame(() => pin());
    }
    const roLocal = new ResizeObserver(() => pin());
    ro = roLocal;
    roLocal.observe(c);
    roLocal.observe(this.ml);
    const media = Array.from(this.ml.querySelectorAll("img, video")).filter(
      (el) => el instanceof HTMLImageElement && !el.complete
        || el instanceof HTMLVideoElement && el.readyState < 2,
    );
    const done = () => {
      pin();
      media.forEach((el) => {
        el.removeEventListener("load", done);
        el.removeEventListener("loadeddata", done);
        el.removeEventListener("error", done);
      });
    };
    if (media.length > 0) {
      media.forEach((el) => {
        el.addEventListener("load", done, { once: true });
        el.addEventListener("loadeddata", done, { once: true });
        el.addEventListener("error", done, { once: true });
      });
    }
    window.setTimeout(() => {
      media.forEach((el) => {
        el.removeEventListener("load", done);
        el.removeEventListener("loadeddata", done);
        el.removeEventListener("error", done);
      });
      pin();
      stop();
    }, 3000);
  }

  /** Keeps the floating scroll-to-bottom button in sync with the real state
   *  of the chat container. The button may only appear when the content
   *  actually overflows the viewport AND the user has scrolled away from
   *  the bottom; when a session is cleared or switched this re-evaluates
   *  the metrics instead of trusting a stale scroll event. */
  export function syncScrollButtonImpl(this: Chat): void {
    const btn = document.getElementById("chat-scroll-bottom-btn");
    if (!btn) return;
    const { scrollTop, scrollHeight, clientHeight } = this.container;
    const scrollable = scrollHeight - clientHeight > 8;
    const dist = scrollHeight - scrollTop - clientHeight;
    this.userScrolledUp = scrollable && dist > 8;
    // Reaching the tail re-arms follow, but a wheel-up gesture that has only
    // moved a few pixels must not be cancelled by the synchronous near-bottom
    // scroll event — otherwise the next stream frame snaps back to bottom.
    const wheelUpGrace = performance.now() - (this._lastWheelUpAt || 0) < 180;
    if (!this.userScrolledUp && dist <= 1 && !wheelUpGrace) this.userScrolledAway = false;
    btn.classList.toggle("hidden", !this.userScrolledUp);
  }

  /** Stable key for one navigable transcript view: the root session, or a
   *  specific sub-agent view inside the currently loaded session. */
  export function viewScrollKeyImpl(st: any): string {
    return viewScrollKey(st);
  }

  /** Remember the current viewport before leaving a view. */
  export function rememberViewScrollImpl(this: Chat): void {
    // Leaving this view invalidates any scroll-pin loop it still owns.
    this._pinToken = (this._pinToken || 0) + 1;
    const st = getState();
    this._viewScrollTops.set(viewScrollKeyImpl(st), this.container.scrollTop);
  }

  /** Schedule the viewport to return to the last saved offset for `key` on
   *  its next render (instead of pinning to the bottom). */
  export function restoreViewScrollImpl(this: Chat, key: string): void {
    this._pinToken = (this._pinToken || 0) + 1;
    const saved = this._viewScrollTops.get(key);
    this._pendingScrollRestore = saved === undefined ? null : { key, top: saved };
  }

  /** Public reset so the view-switch cleanup can hide the button eagerly. */
  export function resetScrollButtonImpl(this: Chat): void {
    this.userScrolledUp = false;
    const btn = document.getElementById("chat-scroll-bottom-btn");
    if (btn) btn.classList.add("hidden");
  }

  /**
   * Keeps the status bar OUT of #message-list on purpose: fullRender rebuilds
   * that list via innerHTML on every structural streaming change, and moving
   * the bar back in after each rebuild restarted its CSS animation (the
   * spinner appeared to stutter).  The bar stays an absolute child of
   * the scroll container and is translated under the latest output by
   * syncStatusBarPosition — same visual spot, but the node (and its running
   * animation) is never touched by list rebuilds.
   */
  export function mountStatusBarImpl(this: Chat): void {
    const bar = this.statusBar;
    if (!bar) return;
    if (bar.parentElement !== this.container) this.container.appendChild(bar);
    if (!this.statusBarRO) {
      this.statusBarRO = new ResizeObserver(() => this.syncStatusBarPosition());
      this.statusBarRO.observe(this.ml);
    }
    this.syncStatusBarPosition();
    this.startStatusBarFollow();
  }

  /** Outermost ancestor inside `root` that hides `lineRect`, or null when the
   *  line is actually painted.
   *
   *  Folded cards keep their full body in the DOM (`.strip-body`,
   *  `.terminal-body`, `.tool-timeline-body` are `height: 0; overflow: hidden`
   *  while collapsed), so a Range over their text still reports a real line
   *  rect — at the position the body WOULD occupy when opened. Trusting that
   *  rect pinned the status bar under an unopened card's expanded footprint,
   *  leaving a tall blank band under the last visible row. The same holds for
   *  content scrolled out of an expanded body's capped viewport. A line counts
   *  only when it intersects every clipping ancestor; returning the outermost
   *  clipped ancestor lets the caller skip that whole subtree in one jump. */
  function clippedOutAncestor(node: Node, root: HTMLElement, lineRect: DOMRect): HTMLElement | null {
    let clipped: HTMLElement | null = null;
    let el = node.parentElement;
    while (el) {
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") return el;
      if (cs.overflowY !== "visible" || cs.overflowX !== "visible") {
        const box = el.getBoundingClientRect();
        const intersects = box.width > 0 && box.height > 0
          && lineRect.bottom > box.top && lineRect.top < box.bottom
          && lineRect.right > box.left && lineRect.left < box.right;
        if (!intersects) clipped = el;
      }
      if (el === root) break;
      el = el.parentElement;
    }
    return clipped;
  }

  /** Viewport-relative bottom of the last non-empty VISIBLE text line inside
   *  `root`, or null when the block paints no text at all (images, cards, a
   *  turn that only holds folded strips whose bodies are clipped away). */
  function lastTextLineBottom(root: HTMLElement): number | null {
    // Walk backwards from the end of the block: the status bar only needs the
    // last painted line, and a streaming block can hold thousands of text
    // nodes. A forward TreeWalker over all of them ran on every follow tick;
    // this is O(depth) in the common case and still bounded to 64 candidates.
    let node: Node | null = root;
    let checked = 0;
    let skipSubtree = false;
    while (node) {
      if (!skipSubtree && node.nodeType === Node.TEXT_NODE) {
        if (node.nodeValue && node.nodeValue.trim()) {
          const range = document.createRange();
          range.selectNodeContents(node);
          const rect = range.getBoundingClientRect();
          if (rect.height || rect.width) {
            const clipped = clippedOutAncestor(node, root, rect);
            if (!clipped) return rect.bottom;
            // Folded body: jump past the whole hidden subtree instead of
            // walking every text node laid out inside it.
            node = clipped;
            skipSubtree = true;
            if (++checked >= 64) return null;
            continue;
          }
        }
        if (++checked >= 64) return null;
      }
      if (!skipSubtree && node.lastChild) {
        node = node.lastChild;
        continue;
      }
      skipSubtree = false;
      while (node && node !== root && !node.previousSibling) node = node.parentNode;
      if (!node || node === root) break;
      node = node.previousSibling;
    }
    return null;
  }

  /** Y, in the scroll container's CONTENT coordinates, of the transcript's
   *  last painted line.
   *
   *  Deliberately not `#message-list.scrollHeight`: the list is `flex: 1`
   *  inside the scroll container, so while a transcript is shorter than the
   *  pane the list is stretched to the full pane height and its scrollHeight
   *  marks the empty tail below the content.  The bar then floated a fixed
   *  distance above the input instead of sitting under the model's last line,
   *  and only snapped into place once the transcript outgrew the pane.
   *
   *  Nor the last block's BOX bottom: `.assistant-text` carries 12px of bottom
   *  padding plus the trailing paragraph's 6px margin, which pushed the line a
   *  plainly visible ~20px below the model's final sentence.  A range over the
   *  last text node measures the LINE, so the status reads as the next line of
   *  the reply.  Falls back to the block box, then to the list content bottom,
   *  for tails that paint no text. */
  function transcriptBottom(ml: HTMLElement, container: HTMLElement): number {
    let last = ml.lastElementChild as HTMLElement | null;
    // Trailing zero-height nodes (hidden action rows) never mark the bottom.
    while (last && last.offsetHeight === 0) {
      last = last.previousElementSibling as HTMLElement | null;
    }
    if (!last) {
      const padBottom = parseFloat(getComputedStyle(ml).paddingBottom) || 0;
      return Math.max(0, ml.scrollHeight - padBottom);
    }
    const lineBottom = lastTextLineBottom(last);
    if (lineBottom !== null) {
      return Math.max(0, lineBottom - container.getBoundingClientRect().top + container.scrollTop);
    }
    // Was `last.offsetTop + last.offsetHeight`. offsetTop resolves against the
    // nearest POSITIONED ancestor, and whenever that chain does not end at the
    // scroll container the fallback lands far below the real content — the bar
    // drifted ~150px under a short transcript and the gap read as "a blank
    // band in the middle of the chat". Viewport rects have no offsetParent
    // chain to get wrong, and this is the same coordinate frame the
    // `lineBottom` path above already uses.
    return Math.max(
      0,
      last.getBoundingClientRect().bottom
        - container.getBoundingClientRect().top + container.scrollTop,
    );
  }

  /** Pins the bar right below the transcript's last rendered line. The
   *  position rides on `transform`, which never restarts CSS animations and
   *  scrolls naturally with the container's content. Styles are only written
   *  when the value actually changed, so the per-frame caller stays cheap. */
  export function syncStatusBarPositionImpl(this: Chat): void {
    const bar = this.statusBar;
    if (!bar || bar.classList.contains("hidden")) return;
    const ml = this.ml;
    const cs = getComputedStyle(ml);
    // One list-gap keeps the bar's rhythm identical to the transcript's own
    // spacing (falls back to 10px if the gap is ever 0 or unparsable).
    const gap = parseFloat(cs.rowGap) || 10;
    const top = transcriptBottom(ml, this.container) + gap;
    const ty = `translateY(${top}px)`;
    if (bar.style.transform !== ty) bar.style.transform = ty;
    // The transcript's text column is the list's CONTENT box (the list carries
    // `padding: 28px 24px 42px`). Spanning the list's BORDER box instead put
    // the status row a full padding-left — 24px — to the left of the assistant
    // name and of every message, so the status line never read as the reply's
    // next line no matter how well its vertical offset was measured.
    const padLeft = parseFloat(cs.paddingLeft) || 0;
    const padRight = parseFloat(cs.paddingRight) || 0;
    const left = `${ml.offsetLeft + padLeft}px`;
    if (bar.style.left !== left) bar.style.left = left;
    const width = `${ml.clientWidth - padLeft - padRight}px`;
    if (bar.style.width !== width) bar.style.width = width;
  }

  /** Re-pins the bar on every frame for as long as it is visible.
   *
   *  The ResizeObserver alone is not enough: it fires when the LIST's box
   *  changes, and with a short transcript the stretched list keeps its height
   *  while the model streams text into the last block — no resize, no
   *  reposition, so the bar lagged behind the incoming text.  A per-frame
   *  measure costs one layout read (no writes unless the value changed) and
   *  makes the bar correct regardless of what moved it: streaming text,
   *  webfonts, KaTeX, lazy media, a resize, a transcript rebuild. */
  export function startStatusBarFollowImpl(this: Chat): void {
    if (this.statusBarRaf) return;
    let lastSync = 0;
    const step = (now: number) => {
      this.statusBarRaf = 0;
      const bar = this.statusBar;
      // Hidden bar (turn finished, session switched) ends the loop.
      if (!bar || bar.classList.contains("hidden")) return;
      // The render pipeline already re-pins on every content tick; this loop
      // only catches layout changes between ticks (media, fonts, resize).
      // ~8 fps is enough for a status line and avoids a forced layout at 60 fps.
      if (now - lastSync >= 120) {
        lastSync = now;
        this.syncStatusBarPosition();
      }
      this.statusBarRaf = requestAnimationFrame(step);
    };
    this.statusBarRaf = requestAnimationFrame(step);
  }

  export function _updateStatusBarImpl(this: Chat, running: boolean): void {
    // Firmiana is a conversation, not a run monitor: the live "brain cells…"
    // line is agent machinery and never belongs in the thread, so the bar is
    // treated as "not running" and hides through the ordinary branch below.
    if (isFirmianaMode()) running = false;
    if (running) {
      this.mountStatusBar();
      if (!this._currentQuote) {
        this._currentQuote = pickRandomQuote();
      }
      const q = this._currentQuote;
      // Rewrite the row only when the quote actually changes: rebuilding it
      // on every render frame would restart the sweep animation and the
      // entrance transition over and over during streaming.
      const want = t(`chat.${q.textKey}`);
      const span = this.statusBar.querySelector(".status-text");
      if (!span || span.textContent !== want) {
        this.statusBar.innerHTML = `<span class="status-text"></span>`;
        this.statusBar.querySelector(".status-text")!.textContent = want;
      }
      if (this.statusBar.classList.contains("hidden")) {
        this.statusBar.classList.remove("hidden");
        this.syncStatusBarPosition();
      }
      this.startStatusBarFollow();
    } else {
      if (this.statusBarRaf) {
        cancelAnimationFrame(this.statusBarRaf);
        this.statusBarRaf = 0;
      }
      this.statusBar.classList.add("hidden");
      this._currentQuote = null;
    }
  }

