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
 * Every row carries the same icon -- what a conversation is (通用 / 工作 /
 * connector platform / archived) is said only by the trailing chips, and
 * 通用 -- the default kind -- is said by carrying no chip at all. Core already
 * sorted newest-first; core also excluded the machine-initiated kinds and the
 * empty (message-less) sessions, so this file formats only, and never invents
 * a value core did not send. The pager and the truncation note stay the module
 * page's job (`module.ts`).
 */

import { t } from "../i18n.js";
import { escapeHtml } from "../../core/text.js";
import { formatDateMs as formatDate } from "../../core/format.js";
import { lucideIcon, subagentGlyph } from "../../ui/primitives.js";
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

/** Human label for a channel wire value. The two desktop kinds speak the
 *  app's canonical mode names -- `mode.normal` (通用 / General) and
 *  `mode.workspace` (工作 / Work) -- never the wire value itself, and never a
 *  merged "general work" label: a conversation is either general or work, not
 *  both. A connector platform speaks the shared platform table; anything else
 *  passes through unchanged (so unknown future channels stay honest). */
export function channelLabel(channel: string): string {
  if (channel === "normal") return t("mode.normal");
  if (channel === "workspace") return t("mode.workspace");
  return PLATFORM_LABELS[channel] ?? channel;
}

/** The trailing chips, all one style: identity first -- a connector platform
 *  via `row.platform`, else 工作 for a workspace conversation -- then the
 *  archived state. 通用 is the default kind and carries **no** chip: the
 *  absence of an identity chip is the 通用 label, so the common case stays
 *  quiet and only the exceptions are marked. */
function sessionChips(row: Row): string {
  const chips: string[] = [];
  const platform = String(row.platform ?? "");
  if (platform) {
    const tip = String(row.source ?? "") || PLATFORM_LABELS[platform] || platform;
    chips.push(
      `<span class="badge" data-tooltip="${escapeAttr(tip)}">${escapeHtml(PLATFORM_LABELS[platform] ?? platform)}</span>`,
    );
  } else if (String(row.channel ?? "") === "workspace") {
    chips.push(`<span class="badge">${escapeHtml(t("mode.workspace"))}</span>`);
  }
  if (row.archived) {
    chips.push(`<span class="badge">${escapeHtml(t("datacenter.col.archived"))}</span>`);
  }
  return chips.join("");
}

/** Row layout switches for sibling lists that reuse this renderer verbatim
 *  (the workspaces module draws folders, not conversations). */
export type SessionListOptions = {
  /** Row glyph. Defaults to the conversation icon. */
  icon?: string;
  /** Draw the identity chip. The workspaces module turns it off: every row
   *  there is already inside the scope its breadcrumb names. */
  chips?: boolean;
  /** Draw the per-row timestamp. */
  time?: boolean;
  /** i18n key for the trailing count, formatted with `{n}`. The workspaces
   *  module says messages; a record list says records. */
  countKey?: string;
  /** Row property rendered as the leading badge (an execution's state). */
  badgeKey?: string;
  /** Row property that becomes `data-sid` — the id the row's click target
   *  needs. Defaults to `id`; automation rows hand over their session id, so
   *  a firing opens the conversation it actually ran. */
  idKey?: string;
  /** Draw the trailing count. */
  count?: boolean;
};

/** The whole list as one card. `rows` is one page's slice. */
export function buildSessionList(rows: Row[], opts: SessionListOptions = {}): string {
  const icon = opts.icon ?? SESSION_ICON;
  const showChips = opts.chips !== false;
  const showTime = opts.time !== false;
  const showCount = opts.count !== false;
  const idKey = opts.idKey ?? "id";
  const countKey = opts.countKey ?? "datacenter.sessMessages";
  const body = rows.map((row) => {
    const name = String(row.name ?? "");
    const updated = Number(row.updated ?? 0);
    const messages = Number(row.messages ?? 0);
    const badge = opts.badgeKey ? String(row[opts.badgeKey] ?? "") : "";
    const chips = [
      badge ? `<span class="badge">${escapeHtml(badge)}</span>` : "",
      showChips ? sessionChips(row) : "",
    ].join("");
    const time = showTime
      ? `<span class="dc-sess-time">${updated ? escapeHtml(formatDate(updated * 1000)) : "—"}</span>`
      : "";
    const glyph = icon === "subagent" ? subagentGlyph() : lucideIcon(icon);
    return `<div class="dc-sess-row" data-sid="${escapeAttr(String(row[idKey] ?? ""))}">`
      + `<div class="dc-sess-icon">${glyph}</div>`
      + `<span class="dc-sess-name">${escapeHtml(name)}</span>`
      + (chips ? `<span class="dc-sess-chips">${chips}</span>` : "")
      + `<span class="dc-sess-meta">`
      + time
      + (showCount
        ? `<span class="dc-sess-count">${escapeHtml(t(countKey, { n: String(messages) }))}</span>`
        : "")
      + `</span>`
      + `</div>`;
  }).join("");
  return `<div class="dc-sess-list">${body}</div>`;
}
