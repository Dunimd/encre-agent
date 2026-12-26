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
 * Encre Plugin UI SDK — single entry point for every plugin-facing surface.
 *
 * Re-exports the plugin UI contract in one place:
 *   - the `ea-ui-*` control classes (EA_UI_CLASS_MAP),
 *   - module-level components (EA_UI_MODULE_NAMES),
 *   - the JSON-safe RPC methods (EA_UI_RPC_NAMES),
 *   - slots and declarative contributions (PLUGIN_SLOTS and the builders below).
 *
 * The same module runs in both supported plugin frontends:
 *   - worker modules injected with `globalThis.Encre`;
 *   - iframe providers injected with `window.encre`.
 */

import {
  EA_UI_CLASS_MAP,
  EA_UI_MODULE_NAMES,
  EA_UI_RPC_NAMES,
  EA_UI_IFRAME_RPC_ALLOWLIST,
  EA_UI_WIDGETS,
  PLUGIN_SLOTS,
  PLUGIN_LOCATION_KINDS,
  PLUGIN_CONTRIBUTION_KINDS,
  PLUGIN_SDK_VERSION,
  PLUGIN_UI_CONTRACT_VERSION,
  type EaUiClassAlias,
  type EaUiIframeRpcName,
  type EaUiModuleName,
  type EaUiRpcName,
  type PluginSlotId,
  type PluginContributionKind,
  type PluginLocationKind,
} from "./contract.js";
import {
  nearestName,
  validateContribution as checkContribution,
  validatePluginHtml,
  validatePluginSource,
  formatDiagnostics,
  type PluginDiagnostic,
} from "./validate.js";

export {
  EA_UI_CLASS_MAP,
  EA_UI_MODULE_NAMES,
  EA_UI_RPC_NAMES,
  EA_UI_IFRAME_RPC_ALLOWLIST,
  EA_UI_WIDGETS,
  PLUGIN_SLOTS,
  PLUGIN_LOCATION_KINDS,
  PLUGIN_CONTRIBUTION_KINDS,
  PLUGIN_SDK_VERSION,
  PLUGIN_UI_CONTRACT_VERSION,
  validatePluginHtml,
  validatePluginSource,
  formatDiagnostics,
};
export type {
  EaUiClassAlias,
  EaUiIframeRpcName,
  EaUiModuleName,
  EaUiRpcName,
  PluginSlotId,
  PluginContributionKind,
  PluginLocationKind,
};
export type { PluginDiagnostic, DiagnosticSeverity, ValidateOptions } from "./validate.js";

/**
 * Options for an additive {@link setSlot} mount.
 *
 * Without options the call takes the slot over (the original behaviour).
 * With `mode: "append"` the fragment is mounted at `anchor` instead — an
 * element id or any CSS selector — so a plugin can place UI in a position
 * it declares rather than only in a first-party slot.
 */
export interface SlotOptions {
  /** `"append"` mounts additively at `anchor`; omitted replaces the slot. */
  mode?: "append";
  /** Anchor element id or CSS selector (defaults to the slot id). */
  anchor?: string;
  /** Location kind used for layout and styling. */
  kind?: PluginLocationKind;
  /** Sort order among sibling fragments at the same anchor. */
  order?: number;
  /** Optional title shown by section/tab/panel locations. */
  title?: string;
  /** Optional icon (EA-UI icon alias) for the location. */
  icon?: string;
}

export interface PluginWorkerHost {
  /** Plugin id injected by the worker preamble; authorises actions.send. */
  plugin?: string;
  ui?: {
    render?: (html: string) => unknown;
    setSlot?: (slot: string, html: string, opts?: SlotOptions | null) => unknown;
  };
  eaui?: { call?: (name: string, ...args: unknown[]) => Promise<unknown> };
  actions?: { send?: (kind: string, plugin: string, action: string, payload?: unknown, requestId?: string) => unknown };
  on?: (event: string, cb: (detail: unknown) => void) => void | (() => void);
}

export interface PluginIframeHost {
  base?: string;
  provider?: Record<string, unknown>;
  post?: (type: string, payload?: unknown) => void;
  call?: (name: string, ...args: unknown[]) => Promise<unknown>;
  on?: (event: string, cb: (detail: unknown) => void) => void;
}

export interface PluginDomEvent {
  /** `data-eaui-action` value from the clicked/changed element. */
  action: string;
  /** Parsed `data-eaui-payload` JSON (or `{}`). */
  payload: Record<string, unknown>;
  /** `data-eaui-value`, or the element's `value`/`checked`. */
  value: unknown;
  /** Lower-case tag name of the originating element. */
  tag: string;
}

export interface PluginUiDefinition {
  plugin?: string;
  /** Worker modules only: markup that replaces the plugin's own root element. */
  render?: () => string;
  /** Named slot overrides: slot id to markup producer. */
  slots?: Partial<Record<PluginSlotId, () => string>>;
  /** Sink for backend `plugin_ui_result` events and EA-UI callbacks. */
  onAction?: (event: { kind: string; action?: string; data?: unknown; ok?: boolean }) => void;
  /**
   * Worker modules only: receives delegated click/input/change events from
   * elements carrying `data-eaui-action`. The worker has no DOM, so this is
   * how rendered markup becomes interactive.
   */
  onDom?: (event: PluginDomEvent) => void;
}

export interface PluginSettingsRow {
  id: string;
  type: "toggle" | "select" | "text" | "number" | "textarea" | "color" | "button";
  label: string;
  desc?: string;
  key?: string;
  options?: { id: string; label: string }[];
  default?: string | boolean;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: number;
  rows?: number;
  action?: string;
  button_label?: string;
}

export interface PluginContribution<T = Record<string, unknown>> {
  kind: PluginContributionKind;
  spec: T;
}

const MAX_HTML = 256 * 1024;
const IFRAME_CALL_TIMEOUT_MS = 15_000;
/** Contract slot ids — the only ids {@link setSlot} may target. */
const SLOT_IDS: readonly string[] = Object.values(PLUGIN_SLOTS);
const RPC_NAMES: readonly string[] = EA_UI_RPC_NAMES;
/** Mount anchors are not enumerated, so only their selector syntax is checked. */
const ANCHOR_RE = /^[A-Za-z0-9_#.\[\]="'^$*:()>+~,\s-]{1,200}$/;
let _seq = 0;
const _pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void; timer: number }>();
let _bridgeInstalled = false;
const _iframeListeners = new Map<string, Set<(detail: unknown) => void>>();

function globalObject(): Record<string, unknown> {
  return globalThis as unknown as Record<string, unknown>;
}

/**
 * Return the worker-module host bridge (`globalThis.Encre`), or null outside a worker.
 * @returns The worker host bridge, or `null` when the SDK is not running in a worker module.
 */
export function workerHost(): PluginWorkerHost | null {
  const g = globalObject();
  const host = g.Encre as PluginWorkerHost | undefined;
  return host && typeof host === "object" ? host : null;
}

/**
 * Return the iframe provider host bridge (`window.encre`), or null outside an iframe.
 * @returns The iframe host bridge, or `null` when the SDK is not running in an iframe provider.
 */
export function iframeHost(): PluginIframeHost | null {
  const g = globalObject() as { window?: { encre?: PluginIframeHost } };
  const host = g.window?.encre;
  return host && typeof host === "object" ? host : null;
}

/**
 * Return whichever host bridge is present, preferring the worker bridge.
 * @returns The worker bridge when present, otherwise the iframe bridge, otherwise `null`.
 */
export function host(): PluginWorkerHost | PluginIframeHost | null {
  return workerHost() || iframeHost();
}

/**
 * Whether the SDK is running inside a worker module.
 * @returns `true` when `globalThis.Encre` is present.
 */
export function isWorkerRuntime(): boolean {
  return workerHost() !== null;
}

/**
 * Whether the SDK is running inside an iframe provider.
 * @returns `true` when only `window.encre` is present (no worker bridge).
 */
export function isIframeRuntime(): boolean {
  return workerHost() === null && iframeHost() !== null;
}

/**
 * Return the active host bridge.
 * @returns The worker or iframe host bridge.
 * @throws When the SDK is not attached to any host.
 */
function requireHost(): PluginWorkerHost | PluginIframeHost {
  const h = host();
  if (!h) {
    throw new Error(
      "Encre plugin SDK: no host bridge found. Worker modules get `Encre`; iframe providers get `window.encre`.",
    );
  }
  return h;
}

/**
 * Validate markup: it must be a non-empty string within the size cap.
 * @param html The markup to validate.
 * @returns The validated markup string.
 * @throws When html is not a non-empty string or exceeds the size cap.
 */
function checkHtml(html: unknown): string {
  if (typeof html !== "string" || !html) throw new Error("Encre plugin SDK: html must be a non-empty string");
  if (html.length > MAX_HTML) throw new Error(`Encre plugin SDK: html exceeds ${MAX_HTML} bytes`);
  return html;
}

/**
 * Register the iframe `message` listener once and resolve EA-UI calls and host events against it.
 * @returns The iframe host bridge, or `null` when not running in an iframe provider.
 */
function installIframeBridge(): PluginIframeHost | null {
  const h = iframeHost();
  if (!h || _bridgeInstalled) return h;
  _bridgeInstalled = true;
  const g = globalObject() as { window?: Window };
  g.window?.addEventListener("message", (event: MessageEvent) => {
    const data = event.data as {
      source?: string;
      type?: string;
      id?: number;
      ok?: boolean;
      value?: unknown;
      error?: string;
      name?: string;
      detail?: unknown;
    } | null;
    if (!data || data.source !== "encre-plugin-host") return;
    if (data.type === "eaui.result" && typeof data.id === "number") {
      const pending = _pending.get(data.id);
      if (!pending) return;
      _pending.delete(data.id);
      clearTimeout(pending.timer);
      if (data.ok) pending.resolve(data.value);
      else pending.reject(new Error(data.error || "EA-UI call failed"));
      return;
    }
    if (data.type === "event" && typeof data.name === "string") {
      const listeners = _iframeListeners.get(data.name);
      if (listeners) {
        for (const fn of Array.from(listeners)) {
          try {
            fn(data.detail);
          } catch {
            // A faulty listener must not break the message bridge.
          }
        }
      }
    }
  });
  return h;
}

/**
 * Replace the plugin's own worker root element with `html`.
 * @param html The validated markup to render into the plugin root.
 * @throws When the SDK is not running in a worker module or the markup fails validation.
 */
export function render(html: string): void {
  const safe = checkHtml(html);
  const h = workerHost();
  if (!h?.ui?.render) {
    throw new Error("Encre plugin SDK: render() is only available in a worker module; iframe UIs own their DOM");
  }
  h.ui.render(safe);
}

/**
 * Take over one first-party slot with `html`, or mount it additively.
 * @param slot The slot id to populate (see {@link PluginSlotId}).
 * @param html The validated markup to place in the slot.
 * @param opts Optional additive mount (`mode: "append"` + `anchor`).
 * @throws When the slot is not in the contract, the anchor or location kind is
 *   invalid, no worker or iframe bridge is available, or the markup fails validation.
 */
export function setSlot(slot: PluginSlotId, html: string, opts?: SlotOptions): void {
  if (!slot) throw new Error("Encre plugin SDK: slot id is required");
  if (!SLOT_IDS.includes(slot)) {
    const near = nearestName(String(slot), SLOT_IDS);
    throw new Error(
      `Encre plugin SDK: unknown slot '${slot}'${near ? ` — did you mean '${near}'?` : ""} (valid slots: ${SLOT_IDS.join(", ")})`,
    );
  }
  const safe = checkHtml(html);
  if (opts?.anchor !== undefined) {
    if (typeof opts.anchor !== "string" || !ANCHOR_RE.test(opts.anchor) || !opts.anchor.trim()) {
      throw new Error(
        "Encre plugin SDK: anchor must be an element id or CSS selector (1-200 selector characters)",
      );
    }
  }
  if (opts?.kind !== undefined && !(PLUGIN_LOCATION_KINDS as readonly string[]).includes(opts.kind)) {
    const near = nearestName(String(opts.kind), PLUGIN_LOCATION_KINDS);
    throw new Error(
      `Encre plugin SDK: unknown location kind '${String(opts.kind)}'${near ? ` — did you mean '${near}'?` : ""} (valid kinds: ${PLUGIN_LOCATION_KINDS.join(", ")})`,
    );
  }
  const worker = workerHost();
  if (worker?.ui?.setSlot) {
    worker.ui.setSlot(slot, safe, opts ?? null);
    return;
  }
  const frame = installIframeBridge();
  if (!frame?.post) throw new Error("Encre plugin SDK: setSlot() needs a worker or iframe bridge");
  frame.post("ui.setSlot", opts ? { slot, html: safe, opts } : { slot, html: safe });
}

/**
 * Invoke an EA-UI method by its stable contract name.
 * @param name The stable RPC method name from the plugin UI contract.
 * @param args Arguments forwarded to the EA-UI method.
 * @returns The method result, resolved through the active host bridge.
 * @throws When no bridge is present, the method is not allowed for iframe providers, or it times out.
 */
export async function call<T = unknown>(name: EaUiRpcName, ...args: unknown[]): Promise<T> {
  if (!name) throw new Error("Encre plugin SDK: EA-UI method name is required");
  if (!RPC_NAMES.includes(name)) {
    const near = nearestName(String(name), RPC_NAMES);
    throw new Error(
      `Encre plugin SDK: unknown EA-UI method '${String(name)}'${near ? ` — did you mean '${near}'?` : ""} (see EA_UI_RPC_NAMES)`,
    );
  }
  const worker = workerHost();
  if (worker?.eaui?.call) {
    return (await worker.eaui.call(name, ...args)) as T;
  }
  const frame = installIframeBridge();
  if (!frame?.post) throw new Error("Encre plugin SDK: call() needs a worker or iframe bridge");
  if (!(EA_UI_IFRAME_RPC_ALLOWLIST as readonly string[]).includes(name)) {
    throw new Error(
      `Encre plugin SDK: '${name}' is not available to iframe providers (element-scoped RPCs require a worker)`,
    );
  }
  const id = ++_seq;
  return await new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => {
      _pending.delete(id);
      reject(new Error(`Encre plugin SDK: '${name}' timed out`));
    }, IFRAME_CALL_TIMEOUT_MS) as unknown as number;
    _pending.set(id, { resolve: resolve as (v: unknown) => void, reject, timer });
    frame.post!("eaui.call", { id, name, args });
  });
}

/**
 * Invoke an EA-UI method that is in the iframe allowlist; compile-time typed
 * so iframe provider code cannot reference worker-only RPCs.
 * @param name One of EA_UI_IFRAME_RPC_ALLOWLIST.
 * @param args Arguments forwarded to the EA-UI method.
 * @returns The method result resolved through the active bridge.
 */
export async function callIframe<T = unknown>(name: EaUiIframeRpcName, ...args: unknown[]): Promise<T> {
  return call<T>(name, ...args);
}

export const actions = {
  /**
   * Send a typed action to the owning plugin's backend handler.
   * @param kind The action kind used to route the action.
   * @param action The action id to be handled by the plugin backend.
   * @param payload Optional structured payload for the action.
   * @param plugin Optional plugin id; defaults to the worker's own plugin id when available.
   * @param requestId Optional correlation id echoed back on the result frame.
   * @throws When kind or action is empty, or no host bridge is present.
   */
  send(
    kind: string,
    action: string,
    payload?: Record<string, unknown>,
    plugin?: string,
    requestId?: string,
  ): void {
    if (!kind || !action) throw new Error("Encre plugin SDK: action kind and id are required");
    const worker = workerHost();
    if (worker?.actions?.send) {
      worker.actions.send(kind, plugin || worker.plugin || "", action, payload || {}, requestId);
      return;
    }
    const frame = installIframeBridge();
    if (!frame?.post) throw new Error("Encre plugin SDK: actions.send() needs a worker or iframe bridge");
    frame.post("action", { kind, action, payload: payload || {}, ...(requestId ? { requestId } : {}) });
  },
};

interface PendingRequest {
  resolve: (value: unknown) => void;
  reject: (error: Error) => void;
  timer: number;
}

const _requests = new Map<string, PendingRequest>();
let _requestSeq = 0;
let _uiResultBound = false;
const DEFAULT_REQUEST_TIMEOUT_MS = 30_000;

function deliverUiResult(detail: unknown): void {
  const result = detail as { request_id?: unknown; ok?: unknown; data?: unknown } | null;
  if (!result || typeof result.request_id !== "string") return;
  const pending = _requests.get(result.request_id);
  if (!pending) return;
  _requests.delete(result.request_id);
  clearTimeout(pending.timer);
  if (result.ok === false) pending.reject(new Error("Encre plugin SDK: plugin action failed"));
  else pending.resolve(result.data);
}

/**
 * Send an action and await its `plugin_ui_result`, correlated by request id.
 *
 * `actions.send` is fire-and-forget and every UI sees every result; this
 * helper adds a correlation id so a plugin can load its own state at mount
 * time (e.g. read persisted notes) without matching on action names.
 *
 * @param kind The action kind used to route the action.
 * @param action The action id to be handled by the plugin backend.
 * @param payload Optional structured payload for the action.
 * @param opts Optional plugin id and timeout override.
 * @returns The `data` field of the matching result frame.
 * @throws When no bridge is present, the backend reports failure, or the timeout elapses.
 */
export function request<T = unknown>(
  kind: string,
  action: string,
  payload?: Record<string, unknown>,
  opts?: { plugin?: string; timeoutMs?: number },
): Promise<T> {
  if (!kind || !action) throw new Error("Encre plugin SDK: action kind and id are required");
  if (!_uiResultBound) {
    if (!host()) throw new Error("Encre plugin SDK: request() needs a worker or iframe bridge");
    _uiResultBound = true;
    on("ui_result", deliverUiResult);
  }
  const id = `req-${++_requestSeq}`;
  const timeoutMs = opts?.timeoutMs && opts.timeoutMs > 0 ? opts.timeoutMs : DEFAULT_REQUEST_TIMEOUT_MS;
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => {
      _requests.delete(id);
      reject(new Error(`Encre plugin SDK: '${action}' timed out`));
    }, timeoutMs) as unknown as number;
    _requests.set(id, { resolve: resolve as (value: unknown) => void, reject, timer });
    try {
      actions.send(kind, action, payload, opts?.plugin, id);
    } catch (error) {
      _requests.delete(id);
      clearTimeout(timer);
      reject(error instanceof Error ? error : new Error(String(error)));
    }
  });
}

/** Typed action client bound to one plugin/action kind. */
export interface ActionClient<TActions extends Record<string, unknown>> {
  /** Fire-and-forget action. */
  send<K extends keyof TActions & string>(action: K, payload?: TActions[K], requestId?: string): void;
  /** Action with a correlated `plugin_ui_result` response. */
  request<T = unknown, K extends keyof TActions & string = keyof TActions & string>(
    action: K,
    payload?: TActions[K],
    opts?: { timeoutMs?: number },
  ): Promise<T>;
}

/**
 * Build a compile-time typed action client for one plugin.
 *
 * ```ts
 * interface NotesActions {
 *   list: Record<string, never>;
 *   save: { text: string };
 * }
 * const notes = defineActions<NotesActions>("notes");
 * await notes.request("save", { text: "hi" }); // arg type checked
 * ```
 * @param kind Action kind sent to the backend `plugin_ui_action` handler.
 * @param plugin Optional plugin id; defaults to the bridge's plugin id.
 * @returns A typed `{ send, request }` client.
 */
export function defineActions<TActions extends Record<string, unknown> = Record<string, unknown>>(
  kind: string,
  plugin?: string,
): ActionClient<TActions> {
  if (!kind) throw new Error("Encre plugin SDK: action kind is required");
  return {
    send(action, payload, requestId) {
      actions.send(kind, action, (payload || {}) as Record<string, unknown>, plugin, requestId);
    },
    request(action, payload, opts) {
      return request(kind, action, (payload || {}) as Record<string, unknown>, {
        plugin,
        timeoutMs: opts?.timeoutMs,
      });
    },
  };
}

/** Validate a contribution and return diagnostics (non-throwing). */
export function validateContribution(contribution: unknown): PluginDiagnostic[] {
  return checkContribution(contribution);
}

/**
 * Subscribe to host events (`ui_result`, `contributions_changed`, `eaui_event`).
 * @param eventName The host event name to subscribe to.
 * @param cb Callback invoked with the event detail.
 * @throws When no host bridge is present.
 */
export function on(eventName: string, cb: (detail: unknown) => void): () => void {
  const worker = workerHost();
  if (worker?.on) {
    const off = worker.on(eventName, cb);
    return typeof off === "function" ? off : () => {};
  }
  const frame = installIframeBridge();
  if (!frame) throw new Error("Encre plugin SDK: on() needs a host bridge");
  let set = _iframeListeners.get(eventName);
  if (!set) {
    set = new Set();
    _iframeListeners.set(eventName, set);
  }
  set.add(cb);
  return () => {
    set?.delete(cb);
  };
}

/**
 * Validate a contribution's shape and kind against the plugin UI contract.
 * @param value The contribution to validate.
 * @returns The same contribution, returned after validation passes.
 * @throws When the contribution is not an object, its kind is unknown, or its spec is not an object.
 */
function assertContribution<T>(value: PluginContribution<T>): PluginContribution<T> {
  const diagnostics = checkContribution(value);
  if (diagnostics.length) {
    const first = diagnostics[0];
    throw new Error(`Encre plugin SDK: ${first.message}${first.hint ? ` ${first.hint}` : ""}`);
  }
  return value;
}

/** Declarative contribution builders; each returns a validated `PluginContribution`. */
export const ui = {
  settingsSection(input: { title: string; icon?: string; rows: PluginSettingsRow[] }): PluginContribution {
    return assertContribution({ kind: "settings", spec: { page: "general", ...input } });
  },
  settingsPage(input: { pageId: string; title: string; icon?: string; rows: PluginSettingsRow[] }): PluginContribution {
    return assertContribution({
      kind: "settings",
      spec: { page: "new", page_id: input.pageId, title: input.title, icon: input.icon, rows: input.rows },
    });
  },
  contextMenu(input: { label: string; surface?: string; icon?: string; danger?: boolean; action?: string }): PluginContribution {
    return assertContribution({ kind: "context_menu", spec: { ...input } });
  },
  searchMode(input: { id: string; label: string; description?: string; icon?: string }): PluginContribution {
    return assertContribution({ kind: "search_mode", spec: { ...input } });
  },
  theme(css: string): PluginContribution {
    return assertContribution({ kind: "theme", spec: { css } });
  },
  override(input: { slot: PluginSlotId; template: string; priority?: number }): PluginContribution {
    if (!input.slot || !input.template) throw new Error("Encre plugin SDK: override needs slot + template");
    return assertContribution({ kind: "ui_override", spec: { ...input } });
  },
  jsModule(input: { path?: string; code?: string }): PluginContribution {
    if (!input.path && !input.code) throw new Error("Encre plugin SDK: jsModule needs path or code");
    return assertContribution({ kind: "js_module", spec: { ...input } });
  },
};

/**
 * Define a worker/iframe plugin UI. Worker modules call this at module scope;
 * iframe providers can use the same file (render() is skipped where the host
 * owns the document).
 * @param definition The plugin UI definition.
 * @returns The same definition, after wiring actions, render, and slots.
 * @throws When the definition is not an object.
 */
export function definePluginUi(definition: PluginUiDefinition): PluginUiDefinition {
  if (!definition || typeof definition !== "object") throw new Error("Encre plugin SDK: definition is required");
  if (definition.onAction) {
    on("ui_result", (detail) => definition.onAction?.({ kind: "ui_result", data: detail }));
    on("eaui_event", (detail) => definition.onAction?.({ kind: "eaui_event", data: detail }));
  }
  if (definition.onDom) {
    on("dom_event", (detail) => {
      const event = detail as Partial<PluginDomEvent> | null;
      if (!event || typeof event.action !== "string" || !event.action) return;
      definition.onDom?.({
        action: event.action,
        payload: event.payload && typeof event.payload === "object" ? event.payload : {},
        value: event.value,
        tag: typeof event.tag === "string" ? event.tag : "unknown",
      });
    });
  }
  if (typeof definition.render === "function" && isWorkerRuntime()) {
    render(definition.render());
  }
  if (definition.slots) {
    for (const [slot, producer] of Object.entries(definition.slots)) {
      if (typeof producer === "function") setSlot(slot as PluginSlotId, producer());
    }
  }
  return definition;
}
