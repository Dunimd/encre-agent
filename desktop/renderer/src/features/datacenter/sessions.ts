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
 * The sessions module's own renderer.
 *
 * Conversations are not key/value rows: the shared record table would turn
 * every session into seven clipped cells. This module draws one uniform
 * single-line row at data-center width instead:
 *
 *   [icon]  Session name .................. [chips]  time  N messages
 *
 * Every row carries the same icon -- what a conversation is (Workspace /
 * connector platform / archived) is said only by the trailing
 * chips, never by the icon. Core already sorted newest-first; core also
 * excluded the machine-initiated kinds and the empty (message-less)
 * sessions, so this file formats only, and never invents a value core
 * did not send. The pager and the truncation note stay the module page's
 * job (`module.ts`).
 */

import { t } from "../i18n.js";
import { escapeHtml } from "../../core/text.js";
import { formatDateMs as formatDate } from "../../core/format.js";
import { lucideIcon } from "../../ui/primitives.js";
import { escapeAttr } from "./list.js";
import type { Row } from "./types.js";

/** Platform display labels -- the same table the sidebar's source badge
 *  (`session.ts::sourceBadge`) uses, so a conversation reads identically in
 *  both surfaces. */
const PLATFORM_LABELS: Record<string, string> = {
  qqbot: "QQ", telegram: "Telegram", webhook: "Webhook", discord: "Discord",
  slack: "Slack", feishu: "Feishu", dingtalk: "DingTalk", wecom: "WeCom",
  weixin: "WeChat", whatsapp: "WhatsApp", signal: "Signal", matrix: "Matrix",
  email: "Email", sms: "SMS",
  bluebubbles: "iMessage", homeassistant: "HomeAssistant",
  google_chat: "GoogleChat", irc: "IRC", line: "LINE",
  mattermost: "Mattermost", ntfy: "ntfy", photon: "Photon",
  raft: "Raft", simplex: "SimpleX", teams: "Teams",
};

/** The one glyph every session row carries. Channels are never drawn as
 *  icons -- differentiation is the chips' job alone. */
const SESSION_ICON = "message-square";

/** Human label for a channel wire value: Workspace speaks its display name,
 *  connector platforms speak the shared platform table, anything else
 *  passes through unchanged (so unknown future channels stay honest). */
export function channelLabel(channel: string): string {
  if (channel === "workspace") return t("datacenter.chipGeneralWork");
  return PLATFORM_LABELS[channel] ?? channel;
}

/** The trailing chips, all one style: identity first (connector platform
 *  via `row.platform`, else the channel pill for Workspace), then the
 *  archived state. Desktop sessions stay clean -- no chips at all. */
function sessionChips(row: Row): string {
  const chips: string[] = [];
  const platform = String(row.platform ?? "");
  if (platform) {
    const tip = String(row.source ?? "") || PLATFORM_LABELS[platform] || platform;
    chips.push(
      `<span class="badge" data-tooltip="${escapeAttr(tip)}">${escapeHtml(PLATFORM_LABELS[platform] ?? platform)}</span>`,
    );
  } else if (String(row.channel ?? "normal") !== "normal") {
    chips.push(`<span class="badge">${escapeHtml(channelLabel(String(row.channel)))}</span>`);
  }
  if (row.archived) {
    chips.push(`<span class="badge">${escapeHtml(t("datacenter.col.archived"))}</span>`);
  }
  return chips.join("");
}

/** The whole list as one card. `rows` is one page's slice. `icon` overrides
 *  the row glyph for sibling lists that reuse this renderer verbatim (the
 *  workspaces module draws folders, not conversations). */
export function buildSessionList(rows: Row[], icon: string = SESSION_ICON): string {
  const body = rows.map((row) => {
    const name = String(row.name ?? "");
    const updated = Number(row.updated ?? 0);
    const messages = Number(row.messages ?? 0);
    const chips = sessionChips(row);
    return `<div class="dc-sess-row" data-sid="${escapeAttr(String(row.id ?? ""))}">`
      + `<div class="dc-sess-icon">${lucideIcon(icon)}</div>`
      + `<span class="dc-sess-name">${escapeHtml(name)}</span>`
      + (chips ? `<span class="dc-sess-chips">${chips}</span>` : "")
      + `<span class="dc-sess-meta">`
      + `<span class="dc-sess-time">${updated ? escapeHtml(formatDate(updated * 1000)) : "—"}</span>`
      + `<span class="dc-sess-count">${escapeHtml(t("datacenter.sessMessages", { n: String(messages) }))}</span>`
      + `</span>`
      + `</div>`;
  }).join("");
  return `<div class="dc-sess-list">${body}</div>`;
}
