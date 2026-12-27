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
 * Per-item HTML renderers for the Chat transcript.
 *
 * Each renderer was extracted from the `Chat` class and is invoked with
 * `impl.call(this, ...)` from a thin class delegate, so `this` still refers
 * to the owning `Chat` instance and every private member stays reachable.
 */

// @ts-nocheck -- renderers relocated from the Chat class; called via
// `XImpl.call(this, ...)` so the instance context is preserved.

import type { Chat } from "./chat.js";
import type { ToolCallState } from "../core/types.js";
import type { TimelineItem, ToolTimelineGroup } from "./timeline.js";
import { getState } from "../core/state.js";
import { reportUiFault } from "../core/ui_boundary.js";
import { renderPluginSlot, PLUGIN_SLOTS } from "../plugin_sdk/slots.js";
import { t } from "../features/i18n.js";
import { findSlashCommand, commandChipLabel } from "../ui/slash-commands.js";
import { findSessionMode, modeChipLabel } from "../ui/session-modes.js";
import { iconButton } from "../ui/icon-button.js";
import { lucideIcon, subagentGlyph, spinnerHtml } from "../ui/primitives.js";
import { chipBodyHtml } from "../ui/chip.js";
import { renderMarkdown, escapeHtml } from "./chat_markdown.js";
import { decodeAttachName } from "../features/files.js";
import { getToolSummary, getToolInlineSummary, getToolBodyText, getAgentName, formatAgentLabel, compactText, isOrchestrationToolCall } from "./chat_tool_display.js";
import { iconFor, labelFor, metaFor, isPluginTool, toolSource, toolIconHtml } from "./tool_meta.js";
import { isFirmianaMode } from "./firmiana_profile.js";
import { renderPluginError } from "./plugin_error_card.js";
import { _fmtTokens, fmtSize, subAgentTaskDividers } from "./timeline.js";

export function renderItemHTMLImpl(this: Chat, item: TimelineItem): string {
    // Isolation boundary: a broken renderer (a plugin-supplied card, malformed
    // timeline data, an i18n miss) must degrade this one item to blank space,
    // never throw out of the timeline loop and blank the whole transcript.
    try {
      switch (item.kind) {
        case "user": return this.renderUserItem(item);
        case "ai_header": return this.renderAIHeader(item);
        case "thinking": return this.renderThinkingStrip(item);
        case "tool": return this.renderToolCall(item);
        case "tool_timeline": return this.renderToolTimeline(item);
        case "assistant_text": return this.renderAssistantText(item);
        case "error_card": return this.renderErrorCard(item);
        case "warning_card": return this.renderWarningCard(item);
        case "compact_starting": return this.renderCompactStartingCard(item);
        case "compact": return this.renderCompactCard(item);
        case "compact_notice": return this.renderCompactNotice(item);
        case "model_switch": return this.renderModelSwitchNotice(item);
        case "retry_notice": return this.renderRetryNotice(item);
        case "system_message": return this.renderSystemMessage(item);
        case "spec_card": return this.renderSpecCard(item);
        case "review_card": return this.renderReviewCard(item);
      }
      return "";
    } catch (e) {
      reportUiFault("chat-item", (item as { id?: string }).id || item.kind, e);
      return "";
    }
  }

  /** Firmiana's per-bubble action row: reply only, revealed on hover. */
  export function firmianaReplyActionImpl(this: Chat): string {
    return `<div class="firmiana-msg-actions"><button class="btn-icon btn-icon--msg msg-reply-btn" data-tooltip="${t("chat.reply")}">${lucideIcon("corner-down-left", "lucide lucide-sm")}</button></div>`;
  }

  export function renderAIHeaderImpl(this: Chat, item: TimelineItem): string {
    // Firmiana has no agent header: a messenger thread does not name the responder
    // above every turn.
    if (isFirmianaMode()) return "";
    const agentName = t("chat.encreAgent");
    const short = item.time;
    const full = (item as { timeFull?: string }).timeFull || short;
    return `<div class="ai-header">
      <span class="ai-name">${agentName}</span>
      <span class="ai-time" data-short="${escapeHtml(short)}" data-full="${escapeHtml(full)}" aria-expanded="false">${escapeHtml(short)}</span>
    </div>`;
  }

  export function renderModeCardImpl(this: Chat, icon: string, label: string, summary?: string): string {
    const iconHtml = icon.startsWith("data:")
      ? `<img src="${icon}" class="chip-icon mode-card-icon">`
      : `${lucideIcon(icon, "lucide chip-icon mode-card-icon")}`;
    return `<span class="mode-chip mode-card">${iconHtml}<span class="mode-card-label">${escapeHtml(label)}</span>${summary ? `<span class="mode-card-summary">· ${escapeHtml(summary)}</span>` : ""}</span>`;
  }

  /**
   * Splits a leading markdown blockquote (the form composer quoting sends)
   * from the message body.  A sent quote then renders with the same card look
   * as the composer preview instead of degrading into a "> …" string, and the
   * replay of a stored session shows exactly the same thing.
   */
  function splitLeadingQuote(content: string): { author: string; quote: string; body: string } | null {
    const lines = content.split("\n");
    const quoted: string[] = [];
    let i = 0;
    while (i < lines.length && /^>\s?/.test(lines[i])) {
      quoted.push(lines[i].replace(/^>\s?/, ""));
      i += 1;
    }
    if (quoted.length === 0) return null;
    while (i < lines.length && lines[i].trim() === "") i += 1;
    const first = quoted[0] || "";
    const sep = first.indexOf("：");
    const author = sep > 0 ? first.slice(0, sep) : "";
    const quote = sep > 0 ? [first.slice(sep + 1), ...quoted.slice(1)].join("\n") : quoted.join("\n");
    return { author, quote, body: lines.slice(i).join("\n") };
  }

  /**
   * WeChat-style time divider: the clock form is shown, the full date/weekday
   * form rides along in `data-full` so a click can swap them in place.  Both
   * strings are formatted by the timeline with the active locale.
   */
  function timeSepHtml(short?: string, full?: string): string {
    if (!short) return "";
    return `<div class="firmiana-time-sep" data-short="${escapeHtml(short)}" data-full="${escapeHtml(full || short)}" aria-expanded="false">${escapeHtml(short)}</div>`;
  }

  export function renderUserItemImpl(this: Chat, item: TimelineItem): string {
    const isSubAgent = !!getState().subAgentView || this._subAgentRender;
    const cmdMatch = item.content.match(/^\/(\w[\w-]*)(?:\s+(.*))?$/s);
    const isTerminal = item.mode?.startsWith("terminal:");
    const modeBadge = item.mode && !isTerminal ? (() => { const c = findSessionMode(item.mode); const icon = c ? (c.icon || "") : (item.mode === "spec" ? "mode-plan" : "mode-goal"); return `<span class="mode-chip" data-mode="${item.mode}">${chipBodyHtml(icon, modeChipLabel(item.mode))}</span>`; })() : "";
    // Inline chips: attachments serialize as `<attach n="…" />` and command /
    // resource chips as `<command>id</command>` at their exact DOM position.
    // Both render back in place in the sent bubble; legacy messages keep the
    // head-card fallback for attachment refs without inline placeholders.
    const inlineChipRe = /<attach\s+n="([^"]*)"(?:\s+c="\d+")?\s*\/>|<command>([^<]+)<\/command>/g;
    const hasInlineAtt = !isSubAgent && (item.content.includes("<attach ") || item.content.includes("<command>"));
    let inlineBody = "";
    let headCards = "";
    if (hasInlineAtt) {
      const refs = [...(item.fileRefs || [])];
      const consumed = new Set<number>();
      const chipFor = (f: { name: string; size: number; icon: string; mime_type?: string }): string => {
        const summary = f.mime_type === "text/x-terminal"
          ? `${f.size} line${f.size !== 1 ? "s" : ""}`
          : f.mime_type === "text/x-directory" ? "folder" : "";
        return this.renderModeCard(f.icon, f.name, summary);
      };
      const commandChipFor = (id: string): string => {
        const cmd = (window as any).__app?.resolveCommandChipMeta?.(id) || findSlashCommand(id);
        const label = cmd ? commandChipLabel(cmd) : id;
        const icon = cmd ? cmd.icon : "wand-2";
        // Same `.command-chip` skin as the composer so sent chips look identical.
        return `<span class="command-chip" data-command="${escapeHtml(id)}">${chipBodyHtml(icon, escapeHtml(label))}</span>`;
      };
      let last = 0;
      let m: RegExpExecArray | null;
      inlineChipRe.lastIndex = 0;
      while ((m = inlineChipRe.exec(item.content)) !== null) {
        inlineBody += escapeHtml(item.content.slice(last, m.index));
        if (m[2]) {
          inlineBody += commandChipFor(m[2]);
        } else {
          const name = decodeAttachName(m[1]);
          const idx = refs.findIndex((r, i) => !consumed.has(i) && r.name === name);
          if (idx >= 0) {
            consumed.add(idx);
            inlineBody += chipFor(refs[idx]);
          } else {
            // Ref unavailable (history restored without fileRefs): render a
            // minimal chip from the placeholder itself so nothing vanishes.
            inlineBody += this.renderModeCard("paperclip", name, "");
          }
        }
        last = m.index + m[0].length;
      }
      inlineBody += escapeHtml(item.content.slice(last));
      headCards = refs.map((f, i) => consumed.has(i) ? "" : chipFor(f)).join("");
    } else {
      headCards = item.fileRefs?.map(f => {
        const summary = f.mime_type === "text/x-terminal"
          ? `${f.size} line${f.size !== 1 ? "s" : ""}`
          : f.mime_type === "text/x-directory" ? "folder" : "";
        return this.renderModeCard(f.icon, f.name, summary);
      }).join("") || "";
    }
    const termCard = isTerminal ? this.renderModeCard("terminal", item.mode!.split(":")[1] || "Terminal", `${item.content.split("\n").length} lines`) : "";
    if (cmdMatch) {
      const cmdName = cmdMatch[1];
      const rest = cmdMatch[2] || "";
      const displayContent = rest ? escapeHtml(rest) : "";
      const cmd = findSlashCommand(cmdName);
      const cmdLabel = cmd ? commandChipLabel(cmd) : cmdName;
      const cmdBadge = `<span class="command-chip" data-command="${escapeHtml(cmdName)}">${chipBodyHtml(cmd ? cmd.icon : "wand-2", escapeHtml(cmdLabel))}</span>`;
      // Mode badge is always first; the slash-command chip follows it.
      const bubble = `<div class="user-bubble">${modeBadge}${cmdBadge}${displayContent}</div>`;
      return `${timeSepHtml(item.timeLabel, (item as { timeFull?: string }).timeFull)}<div class="user-item" data-user-idx="${item.index}">
        ${isFirmianaMode() ? `<div class="firmiana-msg-row">${this.firmianaReplyAction()}${bubble}</div>` : `${bubble}<div class="user-actions">
          <button class="btn-icon btn-icon--msg msg-copy-btn" data-tooltip="${t("chat.copy")}">
            ${lucideIcon("copy", "lucide lucide-sm")}
          </button>
          ${isSubAgent ? "" : `<button class="btn-icon btn-icon--msg msg-rollback-btn" data-tooltip="${t("chat.rollbackEdit")}">
            ${lucideIcon("history", "lucide lucide-sm")}
          </button>
          ${iconButton({ extraClass: "btn-icon--msg msg-delete-btn", iconClass: "lucide lucide-sm", tooltip: t("chat.delete"), danger: true })}`}
        </div>`}
      </div>`;
    }
    const quoteSplit = hasInlineAtt ? null : splitLeadingQuote(item.content);
    const bodyText = quoteSplit ? quoteSplit.body : item.content;
    const quoteHtml = quoteSplit
      ? `<div class="msg-quote"><span class="msg-quote-bar"></span><span class="msg-quote-body">${quoteSplit.author ? `<span class="msg-quote-author">${escapeHtml(quoteSplit.author)}</span>` : ""}${escapeHtml(quoteSplit.quote)}</span></div>`
      : "";
    const contentHtml = hasInlineAtt
      ? inlineBody
      : isSubAgent
        ? escapeHtml(bodyText)
        : (bodyText.includes("<terminal>") || bodyText.includes("<mode>")) ? "" : escapeHtml(bodyText);
    const bubble = `<div class="user-bubble">${modeBadge}${termCard}${headCards}${quoteHtml}${contentHtml}</div>`;
    return `${timeSepHtml(item.timeLabel, (item as { timeFull?: string }).timeFull)}<div class="user-item" data-user-idx="${item.index}">
      ${isFirmianaMode() ? `<div class="firmiana-msg-row">${this.firmianaReplyAction()}${bubble}</div>` : `${bubble}<div class="user-actions">
        <button class="btn-icon btn-icon--msg msg-copy-btn" data-tooltip="${t("chat.copy")}">
          ${lucideIcon("copy", "lucide lucide-sm")}
        </button>
        ${isSubAgent ? "" : `<button class="btn-icon btn-icon--msg msg-rollback-btn" data-tooltip="${t("chat.rollbackEdit")}">
          ${lucideIcon("history", "lucide lucide-sm")}
        </button>
        <button class="btn-icon btn-icon--msg msg-delete-btn btn-icon--danger" data-tooltip="${t("chat.delete")}">
          ${lucideIcon("trash-2", "lucide lucide-sm")}
        </button>`}
      </div>`}
    </div>`;
  }

  export function renderThinkingStripImpl(this: Chat, item: TimelineItem): string {
    const id = item.id;
    const expanded = this.expandedItems.has(id);
    return `<div class="strip-item${expanded ? " expanded" : ""}" data-id="${id}">
      <div class="strip">
        <span class="icon-wrap">
          ${lucideIcon("brain", "semantic")}
          ${lucideIcon("chevron-down", "arrow")}
        </span>
        <span class="strip-name">${t("chat.thought")}</span>
      </div>
      <div class="strip-body thought-body tail-follow">${escapeHtml(item.text)}</div>
    </div>`;
  }

  export function renderToolCallImpl(this: Chat, item: TimelineItem): string {
    const tc = item.tc;
    // A plugin-sourced tool that ended in error shows the unified plugin fault
    // card instead of its normal one, so users always see the plugin, the two
    // recoveries that work and the author's own support channel without having
    // to guess which plugin broke.  The card reads the rest (version, contact,
    // author) from the shared plugin-info store, so only the identity crosses
    // this boundary.
    if (tc.isError && isPluginTool(tc.name)) {
      return renderPluginError({
        tc,
        plugin: toolSource(tc.name) || "plugin",
        expanded: this.expandedItems.has(`tc-${tc.id}`),
      });
    }
    // `PLUGIN_SLOTS.chatToolCard` slot: a plugin may take over any tool card in the
    // message stream.  The plugin fault card above stays on the protected
    // path so recovery UX can never be hidden by an override.
    return renderPluginSlot(
      PLUGIN_SLOTS.chatToolCard,
      { tool: tc.name, status: tc.status, isError: String(tc.isError), card: metaFor(tc.name).card },
      () => {
        // The card primitive is declared by the backend, not guessed from the tool
        // name: each tool ships a `card` field in its UI metadata.
        switch (metaFor(tc.name).card) {
          case "hidden": return "";
          case "agent": return this.renderAgent(tc, item.id);
          case "question":
            // Interactive card while waiting for the answer; once answered it
            // becomes the same expandable strip as thinking (click to reveal the
            // Q/A blocks).
            if ((tc.status === "done" || tc.status === "error") && tc.result) {
              return this.renderExpandableStrip(tc, item.id);
            }
            return this.renderQuestionCard(tc, item.id);
          case "info": return this.renderInfoCard(tc, item.id);
          case "peer": return this.renderPeerCard(tc, item.id);
          // delete_file keeps the compact file-card.
          case "file": return this.renderFileCard(tc);
          // skill / mcp / read / web_fetch / git / notebook / apply_patch / ...
          case "item": return this.renderToolItemSimple(tc);
          // write / edit / search / grep / everything without its own shape.
          default: return this.renderExpandableStrip(tc, item.id);
        }
      },
    );
  }

  /**
   * One execution segment: the thinking strips and tool cards a turn ran
   * before it produced any assistant prose.
   *
   * The head is a plain sentence built from what actually ran -- "Edited 3
   * files, ran 2 commands" -- never a generic step count and never an icon:
   * the counts themselves are the summary. Categorisation comes from the
   * backend's UI declaration (`body: "diff" | "terminal"`), so this renderer
   * still knows no tool names.
   *
   * The segment is a PRESENTATION wrapper only. Its children keep their own
   * `data-id`s and are rendered by the normal card renderers, so the
   * incremental update path, `pinBodyTails` and the per-card toggles keep
   * working without a second code path.
   */
  export function renderToolTimelineImpl(this: Chat, item: ToolTimelineGroup): string {
    const expanded = this.expandedItems.has(item.id);
    const parts: string[] = [];
    if (item.editCount > 0) parts.push(t("chat.timelineEdited", { count: item.editCount }));
    if (item.commandCount > 0) parts.push(t("chat.timelineCommands", { count: item.commandCount }));
    if (item.otherCount > 0) parts.push(t("chat.timelineTools", { count: item.otherCount }));
    const label = parts.join(t("chat.timelineJoin"));
    const children = item.items.map((child) => this.renderItemHTML(child)).join("");
    // The segment is deliberately NOT a `.strip-item`: its steps must keep the
    // plain card rules they get anywhere else in the transcript. Nested inside a
    // `.strip-item`, the global fold rules (`.strip-item.expanded .strip-body`)
    // reached across the boundary and opened every step body at full height,
    // which is the blank band this container exists to avoid.
    return `<div class="tool-timeline${expanded ? " expanded" : ""}" data-id="${escapeHtml(item.id)}">
      <div class="tool-timeline-head">
        <span class="tool-timeline-label">${escapeHtml(label)}</span>
        <span class="tool-timeline-chevron">${lucideIcon("chevron-right")}</span>
      </div>
      <div class="tool-timeline-body">${children}</div>
    </div>`;
  }

  export function renderInfoCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {
    // Parse the info tool result. The backend returns a JSON payload with
    // display/title/content/media; fall back to treating the raw result as HTML.
    let payload: { display?: string; title?: string; content?: string; is_complete_html?: boolean; media?: Array<{type: string; src: string}> } = {};
    if (tc.result) {
      try {
        const parsed = JSON.parse(tc.result);
        if (parsed && typeof parsed === "object") payload = parsed;
      } catch {
        payload = { content: tc.result };
      }
    }

    const display = payload.display || (tc.params.display as string) || "base";
    const title = payload.title || (tc.params.title as string) || "";
    const content = payload.content || (tc.params.content as string) || "";
    const media = payload.media || [];
    const cardId = `tc-${tc.id}`;

    // Media card: render images/videos natively using MediaViewer.
    if (media.length > 0) {
      const itemsHtml = media.map((m, i) =>
        `<div data-type="${escapeHtml(m.type)}" data-src="${escapeHtml(m.src)}"></div>`
      ).join("");
      return `<div class="info-card info-card--media" id="${cardId}">${itemsHtml}</div>`;
    }

    if (!content) {
      return `<div class="info-card info-card--empty" id="${cardId}">
        <div class="info-card-header">
          ${lucideIcon("layout-dashboard", "info-card-icon")}
          <span class="info-card-title">${t("chat.toolInfo")}</span>
        </div>
        <div class="info-card-body">${t("chat.infoWaiting")}</div>
      </div>`;
    }

    // display='base' (default): strip card opens in child-window browser.
    const label = escapeHtml(title || t("chat.toolInfo"));
    return `<div class="strip-item" id="${cardId}" data-source="${escapeHtml(content)}">
      <div class="strip" onclick="window.__openInfoHtmlCard(this, '${cardId}')">
        <span class="icon-wrap">
          ${lucideIcon("layout-dashboard", "semantic")}
          ${lucideIcon("chevron-right", "arrow")}
        </span>
        <span class="strip-name">${label}</span>
      </div>
    </div>`;
  }

  function peerField(value: unknown): string {
    if (Array.isArray(value)) return value.map((v) => String(v)).join(", ");
    return typeof value === "string" ? value.trim() : "";
  }

  /**
   * Sub-agent peer communication card: the same compact strip family as every
   * other tool, but the summary names the recipient/group and the expanded
   * body is the sent message plus its delivery receipt. Keeps the transcript
   * quiet — no extra boxes, badges or nested cards.
   */
  export function renderPeerCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {
    void itemId;
    const id = `tc-${tc.id}`;
    const expanded = this.expandedItems.has(id);
    const iconGlyph = toolIconHtml(tc.name, "semantic");
    const iconHtml = `<span class="icon-wrap">${iconGlyph}${lucideIcon("chevron-down", "arrow")}</span>`;
    const params = tc.params || {};
    const target = peerField(params.to)
      || peerField(params.group)
      || peerField(params.name)
      || peerField(params.target)
      || (peerField(params.agent_a) && peerField(params.agent_b)
        ? `${peerField(params.agent_a)} → ${peerField(params.agent_b)}`
        : peerField(params.agent_a));
    const members = peerField(params.members);
    const kind = peerField(params.kind);
    const content = peerField(params.content) || peerField(params.message);
    const parts = [target, kind, members].filter(Boolean);
    const summary = parts.length ? parts.join(" · ") : compactText(content, 72);
    const bodyParts: string[] = [];
    if (content) bodyParts.push(`<div class="peer-card-content">${escapeHtml(content)}</div>`);
    if (tc.result) bodyParts.push(`<div class="peer-card-result">${escapeHtml(tc.result)}</div>`);
    const hasBody = bodyParts.length > 0;
    const bodyHtml = hasBody ? `<div class="strip-body tail-follow">${bodyParts.join("")}</div>` : "";
    return `<div class="strip-item${expanded ? " expanded" : ""}" data-id="${id}" data-tool-state="${tc.status}">
      <div class="strip">
        ${iconHtml}
        <span class="strip-name">${escapeHtml(labelFor(tc.name))}</span>
        <span class="strip-summary">${summary ? escapeHtml(summary) : ""}</span>
      </div>
      <div class="strip-body-slot" data-has-body="${hasBody ? "1" : "0"}" data-result-len="${hasBody ? String((tc.result || content).length) : ""}">${bodyHtml}</div>
    </div>`;
  }

  export function renderFileCardImpl(this: Chat, tc: ToolCallState): string {
    // Invoked only for delete_file (see renderToolCall routing). Kept as a
    // compact one-line card; no diff badge (delete has no diff) and no
    // "View Changes" button (the file is gone, nothing to review).
    const id = `tc-${tc.id}`;
    const path = (tc.params.path as string) || (tc.params.file_path as string) || "";
    const hasResult = !!tc.result;
    const isError = hasResult && (tc.isError || /^error:/i.test(tc.result || ""));
    const iconName = isError ? "alert-triangle" : "trash-2";
    const iconColor = isError ? "var(--warning)" : "var(--text-muted)";
    const errorText = isError ? t("chat.toolFailed") : "";
    return `<div class="file-card${isError ? " file-card--error" : ""}" data-id="${id}" data-path="${escapeHtml(path)}">
      ${lucideIcon(iconName, "file-card-icon", `color:${iconColor}`)}
      <span class="file-card-name">${escapeHtml(path || labelFor(tc.name))}</span>
      ${errorText ? `<span class="file-card-error-text">${errorText}</span>` : ""}
    </div>`;
  }

  export function renderTerminalCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {
    const id = `tc-${tc.id}`;
    const expanded = this.expandedItems.has(id);
    const term = tc.params.terminal as string | undefined;
    const termIconHtml = toolIconHtml(tc.name, "semantic");
    const summary = getToolSummary(tc);
    const hasResult = !!tc.result;
    const bodyHtml = hasResult ? getToolBodyText(tc) : "";
    return `<div class="terminal-card${expanded ? " expanded" : ""}" data-id="${id}" data-tool-state="${tc.status}">
      <div class="terminal-card-header">
        <span class="icon-wrap">
          ${termIconHtml}
          ${lucideIcon("chevron-down", "arrow")}
        </span>
        <span class="strip-name">${labelFor(tc.name, term)}</span>
        <span class="strip-summary">${summary ? `<code>${escapeHtml(summary)}</code>` : ""}</span>
      </div>
      <div class="terminal-body-slot" data-has-body="${hasResult ? "1" : "0"}" data-result-len="${hasResult ? String((tc.result || "").length) : ""}">${bodyHtml ? `<div class="terminal-body tail-follow">${bodyHtml}</div>` : ""}</div>
    </div>`;
  }

  export function renderExpandableStripImpl(this: Chat, tc: ToolCallState, itemId: string): string {
    const id = `tc-${tc.id}`;
    const expanded = this.expandedItems.has(id);
    const term = tc.params.terminal as string | undefined;
    const iconGlyph = toolIconHtml(tc.name, "semantic");
    const name = labelFor(tc.name, term);
    const summary = getToolSummary(tc);
    const hasResult = !!tc.result;
    const bodyHtml = hasResult ? getToolBodyText(tc) : "";
    // Wrap the tool icon in an icon-wrap that swaps the semantic icon for
    // a chevron-down on hover, mirroring the thinking strip so the expand
    // affordance lives on the icon, not as a separate arrow on the right.
    const iconHtml = iconGlyph
      ? `<span class="icon-wrap">${iconGlyph}${lucideIcon("chevron-down", "arrow")}</span>`
      : "";
    const meta = metaFor(tc.name);
    // A declaration may suppress header actions; currently only "stop" exists.
    const stopBtn = meta.hide.includes("stop")
      ? ""
      : `<button class="strip-stop-btn" data-running="${tc.status === "running" && meta.body === "terminal"}" data-tool-stop="${tc.id}">${t("chat.stopRun")}</button>`;
    return `<div class="strip-item${expanded ? " expanded" : ""}" data-id="${id}" data-tool-state="${tc.status}">
      <div class="strip">
        ${iconHtml}
        <span class="strip-name">${name}</span>
        <span class="strip-summary">${summary ? escapeHtml(summary) : ""}</span>
        ${stopBtn}
      </div>
      <div class="strip-body-slot" data-has-body="${hasResult ? "1" : "0"}" data-result-len="${hasResult ? String((tc.result || "").length) : ""}">${bodyHtml ? `<div class="strip-body tail-follow">${bodyHtml}</div>` : ""}</div>
    </div>`;
  }

  export function renderToolItemSimpleImpl(this: Chat, tc: ToolCallState): string {
    const id = `tc-${tc.id}`;
    const term = tc.params.terminal as string | undefined;
    const iconHtml = toolIconHtml(tc.name, "tool-item-icon");
    const name = labelFor(tc.name, term);
    const summary = getToolInlineSummary(tc);
    return `<div class="tool-item" data-id="${id}" data-tool-state="${tc.status}">
      ${iconHtml}
      <span class="strip-name">${name}</span>
      <span class="strip-summary">${summary ? escapeHtml(summary) : ""}</span>
    </div>`;
  }

  export function renderAgentImpl(this: Chat, tc: ToolCallState, itemId: string): string {
    // Tool cards are keyed by `tc-<tc.id>` everywhere (data-id, expandedItems,
    // patchToolItem); `itemId` is kept in the signature for the shared router.
    const id = `tc-${tc.id}`;
    void itemId;
    const rawAgentName = getAgentName(tc);
    const agentName = formatAgentLabel(rawAgentName);
    const isSpecAgent = tc.params.mode === "spec";
    const iconHtml = isSpecAgent
      ? `<span class="icon-wrap">${lucideIcon("scroll-text", "semantic")}${lucideIcon("chevron-right", "arrow")}</span>`
      : `<span class="icon-wrap">${subagentGlyph()}${lucideIcon("chevron-right", "arrow")}</span>`;

    // The summary floating panel is reachable from the session bar; it is NOT
    // repeated on every sub-agent card, where a "list" icon reads as a
    // per-agent action and invites clicks that only open a session-wide panel.
    const tasks = this._agentTaskDividers(tc);
    if (tasks.length > 1 && !isOrchestrationToolCall(tc)) {
      return tasks.map((task, idx) => {
        const taskName = task.name || `${agentName} ${idx + 1}`;
return `<div class="strip-item agent-strip" id="${id}" data-id="${id}" data-task-index="${task.index}" data-tool-state="${tc.status}">
          <div class="strip" onclick="window.__openSubAgentView('${tc.id}', ${task.index})">
            ${iconHtml}
            <span class="strip-name">${escapeHtml(taskName)}</span>
          </div>
        </div>`;
      }).join("");
    }

    // Workflow / team calls stay ordinary small agent strips in the transcript;
    // clicking one opens its run detail in the right-hand sidebar.
    const openFn = isOrchestrationToolCall(tc) ? "__openOrchestrationSidebar" : "__openSubAgentView";
    return `<div class="strip-item agent-strip" id="${id}" data-id="${id}" data-tool-state="${tc.status}">
      <div class="strip" onclick="window.${openFn}('${tc.id}')">
        ${iconHtml}
        <span class="strip-name">${escapeHtml(agentName)}</span>
      </div>
    </div>`;
  }

  export function renderQuestionCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {
    // Try to extract params — may be raw string or parsed object
    let params = tc.params;
    const rawArgs = params["arguments"];
    if (typeof rawArgs === "string" && rawArgs) {
      try { params = JSON.parse(rawArgs); } catch {}
    }
    const input = params["input"];
    if (input && typeof input === "object") params = input as Record<string, any>;

    // Collect EVERY question the tool asked (single `question` field or the
    // batched `questions` array) so a batched ask renders all of them.
    const qList: Array<{ text: string; details: string; options: string[] }> = [];
    const pushQ = (q: Record<string, any>) => {
      const text = String(q.question ?? "").trim();
      if (!text) return;
      qList.push({
        text,
        details: String(q.details ?? "").trim(),
        options: Array.isArray(q.options) ? q.options.map(String) : [],
      });
    };
    if (params.question) pushQ(params);
    if (qList.length === 0) {
      let qs = params.questions;
      // Handle double-encoded: questions might be a JSON string instead of array
      if (typeof qs === "string") {
        try { qs = JSON.parse(qs); } catch {}
      }
      if (Array.isArray(qs)) {
        for (const q of qs) {
          if (q && typeof q === "object") pushQ(q as Record<string, any>);
        }
      }
    }

    // Show placeholder when data hasn't arrived yet
    if (qList.length === 0) {
      return `<div class="question-card" id="tc-${tc.id}">
        <div class="question-card-header">
          ${lucideIcon("help-circle", "question-card-icon")}
          <span class="question-card-title">${t("chat.toolQuestion")}</span>
        </div>
        <div class="question-card-body">
          <div class="q-step" style="color:var(--text-muted)">${escapeHtml(t("chat.toolQuestionWaiting") || "Waiting for options…")}</div>
        </div>
      </div>`;
    }

    const id = `tc-${tc.id}`;
    const batch = qList.length > 1;
    // Restore picks made before a re-render / session switch (the .selected
    // class alone would be lost when the DOM node is replaced).
    const selMap = this.questionSelections.get(tc.id);
    const itemsHtml = qList.map((q, qi) => {
      const optsHtml = q.options.length
        ? `<div class="q-options">${q.options.map(o => {
            const dash = o.indexOf("—");
            const s = dash > 0 ? o.substring(0, dash).trim() : o;
            const d = dash > 0 ? o.substring(dash + 1).trim() : "";
            return `<button type="button" class="q-option-card${selMap?.[qi] === s ? " selected" : ""}" data-value="${escapeHtml(s)}" onclick="event.stopPropagation();window.__selectQuestionOption(this)">
              <span class="q-option-text">
                <span class="q-option-title">${escapeHtml(s)}</span>
                ${d ? `<span class="q-option-desc">${escapeHtml(d)}</span>` : ""}
              </span>
            </button>`;
          }).join("")}</div>`
        : "";
      const placeholder = escapeHtml(q.options.length ? t("chat.questionOrType") : t("chat.typeAnswer"));
      // Stepped ask: only one question is visible at a time.  Every item is
      // rendered up front (so answers survive switching back and forth) and
      // visibility is toggled via the hidden attribute.  "Q N" sits on the
      // SAME line as the question text, same text style — no separate label
      // row, no model rationale line.
      return `<div class="q-item"${batch && qi > 0 ? " hidden" : ""}>
        <div class="q-field">
          <div class="q-field-text">${batch ? `<span class="q-field-label">${escapeHtml(t("chat.questionField"))} ${qi + 1}</span> ` : ""}${escapeHtml(q.text)}</div>
        </div>
        ${optsHtml}
        <div class="q-custom-row">
          <input class="q-input" type="text" placeholder="${placeholder}"
            oninput="event.stopPropagation();this.closest('.q-item').classList.remove('q-missing')"
            onkeydown="if(event.key==='Enter'){event.preventDefault();window.__answerQuestion(event,this,'${id}')}" />
          ${batch ? "" : `<button type="button" class="q-submit" onclick="event.stopPropagation();window.__answerQuestion(event,this,'${id}')">${t("chat.submit")}</button>`}
        </div>
      </div>`;
    }).join("");

    return `<div class="question-card question-card--ask" id="${id}" data-batch="${batch ? 1 : 0}">
      <div class="question-card-header">
        ${lucideIcon("help-circle", "question-card-icon")}
        <span class="question-card-title">${t("chat.toolQuestion")}</span>
      </div>
      <div class="question-card-body">
        ${itemsHtml}
        ${batch ? `<div class="q-footer">
          <button type="button" class="q-submit" data-nav="-1" onclick="event.stopPropagation();window.__qNav(this,-1)" hidden>${t("chat.questionPrev")}</button>
          <button type="button" class="q-submit" data-nav="1" onclick="event.stopPropagation();window.__qNav(this,1)">${t("chat.questionNext")}</button>
          <button type="button" class="q-submit" data-qsubmit onclick="event.stopPropagation();window.__answerQuestion(event,this,'${id}')" hidden>${t("chat.submit")}</button>
        </div>` : ""}
      </div>
    </div>`;
  }

  export function _agentTaskDividersImpl(this: Chat, tc: ToolCallState): Array<{ index: number; name: string; status?: string }> {
    const msgs = tc.subAgentMessages;
    if (!msgs || msgs.length === 0) return [];
    return subAgentTaskDividers(msgs);
  }

  /**
   * Assistant text block.
   *
   * `raw` renders escaped plain text instead of markdown. Boot uses it to get
   * a long restored transcript on screen immediately (< 1 ms per block),
   * then upgrades each block to full markdown during idle time -- parsing
   * every historical message in one synchronous pass is what froze the whole
   * window (title bar included) on startup and session switches.
   */
  export function renderAssistantTextImpl(this: Chat, item: TimelineItem, raw = false): string {
    const errorClass = item.hasError ? " has-error" : "";
    const msgId = item.messageId || item.id.replace("a-", "").replace(/-seg-\d+$/, "");
    const contentHtml = raw ? escapeHtml(item.content) : renderMarkdown(item.content);
    // Streaming creates the assistant message before the first token arrives,
    // so buildTimeline emits an assistant_text item whose content is empty.
    // Rendering that as a normal .assistant-text leaves a visible blank band
    // (padding + turn gap + list gap) on every turn. Keep the node in the DOM
    // as the stable anchor the incremental path writes into, but take it out
    // of layout until real text arrives (see chat_render_engine.ts).
    const empty = !contentHtml.trim();
    return `<div class="assistant-text${errorClass}" data-id="${item.id}" data-message-id="${msgId}"${empty ? ` data-empty="1" style="display:none"` : ""}>
      <div class="msg-text${raw ? " msg-text--raw" : ""}">${contentHtml}</div>${isFirmianaMode() ? this.firmianaReplyAction() : ""}
    </div>`;
  }

  export function renderErrorCardImpl(this: Chat, item: TimelineItem): string {
    return `<div class="turn-line turn-line--error">
      <div class="turn-line__title">${t("chat.abortedError")}</div>
      <div class="turn-line__body">${escapeHtml(item.errorMessage)}</div>
    </div>`;
  }

  export function renderWarningCardImpl(this: Chat, item: TimelineItem): string {
    // The detail is intentionally not shown: an interrupted turn says only
    // that it stopped. The resume affordance is appended by the timeline
    // builder (showContinue) and only while this card is the tail of the
    // transcript — once anything lands below it the button is gone.
    const continueBtn = item.showContinue
      ? `<button class="btn btn-sm turn-line__action" data-turn-continue>${t("chat.continueRun")}</button>`
      : "";
    return `<div class="turn-line turn-line--warning">
      <div class="turn-line__head">
        <span class="turn-line__title">${t("chat.interrupted")}</span>
        ${continueBtn}
      </div>
    </div>`;
  }

  export function renderBranchSwitcherImpl(this: Chat, group?: { ids: string[]; activeIdx: number }): string {
    // Per-fork-point sibling group built by buildTimeline: only the branches
    // that alternate at THIS fork point are listed, so the indicator reads
    // "x / y" within the turn's own alternatives and prev/next can never jump
    // the conversation to an unrelated fork's tail. Without a group there is
    // nothing meaningful to alternate -- render nothing.
    if (!group || group.ids.length < 2) return "";
    const ids = group.ids;
    const activeIdx = group.activeIdx;
    if (activeIdx < 0) return "";
    return `<span class="branch-switcher" data-branch-ids="${ids.join(",")}" data-active-idx="${activeIdx}">
      <button class="branch-prev btn btn-icon" data-tooltip="${t("chat.prevBranch") || "Previous"}">${lucideIcon("chevron-left", "lucide lucide-sm")}</button>
      <span class="branch-indicator">${activeIdx + 1} / ${ids.length}</span>
      <button class="branch-next btn btn-icon" data-tooltip="${t("chat.nextBranch") || "Next"}">${lucideIcon("chevron-right", "lucide lucide-sm")}</button>
    </span>`;
  }

  /** Shared notice frame: centered text between two divider lines, with an
   *  optional info icon (tooltip) -- the same visual language for context
   *  compaction and model switches. */
  function noticeFrame(textHtml: string, tipHtml: string, extraClass = ""): string {
    const tip = tipHtml
      ? `<span class="timeline-notice-info" data-tooltip="${tipHtml.replace(/"/g, "&quot;")}">${lucideIcon("info")}</span>`
      : "";
    return `<div class="timeline-notice${extraClass}">
      <span class="timeline-notice-line"></span>
      <span class="timeline-notice-text">${textHtml}</span>
      ${tip}
      <span class="timeline-notice-line"></span>
    </div>`;
  }

  export function renderCompactStartingCardImpl(this: Chat, item: TimelineItem): string {
    // Live "compressing" state of the notice line: same frame as the
    // completed notice, caption only (no loading spinner).  It flips in
    // place (same anchor) when the compaction finishes.
    return `<div class="timeline-notice timeline-notice--compacting" data-id="${item.id}">
      <span class="timeline-notice-line"></span>
      <span class="timeline-notice-text">${t("chat.compressingContext")}</span>
      <span class="timeline-notice-line"></span>
    </div>`;
  }

  // Transient retry line: a failed model call is being retried.  Same red
  // vertical-line family as the error card, but it disappears the moment the
  // retried attempt produces output (the timeline drops the item).  A model
  // fallback (scope "model") is not a wait, so it shows the switch instead of
  // an attempt countdown.
  //
  // The reason is the payload's own message field, never the serialized blob:
  // the provider replies with things like
  //   HTTP 429: {"error":{"message":"inference exceeds tpm/rpm limit","type":...}}
  // and the line shows "inference exceeds tpm/rpm limit" -- the same "pick the
  // relevant field, don't dump the object" rule a tool strip follows.  The
  // untouched text stays reachable as a tooltip whenever the shown value
  // differs from it.
  const RETRY_MESSAGE_KEYS = [
    "message", "detail", "error_description", "reason", "description", "msg", "error",
  ];

  /** First message-like string in a payload, unwrapping nested objects/arrays. */
  function pickMessageField(node: unknown, depth = 0): string {
    if (depth > 4 || node === null || typeof node !== "object") return "";
    if (Array.isArray(node)) {
      for (const entry of node) {
        const found = pickMessageField(entry, depth + 1);
        if (found) return found;
      }
      return "";
    }
    const obj = node as Record<string, unknown>;
    for (const key of RETRY_MESSAGE_KEYS) {
      const value = obj[key];
      if (typeof value === "string" && value.trim()) return value.trim();
      if (value && typeof value === "object") {
        const nested = pickMessageField(value, depth + 1);
        if (nested) return nested;
      }
    }
    return "";
  }

  export function pickRetryReason(message: string): string {
    const raw = (message || "").trim();
    // Providers prefix the payload with their own text ("HTTP 429: {...}"), so
    // the object does not start at index 0.  Try every `{`/`[` offset in order
    // and take the first that parses -- a stray bracket in the prefix (e.g.
    // "HTTP 429 [retry] {...}") simply fails to parse and is skipped.
    const starts: number[] = [];
    for (let i = 0; i < raw.length; i++) {
      const ch = raw[i];
      if (ch === "{" || ch === "[") starts.push(i);
    }
    for (const start of starts) {
      try {
        const picked = pickMessageField(JSON.parse(raw.slice(start)));
        if (picked) return picked;
      } catch {
        // Not parseable at this offset -- try the next candidate.
      }
    }
    return raw;
  }

  export function renderRetryNoticeImpl(this: Chat, item: TimelineItem): string {
    const isSwitch = item.scope === "model";
    const maxLabel = item.maxAttempts > 0 ? String(item.maxAttempts) : "∞";
    let titleHtml: string;
    if (isSwitch) {
      titleHtml = escapeHtml(t("chat.switchingModel"));
    } else {
      const remaining = item.deadline > 0
        ? Math.max(0, Math.ceil((item.deadline - Date.now()) / 1000))
        : 0;
      const countdown = remaining > 0
        ? `<span class="turn-line__countdown">${escapeHtml(t("chat.retryCountdown", { seconds: remaining }))}</span>`
        : "";
      titleHtml = escapeHtml(`${t("chat.retrying")} · ${t("chat.retryAttempt", { attempt: item.attempt, max: maxLabel })}`) + countdown;
    }
    const raw = (item.message || "").trim();
    const reason = pickRetryReason(item.message);
    const tip = raw && reason !== raw
      ? ` data-tooltip="${escapeHtml(raw).replace(/"/g, "&quot;")}"`
      : "";
    const body = reason
      ? `<div class="turn-line__body"${tip}>${escapeHtml(reason)}</div>`
      : "";
    const deadlineAttr = item.deadline > 0 ? ` data-retry-deadline="${item.deadline}"` : "";
    return `<div class="turn-line turn-line--error" data-id="${item.id}"${deadlineAttr}>
      <div class="turn-line__head">
        <span class="turn-line__title">${titleHtml}</span>
      </div>
      ${body}
    </div>`;
  }

  export function renderCompactCardImpl(this: Chat, item: TimelineItem): string {
    // Legacy inline divider from a compact_marker message (kept for
    // sessions persisted before notices were recorded).
    return noticeFrame(t("chat.contextCompacted"), "");
  }

  export function renderCompactNoticeImpl(this: Chat, item: TimelineItem): string {
    // Completed compaction record: plain caption only — no info icon/tooltip.
    return noticeFrame(t("chat.contextCompacted"), "");
  }

  export function renderModelSwitchNoticeImpl(this: Chat, item: TimelineItem): string {
    // Model-switch record, two distinct wordings:
    // - manual selection: "Model changed from A to B" with a "switched
    //   manually" tooltip;
    // - automatic pool cycling: "Model pool automatically switched from A to
    //   B", and the info
    //   tooltip shows the SAME note the model-pool settings' info icon
    //   shows (server-side prompt cache is isolated per model) -- one
    //   consistent explanation in both places.
    if (item.source === "pool") {
      const text = t("chat.modelSwitchedPoolAuto", {
        from: item.fromModel || "—",
        to: item.toModel || "—",
      });
      return noticeFrame(escapeHtml(text), escapeHtml(t("settings.modelPoolFallbackCacheHint")));
    }
    const text = t("chat.modelSwitchedFrom", {
      from: item.fromModel || "—",
      to: item.toModel || "—",
    });
    return noticeFrame(escapeHtml(text), escapeHtml(t("chat.modelSwitchReasonManual")));
  }

  export function renderSystemMessageImpl(this: Chat, item: TimelineItem): string {
    const id = item.id;
    const expanded = this.expandedItems.has(id);
    const isError = item.kindTag === "error";
    // A notice is the message itself, not a titled container: showing
    // "System message" above every line both leaked an untranslated label
    // and buried the actual text.  Errors keep their inline label so they
    // stay distinguishable at a glance.
    const icon = isError ? "alert-circle" : "info";
    const label = isError ? `<span class="strip-name">${escapeHtml(t("chat.systemNotice"))}</span>` : "";
    return `<div class="strip-item system-message-strip${expanded ? " expanded" : ""}" data-id="${id}">
      <div class="strip">
        <span class="icon-wrap">${lucideIcon(icon, "semantic")}${lucideIcon("chevron-down", "arrow")}</span>
        ${label}
        <span class="strip-summary">${escapeHtml(item.content.slice(0, 80))}</span>
      </div>
      <div class="strip-body">${escapeHtml(item.content)}</div>
    </div>`;
  }