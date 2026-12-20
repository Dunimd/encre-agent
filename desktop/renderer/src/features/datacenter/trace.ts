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
 * inspector, laid out exactly like a network debugger (Chrome Network):
 *
 *   [duration strip: assistant row / tool row, gutter labels + drag range select]
 *   [flat event stream]  |  [detail panel: Overview/Code/Result/Schema/Timing]
 *
 * The strip is a range selector: dragging across it shades a time window
 * and the stream below filters to the events inside it (a plain click
 * clears the range, a click on a segment selects that event). The stream
 * is one row per event -- a status dot, the `Round N` label at turn starts,
 * the role pill, then either narration text or `# name args → result` with
 * the result right-aligned (failures tinted red). Clicking a row (or a
 * strip segment) opens the five-tab detail card in the right-hand panel;
 * core supplies every value verbatim, and this page only formats, filters
 * and folds. Nothing here writes, edits or reorders anything.
 */

import { t } from "../i18n.js";
import { formatConfiguredDateTime } from "../../core/format.js";
import { escapeHtml } from "../../core/text.js";
import { renderCrumbs } from "../../ui/crumbs.js";
import { emptyState, loadingCenter, lucideIcon, statusDot } from "../../ui/primitives.js";
import { handleCodeCopyClick } from "../../chat/chat_markdown.js";
import { escapeAttr } from "./list.js";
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

/** Ruler tick label: `450 ms` / `1.5 s` / `2 m`, Chrome Network style. */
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

/** Segment tooltip duration: same units as the ruler. */
function durLabel(ms: number): string {
  return tickLabel(ms);
}

export class TracePage {
  readonly root: HTMLElement;
  readonly categoryId: string;
  readonly moduleId: string;
  readonly sid: string;
  private readonly opts: TracePageOptions;
  private events: TraceEvent[] = [];
  /** Turn index -> that turn's detail entries (null = fetch failed). */
  private turnCache = new Map<number, TraceMessage[] | null>();
  private selected = -1;
  private tab: DetailTab = "overview";
  /** Active strip range in event-time ms (null = no range, show all). */
  private range: [number, number] | null = null;
  /** Strip layout cache for pixel→stream-order mapping during a drag. */
  private stripScale: { slots: Array<{ start: number; end: number }>; total: number } | null = null;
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
    this.root.className = `dc-page dc-trace-page${opts.embedded ? " dc-trace-page--embedded" : ""}`;
    parent.appendChild(this.root);
    this.renderSkeleton();
    this.root.addEventListener("click", (e) => this.onClick(e as MouseEvent));
    this.root.addEventListener("mousedown", (e) => this.onStripMouseDown(e as MouseEvent));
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

  private async load(): Promise<void> {
    const data = await this.opts.provider.fetchSessionTrace(this.opts.sid);
    if (this.destroyed) return;
    if (data && !data.error) {
      this.events = data.events ?? [];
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
   *  the strip range (stream-order coordinates are append-only, so they
   *  stay valid while a session is answering) and the current selection. */
  private async refresh(): Promise<void> {
    if (this.refreshing) {
      this.refreshPending = true;
      return;
    }
    this.refreshing = true;
    try {
      const data = await this.opts.provider.fetchSessionTrace(this.opts.sid);
      if (this.destroyed || !data || data.error) return;
      this.events = data.events ?? [];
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
   * The duration strip, DeepSeek-style, doubling as a Chrome-Network range
   * selector: assistant (purple, top) and tools (amber, below), one discrete
   * block per event **packed in stream order** -- one content ends, the next
   * follows immediately, so the blocks tile the whole strip; each block's
   * width is its own duration's share of the run, and an instant event gets
   * the minimum sliver. A measured gap (proportional to the average slot,
   * clamped) keeps neighbouring blocks from reading as one fused ribbon,
   * even in a dense run. The box holds FOUR rows --
   * System prompt / Assistant / User / Tool -- and dragging ANYWHERE inside the
   * box shades a window on this stream-order scale and filters the list
   * to it; a plain click on empty box clears the range, a click on a
   * block selects that event in the stream.
   */
  private renderStrip(): void {
    const strip = this.root.querySelector(".dc-trace-strip");
    if (!strip) return;
    if (!this.events.length) {
      strip.innerHTML = "";
      this.stripScale = null;
      return;
    }

    // Layout pass: an effective [start, end) per event on a pure
    // stream-order scale. Weight = the event's own duration (min 1 unit
    // for instant events), blocks butt up against each other with no wall
    // --clock gaps, summing to exactly the full strip width.
    const slots: Array<{ ev: TraceEvent; i: number; start: number; end: number }> = [];
    let cursor = 0;
    for (let i = 0; i < this.events.length; i++) {
      const ev = this.events[i]!;
      const weight = Math.max(ev.end > ev.ts ? ev.end - ev.ts : 0, 1);
      slots.push({ ev, i, start: cursor, end: cursor + weight });
      cursor += weight;
    }
    const total = cursor;
    const pct = (t: number): number => (t / total) * 100;
    this.stripScale = { slots, total };

    // Block separation: ~40% of the average slot, clamped to [2px, 6px]. A
    // sparse trace therefore gets airy gaps while a dense one still shows
    // every block as its own bar instead of one fused ribbon. Measured on
    // the strip itself -- it is already in the DOM before its content is
    // replaced, so the first render measures the same width as any later one.
    const measured = (strip as HTMLElement).clientWidth;
    const boxWidth = measured > 0 ? measured - 32 : 768;
    const gap = Math.min(6, Math.max(2, (boxWidth / this.events.length) * 0.4));
    const seg = (s: { ev: TraceEvent; i: number; start: number; end: number }): string => {
      // Tooltip duration is the event's REAL wall-clock run time (the strip
      // scale itself is stream order, not time).
      const dur = s.ev.end > s.ev.ts ? s.ev.end - s.ev.ts : 0;
      const label = s.ev.kind === "call"
        ? `${s.ev.name ?? ""}${dur > 0 ? ` · ${durLabel(dur)}` : ""}`
        : `${roleLabel(s.ev.role ?? "")}${dur > 0 ? ` · ${durLabel(dur)}` : ""}`;
      const err = s.ev.error ? " dc-strip-seg--err" : "";
      const left = pct(s.start);
      const width = Math.max(0.5, pct(s.end) - left);
      // The separation is carved in the layout, not painted with a border:
      // half the gap is added to the left edge and the whole gap trimmed off
      // the width, so every block keeps the same air on both sides. A border
      // could not do this -- a block narrower than the border loses its whole
      // fill and the run fuses again.
      return `<button class="dc-strip-seg${err}" data-ev="${s.i}" data-tooltip="${escapeAttr(label)}" style="left:calc(${left}% + ${(gap / 2).toFixed(2)}px);width:calc(${width}% - ${gap.toFixed(2)}px)"></button>`;
    };
    // One row per role, in hierarchy order -- System prompt / Assistant / User /
    // Tool -- every event lands in exactly its own row, at the same
    // stream-order x as the other rows. The role is carried by the row's
    // hue (and the segment tooltip), not by a printed label.
    const rows: Array<{ cls: string; pick: (s: { ev: TraceEvent }) => boolean }> = [
      { cls: "system", pick: (s) => s.ev.kind === "msg" && s.ev.role === "system" },
      { cls: "assistant", pick: (s) => s.ev.kind === "msg" && s.ev.role === "assistant" },
      { cls: "user", pick: (s) => s.ev.kind === "msg" && s.ev.role === "user" },
      { cls: "tool", pick: (s) => s.ev.kind === "call" },
    ];
    // The shaded range window, mirrored into every row at the same
    // stream-order coordinates; empty until a drag draws it.
    const rangeHtml = this.range
      ? `<div class="dc-strip-range" style="left:${pct(this.range[0])}%;width:${Math.max(0.3, pct(this.range[1]) - pct(this.range[0]))}%"></div>`
      : "";
    const present: Array<{ cls: string; key: string }> = [];
    const rowHtml = rows.map((r) => {
      const segs = slots.filter((s) => r.pick(s)).map(seg).join("");
      // A role with no events in this session has no track at all -- an
      // empty tinted line is noise, not information.
      if (!segs) return "";
      present.push({ cls: r.cls, key: `datacenter.traceRole${r.cls.charAt(0).toUpperCase()}${r.cls.slice(1)}` });
      return `<div class="dc-strip-row dc-strip-row--${r.cls}">${segs}${rangeHtml}</div>`;
    }).join("");
    const legend = this.opts.embedded && present.length
      ? `<div class="dc-strip-legend">${present.map((item) =>
          `<span class="dc-strip-legend-item"><i class="dc-strip-dot dc-strip-dot--${item.cls}"></i>${escapeHtml(t(item.key))}</span>`,
        ).join("")}</div>`
      : "";
    strip.innerHTML = `${legend}<div class="dc-strip-box">${rowHtml}</div>`;
  }

  // --- stream list --------------------------------------------------------

  /** Events inside the strip's selected window (null range = all). The
   *  intersection test runs against the same stream-order slots the strip
   *  draws, so the filter matches exactly what is shaded. */
  private visible(): Array<{ ev: TraceEvent; i: number }> {
    const rows = this.events.map((ev, i) => ({ ev, i }));
    if (!this.range || !this.stripScale || this.stripScale.slots.length !== this.events.length) return rows;
    const [r0, r1] = this.range;
    return rows.filter(({ i }) => {
      const slot = this.stripScale!.slots[i]!;
      return slot.end >= r0 && slot.start <= r1;
    });
  }

  private renderList(): void {
    const wrap = this.root.querySelector(".dc-trace-listwrap");
    if (!wrap) return;
    const rows = this.visible();
    if (!rows.length) {
      wrap.innerHTML = `<div class="dc-trace-side-note">${escapeHtml(
        this.events.length ? t("datacenter.traceNoMatch") : t("datacenter.traceNoTurns"),
      )}</div>`;
      return;
    }
    // Rows render left to right, folding runs of identical crash
    // placeholders into one row with a count badge. Turn labels are decided
    // per rendered block (the block's first row opens a turn), so a label
    // never lands on a row that got folded away.
    const html: string[] = [];
    let lastTurn = -1;
    let k = 0;
    while (k < rows.length) {
      const { ev, i: idx } = rows[k]!;
      let count = 1;
      if (ev.error) {
        while (k + count < rows.length && sameCrashPlaceholder(ev, rows[k + count]!.ev)) count++;
      }
      const sel = idx === this.selected ? " selected" : "";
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
        html.push(`<div class="dc-trace-row dc-trace-row--tool${err}${sel}" data-ev="${idx}">`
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
        html.push(`<div class="dc-trace-row dc-trace-row--${escapeAttr(role)}${ev.error ? " is-error" : ""}${sel}" data-ev="${idx}">`
          + statusDot(ev.error ? "status-dot--attention" : "")
          + turn
          + `<span class="badge">${escapeHtml(roleLabel(role))}</span>`
          + `<span class="dc-trace-row-text"><span class="dc-trace-row-msg">${escapeHtml(rowClip(ev.preview ?? ""))}</span></span>`
          + dup
          + `</div>`);
      }
      k += count;
    }
    wrap.innerHTML = `<div class="dc-trace-list">${html.join("")}</div>`;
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

  private paintMain(err: string): void {
    const verdict = err === "not_found" || err === "no_turns" || err === "bad_turn"
      ? t("datacenter.traceNoTurns")
      : t("datacenter.traceLoadFail");
    // Load failure fills the stream area (full width) -- the detail panel
    // only exists while a row is selected.
    const wrap = this.root.querySelector(".dc-trace-listwrap");
    if (wrap) wrap.innerHTML = `<div class="dc-trace-empty">${emptyState("inbox", escapeHtml(verdict))}</div>`;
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
      (main as HTMLElement).innerHTML = `<div class="dc-trace-empty">${emptyState("inbox", escapeHtml(t("datacenter.traceNoTurns")))}</div>`;
      this.refreshIcons();
      return;
    }
    (main as HTMLElement).innerHTML = this.detailHtml(ev, entries, i);
    this.refreshIcons();
  }

  /** The five-tab detail panel for one event, built from the turn's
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
      ? `<button class="dc-trace-kv dc-trace-kv--goto" data-goto="${parentIdx}">`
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

  // --- strip range selection (Chrome-Network-style) ------------------------

  /** Mousedown anywhere inside the strip box starts a potential range drag
   *  -- the whole box is one selector surface, not just the rows (the x
   *  mapping uses the first row's track rect; every row shares the same
   *  stream-order scale). The window-level move/up handlers finalize it. A
   *  click without movement is left to the click delegation (segment
   *  select); a click on empty box clears the range. */
  private onStripMouseDown(e: MouseEvent): void {
    const strip = this.root.querySelector(".dc-trace-strip");
    if (!strip || !strip.contains(e.target as Node)) return;
    const row = this.root.querySelector(".dc-strip-row") as HTMLElement | null;
    if (!row || !this.stripScale) return;
    e.preventDefault();
    const rowRect = row.getBoundingClientRect();
    this.drag = { startX: e.clientX, curX: e.clientX, moved: false, rowRect };
    // Ensure both rows carry an overlay element for the live drag to shape;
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
        // Plain click: a segment selects its event via the click delegation;
        // empty strip clears the active range.
        if (!(ev.target as HTMLElement).closest(".dc-strip-seg")) {
          if (this.range) {
            this.range = null;
            this.renderStrip();
            this.renderList();
          }
        }
        return;
      }
      const t0 = this.pixelToTime(Math.min(drag.startX, ev.clientX), drag.rowRect);
      const t1 = this.pixelToTime(Math.max(drag.startX, ev.clientX), drag.rowRect);
      if (t1 - t0 <= 0) return;
      this.range = [t0, t1];
      this.renderStrip();
      this.renderList();
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }

  /** Map a client X to the stream-order scale via the strip row's rect. */
  private pixelToTime(x: number, rowRect: DOMRect): number {
    const scale = this.stripScale!;
    const pct = Math.min(1, Math.max(0, (x - rowRect.left) / rowRect.width));
    return pct * scale.total;
  }

  /** Live overlay during a drag: shade both rows between start and cursor. */
  private drawDragOverlay(): void {
    const drag = this.drag!;
    const a = Math.min(drag.startX, drag.curX);
    const b = Math.max(drag.startX, drag.curX);
    const left = ((Math.max(a, drag.rowRect.left) - drag.rowRect.left) / drag.rowRect.width) * 100;
    const right = ((Math.min(b, drag.rowRect.right) - drag.rowRect.left) / drag.rowRect.width) * 100;
    const width = Math.max(0, right - left);
    for (const el of Array.from(this.root.querySelectorAll(".dc-strip-range"))) {
      (el as HTMLElement).style.left = `${left}%`;
      (el as HTMLElement).style.width = `${width}%`;
    }
  }

  private refreshIcons(): void {
    const lucide = (window as unknown as { lucide?: { createIcons?: (o: { root: HTMLElement }) => void } }).lucide;
    lucide?.createIcons?.({ root: this.root });
  }
}
