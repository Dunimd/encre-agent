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
 * Pending dock — the square docks above the composer.
 *
 * Two independent docks sit on one row directly above the input wrapper:
 *
 *   - The MODE dock (left).  It has NO square and no upward panel: while a
 *     mode is ACTIVE it renders ONE bar, with the mode glyph as a plain icon
 *     at its leading edge (tight against the mode name) and the edit,
 *     pause/play and exit glyphs at the far end.  Entering a mode happens in
 *     the input box flow; the bar appears on the backend's `mode_changed`
 *     confirmation, carries the run state machine (running ⇄ paused, exit)
 *     and disappears the moment the mode is exited.  With no mode on, nothing
 *     renders.
 *   - The EXECUTION dock (right, hidden when nothing is queued).  Clicking
 *     its square expands a panel that lists rows from the live sources.
 *
 * Sources are anything that can pile up while a turn runs — the submit
 * queue today, background terminals and scheduled jobs wired the same way.
 * A source registers itself with `registerDockSource(dockId, source)` and
 * from then on owns nothing but its own data: the dock renders the rows,
 * the drag reorder, the foot (source icon | status | fold) and the hover
 * source-switch strip.  Adding a source never means touching this file.
 *
 * Panels are mutually exclusive: at most one dock panel is open at any
 * time.  The row machinery (PendingRow / PendingRowAction / drag reorder /
 * render-key repaint cache) is shared, so every source keeps the same
 * contract.
 */

import type { AppState, SlashDriveConfig } from "../core/types.js";
import { getState, subscribe } from "../core/state.js";
import { scheduleRender, RENDER_PRIORITY } from "../core/render_scheduler.js";
import { send } from "../core/ws.js";
import { t, onLocaleChange } from "./i18n.js";
import { escapeAttr as esc } from "../core/text.js";
import { lucideIcon, emptyState } from "../ui/primitives.js";
import { runListReorder } from "../ui/drag.js";

/** One button on the right edge of a row. */
export interface PendingRowAction {
  /** lucide icon name, e.g. "arrow-up". */
  icon: string;
  /** Style variant → `pending-row-{variant}` class (e.g. "guide", "send",
   *  "remove").  Omit for the neutral look. */
  variant?: "guide" | "send" | "remove";
  tooltip: string;
  run(index: number): void;
}

/** One row of the active source. */
export interface PendingRow {
  text: string;
  /** Full text shown on hover; defaults to `text`. */
  tooltip?: string;
  /** Extra cache entropy for state a row does not display (e.g. its mode). */
  key?: string;
  actions?: PendingRowAction[];
}

/**
 * A source — anything that can pile up while a turn runs.  One stable
 * contract every source implements.
 */
export interface PendingSource {
  id: string;
  /** lucide icon for this source (foot icon / switch strip). */
  icon: string;
  /** Leading icon per row; empty string hides it. Defaults to `icon`. */
  rowIcon?: string;
  /** Source tooltip — what the source is called. */
  name(): string;
  /** Status line in the foot; `count` is this source's row count. */
  status(count: number): string;
  /** Live read of the entries to list. Empty ⇒ the source is not live. */
  rows(): PendingRow[];
  /** AppState fields whose mutation should repaint the docks. */
  watch?: readonly (keyof AppState)[];
  /** Present ⇒ rows carry a drag handle and the new order lands here. */
  reorder?(from: number, to: number): void;
}

/** Run state of an active mode: entering lands in "running"; the pause
 *  button is the guarded transition running ⇄ paused; exiting deletes it. */
export type ModeRunState = "running" | "paused";

/** A dock square above the composer. */
export interface DockSpec {
  id: string;
  /** lucide fallback icon shown on the square when no source is active; an
   *  active source's own icon takes over while its rows are live. */
  icon: string;
  /** Square tooltip. */
  name(): string;
  /** Panel body text when the dock has no live sources (alwaysVisible docks). */
  emptyText?: () => string;
  /** Keep the square visible even with zero rows (reserved docks). */
  alwaysVisible?: boolean;
  /** Panel-only dock: no square and no pending sources.  The host owns the
   *  panel element (or lets the dock create an empty one) and opens/closes it
   *  through `setDockOpen`/`toggleDock`; it shares the dock layer, the
   *  `.dock-panel` surface and mutual exclusion with the queue panel. */
  panelOnly?: boolean;
  /** Existing element adopted as a panel-only dock's panel (moved into the
   *  dock layer on registration).  Ignored by square/source docks. */
  panelElement?: HTMLElement;
  /** Panel-only dock: fires when the panel opens or closes, including a close
   *  caused by another dock taking the selection. */
  onPanelToggle?(open: boolean): void;
  /** Mode dock branch: no square/panel.  It owns the persistent bar and the
   *  MSM run-state machine.  Queue docks keep the square+panel branch. */
  modeDock?: boolean;
  /** Mode dock only: fired on every state-machine transition (null = exited).
   *  Pure projection — the composer follows, the backend is never touched. */
  onModeChange?(modeId: string | null, state?: ModeRunState): void;
  /** Mode dock only: the bar's ✕ (the only user-initiated exit).  The host
   *  runs the terminal deactivate sequence; the dock then drops the entry. */
  onModeExit?(modeId: string): void;

  /** Mode dock only: the pause/start control.  Pause stops only the MSM; the
   *  SSM keeps running and finishes its round.  Start from idle starts both.
   *  `prompt` overrides the drive sentence for this start (the goal editor
   *  passes the NEW sentence it just saved, so the run never uses the stale
   *  one). */
  onModeRunState?(modeId: string, paused: boolean, prompt?: string): void;
  /** Mode dock only: localized tooltips for the bar's plain glyph controls. */
  modeLabels?: () => { edit: string; pause: string; resume: string; exit: string };
}

const docks: DockSpec[] = [];
const dockSources = new Map<string, PendingSource[]>();
/** Sources registered before their dock exists — attached on registerDock,
 *  so module init order never decides whether a source shows up. */
const queuedSources = new Map<string, PendingSource[]>();
const activeSource = new Map<string, string>();
/** Repaint cache per dock — rebuild only when visible content changed. */
const renderKeys = new Map<string, string>();
const paintedRows = new Map<string, PendingRow[]>();
const inlineRenderKeys = new Map<string, string>();
/** Whether the mode branch is live for the current session; the execution
 *  branch renders inline in the shared bar only while no mode is active. */
let modeBranchActive = false;

/*
 * Icon contract: the EXECUTION square follows the active source's icon
 * (queue → clock, background terminals → square-terminal, fallback → spec
 * icon), so the square always names the module whose panel it opens.  The
 * MODE dock has no square; its leading glyph is the ACTIVE MODE's icon and
 * lives inside the bar, never in a box of its own.
 */
/**
 * Mode run-state machine — keyed BY SESSION: `Map<sessionId, {modeId, state}>`.
 * Entering a mode lands in "running"; the pause button is the guarded
 * transition running ⇄ paused; exiting deletes the entry. The bar's
 * pause/play icon is a pure projection of this state — the UI text never
 * changes.
 *
 * Keying by session is what makes session switches lossless: there is no
 * "clear on switch / restore from archive" dance to get out of order. The
 * display simply reads the entry under the CURRENT session id, so a paused
 * mode stays paused in its own session and never leaks into another. Writes
 * are keyed by the `mode_changed` event's own session_id (not the ambient
 * state), so a frame that arrives mid-switch still lands on the right
 * session.
 */
interface ModeEntry {
  modeId: string;
  state: ModeRunState;
  /** Goal mode's drive sentence, mirrored from `mode_changed.drive`. */
  prompt?: string;
  /** Backend-authoritative elapsed ms at the moment of the last frame. */
  elapsedMs: number;
  /** Wall-clock time of that frame, for local interpolation only. */
  syncedAt: number;
}

const modeSessionState = new Map<string, ModeEntry>();

/** The current session's machine entry (undefined = no mode on). */
function currentModeEntry(): ModeEntry | undefined {
  return modeSessionState.get(getState().sessionId);
}

/** Elapsed ms: the backend's persisted value, interpolated forward only while
 *  the mode runs AND the session actually has a run in flight.  On session
 *  open (idle SSM) the frozen backend value is shown as-is, so entering a
 *  session never looks like a clock that was already counting. */
function entryElapsedMs(entry: ModeEntry): number {
  if (entry.state === "paused" || !getState().running) return entry.elapsedMs;
  return entry.elapsedMs + Math.max(0, Date.now() - entry.syncedAt);
}

/** Fixed "HH:MM:SS" — three segments always, per the mode bar spec. */
function formatElapsed(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(h)}:${pad(m)}:${pad(s)}`;
}

let rootEl: HTMLElement | null = null;
let layer: HTMLElement | null = null;
let row: HTMLElement | null = null;

function lucideIcons(scope: Element): void {
  const lucide = (window as any).lucide;
  // `createIcons` takes an options object. Scoping it to the subtree we own
  // avoids re-rendering every icon in the app on each dock repaint.
  if (lucide) lucide.createIcons({ root: scope });
}

/**
 * Set one glyph by name. lucide replaces `<i data-lucide>` with an `<svg>` on
 * first paint, so `querySelector("i")` can never find the icon again. Compare
 * a cached name and rebuild the `<i>` only on a real change; the host keeps
 * its listeners.
 */
function setGlyph(host: HTMLElement, icon: string): void {
  if (host.dataset.icon === icon) return;
  // Do not cache a name we failed to paint: if the icon bundle is not ready
  // yet, the next repaint must be allowed to try again.
  if (!(window as any).lucide?.createIcons) return;
  host.dataset.icon = icon;
  host.innerHTML = `${lucideIcon(esc(icon))}`;
  lucideIcons(host);
}

/** Mount point: `#dock-root` inside the input area. */
export function initDocks(root: HTMLElement): void {
  rootEl = root;
  layer = document.createElement("div");
  layer.className = "dock-layer";
  // ONE unified container: a left strip of switcher glyphs — one per
  // registered dock, open to any plugin source — and a content area that
  // renders whichever module is selected.  The expandable task list still
  // hangs above the bar in its own layer.
  row = document.createElement("div");
  row.className = "dock-row";
  switchersEl = document.createElement("div");
  switchersEl.className = "dock-switchers";
  contentEl = document.createElement("div");
  contentEl.className = "dock-content";
  row.append(switchersEl, contentEl);
  root.append(layer, row);
}

/** The left strip of switcher glyphs inside the unified bar. */
let switchersEl: HTMLElement | null = null;
/** The content area right of the strip — holds every dock's content view. */
let contentEl: HTMLElement | null = null;
/**
 * Which module currently owns the bar's content area: a dock id ("mode",
 * "exec", … any registered source) or null (nothing selected — strip only).
 * The queue panel above the bar is open exactly while the queue dock is
 * selected.  One selection at a time; the switcher glyphs are the only
 * expand/collapse control.
 */
let selectedDockId: string | null = null;

/** Wrap a dock panel's children in the inner content column.  The outer
 *  `.dock-panel` height is animated from this inner element's real height by
 *  the shared height transition (design-system.css), so no child needs to
 *  know how the fold works. */
function wrapDockPanel(panel: HTMLElement): void {
  const first = panel.firstElementChild;
  if (first && first.classList.contains("dock-panel-inner")) return;
  const inner = document.createElement("div");
  inner.className = "dock-panel-inner";
  while (panel.firstChild) inner.appendChild(panel.firstChild);
  panel.appendChild(inner);
}

/** One ResizeObserver per dock panel, observing the inner content height. */
const panelHeightObservers = new WeakMap<HTMLElement, ResizeObserver>();

function reducedMotion(): boolean {
  return typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Drive a dock panel's outer height from its inner content.  This is the ONE
 *  path for open, close, page switches, empty states and async/content-driven
 *  resizes: the height change always rides the shared `--motion-collapse`
 *  height transition (same source as the expanded composer), never a snap. */
function syncDockPanelHeight(panel: HTMLElement, contentUpdate = false): void {
  const inner = panel.querySelector<HTMLElement>(":scope > .dock-panel-inner");
  if (!inner) return;
  // Ancestor hidden (e.g. Firmiana mode hides docks): inner reports 0, which
  // must not overwrite the real expanded/collapsed height.
  if (panel.getClientRects().length === 0) return;
  const open = !panel.classList.contains("hidden");
  // Border-box outer height: inner content height + padding + border box
  // chrome, so the last row is never clipped by the card frame.
  const cs = getComputedStyle(panel);
  const padding = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
  const border = Math.max(0, panel.offsetHeight - panel.clientHeight);
  const chrome = border + padding;
  const target = open ? Math.round(inner.getBoundingClientRect().height) + chrome : 0;
  // The More panel keeps its open/close glide, but content-driven height
  // changes while it is already open (page swaps, streamed rows, filtering)
  // snap to the new size instead of animating down/up through intermediate
  // frames — sub-pages are content swaps, not a collapse-and-reopen motion.
  const snap = reducedMotion() || (contentUpdate && panel.id === "mention-dropdown" && open);
  if (snap) {
    panel.classList.add("ea-fold-no-anim");
    panel.style.height = `${target}px`;
    void panel.offsetHeight;
    panel.classList.remove("ea-fold-no-anim");
    return;
  }
  panel.style.height = `${target}px`;
}

/** Observe a panel's inner content so any content-driven height change
 *  (sub-page swap, empty state, streamed rows) glides through the same fold. */
function observeDockPanel(panel: HTMLElement): void {
  const inner = panel.querySelector<HTMLElement>(":scope > .dock-panel-inner");
  if (!inner || panelHeightObservers.has(panel)) return;
  panel.style.height = "0px";
  const ro = new ResizeObserver(() => syncDockPanelHeight(panel, true));
  ro.observe(inner);
  panelHeightObservers.set(panel, ro);
}

/** Create one dock: square + hidden panel.  Every dock (queue, mode, plugin
 *  sources) uses this exact container; there is no bespoke mode bar.  Safe
 *  to re-call with the same id. */
export function registerDock(spec: DockSpec): void {
  if (!layer || !row || docks.some((d) => d.id === spec.id)) return;
  docks.push(spec);

  // Attach sources that registered before the dock did.
  const queued = queuedSources.get(spec.id);
  if (queued) {
    dockSources.set(spec.id, queued);
    queuedSources.delete(spec.id);
  } else {
    dockSources.set(spec.id, []);
  }

  // Panel-only branch: an externally driven card in the dock layer, with no
  // square and no pending sources (the "+" More panel reuses the dock surface
  // this way instead of owning a second popup implementation).
  if (spec.panelOnly) {
    const panel = spec.panelElement ?? document.createElement("div");
    panel.classList.add("dock-panel", "hidden");
    panel.dataset.dock = spec.id;
    wrapDockPanel(panel);
    layer.appendChild(panel);
    observeDockPanel(panel);
    renderDock(spec.id);
    return;
  }

  // Two branches of the SAME dock system:
  //   · mode  → persistent bar (no square, no panel): name + edit/pause/exit.
  //   · queue → square + expandable panel (unchanged).
  // They intentionally look related but are NOT one container.
  if (spec.modeDock) {
    const wrap = document.createElement("div");
    wrap.className = "dock-mode-wrap";
    wrap.dataset.dock = spec.id;

    const bar = document.createElement("div");
    bar.className = "dock-mode-bar hidden";
    bar.innerHTML = `
        <span class="dock-mode-lead" data-glyph="lead"></span>
        <span class="dock-mode-bar-chip"></span>
        <span class="dock-mode-sentence"></span>
        <span class="dock-mode-duration" data-role="duration"></span>
        <span class="dock-mode-icon" data-action="edit" data-glyph="edit" role="button" tabindex="0"></span>
        <span class="dock-mode-icon" data-action="pause" data-glyph="pause" role="button" tabindex="0"></span>
        <span class="dock-mode-exit" data-action="exit" data-glyph="exit" role="button" tabindex="0"></span>`;

    wrap.appendChild(bar);
    contentEl!.appendChild(wrap);
    ensureDurationTicker();

    const onAction = (action: string | undefined): void => {
      const sid = getState().sessionId;
      const entry = sid ? modeSessionState.get(sid) : undefined;
      if (!entry) return;
      if (action === "edit") {
        // Only goal mode has an editor (its drive sentence).  Spec mode's
        // glyph is rendered disabled by the bar, so this is just a guard.
        if (entry.modeId !== "goal") return;
        // Toggle semantics: while the inline editor is open, the edit glyph
        // COMMITS it.  (Its mousedown would otherwise be treated as an
        // outside click that closes the editor, and the subsequent click
        // would instantly reopen it — "never exits, still editable".)
        if (activeGoalEdit && activeGoalEdit.bar === bar) {
          activeGoalEdit.finish(true);
        } else {
          startInlineGoalEdit(bar);
        }
        return;
      }
      if (action === "commit" || action === "cancel") {
        // The edit-mode chrome: duration slot = commit (check), edit slot =
        // cancel (x).  Both close the inline editor; commit saves.
        if (activeGoalEdit && activeGoalEdit.bar === bar) {
          activeGoalEdit.finish(action === "commit");
        }
        return;
      }
      if (action === "pause") {
        // Pure MSM projection: the button reflects the machine state the
        // user set, not the SSM's running flag.  Starting from SSM idle
        // still starts the SSM through the host's resume run.
        const next: ModeRunState = entry.state === "running" ? "paused" : "running";
        entry.state = next;
        renderDock(spec.id);
        spec.onModeChange?.(entry.modeId, next);
        spec.onModeRunState?.(entry.modeId, next === "paused");
        return;
      }
      if (action === "exit") {
        // Temporarily disabled while the inline editor is open: the edit must
        // land (commit/cancel) before the mode can be exited.
        if (bar.querySelector(".dock-mode-goal-edit")) return;
        spec.onModeExit?.(entry.modeId);
        modeSessionState.delete(sid);
        renderDock(spec.id);
      }
    };
    bar.addEventListener("click", (e) => {
      const hit = (e.target as HTMLElement).closest<HTMLElement>("[data-action]");
      if (!hit || !bar.contains(hit)) return;
      e.stopPropagation();
      onAction(hit.dataset.action);
    });
    bar.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const hit = (e.target as HTMLElement).closest<HTMLElement>("[data-action]");
      if (!hit || !bar.contains(hit)) return;
      e.preventDefault();
      e.stopPropagation();
      onAction(hit.dataset.action);
    });
    renderDock(spec.id);
    return;
  }

  const panel = document.createElement("div");
  panel.className = "dock-panel hidden";
  panel.dataset.dock = spec.id;
  panel.innerHTML = `
      <div class="dock-panel-inner">
        <div class="dock-panel-body"></div>
        <div class="dock-panel-foot">
          <div class="dock-source-wrap hidden"></div>
          <span class="dock-panel-status"></span>
        </div>
      </div>`;

  const square = document.createElement("button");
  square.type = "button";
  square.className = "dock-sw";
  square.dataset.dock = spec.id;
  square.title = spec.name();
  square.setAttribute("aria-expanded", "false");
  square.innerHTML = `<span class="dock-sw-ico" data-icon="${esc(spec.icon)}">${lucideIcon(esc(spec.icon))}</span>`;
  // The SQUARE switcher is the only expand/collapse control: selecting the
  // queue dock opens the panel above the bar; selecting it again closes it.
  square.addEventListener("click", () => toggleDock(spec.id));
  switchersEl!.appendChild(square);
  // The panel is a floating card ABOVE the bar (its own layer); it opens
  // exactly while this dock is the selected one.  The bar's content area is
  // NOT touched by this module: while a mode is active it keeps showing the
  // mode content, and with no mode it stays blank.
  layer.appendChild(panel);
  observeDockPanel(panel);

  lucideIcons(square);
  renderDock(spec.id);
}

/** Attach a source to a dock. Safe to re-call with the same id; if the dock
 *  does not exist yet the source is queued until registerDock creates it. */
export function registerDockSource(dockId: string, source: PendingSource): void {
  const list = dockSources.get(dockId) ?? queuedSources.get(dockId);
  if (list) {
    if (list.some((s) => s.id === source.id)) return;
    list.push(source);
  } else {
    queuedSources.set(dockId, [source]);
  }
  // Sources usually read AppState slices; repaint when those mutate —
  // coalesced, because one state flush can touch several watches at once.
  if (source.watch && source.watch.length) subscribe(() => scheduleRefreshDocks(), source.watch);
  refreshDocks();
}

/** Detach a source (feature teardown). Safe to call for unknown ids. */
export function unregisterDockSource(dockId: string, sourceId: string): void {
  const list = dockSources.get(dockId);
  if (list) {
    const idx = list.findIndex((s) => s.id === sourceId);
    if (idx >= 0) list.splice(idx, 1);
  }
  const queued = queuedSources.get(dockId);
  if (queued) {
    const idx = queued.findIndex((s) => s.id === sourceId);
    if (idx >= 0) queued.splice(idx, 1);
  }
  if (activeSource.get(dockId) === sourceId) activeSource.delete(dockId);
  refreshDocks();
}

/** Click on the square: expand the panel — collapsing whatever other dock is
 *  open (mutual exclusion) — or collapse back to the square. */
export function toggleDock(dockId: string): void {
  selectedDockId = selectedDockId === dockId ? null : dockId;
  refreshDocks();
}

/** Explicit open/close for hosts that drive a panel (the "+" More panel uses
 *  this from its button, outside clicks and slash-command state). Mutual
 *  exclusion with the square docks still goes through `selectedDockId`. */
export function setDockOpen(dockId: string, open: boolean): void {
  const next = open ? dockId : selectedDockId === dockId ? null : selectedDockId;
  if (next === selectedDockId) return;
  selectedDockId = next;
  refreshDocks();
}

/** Repaint every dock from its sources' current state (actions mutate the
 *  state, then call this). */
let _docksScheduled = false;

/**
 * Coalesced dock repaint for data-driven triggers.
 *
 * Dock sources register one state subscription each, so a single state flush
 * that touches N of them would otherwise trigger the full `refreshDocks()`
 * sweep N times in one microtask. Routing those through the keyed scheduler
 * collapses the burst into one paint (latest state read at paint time), while
 * explicit lifecycle callers below keep the synchronous form.
 */
function scheduleRefreshDocks(): void {
  if (_docksScheduled) return;
  _docksScheduled = true;
  scheduleRender("pending-docks", () => {
    _docksScheduled = false;
    refreshDocks();
  }, RENDER_PRIORITY.decoration);
}

export function refreshDocks(): void {
  for (const d of docks) renderDock(d.id);
}

/**
 * Forget transient dock state (session switch).  The mode machine needs NO
 * reset here — it is keyed by session id, so each session's entry simply
 * stops being displayed and comes back untouched when that session is
 * reopened.  Only display-transient state (open panel, caches, strip
 * timers) is cleared, silently: the session-switch path owns the composer
 * teardown itself.
 */
export function resetDocks(): void {
  selectedDockId = null;
  // Deliberately NOT clearing modeSessionState: the mode is bound to its
  // session and outlives any number of view switches.
  activeSource.clear();
  renderKeys.clear();
  paintedRows.clear();
  inlineRenderKeys.clear();
  for (const timer of stripCloseTimers.values()) clearTimeout(timer);
  stripCloseTimers.clear();
  stripOpen.clear();
  refreshDocks();
}

/** The current session's active mode entry, for surfaces that must follow
 *  the machine (composer placeholder). `null` when no mode is on. */
export function getActiveDockMode(): { modeId: string; paused: boolean } | null {
  const entry = currentModeEntry();
  return entry ? { modeId: entry.modeId, paused: entry.state === "paused" } : null;
}

/**
 * The state machine's input side: the BACKEND-CONFIRMED persistent mode,
 * called from the `mode_changed` handler (the projection of
 * `session.metadata["slash_command_mode"]`).
 *
 * The entry is keyed by the EVENT's session_id (falling back to the ambient
 * session id), so a frame that lands mid-switch writes to the right session
 * no matter when it arrives.  Idempotent: a re-broadcast of the same mode
 * never clobbers the run state (a user-paused mode stays paused), and
 * `onModeChange` fires only on real transitions.
 *
 * Explicit call, not a state subscription, on purpose: the composer chip
 * sets `state.inputMode` pre-send for its own border, and that draft state
 * must not start the machine — the bar only appears once the mode is
 * actually confirmed, and disappears the moment it is cleared.
 */
export function setConfirmedMode(
  modeId: string | null,
  sessionId?: string,
  paused?: boolean,
  drive?: SlashDriveConfig | null,
  elapsedMs?: number,
): void {
  const sid = sessionId || getState().sessionId;
  if (!sid) return;
  // A frame for a background session (gateway fan-out) writes its own entry;
  // the composer follows only the session actually on screen.
  const isCurrent = sid === getState().sessionId;
  for (const dock of docks) {
    if (!dock.modeDock) continue;
    const prev = modeSessionState.get(sid);
    if (modeId) {
      // Same mode re-confirmed → keep its run state (running or paused);
      // a genuinely new entry lands in "running".
      // The backend's persisted run state wins over the local projection
      // (session switch, replay, another client).  Frames without `paused`
      // keep whatever the dock already knows so older payloads cannot flip
      // a user pause back to running.
      const st: ModeRunState = paused === undefined
        ? (prev && prev.modeId === modeId ? prev.state : "running")
        : (paused ? "paused" : "running");
      // Duration bookkeeping: a genuinely new entry restarts from the
      // backend value (0 on a fresh mode); every frame re-anchors the
      // interpolation.  The backend's persisted clock is authoritative.
      const fresh = !prev || prev.modeId !== modeId;
      const stateChanged = !prev || prev.modeId !== modeId || prev.state !== st;
      modeSessionState.set(sid, {
        modeId,
        state: st,
        prompt: drive?.prompt || prev?.prompt || "",
        elapsedMs: typeof elapsedMs === "number"
          ? Math.max(0, elapsedMs)
          : (fresh ? 0 : prev!.elapsedMs),
        syncedAt: Date.now(),
      });
      if (isCurrent) {
        renderDock(dock.id);
        if (stateChanged || fresh) dock.onModeChange?.(modeId, st);
      }
    } else {
      // An explicit empty confirmation deletes the entry, so the bar can
      // never outlive the mode.
      modeSessionState.delete(sid);
      if (isCurrent) {
        renderDock(dock.id);
        dock.onModeChange?.(null);
      }
    }
  }
}

/**
 * Persistent-state ticker: the mode dock is bound to its session and must not
 * depend on a single edge frame arriving.  Re-project the machine and repaint
 * on a slow cadence, so any dropped frame, late switch or missed confirmation
 * self-heals without user interaction.
 */
const MODE_TICK_MS = 1500;
let _modeTick = 0;
let _lastModeTickKey = "";
export function startModeTicker(): void {
  if (_modeTick) return;
  _modeTick = window.setInterval(() => {
    const sid = getState().sessionId;
    const entry = modeSessionState.get(sid);
    const key = `${sid}|${entry ? entry.modeId + ":" + entry.state : "-"}`;
    renderDock("mode");
    if (key === _lastModeTickKey) return;
    _lastModeTickKey = key;
    for (const dock of docks) {
      if (!dock.modeDock) continue;
      dock.onModeChange?.(entry ? entry.modeId : null, entry?.state);
    }
  }, MODE_TICK_MS);
}

// A real session switch re-points the display at the incoming session's own
// machine entry.  Guarded by an id compare: the state store also fires
// all-changed emits during streaming, and re-rendering the dock per token
// would be pure waste.
let lastDockSessionId: string | undefined;
subscribe(() => {
  const sid = getState().sessionId;
  if (sid === lastDockSessionId) return;
  lastDockSessionId = sid;
  // Non-mode docks are session-scoped: repaint them immediately.
  for (const dock of docks) {
    if (!dock.modeDock) renderDock(dock.id);
  }
  // The mode dock follows the INCOMING session's own entry.  Rendering it
  // here hides a bar left over from the outgoing session immediately; a
  // session that really has a mode keeps it (no blink) because the entry is
  // keyed by that session id and survives the switch.
  const entry = currentModeEntry();
  for (const dock of docks) {
    if (!dock.modeDock) continue;
    renderDock(dock.id);
    dock.onModeChange?.(entry ? entry.modeId : null, entry?.state);
  }
}, ["sessionId"]);

// The mode control also depends on the session machine: when a run starts or
// ends, an armed mode switches between pause and start immediately.
subscribe(() => {
  for (const dock of docks) {
    if (dock.modeDock) renderDock(dock.id);
  }
}, ["running"]);

function liveSources(dockId: string): PendingSource[] {
  return (dockSources.get(dockId) || []).filter((s) => s.rows().length > 0);
}

/** The unified bar collapses to nothing when no switcher is visible and no
 *  content view is showing — no phantom pill above the composer. */
function updateBarVisibility(): void {
  if (!row || !contentEl) return;
  const anySw = !!row.querySelector<HTMLElement>(".dock-switchers .dock-sw:not(.hidden)");
  const modeBarVisible = !!row.querySelector<HTMLElement>(".dock-mode-bar:not(.hidden)");
  const inlineVisible = !!row.querySelector<HTMLElement>(".dock-inline:not(.hidden)");
  // A panel-only dock has no square and no content in the bar: selecting it
  // must not materialise an empty bar above the composer.
  const selectedBarDock =
    !!selectedDockId && !!docks.find((d) => d.id === selectedDockId && !d.panelOnly);
  row.classList.toggle(
    "bar-hidden",
    !anySw && !modeBarVisible && !inlineVisible && !selectedBarDock,
  );
  // The selected-state highlight only exists when there is an actual choice:
  // with a single visible switcher every glyph is just an icon.
  const visibleCount = row.querySelectorAll(".dock-switchers .dock-sw:not(.hidden)").length;
  switchersEl?.classList.toggle("multi", visibleCount >= 2);
}

function renderDock(dockId: string): void {
  const dock = docks.find((d) => d.id === dockId);
  if (!dock) return;
  if (dock.panelOnly) {
    const panel = layer?.querySelector<HTMLElement>(`.dock-panel[data-dock="${dockId}"]`);
    if (!panel) return;
    const open = selectedDockId === dockId;
    const wasOpen = !panel.classList.contains("hidden");
    panel.classList.toggle("hidden", !open);
    syncDockPanelHeight(panel);
    if (open !== wasOpen) dock.onPanelToggle?.(open);
    updateBarVisibility();
    return;
  }
  if (dock.modeDock) {
    renderModeDock(dock);
    return;
  }
  // The panel hangs above the bar in its own layer; the switcher lives in
  // the unified strip and the content view inside the bar's content area.
  const panel = rootEl!.querySelector<HTMLElement>(`.dock-panel[data-dock="${dockId}"]`);
  const sw = switchersEl!.querySelector<HTMLElement>(`.dock-sw[data-dock="${dockId}"]`);
  if (!panel || !sw || !contentEl) return;

  const sources = dockSources.get(dockId) || [];
  const total = sources.reduce((n, s) => n + s.rows().length, 0);
  const live = liveSources(dockId);
  if (live.length && !live.some((s) => s.id === activeSource.get(dockId))) {
    activeSource.set(dockId, live[0].id);
  }
  const active = live.find((s) => s.id === activeSource.get(dockId));

  // The switcher icon follows the active source (falling back to the dock
  // spec when nothing is live); the tooltip names the same active source.
  const switcherIcon = active?.icon || dock.icon;
  const swIconHost = sw.querySelector<HTMLElement>(".dock-sw-ico");
  if (swIconHost && swIconHost.dataset.icon !== switcherIcon) {
    swIconHost.dataset.icon = switcherIcon;
    swIconHost.innerHTML = lucideIcon(esc(switcherIcon));
    lucideIcons(swIconHost);
  }
  sw.title = active ? active.name() : dock.name();

  // Same-container rule: with no mode branch active, the execution branch
  // renders inline in the unified full-width bar (same plate as the mode bar)
  // — no floating card and no lone square underneath.  Only when BOTH the
  // mode branch and the execution branch are live do we fall back to the
  // square + floating panel system.
  const inlineMode = total > 0 && !modeBranchActive;
  let inlineEl = contentEl.querySelector<HTMLElement>(
    `.dock-inline[data-dock="${dockId}"]`,
  );
  if (!inlineEl) {
    inlineEl = document.createElement("div");
    inlineEl.className = "dock-inline hidden";
    inlineEl.dataset.dock = dockId;
    contentEl.appendChild(inlineEl);
  }
  row?.classList.toggle("inline-only", inlineMode);
  inlineEl.classList.toggle("hidden", !inlineMode);
  if (inlineMode && live.length && active) {
    // Hide the square and close any floating panel in inline mode.
    sw.classList.add("hidden");
    if (selectedDockId === dockId) selectedDockId = null;
    panel.classList.add("hidden");
    syncDockPanelHeight(panel);
    const rows = active.rows();
    const rowIcon = active.rowIcon === undefined ? active.icon : active.rowIcon;
    const key = [
      active.id,
      rows
        .map(
          (r) =>
            `${r.key || ""}\u0002${r.text}\u0002${(r.actions || []).map((a) => `${a.icon}\u0003${a.tooltip}`).join("\u0003")}`,
        )
        .join("\u0001"),
    ].join("\u0000");
    if (key !== inlineRenderKeys.get(dockId)) {
      inlineRenderKeys.set(dockId, key);
      const reorderable = typeof active.reorder === "function";
      const dragTitle = t("chat.dragToReorder");
      inlineEl.innerHTML = rows
        .map(
          (r, i) =>
            `<div class="dock-item-row" data-pending-index="${i}">
            ${reorderable ? `<span class="pending-row-drag" draggable="true" data-pending-index="${i}" title="${esc(dragTitle)}">${lucideIcon("grip-vertical")}</span>` : ""}
            ${rowIcon ? `<span class="pending-row-source" title="${esc(active.name())}">${lucideIcon(esc(rowIcon))}</span>` : ""}
            <span class="pending-row-text" title="${esc(r.tooltip || r.text)}">${esc(r.text)}</span>
            <span class="pending-row-actions">${(r.actions || [])
              .map(
                (a, ai) =>
                  `<button type="button" class="pending-row-action${a.variant ? ` pending-row-${a.variant}` : ""}" draggable="false" data-pending-action="${ai}" title="${esc(a.tooltip)}">${lucideIcon(esc(a.icon))}</button>`,
              )
              .join("")}</span>
          </div>`,
        )
        .join("");
      inlineEl.querySelectorAll<HTMLElement>("[data-pending-action]").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          const rowIdx = parseInt(
            btn.closest<HTMLElement>(".dock-item-row")?.dataset.pendingIndex || "0",
            10,
          );
          const action = rows[rowIdx]?.actions?.[
            parseInt(btn.dataset.pendingAction || "0", 10)
          ];
          if (action) action.run(rowIdx);
        });
      });
      if (reorderable) bindDockReorder(dockId, inlineEl);
      lucideIcons(inlineEl);
    }
    updateBarVisibility();
    return;
  }
  inlineRenderKeys.delete(dockId);

  // Hide entirely when the dock has nothing to show and is not reserved.
  // No count badge — the panel itself carries the detail.
  sw.classList.toggle("hidden", total === 0 && !dock.alwaysVisible);
  // A panel whose content drained away deselects with it — an orphan empty
  // panel with no switcher left to close it would just sit there.
  if (total === 0 && !dock.alwaysVisible && selectedDockId === dockId) selectedDockId = null;
  const selected = selectedDockId === dockId;
  sw.classList.toggle("selected", selected);
  sw.setAttribute("aria-expanded", String(selected));
  // Panel above the bar: open exactly while this dock is selected.
  panel.classList.toggle("hidden", !selected);
  syncDockPanelHeight(panel);
  // The status/source foot row is only meaningful when there are several
  // live sources to switch between; with one source it is pure noise, so it
  // is removed outright.
  panel
    .querySelector<HTMLElement>(".dock-panel-foot")!
    .classList.toggle("hidden", live.length < 2);

  if (!selected) {
    renderKeys.delete(dockId);
    paintedRows.delete(dockId);
    updateBarVisibility();
    return;
  }

  const body = panel.querySelector<HTMLElement>(".dock-panel-body")!;
  const wrap = panel.querySelector<HTMLElement>(".dock-source-wrap")!;
  const status = panel.querySelector<HTMLElement>(".dock-panel-status")!;

  // Nothing live (reserved docks): quiet empty state.
  if (!live.length || !active) {
    renderKeys.delete(dockId);
    paintedRows.delete(dockId);
    body.innerHTML = emptyState("inbox", dock.emptyText?.() || t("dock.empty"));
    wrap.innerHTML = "";
    wrap.classList.add("hidden");
    status.textContent = "";
    panel.classList.add("dock-empty");
    lucideIcons(body);
    return;
  }
  panel.classList.remove("dock-empty");

  const rows = active.rows();

  // Repaint-cache discipline: streaming fires a render on every token
  // update; only rebuild when the panel's visible content actually changed
  // (also keeps the drag source alive mid-drag).
  const key = [
    live.map((s) => s.id).join("\u0001"),
    active.id,
    rows
      .map(
        (r) =>
          `${r.key || ""}\u0002${r.text}\u0002${(r.actions || []).map((a) => `${a.icon}\u0003${a.tooltip}`).join("\u0003")}`,
      )
      .join("\u0001"),
  ].join("\u0000");
  if (key === renderKeys.get(dockId)) return;
  renderKeys.set(dockId, key);
  paintedRows.set(dockId, rows);

  // Source switcher — NO tab strip, NO popover. Hovering the source icon
  // slides a horizontal strip of source icons open INLINE, filling the space
  // just left of the status line; selection happens only there.
  buildSourceSwitcher(dockId, wrap, live, active);
  status.textContent = active.status(rows.length);

  const reorderable = typeof active.reorder === "function";
  const dragTitle = t("chat.dragToReorder");
  const rowIcon = active.rowIcon === undefined ? active.icon : active.rowIcon;
  body.innerHTML = rows
    .map(
      (r, i) =>
        `<div class="dock-item-row" data-pending-index="${i}">
        ${reorderable ? `<span class="pending-row-drag" draggable="true" data-pending-index="${i}" title="${esc(dragTitle)}">${lucideIcon("grip-vertical")}</span>` : ""}
        ${rowIcon ? `<span class="pending-row-source" title="${esc(active.name())}">${lucideIcon(esc(rowIcon))}</span>` : ""}
        <span class="pending-row-text" title="${esc(r.tooltip || r.text)}">${esc(r.text)}</span>
        <span class="pending-row-actions">${(r.actions || [])
          .map(
            (a, ai) =>
              `<button type="button" class="pending-row-action${a.variant ? ` pending-row-${a.variant}` : ""}" draggable="false" data-pending-action="${ai}" title="${esc(a.tooltip)}">${lucideIcon(esc(a.icon))}</button>`,
          )
          .join("")}</span>
      </div>`,
    )
    .join("");

  body.querySelectorAll<HTMLElement>("[data-pending-action]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const rowIdx = parseInt(
        btn.closest<HTMLElement>(".dock-item-row")?.dataset.pendingIndex || "0",
        10,
      );
      const action = paintedRows.get(dockId)?.[rowIdx]?.actions?.[
        parseInt(btn.dataset.pendingAction || "0", 10)
      ];
      if (action) action.run(rowIdx);
    });
  });

  if (reorderable) bindDockReorder(dockId, body);
  lucideIcons(panel);
  updateBarVisibility();
}

/* ── Mode branch: the mode owns a switcher glyph in the unified strip and
   its content (chip + sentence + duration + edit/pause/exit) fills the
   bar's content area while selected.  The control projects BOTH machines:
   running round → pause, otherwise start. ── */
function renderModeDock(dock: DockSpec): void {
  if (!row || !contentEl) return;
  const wrap = contentEl.querySelector<HTMLElement>(
    `.dock-mode-wrap[data-dock="${dock.id}"]`,
  );
  if (!wrap) return;
  const bar = wrap.querySelector<HTMLElement>(".dock-mode-bar")!;
  const lead = bar.querySelector<HTMLElement>('[data-glyph="lead"]')!;
  const barChip = bar.querySelector<HTMLElement>(".dock-mode-bar-chip")!;
  const sentenceEl = bar.querySelector<HTMLElement>(".dock-mode-sentence")!;
  // Stable data-role: while editing, this element is re-dressed as the
  // commit button (its class changes), so a class lookup would break.
  const durationEl = bar.querySelector<HTMLElement>('[data-role="duration"]')!;
  // Queried by glyph, not action: while the inline editor is open the edit
  // glyph's action becomes "cancel".
  const editBtn = bar.querySelector<HTMLElement>('[data-glyph="edit"]')!;
  const pauseBtn = bar.querySelector<HTMLElement>('[data-action="pause"]')!;
  const exitBtn = bar.querySelector<HTMLElement>('[data-action="exit"]')!;

  const entry = currentModeEntry();
  const runState = entry?.state;
  const activeModeId = entry?.modeId;
  const activeMode = activeModeId
    ? (dockSources.get(dock.id) || []).find((m) => m.id === activeModeId)
    : undefined;
  const labels = dock.modeLabels?.();

  if (activeMode && runState) {
    // Pure MSM projection: the icon mirrors entry.state only, so a mode the
    // user explicitly started is never mislabeled as startable.
    const showStart = runState === "paused";
    wrap.classList.add("mode-active");
    // The mode content owns the right side of the divider: the mode glyph
    // sits at its leading edge, tight against the sentence.  While a mode is
    // on this content is always shown — the left strip only switches the
    // queue/plugin docks.
    bar.classList.remove("hidden");
    bar.dataset.mode = activeMode.id;
    setGlyph(lead, activeMode.icon);
    lead.title = activeMode.name();
    barChip.innerHTML = `<span>${esc(activeMode.name())}</span>`;
    bar.classList.toggle("mode-paused", showStart);
    // The live goal sentence rides right next to the mode name; spec mode
    // drives files instead and shows none.  An inline edit in progress must
    // not be clobbered by a repaint.
    const editing = !!bar.querySelector(".dock-mode-goal-edit");
    if (!editing) {
      const sentence = entry?.prompt || "";
      sentenceEl.textContent = sentence;
      sentenceEl.title = sentence;
      sentenceEl.style.display = activeMode.id === "goal" && sentence ? "" : "none";
    }
    if (editing) {
      // Edit chrome: the duration slot becomes the COMMIT button, the edit
      // glyph becomes CANCEL, and exit is temporarily inert until the edit
      // is saved or dropped.  renderModeDock restores all of it on the next
      // repaint after the editor closes.
      durationEl.className = "dock-mode-icon as-confirm";
      durationEl.style.display = "";
      // The stale "HH:MM:SS" text node must go, or it sits right next to
      // the check glyph; and the glyph cache must be invalidated because the
      // normal branch wipes this element's innerHTML via textContent.
      durationEl.textContent = "";
      delete durationEl.dataset.icon;
      durationEl.dataset.action = "commit";
      setGlyph(durationEl, "check");
      durationEl.title = t("common.save");
      editBtn.dataset.action = "cancel";
      setGlyph(editBtn, "x");
      editBtn.classList.remove("is-disabled");
      editBtn.title = t("common.cancel");
      exitBtn.classList.add("is-disabled");
    } else {
      // Normal chrome: restore the duration readout and the edit glyph.
      durationEl.className = "dock-mode-duration";
      delete durationEl.dataset.action;
      // textContent below wipes the check svg; also drop the glyph cache so
      // the next edit re-paints the icon instead of skipping on it.
      durationEl.removeAttribute("data-icon");
      durationEl.removeAttribute("data-glyph");
      durationEl.textContent = formatElapsed(entryElapsedMs(entry!));
      durationEl.style.display = "";
      editBtn.dataset.action = "edit";
      exitBtn.classList.remove("is-disabled");
      // Edit glyph: always visible — working for goal, grayed out for spec.
      editBtn.classList.toggle("is-disabled", activeMode.id === "spec");
      setGlyph(editBtn, "pen-line");
    }
    setGlyph(exitBtn, "x");
    setGlyph(pauseBtn, showStart ? "play" : "pause");
    if (labels) {
      if (!editing) editBtn.title = labels.edit;
      pauseBtn.title = showStart ? labels.resume : labels.pause;
      exitBtn.title = labels.exit;
    }
  } else {
    wrap.classList.remove("mode-active");
    bar.classList.add("hidden");
    delete bar.dataset.mode;
  }
  // Mode entering/leaving changes whether the execution branch can stay
  // inline, so repaint exec exactly on the edge.
  const modeNow = !!(activeMode && runState);
  if (modeNow !== modeBranchActive) {
    modeBranchActive = modeNow;
    renderDock("exec");
  }
  updateBarVisibility();
}

/* ── Duration ticker ──
   One lazily-started interval keeps the visible bar's duration line fresh
   while the mode is running; a paused mode's clock is frozen in the entry,
   so the tick simply does not repaint it. */
let durationTimer: ReturnType<typeof setInterval> | null = null;
/** Last observed SSM running flag — detects the idle → running edge so the
 *  local interpolation re-anchors instead of counting the idle gap. */
let lastRunActive = false;

/** The one open inline goal editor, if any — the edit glyph toggles it. */
let activeGoalEdit: { bar: HTMLElement; finish: (save: boolean) => void } | null = null;
function ensureDurationTicker(): void {
  if (durationTimer) return;
  durationTimer = setInterval(() => {
    const entry = currentModeEntry();
    const runActive = getState().running;
    // A run just started: re-anchor the local interpolation to NOW.  The
    // backend resumed its own segment at the same instant, so both continue
    // from the frozen value the bar was showing (never the idle gap).
    if (runActive && !lastRunActive && entry && entry.state === "running") {
      entry.syncedAt = Date.now();
    }
    lastRunActive = runActive;
    if (!entry || entry.state === "paused") return;
    const bar = row?.querySelector<HTMLElement>(".dock-mode-bar:not(.hidden)");
    const durationEl = bar?.querySelector<HTMLElement>(".dock-mode-duration");
    if (durationEl && !bar!.classList.contains("goal-editing")
        && !bar!.querySelector(".dock-mode-goal-edit")) {
      durationEl.textContent = formatElapsed(entryElapsedMs(entry));
    }
  }, 1000);
}

/* ── Inline goal edit ──
   Clicking the edit glyph swaps the sentence span for a text input styled
   with the existing input idiom.  Committing (clicking anywhere outside the
   editor, or Enter) sends the sentence through `set_mode`; Escape discards.
   The composer's own clicks must not leak into this flow, so the outside
   listener is capture-phase and the input stops keydown propagation. */
function startInlineGoalEdit(bar: HTMLElement): void {
  if (bar.querySelector(".dock-mode-goal-edit")) return;
  const entry = currentModeEntry();
  if (!entry || entry.modeId !== "goal") return;
  const sentenceEl = bar.querySelector<HTMLElement>(".dock-mode-sentence");
  if (!sentenceEl) return;
  const original = entry.prompt || "";
  sentenceEl.style.display = "";
  sentenceEl.innerHTML =
    `<input type="text" class="dock-mode-goal-edit" value="${esc(original)}" />`;
  const input = sentenceEl.querySelector<HTMLInputElement>(".dock-mode-goal-edit")!;
  // Mark the bar as editing so the ticker and guards can short-circuit, then
  // repaint so the edit chrome lands immediately: duration slot → check
  // (commit), edit slot → x (cancel), exit → disabled.
  bar.classList.add("goal-editing");
  refreshDocks();
  input.focus();
  input.select();

  let done = false;
  const finish = (save: boolean): void => {
    if (done) return;
    done = true;
    activeGoalEdit = null;
    bar.classList.remove("goal-editing");
    window.removeEventListener("pointerdown", onOutside, true);
    window.removeEventListener("click", onOutside, true);
    const value = (input.value || "").trim();
    if (save && value && value !== original) {
      entry.prompt = value;
      send({
        type: "set_mode",
        mode: "goal",
        session_id: getState().sessionId || undefined,
        prompt: value,
      });
      // Saving a new drive sentence IS an instruction to drive it: send the
      // same frames the play glyph sends.  While a turn is in flight this only
      // unpauses the MSM (no second run); when idle it launches the resume run
      // with the NEW sentence, so the mode proceeds instead of leaving the bar
      // ticking while nothing drives.  Frames are handled in order by the
      // server (set_mode first), so the run sees the new prompt.
      docks
        .find((d) => d.modeDock)
        ?.onModeRunState?.(entry.modeId, false, value);
    }
    // Restore the plain sentence span — the repaint's editing guard skips
    // sentence updates while the input is still mounted, so the input must
    // be removed here, not left to the next render.
    const shown = (save && value) ? value : original;
    sentenceEl.textContent = shown;
    sentenceEl.title = shown;
    refreshDocks();
  };
  const isInside = (target: EventTarget | null): boolean => {
    if (!(target instanceof Element)) return false;
    // Only the input itself counts as "inside": in edit mode the sentence
    // span stretches across the whole middle of the bar, so exempting the
    // span would swallow every click on that empty stretch and the editor
    // could never be dismissed.
    if (target === input || input.contains(target)) return true;
    // The commit/cancel glyphs own their actions via the bar's click handler
    // — a pointerdown there must not close the editor first, or the click
    // would land on chrome that no longer exists.
    if (target.closest('[data-action="commit"], [data-action="cancel"]')) return true;
    return false;
  };
  // Two capture-phase channels on window so ANY click outside the editor —
  // in the bar, on other docks, on the transcript, anywhere — closes it.
  // pointerdown does the real work; click is a belt-and-braces fallback.
  // `finish` is re-entrancy guarded by `done`.
  const onOutside = (e: Event): void => {
    if (isInside(e.target)) return;
    finish(true);
  };
  window.addEventListener("pointerdown", onOutside, true);
  window.addEventListener("click", onOutside, true);
  input.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Enter") {
      e.preventDefault();
      finish(true);
    } else if (e.key === "Escape") {
      finish(false);
    }
  });
  activeGoalEdit = { bar, finish };
}
   /* ── Source strip: hover the source icon → a horizontal strip of source
   icons slides open INLINE in the foot row, occupying the space just left of
   the status line. Stays open while the pointer is over it (or after the
   switch icon was clicked); slides back when the pointer leaves or once a
   selection lands. The only switching affordance. ── */

/** Per-dock strip open state, remembered across repaints. */
const stripOpen = new Map<string, boolean>();
const stripCloseTimers = new Map<string, ReturnType<typeof setTimeout>>();

function setStripOpen(dockId: string, strip: HTMLElement, open: boolean): void {
  const timer = stripCloseTimers.get(dockId);
  if (timer !== undefined) {
    clearTimeout(timer);
    stripCloseTimers.delete(dockId);
  }
  stripOpen.set(dockId, open);
  strip.classList.toggle("open", open);
  // Animate to the strip's EXACT content width — a fixed max-width makes the
  // open motion spend most of its duration travelling over empty space,
  // which reads as lag. The clip then hugs the icons on both ways.
  const rowClip = strip.querySelector<HTMLElement>(".dock-source-row");
  const inner = strip.querySelector<HTMLElement>(".dock-source-row-inner");
  if (rowClip && inner) {
    rowClip.style.maxWidth = open ? `${inner.offsetWidth + 2}px` : "0px";
  }
}

function scheduleStripClose(dockId: string, strip: HTMLElement): void {
  const timer = stripCloseTimers.get(dockId);
  if (timer !== undefined) clearTimeout(timer);
  stripCloseTimers.set(
    dockId,
    setTimeout(() => {
      stripCloseTimers.delete(dockId);
      stripOpen.set(dockId, false);
      // Class first (switches the transition to the exit curve), then the
      // inline width — forgetting the width here would leave the closed
      // strip occupying invisible space and shoving the status line aside.
      strip.classList.remove("open");
      const rowClip = strip.querySelector<HTMLElement>(".dock-source-row");
      if (rowClip) rowClip.style.maxWidth = "0px";
    }, 260),
  );
}

function buildSourceSwitcher(
  dockId: string,
  wrap: HTMLElement,
  live: PendingSource[],
  active: PendingSource,
): void {
  // The switch icon itself IS the active source — repeating it inside the
  // strip would be noise. The strip only offers the OTHER live sources.
  const others = live.filter((s) => s.id !== active.id);
  if (live.length < 2 || others.length === 0) {
    wrap.innerHTML = "";
    wrap.classList.add("hidden");
    return;
  }
  wrap.classList.remove("hidden");
  const open = stripOpen.get(dockId) === true;
  wrap.innerHTML = `
      <div class="dock-source-strip${open ? " open" : ""}">
        <button type="button" class="dock-source-btn" title="${esc(active.name())} · ${esc(t("dock.switchSource"))}">
          ${lucideIcon(esc(active.icon))}
        </button>
        <div class="dock-source-row"${open ? ` style="max-width:${others.length * 25 + 1}px"` : ""}>
          <div class="dock-source-row-inner">
            ${others
              .map(
                (s) =>
                  `<button type="button" class="dock-source-item" data-source="${esc(s.id)}" title="${esc(s.name())}">${lucideIcon(esc(s.icon))}</button>`,
              )
              .join("")}
          </div>
        </div>
      </div>`;
  lucideIcons(wrap);

  const strip = wrap.querySelector<HTMLElement>(".dock-source-strip")!;
  strip.addEventListener("mouseenter", () => setStripOpen(dockId, strip, true));
  strip.addEventListener("mouseleave", () => scheduleStripClose(dockId, strip));

  // Click on the switch icon pins the strip open / closes it.
  strip.querySelector<HTMLElement>(".dock-source-btn")!.addEventListener("click", (e) => {
    e.stopPropagation();
    setStripOpen(dockId, strip, !stripOpen.get(dockId));
  });

  strip.querySelectorAll<HTMLElement>("[data-source]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      activeSource.set(dockId, el.dataset.source || "");
      // Selection landed → the strip slides back.
      setStripOpen(dockId, strip, false);
      renderKeys.delete(dockId);
      renderDock(dockId);
    });
  });
}

/* ── Drag-and-drop reorder (one shared list binding per dock body; rows can
   be repainted freely because the container listener stays installed and
   the active source is read at drop time) ── */

function bindDockReorder(dockId: string, body: HTMLElement): void {
  runListReorder(body, {
    itemSelector: ".dock-item-row",
    handleSelector: ".pending-row-drag",
    dragKind: "row",
    mode: "external",
    onReorder: (from, to) => {
      const active = activeSource.get(dockId);
      const source = (dockSources.get(dockId) || []).find((s) => s.id === active);
      source?.reorder?.(from, to);
      // Defer the rebuild so the drag source isn't destroyed mid-drop, which
      // can leave the renderer's drag state stuck and the prompt input
      // un-focusable afterwards.
      requestAnimationFrame(refreshDocks);
    },
  });
}

// Labels come from the locale table, so a language switch must repaint every
// dock even though no row content changed.
onLocaleChange(() => {
  renderKeys.clear();
  refreshDocks();
});
