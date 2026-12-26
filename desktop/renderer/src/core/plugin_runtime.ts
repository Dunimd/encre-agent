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
 * Plugin JS runtime — sandboxed frontend modules.
 *
 * Plugins may ship frontend JavaScript/TypeScript (contribution kind
 * `js_module`). The code runs inside a hidden sandboxed `<iframe>` with an
 * opaque origin and a lock-down CSP that forbids every direct backend/network
 * path:
 *
 *   default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval';
 *   connect-src 'none'; form-action 'none'; frame-src 'none';
 *   object-src 'none'; base-uri 'none'
 *
 * The module therefore has no `fetch`/XHR/WebSocket/dynamic-import, no form
 * submission, no navigation and no access to the host DOM or preload APIs. It
 * can only talk to the host through the `Encre` capability bridge:
 *
 *   Encre.ui.render(html)                  -> own root container (sanitized)
 *   Encre.ui.setSlot(slot, html)           -> take over a UI slot dynamically
 *   Encre.actions.send(kind, plugin, act, payload) -> backend-validated channel
 *   Encre.on("ui_result" | "contributions_changed" | "dom_event", cb)
 *   Encre.eaui.call(name, ...args)         -> UI-only RPC (Promise)
 *   Encre.console.log/warn/error
 *
 * Every message from the sandbox is attributed to the plugin that owns that
 * frame (never to a self-declared name), and HTML sent by the module is
 * sanitized before insertion.
 */

import { sendPluginUiAction, onPluginUiResult } from "../features/plugin_contributions.js";
import { CONTRIBUTIONS_CHANGED } from "./plugin_events.js";
import { setDynamicSlotOverride, clearDynamicSlotOverrides } from "./ui_slots.js";
import { replaceDynamicLocation } from "./plugin_locations.js";
import { EA_UI_RPC, resolveEaUiCall, type EaUiCallContext } from "../ui/ea_ui.js";
import { attachInputExpand } from "../ui/input-expand.js";
import { reportUiFault } from "./ui_boundary.js";
import { compilePluginHtml, MAX_PLUGIN_HTML } from "./plugin_html.js";
import { createPluginSurface, disposePluginState, type PluginSurfaceHandle } from "./plugin_surface.js";

/** One `js_module` contribution as pushed inside `plugin_ui_sync`. */
export interface PluginJsModule {
  plugin: string;
  code: string;
}

/** Upper bound on a plugin module's source text and on rendered HTML. */
const MAX_CODE_LEN = 512 * 1024;
const MAX_HTML_LEN = MAX_PLUGIN_HTML;

/** CSP for the module sandbox: inline/eval only, zero network or navigation. */
const RUNTIME_CSP =
  "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; " +
  "style-src 'unsafe-inline'; img-src plugin-asset: data:; " +
  "connect-src 'none'; form-action 'none'; frame-src 'none'; " +
  "object-src 'none'; base-uri 'none'";

/**
 * Wire first-party widget behaviour into freshly injected plugin HTML:
 * lucide icons and the rich-textarea expand/collapse toggle (right-top
 * corner, hover reveal). Interactive widgets (dropdown, color picker) are
 * deliberately NOT auto-bound here: the module opts in per widget through
 * the EA-UI RPC (`select.bind` / `color-picker.bind`), which forwards every
 * pick back as an `eaui_event`. An automatic bind would stack a second
 * listener on top of the module's own and double-fire every pick.
 */
function activatePluginWidgets(root: ParentNode): void {
  const lucide = (window as any).lucide;
  if (lucide && typeof lucide.createIcons === "function") {
    try {
      lucide.createIcons({ root });
    } catch {
      // Icons are cosmetic; a bad glyph must not break the plugin surface.
    }
  }
  attachInputExpand(root);
}

/** Remembered draggable card positions, keyed by plugin; re-applied after
 *  every module re-render so a moved panel survives DOM rebuilds. */
const _dragPositions = new Map<string, { x: number; y: number }>();

/**
 * Make a module-rendered card draggable. The card opts in declaratively:
 * its root element carries `data-eaui-draggable` and (recommended) contains
 * a `data-eaui-drag-handle` child acting as the grip. Dragging applies the
 * position straight to the live DOM — it never round-trips through the
 * sandbox — and the last position is remembered so re-renders restore it.
 */
function attachPluginDrag(plugin: string, root: ParentNode): void {
  const card = root.firstElementChild as HTMLElement | null;
  if (!card || !card.hasAttribute("data-eaui-draggable")) return;
  const handle = card.querySelector<HTMLElement>("[data-eaui-drag-handle]") ?? card;
  const saved = _dragPositions.get(plugin);
  if (saved) {
    card.style.right = "auto";
    card.style.bottom = "auto";
    card.style.left = `${saved.x}px`;
    card.style.top = `${saved.y}px`;
  }
  handle.addEventListener("pointerdown", (down) => {
    if (down.button !== 0) return;
    const target = down.target as HTMLElement | null;
    if (target?.closest?.("input, textarea, select, button, label")) return;
    down.preventDefault();
    const rect = card.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    card.style.right = "auto";
    card.style.bottom = "auto";
    card.style.left = `${rect.left}px`;
    card.style.top = `${rect.top}px`;
    card.classList.add("ea-drag-live");
    document.body.classList.add("ea-dragging");
    const dx = down.clientX - rect.left;
    const dy = down.clientY - rect.top;
    const move = (ev: PointerEvent): void => {
      const maxX = Math.max(8, window.innerWidth - rect.width - 8);
      const maxY = Math.max(8, window.innerHeight - rect.height - 8);
      card.style.left = `${Math.min(Math.max(ev.clientX - dx, 8), maxX)}px`;
      card.style.top = `${Math.min(Math.max(ev.clientY - dy, 8), maxY)}px`;
    };
    const up = (): void => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      card.classList.remove("ea-drag-live");
      document.body.classList.remove("ea-dragging");
      const r = card.getBoundingClientRect();
      _dragPositions.set(plugin, { x: r.left, y: r.top });
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  });
}

/** Bootstrap executed inside each sandboxed module frame. The
 *  `__EAUI_METHODS__` token is replaced with the UI RPC method list. */
const RUNTIME_PREAMBLE = `
"use strict";
const handlers = { ui_result: new Set(), contributions_changed: new Set(), dom_event: new Set() };
let __eauiSeq = 0;
const __eauiPending = new Map();
const __host = window.parent;
const __PLUGIN = __PLUGIN_ID__;
const __post = (msg) => __host.postMessage(Object.assign({ source: "encre-plugin-runtime", plugin: __PLUGIN }, msg), "*");
const Encre = {
  plugin: __PLUGIN,
  ui: {
    render: (html) => __post({ type: "call", fn: "ui.render", args: [String(html ?? "")] }),
    setSlot: (slot, html, opts) => __post({ type: "call", fn: "ui.setSlot", args: [String(slot ?? ""), String(html ?? ""), opts && typeof opts === "object" ? opts : null] }),
  },
  actions: {
    send: (kind, plugin, action, payload, requestId) =>
      __post({ type: "call", fn: "actions.send", args: [kind, plugin, action, payload, requestId] }),
  },
  on: (name, cb) => {
    let set = handlers[name];
    if (!set) { set = new Set(); handlers[name] = set; }
    if (typeof cb !== "function") return () => {};
    set.add(cb);
    return () => { set.delete(cb); };
  },
  console,
};
// EA-UI registry bridge: JSON-only args; callbacks arrive as "eaui_event".
Encre.eaui = {
  call: (name, ...args) => new Promise((resolve, reject) => {
    const id = ++__eauiSeq;
    __eauiPending.set(id, { resolve, reject });
    __post({ type: "call", fn: "eaui.call", args: [String(name), args, id] });
  }),
  methods: __EAUI_METHODS__,
};
window.Encre = Encre;
window.addEventListener("message", (ev) => {
  if (ev.source !== window.parent) return;
  const msg = ev.data || {};
  if (msg.source !== "encre-plugin-runtime-host") return;
  if (msg.type === "eaui_result") {
    const p = __eauiPending.get(msg.id);
    if (p) {
      __eauiPending.delete(msg.id);
      if (msg.ok) p.resolve(msg.value);
      else p.reject(new Error(msg.error || "eaui call failed"));
    }
    return;
  }
  if (msg.type === "event") {
    const set = handlers[msg.name];
    if (set) for (const cb of Array.from(set)) {
      try { cb(msg.detail); } catch (e) { console.error("[plugin] event handler failed:", e); }
    }
  } else if (msg.type === "run") {
    try {
      const run = new Function("Encre", msg.code);
      run(Encre);
    } catch (e) {
      console.error("[plugin] module failed:", e);
      __post({ type: "module_error", message: String((e && e.stack) || e) });
    }
  }
});
`;

interface RuntimeFrame {
  plugin: string;
  frame: HTMLIFrameElement;
}

const _frames = new Map<string, RuntimeFrame>();
const _byWindow = new Map<Window, RuntimeFrame>();
let _uiResultUnsub: (() => void) | null = null;
let _contribListener: (() => void) | null = null;
let _messageListenerBound = false;

const _roots = new Map<string, PluginSurfaceHandle>();

function ensureRootSurface(plugin: string): PluginSurfaceHandle {
  let handle = _roots.get(plugin);
  if (!handle || handle.disposed) {
    handle = createPluginSurface({
      plugin,
      surface: "runtime",
      kind: "runtime",
      // Shadow root: plugin `<style>` stays inside, while the app's own
      // stylesheets are adopted so `ea-ui-*` classes keep their look.
      shadow: true,
      showFault: true,
    });
    // A module-rendered card has no host-provided layout, so place it as a
    // floating panel instead of appending unstyled markup at the body end.
    handle.host.style.cssText =
      "position:fixed;right:16px;bottom:16px;z-index:70;display:block;" +
      "width:min(360px,calc(100vw - 32px));max-height:70vh;overflow:auto;" +
      "pointer-events:auto;";
    document.body.appendChild(handle.host);
    _roots.set(plugin, handle);
  }
  return handle;
}

/** Roots that already have the delegated DOM listeners. */
const _domBound = new WeakSet<ParentNode>();

/**
 * Forward clicks/changes from module-rendered markup to the sandbox.
 *
 * The sandbox owns no host DOM, so agreement is declarative: an element
 * carries `data-eaui-action` (plus optional `data-eaui-payload` JSON and
 * `data-eaui-value`). The host emits one `dom_event` per interaction.
 */
function attachDomEvents(plugin: string, root: ParentNode): void {
  if (_domBound.has(root)) return;
  _domBound.add(root);
  const rootNode = root as unknown as Node;
  const rootEvents = root as unknown as EventTarget;

  const emit = (element: Element): void => {
    const action = element.getAttribute("data-eaui-action") || "";
    if (!action) return;
    let payload: Record<string, unknown> = {};
    const raw = element.getAttribute("data-eaui-payload");
    if (raw) {
      try {
        const parsed = JSON.parse(raw) as unknown;
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
          payload = parsed as Record<string, unknown>;
        }
      } catch {
        // Malformed payload is author error; still deliver the action.
      }
    }
    const explicit = element.getAttribute("data-eaui-value");
    const field = element as HTMLInputElement;
    const value = explicit !== null
      ? explicit
      : element.tagName === "INPUT" && field.type === "checkbox"
        ? field.checked
        : element.tagName === "INPUT" || element.tagName === "SELECT" || element.tagName === "TEXTAREA"
          ? field.value
          : undefined;
    _frames.get(plugin)?.frame.contentWindow?.postMessage(
      {
        source: "encre-plugin-runtime-host",
        type: "event",
        name: "dom_event",
        detail: { action, payload, value, tag: element.tagName.toLowerCase() },
      },
      "*",
    );
  };

  rootEvents.addEventListener("click", (event) => {
    const target = event.target as Element | null;
    const element = target?.closest?.("[data-eaui-action]");
    if (element && rootNode.contains(element)) {
      const tag = element.tagName;
      if (tag !== "INPUT" && tag !== "SELECT" && tag !== "TEXTAREA") emit(element);
    }
  });
  rootEvents.addEventListener("change", (event) => {
    const target = event.target as Element | null;
    const element = target?.closest?.("[data-eaui-action]");
    if (element && rootNode.contains(element)) emit(element);
  });
}

/** Handles one guarded call coming from a sandboxed plugin frame. */
function handleRuntimeCall(plugin: string, entry: RuntimeFrame, fn: string, args: unknown[]): void {
  const postToFrame = (message: Record<string, unknown>): void => {
    try {
      entry.frame.contentWindow?.postMessage(
        { source: "encre-plugin-runtime-host", ...message },
        "*",
      );
    } catch {
      // Frame gone: nothing to deliver.
    }
  };
  switch (fn) {
    case "ui.render": {
      const html = typeof args[0] === "string" ? args[0] : "";
      if (!html || html.length > MAX_HTML_LEN) return;
      const surface = ensureRootSurface(plugin);
      if (!surface.update(html, { allowStyle: true })) return;
      activatePluginWidgets(surface.root);
      attachDomEvents(plugin, surface.root);
      attachPluginDrag(plugin, surface.root);
      break;
    }
    case "ui.setSlot": {
      const slot = typeof args[0] === "string" ? args[0] : "";
      const html = typeof args[1] === "string" ? args[1] : "";
      const opts = args[2] && typeof args[2] === "object" ? args[2] as Record<string, unknown> : null;
      if (!slot || !html || html.length > MAX_HTML_LEN) return;
      // Sanitize once before storing: the slot renderer sanitizes again, but
      // no unsanitized plugin string should be retained in the registry.
      const safe = compilePluginHtml(html, { stripIds: true });
      if (opts && opts.mode === "append") {
        replaceDynamicLocation(plugin, {
          anchor: typeof opts.anchor === "string" && opts.anchor ? opts.anchor : slot,
          kind: (typeof opts.kind === "string" ? opts.kind : "inline") as "inline" | "section" | "tab" | "menu-item" | "panel",
          order: Number.isFinite(Number(opts.order)) ? Number(opts.order) : 0,
          title: typeof opts.title === "string" ? opts.title : "",
          icon: typeof opts.icon === "string" ? opts.icon : "",
          render: () => safe,
        });
      } else {
        setDynamicSlotOverride(slot, plugin, () => safe);
      }
      break;
    }
    case "actions.send": {
      const [kind, pluginId, action, payload, requestId] = args;
      if (typeof kind !== "string" || typeof pluginId !== "string" || typeof action !== "string") return;
      if (pluginId !== plugin) return; // a module may only act as its own plugin
      sendPluginUiAction(
        kind,
        plugin,
        action,
        (payload && typeof payload === "object" ? payload : {}) as Record<string, unknown>,
        typeof requestId === "string" ? requestId : undefined,
      );
      break;
    }
    case "eaui.call": {
      const name = typeof args[0] === "string" ? args[0] : "";
      const callArgs = Array.isArray(args[1]) ? args[1] : [];
      const callId = typeof args[2] === "number" ? args[2] : 0;
      const ctx: EaUiCallContext = {
        root: ensureRootSurface(plugin).root,
        emit: (evtName, detail) => postToFrame({ type: "event", name: evtName, detail }),
      };
      resolveEaUiCall(name, callArgs, ctx).then(
        (value) => postToFrame({ type: "eaui_result", id: callId, ok: true, value }),
        (e) => postToFrame({ type: "eaui_result", id: callId, ok: false, error: String((e as Error)?.message || e) }),
      );
      break;
    }
    default:
      break;
  }
}

function onWindowMessage(event: MessageEvent): void {
  const data = event.data as { source?: string; type?: string; fn?: string; args?: unknown[]; message?: string } | null;
  if (!data || data.source !== "encre-plugin-runtime") return;
  const entry = (event.source ? _byWindow.get(event.source as Window) : undefined)
    ?? Array.from(_frames.values()).find((e) => e.frame.contentWindow === event.source);
  if (!entry) return;
  try {
    if (data.type === "call" && Array.isArray(data.args)) {
      handleRuntimeCall(entry.plugin, entry, String(data.fn || ""), data.args);
    } else if (data.type === "module_error") {
      reportUiFault("plugin-runtime", entry.plugin, new Error(String(data.message || "module error")));
    }
  } catch (e) {
    // A malformed message must never break the renderer.
    reportUiFault("plugin-runtime", entry.plugin, e);
  }
}

function buildSandboxHtml(plugin: string, code: string): string {
  const safePlugin = JSON.stringify(plugin).replace(/</g, "\\u003c");
  const preamble = RUNTIME_PREAMBLE
    .replace("__PLUGIN_ID__", safePlugin)
    .replace("__EAUI_METHODS__", JSON.stringify(Object.keys(EA_UI_RPC)));
  // Escape any closing script tag inside the generated source so the inline
  // script cannot be broken out of.
  const inline = preamble.replace(/<\/script/gi, "<\\/script");
  void code;
  return `<!doctype html><html><head><meta charset="utf-8">`
    + `<meta http-equiv="Content-Security-Policy" content="${RUNTIME_CSP}">`
    + `</head><body><script>${inline}</script></body></html>`;
}

function spawnFrame(mod: PluginJsModule): void {
  if (_frames.has(mod.plugin)) return;
  if (typeof mod.code !== "string" || !mod.code || mod.code.length > MAX_CODE_LEN) return;
  const frame = document.createElement("iframe");
  frame.setAttribute("sandbox", "allow-scripts");
  frame.setAttribute("aria-hidden", "true");
  frame.tabIndex = -1;
  frame.style.cssText =
    "position:fixed;width:0;height:0;border:0;opacity:0;pointer-events:none;left:-9999px;top:-9999px;";
  const entry: RuntimeFrame = { plugin: mod.plugin, frame };
  _frames.set(mod.plugin, entry);
  frame.addEventListener("load", () => {
    const cw = frame.contentWindow;
    if (!cw) return;
    _byWindow.set(cw, entry);
    try {
      cw.postMessage(
        { source: "encre-plugin-runtime-host", type: "run", code: mod.code },
        "*",
      );
    } catch {
      // Frame gone immediately: nothing to run.
    }
  });
  frame.srcdoc = buildSandboxHtml(mod.plugin, mod.code);
  document.body.appendChild(frame);
  if (!_messageListenerBound) {
    _messageListenerBound = true;
    window.addEventListener("message", onWindowMessage);
  }
}

function terminateFrame(plugin: string): void {
  const entry = _frames.get(plugin);
  if (!entry) return;
  _frames.delete(plugin);
  for (const [win, value] of Array.from(_byWindow)) {
    if (value === entry) _byWindow.delete(win);
  }
  try {
    entry.frame.remove();
  } catch {
    // Already gone.
  }
  _dragPositions.delete(plugin);
  clearDynamicSlotOverrides(plugin);
  _roots.get(plugin)?.dispose();
  _roots.delete(plugin);
  disposePluginState(plugin);
}

/** Signature of the current module set; rebuilds frames only on change. */
let _lastSig = "";

/**
 * Syncs the running module set with the `js_module` contributions from the
 * latest `plugin_ui_sync`. Sandboxes whose module list changed are rebuilt;
 * the bridge listeners are installed lazily on first call.
 */
export function syncPluginRuntime(modules: PluginJsModule[]): void {
  const list = (modules || []).filter(
    (m) => m && typeof m.plugin === "string" && m.plugin && typeof m.code === "string" && m.code,
  );
  const sig = list.map((m) => `${m.plugin}:${m.code.length}`).join("|");
  if (sig === _lastSig) return;
  _lastSig = sig;

  const wanted = new Set(list.map((m) => m.plugin));
  for (const plugin of Array.from(_frames.keys())) {
    if (!wanted.has(plugin)) terminateFrame(plugin);
  }
  for (const mod of list) {
    if (!_frames.has(mod.plugin)) spawnFrame(mod);
  }

  if (!_uiResultUnsub) {
    _uiResultUnsub = onPluginUiResult((result) => {
      for (const { frame } of _frames.values()) {
        try {
          frame.contentWindow?.postMessage(
            { source: "encre-plugin-runtime-host", type: "event", name: "ui_result", detail: result },
            "*",
          );
        } catch {
          // Frame gone: nothing to deliver.
        }
      }
    });
  }
  if (!_contribListener) {
    _contribListener = () => {
      for (const { frame } of _frames.values()) {
        try {
          frame.contentWindow?.postMessage(
            { source: "encre-plugin-runtime-host", type: "event", name: "contributions_changed", detail: null },
            "*",
          );
        } catch {
          // Frame gone: nothing to deliver.
        }
      }
    };
    window.addEventListener(CONTRIBUTIONS_CHANGED, _contribListener);
  }
}

/** Stops the whole runtime (plugin system reload / teardown). */
export function stopPluginRuntime(): void {
  _lastSig = "";
  for (const plugin of Array.from(_frames.keys())) terminateFrame(plugin);
  _uiResultUnsub?.();
  _uiResultUnsub = null;
  if (_contribListener) {
    window.removeEventListener(CONTRIBUTIONS_CHANGED, _contribListener);
    _contribListener = null;
  }
}

/** Number of live plugin sandboxes (diagnostics). */
export function pluginRuntimeCount(): number {
  return _frames.size;
}
