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
 * Pluggable UI locations — the entry point for EVERY position the app draws.
 *
 * Where `ui_slots.ts` lets ONE plugin take over an existing fragment, this
 * registry lets MANY plugins ADD fragments. A position is declared by the
 * plugin, never enumerated by the host:
 *
 *   - an explicit CSS selector (`#id`, `.class`, `[attr=...]`) reaches any
 *     container directly;
 *   - a bare id resolves against `[data-ea-anchor]`, `#id`, `[data-panel]`,
 *     `[data-tab]`, `[data-view]` or `[data-surface]` — i.e. every stable
 *     container the renderer already emits;
 *   - `availableAnchors()` enumerates the live DOM so a plugin (or the SDK)
 *     can discover positions without reading host source.
 *
 * `position` controls insertion (append / prepend / before / after / replace),
 * `style` injects plugin-scoped CSS and `className` extends the wrapper, so a
 * fragment can keep the untouched first-party look by default or be fully
 * restyled. Fragments pass through compilePluginHtml (sanitize + `ea-ui-*`
 * alias translation) and are individually guarded.
 *
 * First-party render sites that go through `renderPluginSlot` gain append
 * support for free; an empty registry contributes the empty string, so
 * unchanged markup stays byte-for-byte identical.
 */

import { compileSlotTemplate } from "./ui_slots.js";
import { compilePluginHtml, escapePluginAttr, sanitizePluginCss } from "./plugin_html.js";
import { guardHtml } from "./ui_boundary.js";
import type { PluginLocationKind, PluginLocationPosition } from "../plugin_sdk/contract.js";

export type { PluginLocationKind, PluginLocationPosition };

export interface PluginLocationInput {
  /** Bare anchor id or a CSS selector (`#id`, `.class`, `[attr]`). */
  anchor: string;
  kind?: PluginLocationKind;
  /** HTML template with `{{token}}` placeholders; ignored when `render` is set. */
  template?: string;
  /** Runtime renderer (Worker path); takes precedence over `template`. */
  render?: (ctx: Record<string, unknown>) => string;
  /** Lower first; ties keep registration order. */
  order?: number;
  /** Insertion relative to the anchor container (default "append"). */
  position?: PluginLocationPosition;
  /** Plugin-scoped CSS; selectors are automatically prefixed with this
   *  plugin's `[data-ea-plugin=...]` scope so the host UI cannot be restyled
   *  by accident. Omit it to keep the untouched first-party look. */
  style?: string;
  /** Extra classes on the fragment wrapper. */
  className?: string;
  title?: string;
  icon?: string;
}

interface LocationEntry {
  id: string;
  plugin: string;
  anchor: string;
  kind: PluginLocationKind;
  order: number;
  position: PluginLocationPosition;
  style: string;
  className: string;
  template: string;
  render?: (ctx: Record<string, unknown>) => string;
  title: string;
  icon: string;
}

/** anchor -> registered fragments, in registration order. */
const _locations = new Map<string, LocationEntry[]>();
let _seq = 0;

const AUTO_ATTR = "data-ea-auto";
const ID_ATTR = "data-ea-location-id";
const STYLE_ATTR = "data-plugin-style";

function sortedFor(anchor: string): LocationEntry[] {
  const list = _locations.get(anchor) || [];
  return [...list].sort((a, b) => a.order - b.order || a.id.localeCompare(b.id));
}

function cssId(value: string): string {
  try {
    return typeof CSS !== "undefined" && typeof CSS.escape === "function" ? CSS.escape(value) : value;
  } catch {
    return value;
  }
}

function makeEntry(plugin: string, input: PluginLocationInput, id: string, anchor: string): LocationEntry {
  return {
    id,
    plugin,
    anchor,
    kind: (input.kind || "inline") as PluginLocationKind,
    order: Number.isFinite(Number(input.order)) ? Number(input.order) : 0,
    position: (input.position || "append") as PluginLocationPosition,
    style: typeof input.style === "string" ? sanitizePluginCss(input.style) : "",
    className: typeof input.className === "string" ? input.className : "",
    template: typeof input.template === "string" ? input.template : "",
    render: input.render,
    title: typeof input.title === "string" ? input.title : "",
    icon: typeof input.icon === "string" ? input.icon : "",
  };
}

/** Wrap one fragment in its own removable, plugin-tagged host. */
function wrapLocation(e: LocationEntry, safeHtml: string, auto: boolean): string {
  const cls = `ea-plugin-location${e.className ? ` ${e.className}` : ""}`;
  const attrs = [
    `class="${escapePluginAttr(cls)}"`,
    `data-ea-plugin="${escapePluginAttr(e.plugin)}"`,
    `data-ea-anchor="${escapePluginAttr(e.anchor)}"`,
    `data-ea-kind="${escapePluginAttr(e.kind)}"`,
    `data-ea-position="${escapePluginAttr(e.position)}"`,
    `${ID_ATTR}="${escapePluginAttr(e.id)}"`,
    auto ? `${AUTO_ATTR}=""` : "",
    'style="display:contents"',
  ].filter(Boolean).join(" ");
  return `<span ${attrs}>${safeHtml}</span>`;
}

/** Render one fragment through the shared sanitize/alias pipeline. */
function fragmentHtml(e: LocationEntry, anchor: string, ctx: Record<string, unknown>, auto: boolean): string {
  return guardHtml("plugin-location", `${e.plugin}:${anchor}`, () => {
    const raw = e.render ? e.render(ctx) : compileSlotTemplate(e.template)(ctx);
    if (typeof raw !== "string" || !raw) return "";
    const safe = compilePluginHtml(raw, { stripIds: true });
    return wrapLocation(e, safe, auto);
  }, "");
}

/**
 * Registers one additive location. Returns an undo closure. Anchors are
 * arbitrary strings, so declaring a new position never requires a host edit.
 */
export function registerLocation(plugin: string, input: PluginLocationInput): () => void {
  if (!plugin || !input || typeof input.anchor !== "string" || !input.anchor) return () => {};
  if (typeof input.render !== "function" && (typeof input.template !== "string" || !input.template)) return () => {};
  const anchor = input.anchor.trim();
  const entry = makeEntry(plugin, input, `${plugin}:${anchor}:${++_seq}`, anchor);
  const list = _locations.get(anchor) || [];
  list.push(entry);
  _locations.set(anchor, list);
  syncPluginStyles();
  refreshLocations();
  return () => {
    const cur = _locations.get(anchor);
    if (!cur) return;
    const kept = cur.filter((x) => x.id !== entry.id);
    if (kept.length) _locations.set(anchor, kept);
    else _locations.delete(anchor);
    syncPluginStyles();
    refreshLocations();
  };
}

/**
 * Registers (or replaces) one runtime location for a plugin. Worker modules
 * are rebuilt on every resync, so the same (plugin, anchor) key must never
 * accumulate duplicate fragments. A fixed id makes this idempotent.
 */
export function replaceDynamicLocation(plugin: string, input: PluginLocationInput): () => void {
  const anchor = typeof input.anchor === "string" && input.anchor ? input.anchor.trim() : "";
  if (!plugin || !anchor || typeof input.render !== "function") return () => {};
  const id = `${plugin}:__dynamic__:${anchor}`;
  const cur = _locations.get(anchor) || [];
  const kept = cur.filter((e) => e.id !== id);
  kept.push(makeEntry(plugin, input, id, anchor));
  _locations.set(anchor, kept);
  syncPluginStyles();
  refreshLocations();
  return () => {
    const list = _locations.get(anchor);
    if (!list) return;
    const next = list.filter((e) => e.id !== id);
    if (next.length) _locations.set(anchor, next);
    else _locations.delete(anchor);
    syncPluginStyles();
    refreshLocations();
  };
}

/** Scope plugin CSS to that plugin's own fragments, then inject once. */
function scopeCss(css: string, plugin: string): string {
  const scope = `[data-ea-plugin="${cssId(plugin)}"] `;
  return css.replace(/([^{}]+)\{/g, (match, sel: string) => {
    const trimmed = sel.trim();
    if (!trimmed || trimmed.startsWith("@") || trimmed.startsWith("from") || trimmed.startsWith("to")) return match;
    return `${scope}${trimmed}{`;
  });
}

function syncPluginStyles(): void {
  if (typeof document === "undefined" || !document.head) return;
  const wanted = new Map<string, string>();
  for (const [, list] of _locations) {
    for (const e of list) {
      if (e.style) wanted.set(`${e.plugin}:${e.id}`, scopeCss(e.style, e.plugin));
    }
  }
  document.querySelectorAll<HTMLStyleElement>(`style[${STYLE_ATTR}]`).forEach((el) => {
    if (!wanted.has(el.getAttribute(STYLE_ATTR) || "")) el.remove();
  });
  for (const [key, css] of wanted) {
    if (document.querySelector(`style[${STYLE_ATTR}="${cssId(key)}"]`)) continue;
    const style = document.createElement("style");
    style.setAttribute(STYLE_ATTR, key);
    style.textContent = css;
    document.head.appendChild(style);
  }
}

/** Drops every location contributed by one plugin (hot reload / disable). */
export function removePluginLocations(plugin: string): void {
  if (!plugin) return;
  for (const [anchor, list] of _locations) {
    const kept = list.filter((e) => e.plugin !== plugin);
    if (kept.length) _locations.set(anchor, kept);
    else _locations.delete(anchor);
  }
  syncPluginStyles();
  refreshLocations();
}

/** Clears the whole registry (full resync). */
export function clearAllLocations(): void {
  _locations.clear();
  syncPluginStyles();
  refreshLocations();
}

/**
 * Additive markup for a host render site. Returns "" when nothing is
 * registered, which keeps first-party output byte-for-byte unchanged.
 */
export function renderLocationsHtml(anchor: string, ctx: Record<string, unknown> = {}): string {
  if (!anchor || !_locations.has(anchor)) return "";
  return sortedFor(anchor)
    .map((e) => fragmentHtml(e, anchor, ctx, false))
    .filter(Boolean)
    .join("\n");
}

/** Selectors covering every stable container the renderer emits. */
const DISCOVERY_SELECTOR = [
  "[data-ea-anchor]",
  "[data-panel]",
  "[data-tab]",
  "[data-view]",
  "[data-surface]",
  "[id]",
  ".settings-panel",
  ".settings-card",
  ".settings-section-title",
  ".panel-editor",
  ".session-sidebar",
  ".side-panel",
  ".si-panel",
  ".header-tabs",
  "#chat-container",
].join(",");

export interface AnchorInfo {
  id: string;
  selector: string;
  tag: string;
  classes: string;
}

/**
 * Enumerate the live host positions a plugin may target. Ids come from the
 * same attributes `targetsFor` resolves, so anything listed here is directly
 * usable as an `anchor`.
 */
export function availableAnchors(): AnchorInfo[] {
  if (typeof document === "undefined") return [];
  const out = new Map<string, AnchorInfo>();
  const add = (el: Element, id: string, selector: string) => {
    if (!id || out.has(id)) return;
    out.set(id, {
      id,
      selector,
      tag: el.tagName.toLowerCase(),
      classes: (el.getAttribute("class") || "").trim(),
    });
  };
  try {
    document.querySelectorAll<HTMLElement>(DISCOVERY_SELECTOR).forEach((el) => {
      const explicit = el.getAttribute("data-ea-anchor");
      if (explicit) add(el, explicit, `[data-ea-anchor="${cssId(explicit)}"]`);
      const id = el.getAttribute("id");
      if (id) add(el, id, `#${cssId(id)}`);
      for (const attr of ["data-panel", "data-tab", "data-view", "data-surface"]) {
        const value = el.getAttribute(attr);
        if (value) add(el, value, `[${attr}="${cssId(value)}"]`);
      }
      const cls = (el.getAttribute("class") || "").trim().split(/\s+/)[0];
      if (cls) add(el, `class:${cls}`, `.${cssId(cls)}`);
    });
  } catch {
    // A malformed selector must never break discovery.
  }
  return Array.from(out.values());
}

function targetsFor(anchor: string): HTMLElement[] {
  const doc = typeof document === "undefined" ? null : document;
  if (!doc) return [];
  const find = (sel: string): HTMLElement[] => {
    try { return Array.from(doc.querySelectorAll<HTMLElement>(sel)); } catch { return []; }
  };
  if (/^[.#[]/.test(anchor)) return find(anchor);
  const id = cssId(anchor);
  const candidates = [
    `[data-ea-anchor="${id}"]`,
    `#${id}`,
    `[data-panel="${id}"]`,
    `[data-tab="${id}"]`,
    `[data-view="${id}"]`,
    `[data-surface="${id}"]`,
    `.${id}`,
  ];
  for (const sel of candidates) {
    const hit = find(sel);
    if (hit.length) return hit;
  }
  return [];
}

let _pending = false;
let _autoMounted = false;

/** Re-mount auto-anchored fragments; idempotent, safe to call repeatedly. */
export function refreshLocations(): void {
  if (typeof document === "undefined" || !document.body) return;
  // The observer fires on every DOM mutation in the app, including each
  // streamed token, so the no-plugin steady state must cost nothing at all.
  // `_autoMounted` is the O(1) answer to "is there anything to clean up";
  // only an actual insertion flips it, and a wiped parent is detected by the
  // sweep below, which then flips it back.
  if (!_locations.size && !_autoMounted) return;
  if (_pending) return;
  _pending = true;
  queueMicrotask(() => {
    _pending = false;
    try {
      mountAll();
    } catch {
      // A malformed selector must never take down the host UI.
    }
  });
}

function insertFragment(target: HTMLElement, e: LocationEntry, html: string): void {
  switch (e.position) {
    case "prepend": target.insertAdjacentHTML("afterbegin", html); break;
    case "before": target.insertAdjacentHTML("beforebegin", html); break;
    case "after": target.insertAdjacentHTML("afterend", html); break;
    case "replace": target.innerHTML = html; break;
    default: target.insertAdjacentHTML("beforeend", html); break;
  }
}

function mountAll(): void {
  // Fast path: the observer sees every DOM mutation in the app, so bail out
  // before any query when nothing is registered and nothing needs cleanup.
  if (!_locations.size && !_autoMounted) return;
  const live = new Set<string>();
  for (const e of sortedAnchors()) live.add(e.id);

  // Drop fragments whose registration went away.
  document.querySelectorAll<HTMLElement>(`.ea-plugin-location[${AUTO_ATTR}]`).forEach((el) => {
    if (!live.has(el.getAttribute(ID_ATTR) || "")) el.remove();
  });
  if (!_locations.size) {
    // Nothing is registered any more: the sweep above removed every auto
    // fragment, so the next mutation takes the fast path again.
    _autoMounted = false;
    return;
  }

  for (const [anchor] of _locations) {
    const targets = targetsFor(anchor);
    if (!targets.length) continue;
    for (const e of sortedFor(anchor)) {
      const html = fragmentHtml(e, anchor, {}, true);
      if (!html) continue;
      for (const target of targets) {
        if (target.querySelector(`[${ID_ATTR}="${cssId(e.id)}"]`)) continue;
        // A slot-rendered fragment carries the same id; never duplicate it.
        if (document.querySelector(`[${ID_ATTR}="${cssId(e.id)}"]:not([${AUTO_ATTR}])`)) continue;
        insertFragment(target, e, html);
        _autoMounted = true;
      }
    }
  }
}

function sortedAnchors(): LocationEntry[] {
  const out: LocationEntry[] = [];
  for (const [, list] of _locations) out.push(...list);
  return out;
}

let _observer: MutationObserver | null = null;

/**
 * Starts automatic anchor discovery. Every dynamically created container is
 * picked up without a host-side registration step; mounting is idempotent, so
 * the observer can never loop on its own insertions. Safe to call twice.
 */
export function initLocationAnchors(): () => void {
  if (typeof document === "undefined" || typeof MutationObserver === "undefined") return () => {};
  const start = () => {
    if (_observer) return;
    _observer = new MutationObserver(() => refreshLocations());
    _observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-ea-anchor", "data-panel", "data-tab", "data-view", "data-surface", "id", "class"] });
    refreshLocations();
  };
  if (document.body) start();
  else document.addEventListener("DOMContentLoaded", start, { once: true });
  return () => {
    if (_observer) { _observer.disconnect(); _observer = null; }
  };
}

/** Total registered location fragments across every anchor. */
export function locationCount(): number {
  return sortedAnchors().length;
}

/** Every anchor id that currently has at least one registered fragment. */
export function registeredAnchors(): string[] {
  return Array.from(_locations.keys());
}

// Auto-start: importing this module is enough to make declared positions
// live, so no host bootstrap file needs a new call site.
initLocationAnchors();
