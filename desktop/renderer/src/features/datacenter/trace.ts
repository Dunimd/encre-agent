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
 * The session trace page -- the data center's read-only conversation
 * inspector:
 *
 *   [event strip: Input / Model / Tool lanes, one fixed-width block per
 *    event in stream order, horizontal scroll + drag range select]
 *   [flat event stream]  |  [detail panel: Overview/Code/Result/Timing]
 *
 * The strip follows the DeepSeek Harness sequence strip: a gutter labels the
 * Input (system + user), Model (assistant) and Tool (tool calls / results)
 * lanes, and every event owns one fixed-width block on its lane. A long
 * session scrolls horizontally instead of compressing into slivers; dragging
 * across the track shades a slot window and filters the stream below to it
 * (a plain click clears the range, a click on a block selects that event).
 * The stream is one row per event -- a status dot, the `Round N` label at turn
 * starts, the role pill, then either narration text or `# name args → result`
 * with the result right-aligned (failures tinted red). Clicking a row (or a
 * strip block) opens the four-tab detail card in the right-hand panel; core
 * supplies every value verbatim, and this page only formats, filters and
 * folds. Nothing here writes, edits or reorders anything.
 */

import { t } from "../i18n.js";
import { formatConfiguredDateTime } from "../../core/format.js";
import { escapeHtml } from "../../core/text.js";
import { renderCrumbs } from "../../ui/crumbs.js";
import { emptyState, loadingCenter, lucideIcon, statusDot } from "../../ui/primitives.js";
import { handleCodeCopyClick } from "../../chat/chat_markdown.js";
import { escapeAttr } from "./list.js";
import { PAGE_SIZE, pagerHtml, pagerPages } from "../../ui/pager.js";
import { MODULES } from "./registry.js";
import type { DataProvider, TraceEvent, TraceMessage } from "./types.js";

export interface TracePageOptions {
  provider: DataProvider;
  sid: string;
  categoryId: string;
  moduleId: string;
  /** Breadcrumb: back to the module table. */
  onBack(): void;
  /** Breadcrumb root: back to the data-center home. */
  onRoot(): void;
  /** Embedded mode: omit the data-center breadcrumb bar (used by the
   *  work-log dialog, where the dialog's own back arrow owns navigation). */
  hideCrumbs?: boolean;
  /** Compact layout for a small embedded host: a labelled thin strip, and the
   *  detail panel overlays the list instead of squeezing it. */
  embedded?: boolean;
  /** Called with the session's display name once the overview loads. */
  onTitle?: (name: string) => void;
}

/** Bodies longer than this fold behind a "Show all" toggle. */
const FOLD_THRESHOLD = 2000;

/** Minimum gap between live overview re-fetches while a session answers. */
const REFRESH_DEBOUNCE_MS = 2000;

type DetailTab = "overview" | "code" | "result" | "timing";

/** Localized pill label per role. */
function roleLabel(role: string): string {
  switch (role) {
    case "system": return t("datacenter.traceRoleSystem");
    case "user": return t("datacenter.traceRoleUser");
    case "assistant": return t("datacenter.traceRoleAssistant");
    case "tool": return t("datacenter.traceRoleTool");
    default: return role;
  }
}

/**
 * Whether two failed events are the same crash placeholder repeated. A
 * crashed run leaves dozens of identical "interrupted by a crash" rows;
 * the stream folds that run into one row with a count badge instead of
 * wall-to-wall identical text. Only failed events fold -- normal repeats
 * are real content and always render individually.
 */
function sameCrashPlaceholder(a: TraceEvent, b: TraceEvent): boolean {
  return a.error && b.error
    && a.kind === b.kind && a.role === b.role && a.name === b.name
    && a.args === b.args && a.result === b.result && a.preview === b.preview
    && a.turn === b.turn;
}

/** One rendered unit of the stream: a single event, or a run of identical
 *  crash placeholders folded together (count > 1). The strip, the list and
 *  the drag range all work on these units so every view agrees on what one
 *  "slot" is -- a ×256 crash run takes one slot, not 256. */
interface TraceBlock {
  ev: TraceEvent;
  /** Index of the run's first event in `events`. */
  start: number;
  /** Number of consecutive events folded into this block (1 = single). */
  count: number;
}

/** Fold consecutive identical crash placeholders into one block each. Only
 *  failed events fold; normal repeats are real content and stay separate. */
function foldEvents(events: TraceEvent[]): TraceBlock[] {
  const blocks: TraceBlock[] = [];
  let i = 0;
  while (i < events.length) {
    const ev = events[i]!;
    let count = 1;
    if (ev.error) {
      while (i + count < events.length && sameCrashPlaceholder(ev, events[i + count]!)) count++;
    }
    blocks.push({ ev, start: i, count });
    i += count;
  }
  return blocks;
}

/** Display-layer clip for stream rows: the backend already caps the stored
 *  preview at 100 chars, but 100 mono chars still overflow a row visually,
 *  so rows render an even shorter cut with an explicit ellipsis. Detail
 *  panels always read the full stored content. */
function rowClip(s: string, n = 60): string {
  return s.length > n ? `${s.slice(0, n)}…` : s;
}

/** Signed elapsed time between two recorded timestamps, as m:ss.mmm --
 *  the offset of an event from the session's first recorded event. */
function relOffset(from: number | string, to: number | string): string {
  const a = typeof from === "number" ? from : Date.parse(from);
  const b = typeof to === "number" ? to : Date.parse(to);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return "—";
  let ms = b - a;
  const sign = ms < 0 ? "-" : "";
  ms = Math.abs(ms);
  const m = Math.floor(ms / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  const frac = ms % 1000;
  return `${sign}${m}:${String(s).padStart(2, "0")}.${String(frac).padStart(3, "0")}`;
}

/** `YYYY-MM-DD HH:MM:SS.mmm` -- the timing tab's start-time stamp, precise
 *  to the millisecond like the reference inspector. */
function exactStamp(ms: number): string {
  const base = formatConfiguredDateTime(ms, { seconds: true });
  const frac = String(new Date(ms).getMilliseconds()).padStart(3, "0");
  return `${base}.${frac}`;
}

/** Compact duration label: `450 ms` / `1.5 s` / `2 m`. */
function tickLabel(ms: number): string {
  if (ms >= 60000) {
    const m = ms / 60000;
    return `${Number.isInteger(m) ? m : m.toFixed(1)} m`;
  }
  if (ms >= 1000) {
    const s = ms / 1000;
    return `${Number.isInteger(s) ? s : s.toFixed(1)} s`;
  }
  return `${Math.round(ms)} ms`;
}

/** Strip geometry: one fixed-width block per event in stream order (DeepSeek
 *  Harness sequence strip), with the track scrolling horizontally instead of
 *  compressing a long session into unreadable slivers. */
const STRIP_SLOT_PITCH = 27;
const STRIP_SLOT_WIDTH = 25;

export class TracePage {
  readonly root: HTMLElement;
  readonly categoryId: string;
  readonly moduleId: string;
  readonly sid: string;
  private readonly opts: TracePageOptions;
  private events: TraceEvent[] = [];
  /** Display units derived from `events` (identical crash runs folded). */
  private blocks: TraceBlock[] = [];
  /** Turn index -> that turn's detail entries (null = fetch failed). */
  private turnCache = new Map<number, TraceMessage[] | null>();
  private selected = -1;
  private tab: DetailTab = "overview";
  /** Current page of the event list (PAGE_SIZE blocks per page). */
  private listPage = 1;
  /** Active strip range as inclusive block-index bounds (null = no range,
   *  show all). */
  private range: [number, number] | null = null;
  /** Strip geometry cached for pixel→slot mapping during a drag. */
  private stripScale: { pitch: number; count: number } | null = null;
  /** Live drag state: start X, current X, and whether the mouse moved. */
  private drag: { startX: number; curX: number; moved: boolean; rowRect: DOMRect } | null = null;
  /** Live-refresh state: debounce timer + in-flight guard, fed by the
   *  `encre-session-activity` signal while the traced session is answering. */
  private activityTimer: number | null = null;
  private refreshing = false;
  private refreshPending = false;
  private destroyed = false;

  constructor(parent: HTMLElement, opts: TracePageOptions) {
    this.opts = opts;
    this.categoryId = opts.categoryId;
    this.moduleId = opts.moduleId;
    this.sid = opts.sid;
    this.root = document.createElement("div");
    this.root.className = `dc-page${opts.embedded ? " dc-trace-page--embedded" : ""}`;
    parent.appendChild(this.root);
    this.renderSkeleton();
    this.root.addEventListener("click", (e) => this.onClick(e as MouseEvent));
    this.root.addEventListener("mousedown", (e) => this.onStripMouseDown(e as MouseEvent));
    this.root.addEventListener("wheel", (e) => this.onStripWheel(e as WheelEvent), { passive: false });
    window.addEventListener("encre-session-activity", this.onActivity as EventListener);

    void this.load().catch(() => {
      this.renderCrumbs(null);
      this.renderStrip();
      this.paintMain("");
    });
  }

  destroy(): void {
    this.destroyed = true;
    window.removeEventListener("encre-session-activity", this.onActivity as EventListener);
    if (this.activityTimer !== null) window.clearTimeout(this.activityTimer);
    this.root.remove();
  }

  /** Replace the event list and rebuild the folded display units. */
  private setEvents(events: TraceEvent[]): void {
    this.events = events;
    this.blocks = foldEvents(events);
    this.listPage = 1;
    if (this.range) {
      const last = this.blocks.length - 1;
      if (last < 0) this.range = null;
      else this.range = [Math.min(this.range[0], last), Math.min(this.range[1], last)];
    }
  }

  private async load(): Promise<void> {
    const data = await this.opts.provider.fetchSessionTrace(this.opts.sid);
    if (this.destroyed) return;
    if (data && !data.error) {
      this.setEvents(data.events ?? []);
      this.opts.onTitle?.(data.name || this.opts.sid);
      this.renderCrumbs(data.name);
      this.renderStrip();
      this.renderList();
    } else {
      this.renderCrumbs(data ? undefined : null);
      this.renderStrip();
      this.paintMain(data?.error ?? "");
    }
  }

  // --- live refresh ---------------------------------------------------------

  /** Activity signal from the stream: a run/tool/turn boundary happened in
   *  SOME session -- only the traced one matters here. Debounced so a burst
   *  of tool events triggers one refresh, not one per event. */
  private onActivity = (e: CustomEvent): void => {
    const detail = e.detail as { session_id?: string } | undefined;
    if (detail?.session_id !== this.sid) return;
    if (this.activityTimer !== null) return;
    this.activityTimer = window.setTimeout(() => {
      this.activityTimer = null;
      void this.refresh();
    }, REFRESH_DEBOUNCE_MS);
  };

  /** Re-fetch the overview and repaint, preserving the open detail panel,
   *  the strip range (block slots are append-only, so their indices stay
   *  valid while a session is answering) and the current selection. */
  private async refresh(): Promise<void> {
    if (this.refreshing) {
      this.refreshPending = true;
      return;
    }
    this.refreshing = true;
    try {
      const data = await this.opts.provider.fetchSessionTrace(this.opts.sid);
      if (this.destroyed || !data || data.error) return;
      this.setEvents(data.events ?? []);
      // In-flight turns rewrite their files: cached turn bodies are stale.
      this.turnCache.clear();
      this.renderCrumbs(data.name);
      this.renderStrip();
      this.renderList();
      if (this.selected >= this.events.length) {
        // The selection vanished (should not happen on an append-only feed,
        // but never leave a dangling detail panel).
        this.selected = -1;
        this.root.querySelector(".dc-trace-body")?.classList.remove("has-detail");
      } else if (this.selected >= 0 && this.root.querySelector(".dc-trace-body")?.classList.contains("has-detail")) {
        void this.selectEvent(this.selected);
      }
    } finally {
      this.refreshing = false;
      if (this.refreshPending) {
        this.refreshPending = false;
        this.onActivity({ detail: { session_id: this.sid } } as CustomEvent);
      }
    }
  }

  // --- shell --------------------------------------------------------------

  private renderSkeleton(): void {
    this.root.innerHTML = `
      ${this.opts.hideCrumbs ? "" : `<div class="dc-page-bar"><div class="dc-crumb-slot"></div></div>`}
      <div class="dc-trace-strip"></div>
      <div class="dc-trace-body">
        <div class="dc-trace-listwrap">${loadingCenter()}</div>
        <div class="dc-trace-main"></div>
      </div>`;
    this.renderCrumbs();
  }

  /** Four-level breadcrumb; the session name lands once the overview does. */
  private renderCrumbs(name?: string | null): void {
    if (this.opts.hideCrumbs) return;
    const slot = this.root.querySelector(".dc-crumb-slot");
    if (!slot) return;
    renderCrumbs(slot as HTMLElement, [
      { label: t("settings.dataCenter"), onActivate: () => this.opts.onRoot() },
      { label: t("datacenter.category.runtime"), onActivate: () => this.opts.onBack() },
      // The module level follows the entry path: a conversation opened from
      // a workspace reads Workspace, one opened from the sessions list reads
      // Sessions -- same trace page, breadcrumb follows where you came from.
      { label: t(MODULES[this.opts.moduleId]?.labelKey ?? "datacenter.module.sessions"), onActivate: () => this.opts.onBack() },
      { label: name === undefined ? this.opts.sid.slice(0, 8) : name || this.opts.sid.slice(0, 8) },
    ]);
  }

  /**
   * The event strip -- a DeepSeek-Harness-style sequence toolbar: a gutter
   * labels three lanes (Input: system + user messages, Model: assistant
   * messages, Tool: tool calls and tool-result messages) and every display
   * block owns one fixed-width slot at its stream position on the matching
   * lane. A run of identical crash placeholders folds into ONE striped slot
   * (matching the `× N` row in the list) so repeated crashes never flood the
   * strip and hide the rest of the session. The track scrolls horizontally
   * (wheel included) instead of squeezing a long session into slivers.
   * Dragging across the track shades a block window and filters the stream
   * list; a plain click on empty track clears the range, a click on a block
   * selects its first event in the stream.
   */
  private renderStrip(): void {
    const strip = this.root.querySelector(".dc-trace-strip");
    if (!strip) return;
    if (!this.blocks.length) {
      strip.innerHTML = "";
      this.stripScale = null;
      return;
    }
    const count = this.blocks.length;
    const pitch = STRIP_SLOT_PITCH;
    this.stripScale = { pitch, count };

    // Lane ownership is exhaustive: every block lands in exactly one lane.
    const lanes: Array<{ cls: string; labelKey: string; pick: (ev: TraceEvent) => boolean }> = [
      {
        cls: "input",
        labelKey: "datacenter.traceLaneInput",
        pick: (ev) => ev.kind === "msg" && (ev.role === "user" || ev.role === "system"),
      },
      {
        cls: "model",
        labelKey: "datacenter.traceLaneModel",
        pick: (ev) => ev.kind === "msg" && ev.role === "assistant",
      },
      {
        cls: "tool",
        labelKey: "datacenter.traceLaneTool",
        pick: (ev) => ev.kind === "call"
          || (ev.kind === "msg" && ev.role !== "user" && ev.role !== "system" && ev.role !== "assistant"),
      },
    ];

    const seg = (slot: number, block: TraceBlock): string => {
      const ev = block.ev;
      const dur = ev.end > ev.ts ? ev.end - ev.ts : 0;
      const base = ev.kind === "call"
        ? `${ev.name ?? ""}${dur > 0 ? ` · ${tickLabel(dur)}` : ""}`
        : `${roleLabel(ev.role ?? "")}${dur > 0 ? ` · ${tickLabel(dur)}` : ""}`;
      const label = block.count > 1 ? `${base} × ${block.count}` : base;
      const err = ev.error ? " dc-strip-seg--err" : "";
      const fold = block.count > 1 ? " dc-strip-seg--fold" : "";
      const sel = this.selected >= block.start && this.selected < block.start + block.count ? " selected" : "";
      return `<button class="dc-strip-seg${err}${fold}${sel}" data-ev="${block.start}" data-tooltip="${escapeAttr(label)}" style="left:${slot * pitch}px;width:${STRIP_SLOT_WIDTH}px"></button>`;
    };

    // The shaded range window in slot coordinates; empty until a drag.
    const rangeHtml = this.range ? (() => {
      const a = Math.max(0, Math.min(count - 1, this.range[0]));
      const b = Math.max(a, Math.min(count - 1, this.range[1]));
      return `<div class="dc-strip-range" style="left:${a * pitch}px;width:${(b - a + 1) * pitch - 2}px"></div>`;
    })() : "";

    const gutter = lanes.map((lane) =>
      `<span class="dc-strip-label dc-strip-label--${lane.cls}">${escapeHtml(t(lane.labelKey))}</span>`,
    ).join("");
    const rows = lanes.map((lane) => {
      const segs = this.blocks.map((b, slot) => (lane.pick(b.ev) ? seg(slot, b) : "")).join("");
      return `<div class="dc-strip-row dc-strip-row--${lane.cls}">${segs}${rangeHtml}</div>`;
    }).join("");
    strip.innerHTML = `<div class="dc-strip-box"><div class="dc-strip-gutter">${gutter}</div>`
      + `<div class="dc-strip-viewport"><div class="dc-strip-tracks" style="width:${count * pitch}px">${rows}</div></div></div>`;
  }

  // --- stream list --------------------------------------------------------

  /** Display blocks inside the strip's selected slot window (null range =
   *  all). Slots are block indices, so the filter matches exactly the blocks
   *  the strip shades. */
  private visibleBlocks(): TraceBlock[] {
    if (!this.range) return this.blocks;
    const [a, b] = this.range;
    return this.blocks.slice(a, b + 1);
  }

  private renderList(): void {
    const wrap = this.root.querySelector(".dc-trace-listwrap");
    if (!wrap) return;
    const blocks = this.visibleBlocks();
    if (!blocks.length) {
      this.listPage = 1;
      // Empty / filtered-empty page state follows the project standard: no
      // framed panel or table, just the unified centred empty state with the
      // module's own icon.
      wrap.innerHTML = emptyState(
        this.emptyIcon(),
        escapeHtml(this.events.length ? t("datacenter.traceNoMatch") : t("datacenter.traceNoTurns")),
      );
      return;
    }
    const pages = pagerPages(blocks.length, PAGE_SIZE);
    this.listPage = Math.min(Math.max(1, this.listPage), pages);
    const start = (this.listPage - 1) * PAGE_SIZE;
    const pageBlocks = blocks.slice(start, start + PAGE_SIZE);
    // One row per display block. Identical crash runs are already folded by
    // `foldEvents` (same units as the strip), so a ×N run renders one row
    // with a count badge. Turn labels are decided per rendered row, so a
    // label never lands on a row that got folded away.
    const html: string[] = [];
    let lastTurn = -1;
    for (const block of pageBlocks) {
      const { ev, start: idx, count } = block;
      const sel = this.selected >= idx && this.selected < idx + count ? " selected" : "";
      const turn = ev.turn !== lastTurn
        ? `<span class="dc-trace-turnlabel">${escapeHtml(t("datacenter.traceTurn", { n: String(ev.turn) }))}</span>`
        : `<span class="dc-trace-turnslot"></span>`;
      lastTurn = ev.turn;
      const dup = count > 1
        ? `<span class="badge">× ${count}</span>`
        : "";
      // div, not button: button content is not text-selectable, and the
      // stream is exactly where an operator wants to copy an argument or
      // an error line. The click delegation does not care either way.
      if (ev.kind === "call") {
        const err = ev.error ? " is-error" : "";
        html.push(`<div class="dc-trace-row${err}${sel}" data-ev="${idx}">`
          + statusDot(err ? "status-dot--attention" : "")
          + turn
          + `<span class="badge badge-info">${escapeHtml(t("datacenter.traceRoleTool"))}</span>`
          + `<span class="dc-trace-row-text"><span class="dc-trace-row-call"><span class="dc-trace-row-name"># ${escapeHtml(ev.name ?? "")}</span> ${escapeHtml(rowClip(ev.args ?? ""))}</span>`
          + `<span class="dc-trace-row-lead"></span>`
          + `<span class="dc-trace-arrow">${lucideIcon("arrow-right", "lucide lucide-sm")}</span>`
          + `<span class="dc-trace-row-result">${escapeHtml(rowClip(ev.result ?? ""))}</span></span>`
          + dup
          + `</div>`);
      } else {
        const role = ev.role ?? "";
        html.push(`<div class="dc-trace-row${ev.error ? " is-error" : ""}${sel}" data-ev="${idx}">`
          + statusDot(ev.error ? "status-dot--attention" : "")
          + turn
          + `<span class="badge">${escapeHtml(roleLabel(role))}</span>`
          + `<span class="dc-trace-row-text"><span class="dc-trace-row-msg">${escapeHtml(rowClip(ev.preview ?? ""))}</span></span>`
          + dup
          + `</div>`);
      }
    }
    wrap.innerHTML = `${html.join("")}${pagerHtml(this.listPage, pages)}`;
  }

  // --- detail panel -------------------------------------------------------

  private async getTurn(turn: number): Promise<TraceMessage[] | null> {
    if (this.turnCache.has(turn)) return this.turnCache.get(turn) ?? null;
    let data: Awaited<ReturnType<DataProvider["fetchSessionTrace"]>> | null = null;
    try {
      data = await this.opts.provider.fetchSessionTrace(this.opts.sid, turn);
    } catch {
      data = null;
    }
    const entries = data && !data.error ? (data.entries ?? null) : null;
    this.turnCache.set(turn, entries);
    return entries;
  }

  /** Module icon used by every empty state on this page (never a generic inbox). */
  private emptyIcon(): string {
    const icon = MODULES[this.opts.moduleId]?.icon;
    return icon && icon !== "subagent" ? icon : "message-square";
  }

  private paintMain(err: string): void {
    const verdict = err === "not_found" || err === "no_turns" || err === "bad_turn"
      ? t("datacenter.traceNoTurns")
      : t("datacenter.traceLoadFail");
    // Load failure fills the stream area (full width) -- the detail panel
    // only exists while a row is selected.
    const wrap = this.root.querySelector(".dc-trace-listwrap");
    if (wrap) wrap.innerHTML = emptyState(this.emptyIcon(), escapeHtml(verdict));
    this.refreshIcons();
  }

  private async selectEvent(i: number, keepTab = false): Promise<void> {
    this.selected = i;
    // Fresh row clicks reset to the first tab; a tab switch re-renders the
    // SAME event and must keep the tab the user just clicked, or the panel
    // would snap back to the first tab and look like a dead button.
    if (!keepTab) this.tab = "overview";
    for (const el of Array.from(this.root.querySelectorAll(".dc-trace-row"))) {
      el.classList.toggle("selected", Number((el as HTMLElement).dataset.ev) === i);
    }
    for (const el of Array.from(this.root.querySelectorAll(".dc-strip-seg"))) {
      el.classList.toggle("selected", Number((el as HTMLElement).dataset.ev) === i);
    }
    const ev = this.events[i];
    const main = this.root.querySelector(".dc-trace-main");
    if (!main || !ev) return;
    // The detail panel materializes on demand: hidden until a row is
    // clicked, gone again when the selection closes.
    this.root.querySelector(".dc-trace-body")?.classList.add("has-detail");
    (main as HTMLElement).innerHTML = loadingCenter();

    const entries = await this.getTurn(ev.turn);
    if (!entries || entries.length === 0) {
      (main as HTMLElement).innerHTML = `<div class="dc-trace-empty">${emptyState(this.emptyIcon(), escapeHtml(t("datacenter.traceNoTurns")))}</div>`;
      this.refreshIcons();
      return;
    }
    (main as HTMLElement).innerHTML = this.detailHtml(ev, entries, i);
    this.refreshIcons();
  }

  /** The four-tab detail panel for one event, built from the turn's
   *  verbatim entries. */
  private detailHtml(ev: TraceEvent, entries: TraceMessage[], idx: number): string {
    const entry = entries[ev.step - 1] ?? null;
    let call: { id: string; name: string; arguments: string } | null = null;
    let resultEntry: TraceMessage | null = null;
    if (ev.kind === "call" && entry && entry.role === "assistant") {
      call = (entry.tool_calls ?? [])[ev.call] ?? null;
      if (call?.id) {
        for (let j = ev.step - 1; j < entries.length; j++) {
          if (entries[j].tool_call_id === call.id) {
            resultEntry = entries[j];
            break;
          }
        }
      }
    }
    const body = entry ? this.bodyText(entry) : "";
    const resultBody = resultEntry ? this.bodyText(resultEntry) : (ev.result ?? "");
    const dur = ev.end > ev.ts ? ev.end - ev.ts : 0;

    const head = `<div class="dc-trace-dhead">`
      + `<span class="badge${ev.kind === "call" ? " badge-info" : ""}">`
      + `${escapeHtml(ev.kind === "call" ? t("datacenter.traceRoleTool") : roleLabel(ev.role ?? ""))}</span>`
      + `<span class="dc-trace-dstep">${escapeHtml(t("datacenter.traceStep", { t: String(ev.turn), s: String(ev.step) }))}</span>`
      + `<button class="dc-trace-close" data-close>${lucideIcon("x")}</button>`
      + `</div>`;

    const tabs: Array<{ id: DetailTab; label: string; show: boolean }> = [
      { id: "overview", label: t("datacenter.traceTabOverview"), show: true },
      { id: "code", label: t("datacenter.traceTabCode"), show: true },
      { id: "result", label: t("datacenter.traceTabResult"), show: ev.kind === "call" },
      { id: "timing", label: t("datacenter.traceTabTiming"), show: true },
    ];
    const tabBar = `<div class="dc-trace-tabs seg" role="tablist">${tabs.filter((x) => x.show).map((x) =>
      `<button class="dc-trace-tab seg-item${x.id === this.tab ? " active" : ""}" role="tab" aria-selected="${x.id === this.tab}" data-tab="${x.id}">${escapeHtml(x.label)}</button>`
    ).join("")}</div>`;

    // Per-tab body. Title: the call's name, or the text's first line.
    const title = (ev.kind === "call" ? (ev.name ?? "") : (body.split("\n")[0] ?? "")).slice(0, 120);
    // Level: where the event came from. A tool call's parent is the
    // assistant message that issued it -- the nearest assistant msg event
    // in the same turn -- and that row is clickable, walking one level up
    // exactly like the reference's `assistant message >` breadcrumb.
    const roleLabel0 = ev.kind === "call"
      ? t("datacenter.traceLvlAssistant")
      : ev.role === "assistant" ? t("datacenter.traceLvlAssistant")
        : ev.role === "user" ? t("datacenter.traceLvlUser")
          : ev.role === "system" ? t("datacenter.traceSystem")
            : t("datacenter.traceToolResult");
    let parentIdx = -1;
    if (ev.kind === "call") {
      for (let j = idx - 1; j >= 0; j--) {
        const p = this.events[j];
        if (p.kind === "msg" && p.role === "assistant" && p.turn === ev.turn) {
          parentIdx = j;
          break;
        }
      }
    }
    const levelRow = parentIdx >= 0
      ? `<button class="dc-trace-kv" data-goto="${parentIdx}">`
        + `<span class="dc-trace-kv-k">${escapeHtml(t("datacenter.traceLevel"))}</span>`
        + `<span class="dc-trace-kv-v">${escapeHtml(roleLabel0)}<i data-lucide="chevron-right" class="lucide lucide-sm"></i></span></button>`
      : `<div class="dc-trace-kv"><span class="dc-trace-kv-k">${escapeHtml(t("datacenter.traceLevel"))}</span><span class="dc-trace-kv-v">${escapeHtml(roleLabel0)}</span></div>`;
    // An assistant message lists the tool calls it issued -- every chip
    // jumps to the matching call event (same turn + step + call index),
    // which is the real navigation an agent trace needs.
    let toolCallRows = "";
    if (ev.kind === "msg" && ev.role === "assistant" && entry?.tool_calls?.length) {
      const chips = entry.tool_calls.map((tc, n) => {
        let callIdx = -1;
        for (let j = idx + 1; j < this.events.length; j++) {
          const c = this.events[j]!;
          if (c.turn !== ev.turn) break;
          if (c.kind === "call" && c.step === ev.step && c.call === n) {
            callIdx = j;
            break;
          }
        }
        const label = `# ${tc.name ?? ""}`;
        return callIdx >= 0
          ? `<button class="dc-trace-toolchip" data-goto="${callIdx}">${escapeHtml(label)}<i data-lucide="chevron-right" class="lucide lucide-sm"></i></button>`
          : `<span class="dc-trace-toolchip">${escapeHtml(label)}</span>`;
      }).join("");
      toolCallRows = `<div class="dc-trace-kv"><span class="dc-trace-kv-k">${escapeHtml(t("datacenter.traceRoleTool"))}</span><span class="dc-trace-toolchips">${chips}</span></div>`;
    }
    let content = "";
    if (this.tab === "overview") {
      // Real-agent layout: heading, where the event sits, then the actual
      // payload. No status/start/duration rows here -- facts live in Timing,
      // errors are already carried by the result text and the row tint.
      const blocks: string[] = [];
      if (title) blocks.push(`<div class="dc-trace-dtitle">${escapeHtml(title)}</div>`);
      blocks.push(levelRow);
      if (toolCallRows) blocks.push(toolCallRows);
      if (ev.kind === "call") {
        if (ev.args) blocks.push(this.codeBlock(ev.args, t("datacenter.traceTabCode"), true));
        if (resultBody) blocks.push(this.codeBlock(resultBody, t("datacenter.traceTabResult")));
        else blocks.push(`<div class="dc-trace-nonote">${escapeHtml(t("datacenter.traceNoResult"))}</div>`);
      } else if (body) {
        blocks.push(this.codeBlock(body, t("datacenter.tracePreview")));
      }
      content = blocks.join("");
    } else if (this.tab === "code") {
      if (ev.kind === "call") {
        const raw = call?.arguments ?? ev.args ?? "";
        content = raw
          ? this.codeBlock(this.prettyJson(raw) ?? raw, t("datacenter.traceTabCode"), true)
          : `<div class="dc-trace-nonote">${escapeHtml(t("datacenter.traceNoResult"))}</div>`;
      } else {
        // The message's raw recorded body, exactly as the turn file kept
        // it (role/name/timestamps/text/tool_calls/blocks), pretty-printed.
        const raw = entry ? JSON.stringify(entry, null, 2) : "";
        content = raw
          ? this.codeBlock(raw, t("datacenter.traceRawContent"), true)
          : `<div class="dc-trace-nonote">${escapeHtml(t("datacenter.traceNoResult"))}</div>`;
      }
    } else if (this.tab === "result") {
      content = resultBody
        ? this.codeBlock(resultBody, t("datacenter.traceTabResult"))
        : `<div class="dc-trace-nonote">${escapeHtml(t("datacenter.traceNoResult"))}</div>`;
    } else {
      // Timing tab, all real data: absolute start/end, wall duration, the
      // event's offset from the session's first event, its position in the
      // recorded sequence, and its turn/step coordinates.
      const firstTs = this.events[0]?.ts ?? "";
      const kv = (k: string, v: string, mono = true): string =>
        `<div class="dc-trace-kv"><span class="dc-trace-kv-k">${escapeHtml(k)}</span>`
        + `<span class="dc-trace-kv-v${mono ? " dc-trace-kv-mono" : ""}">${escapeHtml(v)}</span></div>`;
      content = kv(t("datacenter.traceStartTime"), ev.ts ? exactStamp(ev.ts) : "—")
        + kv(t("datacenter.traceEndTime"), ev.end > ev.ts ? exactStamp(ev.end) : "—")
        + kv(t("datacenter.traceDuration"), dur ? `${dur} ms` : "—")
        + kv(t("datacenter.traceRelOffset"), ev.ts && firstTs ? relOffset(firstTs, ev.ts) : "—")
        + kv(t("datacenter.traceEventPos"), `${idx + 1} / ${this.events.length}`)
        + kv(t("datacenter.traceTimingSrc"), t("datacenter.traceTimingSrcVal"), false);
    }

    return `<div class="dc-trace-detail">${head}${tabBar}<div class="dc-trace-dbody">${content}</div></div>`;
  }

  /** The message body's text: block lists render their text blocks plus an
   *  honest placeholder per omitted non-text payload (core reduces every
   *  non-text block to its type marker). */
  private bodyText(m: TraceMessage): string {
    if (m.blocks?.length) {
      const parts: string[] = [];
      for (const b of m.blocks) {
        const btype = String(b["type"] ?? "unknown");
        if (btype === "text") parts.push(String(b["text"] ?? ""));
        else parts.push(`[${btype}: ${t("datacenter.tracePayloadOmitted")}]`);
      }
      return parts.join("\n");
    }
    return m.text ?? "";
  }

  /** Pretty-printed JSON when the payload parses; the raw string otherwise
   *  (arguments are model-written and not always valid JSON). */
  private prettyJson(raw: string): string | null {
    try {
      const parsed = JSON.parse(raw);
      return JSON.stringify(parsed, null, 2);
    } catch {
      return null;
    }
  }

  /** A section body with the universal code-copy button -- the same
   *  `.code-copy` affordance + `data-code` + flash checkmark every markdown
   *  surface uses (`handleCodeCopyClick` handles it in `onClick`). Long
   *  bodies fold; `numbered` renders the DeepSeek-style line-number gutter. */
  private codeBlock(text: string, label: string, numbered = false): string {
    const long = text.length > FOLD_THRESHOLD;
    const open = long ? "" : " is-open";
    const body = numbered
      ? `<div class="dc-trace-code${open}">${this.numberedLines(text)}</div>`
      : `<pre class="dc-trace-pre${open}">${escapeHtml(text)}</pre>`;
    return `<div class="dc-trace-fold">`
      + `<div class="dc-trace-sechead"><span class="dc-trace-sechead-t">${escapeHtml(label)}</span>`
      + `<span class="dc-trace-sechead-actions">`
      + (long ? `<button class="dc-trace-more" data-more>${escapeHtml(t("datacenter.traceShowAll"))}</button>` : "")
      + `<button class="btn-icon btn-icon--msg code-copy" type="button" data-tooltip="${escapeAttr(t("chat.copy"))}" data-code="${escapeHtml(text)}"><i data-lucide="copy" class="lucide lucide-sm"></i></button>`
      + `</span></div>`
      + body
      + `</div>`;
  }

  /** One row per line: gutter number + text, empty lines kept visible. */
  private numberedLines(text: string): string {
    return text.split("\n").map((ln, i) =>
      `<div class="dc-trace-cl"><span class="dc-trace-ln">${i + 1}</span><span class="dc-trace-cl-t">${escapeHtml(ln.length ? ln : " ")}</span></div>`,
    ).join("");
  }

  // --- delegated events ---------------------------------------------------

  private onClick(e: MouseEvent): void {
    // The universal code-copy affordance first: `.code-copy` buttons carry
    // their raw text in `data-code`, flash the shared checkmark and toast on
    // failure -- exactly what every markdown surface does.
    if (handleCodeCopyClick(e)) return;
    const target = e.target as HTMLElement;

    const close = target.closest("[data-close]") as HTMLElement | null;
    if (close) {
      this.selected = -1;
      this.root.querySelector(".dc-trace-body")?.classList.remove("has-detail");
      for (const el of Array.from(this.root.querySelectorAll(".dc-trace-row.selected, .dc-strip-seg.selected"))) {
        el.classList.remove("selected");
      }
      return;
    }

    const more = target.closest("[data-more]") as HTMLElement | null;
    if (more) {
      const pre = more.closest(".dc-trace-fold")?.querySelector(".dc-trace-pre");
      const opened = pre?.classList.toggle("is-open");
      more.textContent = opened
        ? t("datacenter.traceCollapse")
        : t("datacenter.traceShowAll");
      return;
    }

    const tab = target.closest("[data-tab]") as HTMLElement | null;
    if (tab) {
      this.tab = tab.dataset.tab as DetailTab;
      if (this.selected >= 0) void this.selectEvent(this.selected, true);
      return;
    }

    const goto = target.closest("[data-goto]") as HTMLElement | null;
    if (goto) {
      const i = Number(goto.dataset.goto);
      if (Number.isFinite(i) && i >= 0 && i < this.events.length) {
        void this.selectEvent(i);
        const row = this.root.querySelector(`.dc-trace-row[data-ev="${i}"]`);
        row?.scrollIntoView({ block: "nearest" });
      }
      return;
    }

    const pageBtn = target.closest("[data-page]") as HTMLButtonElement | null;
    if (pageBtn && !pageBtn.disabled) {
      const blocks = this.visibleBlocks();
      const pages = pagerPages(blocks.length, PAGE_SIZE);
      const next = pageBtn.dataset.page === "prev"
        ? this.listPage - 1
        : pageBtn.dataset.page === "next"
          ? this.listPage + 1
          : this.listPage;
      if (next >= 1 && next <= pages && next !== this.listPage) {
        this.listPage = next;
        this.renderList();
        this.root.querySelector(".dc-trace-listwrap")?.scrollTo({ top: 0 });
      }
      return;
    }

    const evEl = target.closest("[data-ev]") as HTMLElement | null;
    if (evEl) {
      const i = Number(evEl.dataset.ev);
      if (Number.isFinite(i)) {
        void this.selectEvent(i);
        const row = this.root.querySelector(`.dc-trace-row[data-ev="${i}"]`);
        row?.scrollIntoView({ block: "nearest" });
      }
    }
  }

  // --- strip range selection (sequence-strip style) ------------------------

  /** Mousedown inside the strip starts a potential range drag. The x mapping
   *  uses the track content rect (already offset by horizontal scroll), so
   *  the same slot scale applies at any scroll position. The window-level
   *  move/up handlers finalize it. A click without movement is left to the
   *  click delegation (block select; empty track clears the range). */
  private onStripMouseDown(e: MouseEvent): void {
    const strip = this.root.querySelector(".dc-trace-strip");
    if (!strip || !strip.contains(e.target as Node)) return;
    const tracks = this.root.querySelector(".dc-strip-tracks") as HTMLElement | null;
    if (!tracks || !this.stripScale) return;
    e.preventDefault();
    const rowRect = tracks.getBoundingClientRect();
    this.drag = { startX: e.clientX, curX: e.clientX, moved: false, rowRect };
    // Ensure every lane carries an overlay element for the live drag to shape;
    // an existing range's overlays are reused and reshaped from scratch.
    for (const r of Array.from(this.root.querySelectorAll(".dc-strip-row"))) {
      if (!r.querySelector(".dc-strip-range")) {
        const el = document.createElement("div");
        el.className = "dc-strip-range";
        r.appendChild(el);
      }
    }
    const onMove = (ev: MouseEvent): void => {
      if (!this.drag) return;
      this.drag.curX = ev.clientX;
      if (Math.abs(ev.clientX - this.drag.startX) > 3) this.drag.moved = true;
      if (this.drag.moved) this.drawDragOverlay();
    };
    const onUp = (ev: MouseEvent): void => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      const drag = this.drag;
      this.drag = null;
      if (!drag) return;
      if (!drag.moved) {
        // Plain click: a block selects its event via the click delegation;
        // empty track clears the active range.
        if (!(ev.target as HTMLElement).closest(".dc-strip-seg")) {
          if (this.range) {
            this.range = null;
            this.listPage = 1;
            this.renderStrip();
            this.renderList();
          }
        }
        return;
      }
      const a = this.pixelToSlot(Math.min(drag.startX, ev.clientX), drag.rowRect);
      const b = this.pixelToSlot(Math.max(drag.startX, ev.clientX), drag.rowRect);
      this.range = [a, b];
      this.listPage = 1;
      this.renderStrip();
      this.renderList();
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }

  /** Vertical wheel over the strip scrolls the track horizontally, so a long
   *  session is navigable without finding the scrollbar (Shift+wheel and
   *  trackpad horizontal gestures already arrive as deltaX). */
  private onStripWheel(e: WheelEvent): void {
    if (e.deltaX !== 0) return;
    const viewport = (e.target as HTMLElement).closest(".dc-strip-viewport") as HTMLElement | null;
    if (!viewport || viewport.scrollWidth <= viewport.clientWidth) return;
    viewport.scrollLeft += e.deltaY;
    e.preventDefault();
  }

  /** Map a client X to a display-block slot index via the track content rect. */
  private pixelToSlot(x: number, trackRect: DOMRect): number {
    const scale = this.stripScale!;
    const raw = Math.floor((x - trackRect.left) / scale.pitch);
    return Math.min(scale.count - 1, Math.max(0, raw));
  }

  /** Live overlay during a drag: shade every lane between start and cursor
   *  in track-content pixels. */
  private drawDragOverlay(): void {
    const drag = this.drag!;
    const a = Math.min(drag.startX, drag.curX);
    const b = Math.max(drag.startX, drag.curX);
    const left = Math.max(a, drag.rowRect.left) - drag.rowRect.left;
    const right = Math.min(b, drag.rowRect.right) - drag.rowRect.left;
    const width = Math.max(0, right - left);
    for (const el of Array.from(this.root.querySelectorAll(".dc-strip-range"))) {
      (el as HTMLElement).style.left = `${left}px`;
      (el as HTMLElement).style.width = `${width}px`;
    }
  }

  private refreshIcons(): void {
    const lucide = (window as unknown as { lucide?: { createIcons?: (o: { root: HTMLElement }) => void } }).lucide;
    lucide?.createIcons?.({ root: this.root });
  }
}
