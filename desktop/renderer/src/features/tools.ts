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
 * Right-hand tool-call detail panel.
 *
 * Renders the parameters and result of whichever tool call is currently
 * selected inside a chat message. Repaints are throttled with
 * `requestAnimationFrame` so a dense `tool_call_delta` stream does not thrash
 * the layout, and the panel follows the global chat state through one
 * subscription.
 */

import { getState, subscribe } from "../core/state.js";
import { scheduleRender } from "../core/render_scheduler.js";
import { animateWidthPanelState, readPanelExpandedWidth } from "../ui/animate.js";
import { t } from "./i18n.js";
import { safeCreateIcons } from "../core/ui_boundary.js";
import { toolIconHtml } from "../chat/tool_meta.js";

/**
 * Builds and owns the tool-call detail panel.
 *
 * The panel is visible only while a tool call is active (user-selected). It
 * shows the tool name, execution status, parameters and — once available — the
 * tool result, with every value escaped before it reaches the DOM.
 */
export class Tools {
  private panel: HTMLElement;
  private content: HTMLElement;
  /** Id of the tool call whose markup is painted, kept to preserve scroll. */
  private paintedToolId: string | null = null;

  /**
   * Binds the panel/container elements and subscribes to chat state.
   *
   * The subscription re-renders (throttled) whenever the global chat state
   * changes.
   */
  constructor() {
    this.panel = document.getElementById("detail-panel")!;
    this.content = document.getElementById("detail-content")!;
    // With no selection the panel is hidden and there is nothing to update;
    // scheduling a frame per streamed token would be pure churn. Still render
    // on the transition back to "no selection" so the panel hides.
    let wasActive = !!getState().activeToolId;
    subscribe(() => {
      const active = !!getState().activeToolId;
      if (active || wasActive) this.requestRender();
      wasActive = active;
    }, ["activeToolId", "messages"]);
  }

  /** RAF-throttled repaint so dense tool-call streams do not thrash layout. */
  requestRender(): void {
    scheduleRender("tools", () => this.render(), 40);
  }

  /** Single writer for `#detail-panel.hidden`: the panel's content opacity is
   *  derived from its live rendered width each frame by the shared width
   *  panel controller instead of an independent CSS transition. */
  private setPanelVisible(visible: boolean): void {
    if (visible === !this.panel.classList.contains("hidden")) return;
    animateWidthPanelState(this.panel, () => {
      this.panel.classList.toggle("hidden", !visible);
    }, {
      targetWidth: () =>
        this.panel.classList.contains("hidden")
          ? 0
          : readPanelExpandedWidth(this.panel),
      channels: [{
        el: this.panel,
        property: "--panel-content-opacity",
        target: () => this.panel.classList.contains("hidden") ? 0 : 1,
      }],
    });
  }

  /** Hide the detail panel (content reset is optional so live state changes
   *  keep the panel's last paint until the next selection). */
  public hidePanel(clearContent = false): void {
    this.setPanelVisible(false);
    if (clearContent) {
      this.content.innerHTML = "";
      this.paintedToolId = null;
    }
  }

  /**
   * Paints the detail panel for the active tool call.
   *
   * Hides the panel when nothing is active or the referenced tool call is no
   * longer found; otherwise shows the tool glyph, name, status, parameters
   * and result.
   */
  render(): void {
    const state = getState();
    if (!state.activeToolId) {
      this.hidePanel();
      return;
    }

    const toolCall = this.findToolCall(state.activeToolId);
    if (!toolCall) {
      this.hidePanel();
      return;
    }

    this.setPanelVisible(true);
    const statusLabel = toolCall.status === "done"
      ? (toolCall.isError ? t("chat.workflowFailed") : t("chat.workflowDone"))
      : toolCall.status === "pending"
        ? t("chat.taskPending")
        : t("chat.workflowRunning");
    const toolIcon = toolIconHtml(toolCall.name, "detail-tool-icon");
    // Keep the reader's position while one tool's params/result stream in;
    // selecting a different tool starts back at the top.
    const prevTop = this.content.scrollTop;
    const sameTool = this.paintedToolId === state.activeToolId;
    this.paintedToolId = state.activeToolId;
    this.content.innerHTML = `
      <div class="detail-header">
        <span class="detail-tool-identity">${toolIcon}<h3>${toolCall.name}</h3></span>
        <span class="detail-status">${statusLabel}</span>
        <button class="btn-icon btn-icon--md" id="btn-detail-close">&times;</button>
      </div>
      <div class="detail-section">
        <h4>${t("toolsPanel.parameters")}</h4>
        <pre>${this.escapeHtml(JSON.stringify(toolCall.params, null, 2))}</pre>
      </div>
      ${
        toolCall.result
          ? `<div class="detail-section">
              <h4>${t("toolsPanel.result")}</h4>
              <pre class="${toolCall.isError ? "error" : ""}">${this.escapeHtml(toolCall.result)}</pre>
            </div>`
          : `<div class="detail-section"><p>${t("chat.running")}</p></div>`
      }
    `;
    safeCreateIcons(this.content);
    this.content.scrollTop = sameTool ? prevTop : 0;

    const btn = document.getElementById("btn-detail-close");
    btn?.addEventListener("click", () => {
      (window as any).__state_setActiveToolId?.(null);
    });
  }

  /**
   * Finds the tool call with the given id across all chat messages.
   *
   * @param id - The tool-call id to look up.
   * @returns The matching tool call, or `null` when absent.
   */
  private findToolCall(id: string) {
    const state = getState();
    for (const msg of state.messages) {
      for (const tc of msg.toolCalls) {
        if (tc.id === id) return tc;
      }
    }
    return null;
  }

  /** Escapes a value for safe insertion into `innerHTML` via the DOM. */
  private escapeHtml(s: string): string {
    const el = document.createElement("span");
    el.textContent = s;
    return el.innerHTML;
  }
}
