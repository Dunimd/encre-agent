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
 * Embedded browser feature.
 *
 * Hosts the in-app browser webviews, its bookmarks and downloads flyouts, and
 * the shared agent-control overlay. Maintains a registry of live BrowserViews
 * so the `browser` keybind scope targets the most recently interacted one.
 */

import { EALoader } from "./ealoader.js";
import { getState, isEnabled, subscribe, showToast } from "../core/state.js";
import { activeContentRoot } from "../core/scope.js";
import { Dialog } from "../ui/dialog.js";
import { sendSetCdpUrl } from "../core/ws.js";
import { t, onLocaleChange, applyI18n } from "./i18n.js";
import { createAgentControlOverlay, AgentControlOverlayHandle } from "./agent-control.js";
import { setBrowserScopeChecker } from "../ui/keybind-scope.js";
import { parseJsonArray, tryParseJson } from "../core/json.js";
import { lucideIcon, spinnerHtml } from "../ui/primitives.js";
import { getFileIcon } from "./files.js";

interface BookmarkEntry {
  date_added: string;
  date_modified?: string;
  guid: string;
  id: string;
  name: string;
  type: "url" | "folder";
  url?: string;
  icon?: string;
  children?: BookmarkEntry[];
}

interface BookmarkRoot {
  children: BookmarkEntry[];
  date_added: string;
  date_modified: string;
  guid: string;
  id: string;
  name: string;
  type: "folder";
}

interface BookmarksData {
  checksum: string;
  roots: {
    bookmark_bar: BookmarkRoot;
    other: BookmarkRoot;
  };
  version: number;
}

/** One row of the downloads flyout (mirrors the main-process record). A push
 *  with state "removed" means the row with that id was deleted elsewhere.
 *  `sourceId` is the guest webContents that started the transfer — only the
 *  view hosting that guest auto-opens its flyout on a new download.
 *  `exists` (set by main on fetch) is false once the file was moved/deleted
 *  from its recorded path — the row then renders a strikethrough. */
interface DownloadRecord {
  id: string;
  filename: string;
  url: string;
  path: string;
  state: string;
  receivedBytes: number;
  totalBytes: number;
  startedAt: number;
  sourceId?: number;
  exists?: boolean;
  /** File identity captured at completion (see main.ts); unused by the row
   *  renderer but kept so the type mirrors the persisted record. */
  fileId?: number;
  fileBirth?: number;
  fileMtime?: number;
  fileSize?: number;
}

const LOAD_TIMEOUT_MS = 30000;
/** Delay before the loading indicator appears, so fast loads never flash it. */
const LOADING_INDICATOR_DELAY_MS = 200;

// ── Active-instance registry for the browser/ESD shortcuts ─────────────
// Every BrowserView registers itself; the most recently INTERACTED one (last
// pointerdown/focus inside its container) is the shortcut target. The
// `browser` keybind scope resolves through this registry, so the keys fire
// only while a browser panel is actually visible — otherwise they fall
// through to the page beneath.
const liveBrowserViews = new Set<BrowserView>();
let lastActiveBrowserView: BrowserView | null = null;

/** Most recently active live BrowserView, or the only one alive. */
export function activeBrowserView(): BrowserView | null {
  if (lastActiveBrowserView && !lastActiveBrowserView._isDestroyedForScope() && lastActiveBrowserView.container.isConnected) {
    return lastActiveBrowserView;
  }
  for (const v of liveBrowserViews) {
    if (!v._isDestroyedForScope() && v.container.isConnected) return v;
  }
  return null;
}

/** Whether a browser surface (session panel tab or the ESD sub-app browser)
 *  is currently rendered — gates the `browser` keybind scope. */
export function browserSurfaceActive(): boolean {
  const v = activeBrowserView();
  if (!v) return false;
  // A tab switched away hides its container with CSS (offsetParent null);
  // only a painted panel counts as the foreground.
  return v.container.offsetParent !== null;
}

/**
 * Run a browser/ESD shortcut action on the active browser view.
 * Called from the keybind dispatcher (app.ts) AND from the main-process
 * guest relay (`browser-shortcut-relay` IPC) for keys pressed while the
 * guest webview itself owns keyboard focus.
 */
export function dispatchBrowserShortcut(id: string): void {
  const v = activeBrowserView();
  if (!v) return;
  switch (id) {
    case "browser_back": v.goBack(); break;
    case "browser_forward": v.goForward(); break;
    case "browser_reload": v.reload(); break;
    case "browser_bookmark": v.toggleBookmark(); break;
    case "browser_bookmarks": v.toggleBookmarksFlyout(); break;
    case "browser_settings": v.openBrowserSettings(); break;
    case "browser_new_tab": v.requestNewBlankTab(); break;
  }
}

// Scope wiring + main-process guest relay (module init, single call site).
setBrowserScopeChecker(browserSurfaceActive);
try {
  const _api = (window as any).electronAPI;
  if (_api?.onBrowserShortcut) {
    _api.onBrowserShortcut((id: string) => {
      try { dispatchBrowserShortcut(String(id)); } catch {}
    });
  }
} catch {}

/** Checkmark glyph used by the bookmark action sheet's copy feedback. */
const CHECK_ICON = '<path d="M20 6 9 17l-5-5"/>';

/**
 * Page-side credential capture script, injected into every document of the
 * in-app browser while "auto-save passwords & keys" is enabled. A submitted
 * password / API-key form is stashed as a *pending* entry in sessionStorage
 * (which survives same-tab navigations), and is only promoted to the saved
 * queue once authentication actually succeeded: either the next document
 * loads without a password prompt, or a same-origin POST/PUT answers 2xx
 * (SPA logins). The renderer drains the queue via `__encreDrainCreds()` and
 * hands entries to the main process for encrypted persistence.
 */
const CRED_CAPTURE_SCRIPT = String.raw`(function () {
  if (window.__encreCredCap) return;
  window.__encreCredCap = true;

  var KEY_FIELD_RE = /api[_-]?key|apikey|secret|token|private[_-]?key|access[_-]?key|auth/i;
  var KEY_VALUE_RE = /^(sk|ghp|gho|xox[baprs]|AKIA|glpat)[-_][A-Za-z0-9_-]{10,}$|^[A-Za-z0-9+/=_-]{40,}$/;

  function readSS(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } }
  function writeSS(k, v) { try { sessionStorage.setItem(k, v); } catch (e) {} }
  function removeSS(k) { try { sessionStorage.removeItem(k); } catch (e) {} }

  function queue(entry) {
    var q = parseJsonArray(readSS('__encre_cred_queue') || '[]');
    q.push(entry);
    writeSS('__encre_cred_queue', JSON.stringify(q));
  }

  function isKeyField(el) {
    var meta = ((el.name || '') + ' ' + (el.id || '') + ' ' + (el.placeholder || '')).toLowerCase();
    return KEY_FIELD_RE.test(meta);
  }

  function detect(form) {
    var inputs = Array.prototype.slice.call(form.querySelectorAll('input, textarea'));
    var pw = null, kf = null, user = null;
    for (var i = 0; i < inputs.length; i++) {
      var el = inputs[i];
      if (el.hidden) continue;
      var type = String(el.type || 'text').toLowerCase();
      if (type === 'hidden' || type === 'checkbox' || type === 'radio' || type === 'submit' || type === 'button') continue;
      if (type === 'password' && !pw) { pw = el; continue; }
      if ((type === 'text' || type === 'email' || type === 'tel') && !user && !isKeyField(el)) user = el;
      if (!kf && el.value && isKeyField(el)) kf = el;
    }
    var kind = 'password', secret = pw;
    if (!pw) {
      if (!kf) return null;
      kind = 'key';
      secret = kf;
    }
    var val = String(secret.value || '').trim();
    if (!val) return null;
    if (kind === 'key' && !KEY_VALUE_RE.test(val)) return null;
    var uname = user && user.value ? String(user.value).trim() : '';
    if (!uname) uname = String(secret.name || secret.id || (kind === 'key' ? 'api_key' : ''));
    return {
      origin: location.origin,
      username: uname,
      password: val,
      kind: kind,
      url: location.href,
      created_at: Date.now()
    };
  }

  function stash(entry) {
    var p = Object.assign({}, entry);
    p._t = Date.now();
    writeSS('__encre_cred_pending', JSON.stringify(p));
  }

  function confirmPending(maxAge) {
    var raw = readSS('__encre_cred_pending');
    if (!raw) return;
    removeSS('__encre_cred_pending');
    var p: any = tryParseJson(raw);
    if (!p) return;
    if (Date.now() - (p._t || 0) > maxAge) return;
    queue({ origin: p.origin, username: p.username, password: p.password, kind: p.kind, url: p.url, created_at: p.created_at });
  }

  // A new document that still shows a password prompt means the login failed
  // — drop the pending entry. No prompt + a recent submit means success.
  function checkNavigation() {
    if (!readSS('__encre_cred_pending')) return;
    if (document.querySelector('input[type=password]')) { removeSS('__encre_cred_pending'); return; }
    confirmPending(60000);
  }

  // SPA logins never navigate: confirm via the auth request's 2xx answer.
  function hookNetwork() {
    var origFetch = window.fetch;
    if (origFetch) {
      window.fetch = function (input, init) {
        var result = origFetch.apply(this, arguments);
        try {
          var url = typeof input === 'string' ? input : (input && input.url) || '';
          var method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
          if ((method === 'POST' || method === 'PUT') && url.indexOf(location.origin) === 0 && readSS('__encre_cred_pending')) {
            if (result && result.then) {
              result.then(function (r) { if (r && r.ok) confirmPending(20000); }, function () {});
            }
          }
        } catch (e) {}
        return result;
      };
    }
    try {
      var origOpen = XMLHttpRequest.prototype.open;
      var origSend = XMLHttpRequest.prototype.send;
      XMLHttpRequest.prototype.open = function (m, u) {
        this.__encreReq = { m: String(m || '').toUpperCase(), u: String(u || '') };
        return origOpen.apply(this, arguments);
      };
      XMLHttpRequest.prototype.send = function () {
        var x = this;
        var info = x.__encreReq || {};
        if ((info.m === 'POST' || info.m === 'PUT') && info.u.indexOf(location.origin) === 0) {
          x.addEventListener('load', function () {
            if (x.status >= 200 && x.status < 300 && readSS('__encre_cred_pending')) confirmPending(20000);
          });
        }
        return origSend.apply(this, arguments);
      };
    } catch (e) {}
  }

  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || form.tagName !== 'FORM') return;
    var entry = detect(form);
    if (entry) stash(entry);
  }, true);

  hookNetwork();
  checkNavigation();

  window.__encreDrainCreds = function () {
    var q = parseJsonArray(readSS('__encre_cred_queue') || '[]');
    if (q.length) writeSS('__encre_cred_queue', '[]');
    return q;
  };
})();`;

export interface SearchEngine {
  id: string;
  name: string;
  homepage: string;
  searchUrl: string;
}

export const SEARCH_ENGINES: SearchEngine[] = [
  { id: "bing", name: "Bing", homepage: "https://www.bing.com", searchUrl: "https://www.bing.com/search?q={query}" },
  { id: "google", name: "Google", homepage: "https://www.google.com", searchUrl: "https://www.google.com/search?q={query}" },
  { id: "duckduckgo", name: "DuckDuckGo", homepage: "https://duckduckgo.com", searchUrl: "https://duckduckgo.com/?q={query}" },
  { id: "baidu", name: "\u767E\u5EA6", homepage: "https://www.baidu.com", searchUrl: "https://www.baidu.com/s?wd={query}" },
  { id: "sogou", name: "\u641C\u72D7", homepage: "https://www.sogou.com", searchUrl: "https://www.sogou.com/web?query={query}" },
  { id: "yahoo", name: "Yahoo", homepage: "https://search.yahoo.com", searchUrl: "https://search.yahoo.com/search?p={query}" },
  { id: "brave", name: "Brave", homepage: "https://search.brave.com", searchUrl: "https://search.brave.com/search?q={query}" },
  { id: "qwant", name: "Qwant", homepage: "https://www.qwant.com", searchUrl: "https://www.qwant.com/?q={query}" },
];

export function getDefaultSearchEngine(): SearchEngine {
  const st = getState();
  const id = (st.settings.default_search_engine as string) || "bing";
  return SEARCH_ENGINES.find(e => e.id === id) || SEARCH_ENGINES[0];
}

export function getDefaultHomepage(): string {
  const v = getState().settings.browser_homepage;
  if (typeof v === "string") {
    const trimmed = v.trim();
    if (trimmed !== "" && trimmed !== "search") return trimmed;
  }
  return getDefaultSearchEngine().homepage;
}

/** Guest page zoom as a factor, read per call.  Chromium replays its own
 *  per-site zoom whenever a document commits, so the value still has to be
 *  re-asserted on every load -- only the number it is clobbered back to now
 *  comes from Settings instead of the constant 1. */
export function browserZoomFactor(): number {
  const v = getState().settings.browser_zoom_percent;
  const n = typeof v === "number" ? v : parseInt(String(v ?? ""), 10);
  if (!Number.isFinite(n)) return 0.75;
  return Math.min(500, Math.max(25, n)) / 100;
}

/** Whether a page may pick its own dark stylesheet inside the browser. */
export function browserForceLightPage(): boolean {
  const v = getState().settings.browser_force_light_page;
  return v === undefined ? true : isEnabled(v);
}

/** Schemes that legitimately appear WITHOUT a trailing `//` in an address bar. */
const KNOWN_NO_SLASH_SCHEMES = new Set([
  "data", "javascript", "mailto", "about", "view-source", "tel", "blob", "cid",
]);

/** True for an explicit scheme such as `http://`, `file://`, `data:`, `about:`. */
function isExplicitScheme(s: string): boolean {
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(s);
  if (!m) return false;
  const scheme = m[1].toLowerCase();
  const rest = s.slice(m[0].length); // text after "scheme:"
  return rest.startsWith("//") || KNOWN_NO_SLASH_SCHEMES.has(scheme);
}

/** True for inputs that are local filesystem paths needing a `file://` prefix. */
function isLocalFilePath(s: string): boolean {
  if (s.startsWith("\\\\")) return true; // Windows UNC share \\host\share
  if (/^[a-zA-Z]:[\\/]/.test(s)) return true; // C:\ or C:/
  if (s.startsWith("/") || s.startsWith("~")) return true;
  if (s.includes("\\")) return true;
  return false;
}

/** Convert a local filesystem path into a proper, space-safe `file://` URL. */
function pathTofileUrl(s: string): string {
  // Windows network share: \\host\share\file  ->  file://host/share/file
  if (s.startsWith("\\\\")) {
    const p = s.slice(2).replace(/\\/g, "/");
    return "file://" + encodeURI(p);
  }
  let p = s.replace(/\\/g, "/").trim();
  let prefix: string;
  if (/^[a-zA-Z]:/.test(p)) {
    p = p.replace(/^\/+/, "");
    prefix = "file:///";
  } else if (p.startsWith("~")) {
    prefix = "file://";
  } else {
    prefix = "file://" + (p.startsWith("/") ? "" : "/");
  }
  return prefix + encodeURI(p);
}

/** True for a host-style target (domain, IPv4, localhost, host:port). */
function isHostLike(s: string): boolean {
  if (/^\d{1,3}(\.\d{1,3}){1,3}(:\d+)?$/.test(s)) return true; // IPv4 (>=2 octets), optional port
  if (/^localhost6?$/i.test(s)) return true;
  if (/^[a-z0-9-]+(\.[a-z0-9-]+)+(:\d+)?$/i.test(s)) return true; // domain w/ a dot, optional port
  return false;
}

/** Pick the protocol, mirroring Edge: HTTPS-First for bare hosts, HTTP for
 *  localhost and explicit-port hosts (dev/intranet servers are http-only). */
function hostToUrl(s: string): string {
  if (/^localhost6?$/i.test(s)) return "http://" + s;
  if (/:\d+$/.test(s)) return "http://" + s;
  return "https://" + s;
}

/**
 * Extensions Chromium can render as a document by itself. Everything else —
 * source code, configs, logs, extension-less files like `Makefile` — has no
 * usable MIME on Windows, so a webview navigation to `file:///…/build.py` is
 * treated as a download and aborts with `ERR_ABORTED (-3)`. The renderer sends
 * such targets through the privileged `encre-file://` scheme instead, which
 * the main process serves as plain text (see main.ts).
 */
const RENDERABLE_FILE_EXTS = new Set([
  "html", "htm", "xhtml", "shtml", "svg", "xml", "xsl", "xslt", "pdf",
  "png", "jpg", "jpeg", "gif", "webp", "bmp", "ico", "avif", "apng",
  "mp4", "m4v", "webm", "ogv", "mov", "mkv",
  "mp3", "wav", "m4a", "flac", "oga", "aac", "opus",
]);

/**
 * Rewrite a `file://` URL to `encre-file://` when Chromium cannot display the
 * file as a document, so the in-app browser shows its text content instead of
 * aborting the navigation. Renderable types (HTML, images, PDF, media) and
 * every non-`file://` URL are returned unchanged.
 */
function toBrowserUrl(fileUrl: string): string {
  const m = /^file:\/\/([^/?#]*)([^?#]*)/i.exec(fileUrl);
  if (!m) return fileUrl;
  const host = m[1] || "";
  const p = m[2] || "/";
  const base = p.slice(p.lastIndexOf("/") + 1);
  const dot = base.lastIndexOf(".");
  const ext = dot > 0 ? base.slice(dot + 1).toLowerCase() : "";
  // No extension (Makefile, LICENSE, …) is still a text file.
  if (ext && RENDERABLE_FILE_EXTS.has(ext)) return fileUrl;
  return "encre-file://" + host + p;
}

/**
 * Resolve whatever the user / a caller passed into the final webview target,
 * matching Microsoft Edge's address-bar behavior:
 *   - explicit scheme (http/https/file/local/data/about/...) -> used verbatim
 *   - local path (drive / UNIX abs / home / UNC share)       -> `file://` URL
 *   - host-like (domain / IPv4 / localhost / host:port)      -> `http(s)://` URL
 *   - anything else (free text, single word)                 -> search-engine query
 * `file://` targets Chromium cannot render are upgraded to `encre-file://`.
 */
function normalizeNavigationTarget(input: string): string {
  const s = (input || "").trim();
  if (!s) return s;
  if (isExplicitScheme(s)) return toBrowserUrl(s);
  if (isLocalFilePath(s)) return toBrowserUrl(pathTofileUrl(s));
  if (isHostLike(s)) return hostToUrl(s);
  return buildSearchUrl(s);
}

export function buildSearchUrl(input: string, engine?: SearchEngine): string {
  const se = engine || getDefaultSearchEngine();
  return se.searchUrl.replace("{query}", encodeURIComponent(input));
}

export interface BrowserViewOptions {
  startUrl?: string;
  partition?: string;
  onTitleChange?: (title: string) => void;
  onUrlChange?: (url: string) => void;
  onFaviconChange?: (favicon: string) => void;
  onNewWindow?: (url: string) => void;
  /** A new BLANK tab was requested (Ctrl+T on the browser surface). The
   *  browser view can't create tabs itself — the session manager owns the
   *  tab strip — so it delegates through this callback. */
  onNewBlankTab?: () => void;
  onDialog?: (type: string, message: string, defaultPromptText: string, respond: (value: string | null) => void) => void;
  onPermissionRequest?: (permission: string, origin: string, details: any) => void;
  /** The page registered a beforeunload handler and tried to leave — show
   *  the in-app "leave without saving?" dialog, then respond with the user's
   *  choice (true = leave, false = stay). */
  onBeforeUnload?: (respond: (allow: boolean) => void) => void;
  cdpPort?: number;
  compact?: boolean;
}

/* ── Agent control overlay wiring ────────────────────────────────────────
 * Each renderer window runs its own copy of this module. While the Agent is
 * operating the browser, EVERY live view locks — green tint + pill + input
 * isolation on all of them, in the main window and in the ESD sub-app alike.
 * The lock follows the Agent's operating STATE, not any single webview: a
 * navigation, a new tab, or a guest swap cannot dodge it, because whichever
 * view ends up hosting the operated page is already locked by definition.
 * A per-window broadcast from main keeps every renderer in sync; views
 * created mid-operation inherit the current state at construction.
 * The live-view registry at the top of this file (liveBrowserViews) is
 * shared here: every constructed view is already tracked in it. */
let agentControlListenerBound = false;

/* ── beforeunload guard fan-out ──────────────────────────────────────────
 * One global IPC listener routes "page wants to leave" requests to the view
 * that owns the guest webContents.  The mapping is refreshed on every
 * dom-ready: a <webview> detached from the DOM (sidebar teardown, tab
 * close/recreate) gets its guest destroyed and rebuilt with a NEW
 * webContentsId, so the guard must re-bind alongside the CDP relay. */
const unloadGuardTargets = new Map<number, BrowserView>();
let unloadListenerBound = false;
function bindUnloadRequestFanout(): void {
  if (unloadListenerBound) return;
  unloadListenerBound = true;
  const api = (window as any).electronAPI;
  api?.onBrowserUnloadRequest?.((wcId: number) => {
    unloadGuardTargets.get(wcId)?.handleUnloadRequest();
  });
}
/** Whether a browser tool call is running. */
let agentControlActive = false;
/** Whether the user took over mid-operation (pill switches, input released). */
let agentControlTakenOver = false;
/** Pending Agent control-change request, if any (pill shows Agree/Decline). */
let agentControlRequest: string | null = null;

function applyAgentControlToAll(): void {
  for (const view of liveBrowserViews) view.syncAgentControl(agentControlActive, agentControlTakenOver);
  for (const view of liveBrowserViews) {
    const overlay = view.agentOverlay;
    if (overlay) overlay.showRequest(agentControlActive ? agentControlRequest : null, (granted) => {
      (window as any).electronAPI?.respondAgentControlRequest?.(granted);
    });
  }
  // Window-level chrome: while the Agent operates, the subwindow's tab strip
  // is locked too (the user must not switch or close the page being driven).
  // Taken over = the user holds the wheel, everything unlocks.
  if (document.body.classList.contains("child-mode")) {
    const tabStrip = document.getElementById("child-header-tabs");
    if (tabStrip) tabStrip.classList.toggle("agent-tabs-locked", agentControlActive && !agentControlTakenOver);
  }
}

function ensureAgentControlListener(): void {
  if (agentControlListenerBound) return;
  agentControlListenerBound = true;
  const api = (window as any).electronAPI;
  if (!api?.onAgentControl) return;
  api.onAgentControl((state: { active: boolean; webContentsId: number | null; takenOver?: boolean; request?: string | null }) => {
    agentControlActive = !!state.active;
    // Main is the source of truth for the taken-over flag (it also gates
    // the CDP relay), so adopt whatever it says instead of keeping local
    // bookkeeping authoritative.
    agentControlTakenOver = agentControlActive && !!state.takenOver;
    agentControlRequest = agentControlActive ? (state.request || null) : null;
    applyAgentControlToAll();
  });
}

/* Settings land asynchronously (fresh windows, e.g. the ESD sub-app, start
 * with an empty local snapshot). When the snapshot arrives, re-assert the
 * configured zoom on every live view — including views created before the
 * snapshot landed, whose applyZoom calls were skipped for lack of the key. */
subscribe(() => {
  for (const view of liveBrowserViews) view.refreshZoom();
}, ["settings"]);

export class BrowserView {
  readonly container: HTMLElement;
  readonly webview: any;
  private urlInput: HTMLInputElement;
  private statusEl: HTMLElement | null;
  private loadingEl: HTMLElement | null;
  private errorEl: HTMLElement | null;
  private loader: EALoader | null = null;
  private loadTimer: number | null = null;
  private loadingTimer: number | null = null;
  /** True while the load-failure screen is mounted. Sole source of truth for
   *  the error state: set only by did-fail-load, cleared only by a new
   *  main-frame navigation (hideStatus). */
  private _showedError = false;
  /** URL whose main-frame load just failed — the retry target. */
  private _failedUrl = "";
  /** Target URL of the latest main-frame navigation (requested or committed).
   *  Reload re-navigates this URL instead of calling guest.reload(), which
   *  after a stopped navigation could reload the stale committed document
   *  instead of the URL the user actually tried to load. */
  private _pendingUrl = "";
  /** Reload/stop button: Edge-style, shows the stop glyph while a main-frame
   *  navigation is in flight and stops it instead of reloading. */
  private _navLoading = false;
  private explicitNav = true;
  private _destroyed = false;
  private _cdpPort: number;
  private _webContentsId: number = -1;
  private _ro: ResizeObserver | null = null;
  private _onTitleChange?: (title: string) => void;
  private _onUrlChange?: (url: string) => void;
  private _onFaviconChange?: (favicon: string) => void;
  private _onNewWindow?: (url: string) => void;
  private _onNewBlankTab?: () => void;
  private _onDialog?: (type: string, message: string, defaultPromptText: string, respond: (value: string | null) => void) => void;
  private _onPermissionRequest?: (permission: string, origin: string, details: any) => void;
  private _onBeforeUnload?: (respond: (allow: boolean) => void) => void;
  private _settingsBtn: HTMLButtonElement;
  private _reloadBtn: HTMLButtonElement;
  private _bookmarks: BookmarksData | null = null;
  private _starBtn: HTMLButtonElement;
  private _bookmarksBtn: HTMLButtonElement;
  private _bookmarksMenu: HTMLDivElement | null = null;
  private _bookmarksDocClick: ((e: MouseEvent) => void) | null = null;
  private _downloadsBtn: HTMLButtonElement;
  private _downloadsMenu: HTMLDivElement | null = null;
  private _downloadsDocClick: ((e: MouseEvent) => void) | null = null;
  /** Latest known download records (from IPC push + fetches on open). */
  private _lastDownloadRecords: DownloadRecord[] = [];
  private _unsubDownloadProgress: (() => void) | null = null;
  /** Periodically re-checks whether each row's file still exists while the
   *  flyout is open, so deleting the file on disk updates the strikethrough
   *  without closing + reopening the menu. Cleared on close / destroy. */
  private _downloadsPollTimer: number | null = null;
  /** Record ids whose first progress push already auto-opened this view's
   *  flyout — a download must not re-open it on every byte that arrives. */
  private _autoOpenedDownloadIds = new Set<string>();
  /** Page favicon URL reported by page-favicon-updated, captured at bookmark
   *  save time so the stored icon is the site's REAL icon (not /favicon.ico). */
  private _currentFavicon = "";
  /** Bookmark URLs whose icon backfill is already in flight (one-shot guard —
   *  avoids re-fetching the same site on every flyout re-open). */
  private _backfilledIcons = new Set<string>();
  /** Marks the most-recently-interacted panel for browser/ESD shortcuts. */
  private _activityHandler: (() => void) | null = null;
  private _unsubLocale: (() => void) | null = null;
  /** Key of the CSS injected into the webview via insertCSS, kept so we can
   *  remove + re-insert it when the host theme flips (re-inject) or destroy. */
  private _injectedCssKey: string | null = null;
  /** Watches the host <html data-theme> so the scrollbar thumb can re-track
   *  the project palette (an injected stylesheet can't read host CSS vars). */
  private _themeObserver: MutationObserver | null = null;
  /** Watches this panel's `.active` class and forces a compositor repaint
   *  the moment it becomes visible (webviews shown via visibility can paint
   *  blank / stale until nudged). */
  private _visObserver: MutationObserver | null = null;
  private _wasActive = false;
  /** Periodic drain of the page-side credential queue (auto-save). */
  private _credDrainTimer: number | null = null;
  private _credDraining = false;
  /** "Agent is operating" isolation overlay, when mounted. */
  private _agentOverlay: AgentControlOverlayHandle | null = null;
  /** Public accessor so the global control-state fan-out can reach the overlay. */
  get agentOverlay(): AgentControlOverlayHandle | null {
    return this._agentOverlay;
  }

  /** Lifecycle flag for the module-level shortcut registry (private `_destroyed`
   *  stays non-public; the registry only needs a boolean). Only user
   *  interaction inside a live panel promotes it to the shortcut target. */
  _isDestroyedForScope(): boolean {
    return this._destroyed;
  }

  constructor(container: HTMLElement, options: BrowserViewOptions = {}) {
    this.container = container;
    this._onTitleChange = options.onTitleChange;
    this._onUrlChange = options.onUrlChange;
    this._onFaviconChange = options.onFaviconChange;
    this._onNewWindow = options.onNewWindow;
    this._onNewBlankTab = options.onNewBlankTab;
    this._onDialog = options.onDialog;
    this._onPermissionRequest = options.onPermissionRequest;
    this._onBeforeUnload = options.onBeforeUnload;
    this._cdpPort = options.cdpPort || 0;
    container.style.cssText = "display:flex;flex-direction:column;flex:1;min-height:0;";

    const startUrl = normalizeNavigationTarget(options.startUrl && options.startUrl !== "about:blank" ? options.startUrl : "");
    const partition = options.partition || "persist:encre-browser";
    const compact = options.compact ? " browser-compact" : "";

    const localePlaceholder = t("browserNav.searchOrEnter");
    container.innerHTML = `
      <div class="browser-nav-bar${compact}">
        <button class="browser-nav-btn" data-nav="back" data-i18n-title="browserNav.back">
          ${lucideIcon("chevron-left")}
        </button>
        <button class="browser-nav-btn" data-nav="forward" data-i18n-title="browserNav.forward">
          ${lucideIcon("chevron-right")}
        </button>
        <button class="browser-nav-btn browser-reload-btn" data-nav="reload" data-i18n-title="browserNav.reload">
          <span class="browser-reload-glyph">${lucideIcon("rotate-cw")}</span>
          <span class="browser-stop-glyph">${lucideIcon("x")}</span>
        </button>
        <div class="browser-url-field">
          <input type="text" class="browser-url-input" placeholder="${localePlaceholder}" data-i18n-placeholder="browserNav.searchOrEnter" spellcheck="false" />
          <button class="browser-star-btn" data-i18n-title="browserNav.bookmark" type="button">
            ${lucideIcon("star")}
          </button>
        </div>
        <button class="browser-bookmarks-btn" data-i18n-title="browserNav.bookmarks" type="button">
          ${lucideIcon("bookmark")}
        </button>
        <button class="browser-downloads-btn" data-i18n-title="browserNav.downloads" type="button">
          ${lucideIcon("download")}
          <span class="browser-dl-badge" hidden></span>
        </button>
        <button class="browser-settings-btn" data-i18n-title="browserNav.settings">
          ${lucideIcon("settings")}
        </button>
      </div>
      <div class="browser-webview-wrap">
        <webview class="browser-webview" src="${startUrl || "about:blank"}" partition="${partition}" allowpopups></webview>
        <div class="browser-webview-status hidden">
          <div class="browser-status-loading"></div>
          <div class="browser-status-error hidden">
            <div class="si-empty-center browser-error-state">
              ${lucideIcon("triangle-alert")}
              <span class="si-empty-title" data-i18n="browserNav.failedToLoad">Failed to load</span>
            </div>
          </div>
        </div>
      </div>`;

    this.urlInput = container.querySelector(".browser-url-input") as HTMLInputElement;
    // Set the address as a property, never as an HTML attribute: interpolating
    // a URL into `value="..."` broke on `&`, `"` and `<`, and non-ASCII paths
    // showed up percent-encoded (garbled) until the first navigation event.
    this.urlInput.value = this._toDisplayUrl(startUrl || "");
    this.statusEl = container.querySelector(".browser-webview-status");
    this.loadingEl = container.querySelector(".browser-status-loading");
    this.errorEl = container.querySelector(".browser-status-error");
    this._settingsBtn = container.querySelector(".browser-settings-btn") as HTMLButtonElement;
    this._reloadBtn = container.querySelector(".browser-reload-btn") as HTMLButtonElement;

    this._starBtn = container.querySelector(".browser-star-btn") as HTMLButtonElement;
    this._bookmarksBtn = container.querySelector(".browser-bookmarks-btn") as HTMLButtonElement;
    this._downloadsBtn = container.querySelector(".browser-downloads-btn") as HTMLButtonElement;

    applyI18n();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: container });
    }
    this._bindSettings();
    this._bindStarButton();
    this._bindBookmarksButton();
    this._bindDownloadsButton();
    this.loadBookmarks();
    // Live-update an open downloads flyout while a transfer is in flight, and
    // auto-open it the moment a NEW download begins in THIS view — the user
    // must see a transfer started without hunting for the button (Edge/Chrome
    // pop the download bubble automatically for the same reason).
    const downloadApi = window.electronAPI as any;
    if (typeof downloadApi?.onBrowserDownloadProgress === "function") {
      this._unsubDownloadProgress = downloadApi.onBrowserDownloadProgress((rec: DownloadRecord) => {
        // Preserve a previously-known `exists` (row already rendered a
        // strikethrough) across status pushes; a brand-new record is a live
        // transfer, so its file exists by definition.
        if (typeof rec.exists !== "boolean") {
          const prev = this._lastDownloadRecords.find((r) => r.id === rec.id);
          rec.exists = prev ? prev.exists : true;
        }
        this._lastDownloadRecords = this._lastDownloadRecords.filter((r) => r.id !== rec.id);
        if (rec.state !== "removed") this._lastDownloadRecords.unshift(rec);
        this._updateDownloadsBadge();
        if (!this._autoOpenedDownloadIds.has(rec.id)) {
          this._autoOpenedDownloadIds.add(rec.id);
          if ((rec.state === "progress" || rec.state === "paused")
              && (!rec.sourceId || rec.sourceId === this._webContentsId)
              && !this._downloadsMenu && !this._destroyed) {
            this._openDownloadsMenu();
          }
        }
        this._renderDownloadRows();
      });
    }
    this._unsubLocale = onLocaleChange(() => applyI18n());

    const wv = container.querySelector("webview") as any;
    this.webview = wv;

    this.bindEvents();
    this.bindNavButtons();
    this.bindUrlInput();

    // ── Shortcut-registry registration ─────────────────────────────────
    // Any pointerdown / focus inside this panel (including on the nav bar —
    // outside the webview's shadow of event swallowing) promotes it to the
    // shortcut target, so Alt+Left etc. always apply to the panel the user
    // is actually looking at.
    liveBrowserViews.add(this);
    this._activityHandler = () => { lastActiveBrowserView = this; };
    this.container.addEventListener("pointerdown", this._activityHandler, true);
    this.container.addEventListener("focusin", this._activityHandler, true);
    // Re-assert the 100% zoom lock on any layout change. The factor is a
    // constant now (see applyZoom) — this is purely a guard, so resizing the
    // side panel or the window can never rescale the page again.
    let zoomRaf = 0;
    const ro = new ResizeObserver(() => {
      if (this._destroyed || zoomRaf) return;
      zoomRaf = requestAnimationFrame(() => {
        zoomRaf = 0;
        this.applyZoom();
      });
    });
    ro.observe(this.container);
    this._ro = ro;
    const api = (window as any).electronAPI;
    if (api?.onNewWindow) {
      api.onNewWindow((url: string, wcId: number) => {
        let myId = -1;
        try { myId = this.webview.getWebContentsId(); } catch {}
        if (myId === wcId) {
          if (url && /^https?:\/\//i.test(url)) {
            this.hideStatus();
            this._onNewWindow?.(url);
          }
        }
      });
    }
    // Register CDP relay for the internal webview and send URL to the backend.
    // NOT a { once: true } listener: a <webview> that gets detached from the
    // DOM (sidebar teardown, tab close/recreate) has its guest WebContents
    // destroyed and rebuilt with a NEW webContentsId, and the relay dies with
    // it. Re-registering on every dom-ready — but skipping when the same guest
    // is merely navigating — keeps the backend endpoint always fresh.
    wv.addEventListener("dom-ready", () => {
      try {
        const wcId = wv.getWebContentsId();
        if (wcId === this._webContentsId && this._cdpPort > 0) return;
        const api = (window as any).electronAPI;
        if (api?.registerCdpWebview) {
          api.registerCdpWebview(wcId).then((port: number) => {
            this._webContentsId = wcId;
            this._cdpPort = port;
            sendSetCdpUrl(`ws://127.0.0.1:${port}`);
          }).catch((err: any) => {
            console.warn("[browser] CDP relay registration failed:", err);
          });
        } else {
          this._webContentsId = wcId;
        }
        // (Re)bind the beforeunload guard — rides the same dom-ready refresh
        // as the CDP relay, since a re-attached webview gets a new guest id.
        if (api?.browserBindUnloadGuard) {
          unloadGuardTargets.set(wcId, this);
          api.browserBindUnloadGuard(wcId).catch(() => {});
        }
        bindUnloadRequestFanout();
      } catch (err) {
        console.warn("[browser] CDP setup failed:", err);
      }
    });

    // Unified scrollbar + disable Chromium auto dark-mode inversion (so web
    // content / opened files render readable instead of black-on-black), and
    // force a repaint when this panel is shown via the shared `.active` switch.
    this._setupUnifiedWebviewStyles();
    this._setupCredentialCapture();
    this._startVisibilityWatch();
    // Join the live-instance registry and listen for the Agent-control
    // broadcast. A view created while the Agent is already operating (new
    // tab / navigated page) inherits the lock immediately at construction.
    liveBrowserViews.add(this);
    ensureAgentControlListener();
    if (agentControlActive) this.syncAgentControl(true, agentControlTakenOver);
  }

  get cdpPort(): number {
    return this._cdpPort;
  }

  set cdpPort(port: number) {
    this._cdpPort = port;
  }

  navigate(url: string): void {
    if (!url || this._destroyed) return;
    const target = normalizeNavigationTarget(url);
    this._pendingUrl = target;
    this.hideStatus();
    this.explicitNav = true;
    // loadURL (not the src attribute) so re-navigating the SAME URL — e.g.
    // retrying a failed load — actually starts a fresh request; assigning the
    // attribute its current value leaves the guest stuck on the blank error
    // document without firing did-fail-load again.
    if (typeof this.webview.loadURL === "function") {
      try {
        const pending = this.webview.loadURL(target);
        if (pending && typeof pending.catch === "function") pending.catch(() => {});
        return;
      } catch {}
    }
    this.webview.src = target;
  }

  goBack(): void {
    if (this._destroyed) return;
    this.explicitNav = true;
    this.hideStatus();
    this.webview.goBack();
  }

  goForward(): void {
    if (this._destroyed) return;
    this.explicitNav = true;
    this.hideStatus();
    this.webview.goForward();
  }

  reload(): void {
    if (this._destroyed) return;
    // Always drive reload through navigate(): a failed or stopped navigation
    // leaves the guest on a blank internal document, where guest.reload() can
    // restore the stale committed page (or nothing at all) instead of
    // re-requesting the URL the user sees. navigate() issues a fresh loadURL.
    const target = (this._showedError
      ? (this._failedUrl || this._pendingUrl || this.getUrl() || this.urlInput.value.trim())
      : (this._pendingUrl || this.getUrl() || this.urlInput.value.trim())).trim();
    if (target && target !== "about:blank" && !target.startsWith("chrome-error://")) {
      this.navigate(target);
      return;
    }
    this.webview.reload();
  }

  /** Stop the in-flight navigation (Edge-style: the reload button doubles as
   *  the stop button while loading). */
  private _stopLoading(): void {
    this._setLoadingUi(false);
    try { this.webview.stop(); } catch {}
  }

  /** Flip the reload button between the reload glyph and the stop glyph (and
   *  their tooltips) — Edge parity while a main-frame navigation is loading. */
  private _setLoadingUi(loading: boolean): void {
    if (this._navLoading === loading) return;
    this._navLoading = loading;
    this._reloadBtn.classList.toggle("is-loading", loading);
    const key = loading ? "browserNav.stop" : "browserNav.reload";
    this._reloadBtn.setAttribute("data-i18n-title", key);
    this._reloadBtn.setAttribute("data-tooltip", t(key));
  }

  getUrl(): string {
    try { return this.webview.getURL(); } catch { return ""; }
  }

  getTitle(): string {
    try { return this.webview.getTitle(); } catch { return ""; }
  }

  canGoBack(): boolean {
    try { return this.webview.canGoBack(); } catch { return false; }
  }

  canGoForward(): boolean {
    try { return this.webview.canGoForward(); } catch { return false; }
  }

  /** Back/forward buttons render solid when navigation is possible and ghosted
   *  (faded) when not. Driven by the guest's live navigation history; must run
   *  after every committed navigation and after the view first attaches. */
  private _updateNavButtons(): void {
    const back = this.container.querySelector<HTMLButtonElement>('[data-nav="back"]');
    const forward = this.container.querySelector<HTMLButtonElement>('[data-nav="forward"]');
    if (back) back.disabled = !this.canGoBack();
    if (forward) forward.disabled = !this.canGoForward();
  }

  isLoading(): boolean {
    try { return this.webview.isLoading(); } catch { return false; }
  }

  executeJavaScript(code: string): Promise<any> {
    try { return this.webview.executeJavaScript(code); } catch { return Promise.resolve(null); }
  }

  /**
   * Build the project-unified stylesheet injected into the webview's OWN
   * document. Two jobs:
   *   1. `color-scheme: light` opts the page out of Chromium's automatic
   *      dark-mode inversion, so web content (and locally-opened files) render
   *      in their authored colors instead of black-text-on-black-background.
   *   2. Mirror the app's zero-layout overlay scrollbar: native track is 0x0
   *      so page content is never squeezed; guest-scrollbar-reveal.js paints a
   *      fixed floating thumb on hover using the host's palette.
   * Host vars are read at injection time because an injected stylesheet cannot
   * resolve the host page's CSS custom properties.
   */
  private _buildUnifiedCss(): string {
    const cs = getComputedStyle(document.documentElement);
    const thumb = (cs.getPropertyValue("--text-muted") || "").trim() || "rgba(136,140,152,0.6)";
    const thumbHover = (cs.getPropertyValue("--text-secondary") || "").trim() || "rgba(110,114,126,0.9)";
    // NOTE: do NOT emit `scrollbar-width` / `scrollbar-color` here. In Chromium
    // the standard scrollbar properties take precedence and DISABLE the
    // ::-webkit-scrollbar pseudo-elements, which silently falls back to the
    // native OS scrollbar (the one with the up/down arrow buttons). The webkit
    // pseudo-elements are the only way to remove the guest track from layout.
    return `
${browserForceLightPage() ? ":root, :host { color-scheme: light !important; }" : ""}
::-webkit-scrollbar { width: 0 !important; height: 0 !important; background: transparent !important; }
::-webkit-scrollbar-button { display: none !important; width: 0 !important; height: 0 !important; }
::-webkit-scrollbar-corner { background: transparent !important; }
::-webkit-scrollbar-track { background: transparent !important; }
::-webkit-scrollbar-thumb { background: transparent !important; }
.encre-guest-scrollbar-thumb {
  display: block !important;
  position: fixed !important;
  left: 0 !important;
  top: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  border: 0 !important;
  box-sizing: border-box !important;
  z-index: 2147483647 !important;
  border-radius: 999px !important;
  background: ${thumb} !important;
  opacity: 0 !important;
  pointer-events: none !important;
  transition: opacity 140ms ease, background-color 140ms ease !important;
  will-change: transform, width, height, opacity !important;
}
.encre-guest-scrollbar-thumb.visible { opacity: 0.7 !important; pointer-events: auto !important; }
.encre-guest-scrollbar-thumb.visible:hover,
.encre-guest-scrollbar-thumb.dragging { opacity: 1 !important; background: ${thumbHover} !important; }
.encre-guest-scrollbar-thumb::before { content: "" !important; position: absolute !important; inset: 0 !important; }
.encre-guest-scrollbar-thumb--v::before { left: -5px !important; right: -5px !important; }
.encre-guest-scrollbar-thumb--h::before { top: -5px !important; bottom: -5px !important; }
`;
  }

  private async _injectUnifiedStyles(freshDocument = false): Promise<void> {
    const wv = this.webview;
    if (!wv || this._destroyed) return;
    const css = this._buildUnifiedCss();
    try {
      // A key from a previous document is dead after navigation — the whole
      // inserted sheet was destroyed with that document, so skip the removal.
      if (!freshDocument && this._injectedCssKey && typeof wv.removeInsertedCSS === "function") {
        try { await wv.removeInsertedCSS(this._injectedCssKey); } catch {}
      }
      this._injectedCssKey = null;
      if (typeof wv.insertCSS === "function") {
        const key = await wv.insertCSS(css);
        this._injectedCssKey = key;
      }
    } catch (err) {
      console.warn("[browser] unified style injection failed:", err);
    }
  }

  /** Inject the unified stylesheet on every document load and re-inject whenever
   *  the host theme flips (so the scrollbar thumb tracks the project palette).
   *  The listener is deliberately NOT `{ once: true }`: inserted CSS lives on the
   *  current document only, so a single-shot listener would drop back to the
   *  native scrollbar as soon as the user navigates. */
  private _setupUnifiedWebviewStyles(): void {
    const wv = this.webview;
    if (!wv) return;
    wv.addEventListener("dom-ready", () => {
      void this._injectUnifiedStyles(true);
    });
    try {
      this._themeObserver = new MutationObserver(() => {
        void this._injectUnifiedStyles();
      });
      this._themeObserver.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"],
      });
    } catch {}
  }

  /** True unless the user explicitly turned credential auto-save off. The
   *  setting travels over the WS `configure` channel as a string, so only a
   *  literal "false" counts as disabled — an unset value defaults to on. */
  private static _autosaveEnabled(): boolean {
    const v = getState().settings.browser_autosave_credentials;
    return !(v === "false" || v === false);
  }

  /** Inject the credential capture script into every document while the
   *  auto-save setting is on, and drain confirmed entries every 2s. */
  private _setupCredentialCapture(): void {
    const wv = this.webview;
    if (!wv) return;
    wv.addEventListener("dom-ready", () => {
      if (this._destroyed || !BrowserView._autosaveEnabled()) return;
      try {
        wv.executeJavaScript(CRED_CAPTURE_SCRIPT).catch(() => {});
      } catch {}
    });
    this._credDrainTimer = window.setInterval(() => this._drainCredentials(), 2000);
  }

  /** Pull confirmed credentials out of the webview's sessionStorage queue
   *  and hand them to the main process for encrypted persistence. */
  private _drainCredentials(): void {
    if (this._destroyed || this._credDraining) return;
    const wv = this.webview;
    const api = (window as any).electronAPI;
    if (!wv || !api?.browserSaveCredential) return;
    this._credDraining = true;
    let p: Promise<any>;
    try {
      p = Promise.resolve(wv.executeJavaScript("window.__encreDrainCreds ? window.__encreDrainCreds() : []"));
    } catch {
      this._credDraining = false;
      return;
    }
    p.then((list: any) => {
      if (!Array.isArray(list) || list.length === 0) return undefined;
      return Promise.all(list.map((e: any) =>
        api.browserSaveCredential({
          origin: String(e?.origin || ""),
          username: String(e?.username || ""),
          password: String(e?.password || ""),
          kind: e?.kind === "key" ? "key" : "password",
          url: String(e?.url || ""),
          created_at: Number(e?.created_at) || Date.now(),
        }).catch(() => {})
      ));
    }).catch(() => {}).finally(() => { this._credDraining = false; });
  }

  /**
   * A browser panel is shown/hidden through the shared `.active` class (CSS
   * toggles `visibility` + `z-index`, never `display`). Electron webviews
   * brought back from `visibility:hidden` frequently paint blank or stale until
   * the compositor is forced to repaint — nudge it the instant we go visible.
   */
  private _startVisibilityWatch(): void {
    const container = this.container;
    try {
      this._visObserver = new MutationObserver(() => {
        const active = container.classList.contains("active");
        if (active && !this._wasActive) {
          this._wasActive = true;
          requestAnimationFrame(() => {
            if (this._destroyed || !this.webview) return;
            this.applyZoom();
            const wv = this.webview;
            wv.style.transform = "translateZ(0)";
            requestAnimationFrame(() => {
              if (wv) wv.style.transform = "";
            });
          });
        } else if (!active) {
          this._wasActive = false;
        }
      });
      this._visObserver.observe(container, { attributes: true, attributeFilter: ["class"] });
    } catch {}
  }

  /* ── Agent control overlay (host-side input isolation) ───────────────── */

  /** Reconcile this view with the module-level agent-control state. While
   *  the Agent is operating, every live view locks — navigation, new tabs
   *  and guest swaps cannot dodge the overlay because it tracks the
   *  operating STATE, not any single webview. */
  syncAgentControl(active: boolean, takenOver: boolean): void {
    if (this._destroyed) return;
    if (!active) {
      this._hideAgentOverlay();
      return;
    }
    if (!this._agentOverlay) {
      const wrap = this.container.querySelector(".browser-webview-wrap") as HTMLElement | null;
      if (!wrap) return;
      this._agentOverlay = createAgentControlOverlay({
        // User clicked "take over" — release isolation on EVERY view and
        // switch all pills to the taken-over presentation until the tool
        // call ends (takeover is a global action, not per-view). Main also
        // blocks the CDP relay while taken over, so the Agent cannot keep
        // operating and must ask the user to hand control back.
        onTakeover: () => {
          agentControlTakenOver = true;
          (window as any).electronAPI?.setAgentTakeover?.(true);
          applyAgentControlToAll();
        },
        // User handed the pages back — re-engage isolation everywhere.
        onRelease: () => {
          agentControlTakenOver = false;
          (window as any).electronAPI?.setAgentTakeover?.(false);
          applyAgentControlToAll();
        },
      });
      wrap.appendChild(this._agentOverlay.el);
    }
    this._agentOverlay.setPhase(takenOver ? "taken-over" : "operating");
    this._applyAgentIsolation(!takenOver);
  }

  /** Re-assert the configured zoom factor. Called from the module-level
   *  settings subscription when the settings snapshot lands in windows that
   *  started before it arrived. */
  refreshZoom(): void {
    this.applyZoom();
  }

  private _hideAgentOverlay(): void {
    const overlay = this._agentOverlay;
    if (!overlay) return;
    this._agentOverlay = null;
    // Reset the taken-over gate so the next operation starts un-blocked
    // (a turn that ends while taken over must not poison the next one).
    (window as any).electronAPI?.setAgentTakeover?.(false);
    this._applyAgentIsolation(false);
    overlay.destroy();
  }

  /** Engage / disengage user-input isolation. The overlay itself swallows
   *  every pointer event aimed at the page; stealing host focus plus a
   *  tabindex=-1 on the webview keeps keyboard input out of the page. The
   *  Agent's CDP-synthesized input never travels the UI input pipeline, so
   *  it is unaffected by any of this. */
  private _applyAgentIsolation(isolate: boolean): void {
    const wv = this.webview as HTMLElement | null;
    if (wv) {
      wv.classList.toggle("agent-input-blocked", isolate);
      if (isolate) {
        wv.setAttribute("tabindex", "-1");
        const overlay = this._agentOverlay;
        if (overlay) {
          overlay.el.setAttribute("tabindex", "-1");
          try { overlay.el.focus({ preventScroll: true }); } catch { /* focus is best-effort */ }
        }
      } else {
        wv.removeAttribute("tabindex");
      }
    }
    // Navigation chrome (back / forward / reload / URL bar / bookmark /
    // settings) is locked while the Agent operates — the user must not
    // navigate the page underneath the automation. Unlocked on takeover.
    this.container.classList.toggle("agent-nav-locked", isolate);
  }

  /**
   * The guest page tripped its beforeunload handler while leaving.  Hand the
   * decision to the embedder's dialog; an absent handler (or a destroyed
   * view) answers "stay" — the safe default that also keeps the parked
   * Electron event from leaking.
   */
  public handleUnloadRequest(): void {
    const api = (window as any).electronAPI;
    if (this._destroyed || !this._onBeforeUnload) {
      api?.browserRespondUnload?.(this._webContentsId, false);
      return;
    }
    this._onBeforeUnload((allow: boolean) => {
      api?.browserRespondUnload?.(this._webContentsId, allow);
    });
  }

  destroy(): void {
    this._destroyed = true;
    this._closeBookmarksMenu();
    this._closeDownloadsMenu();
    if (this._unsubDownloadProgress) {
      this._unsubDownloadProgress();
      this._unsubDownloadProgress = null;
    }
    if (this._webContentsId) unloadGuardTargets.delete(this._webContentsId);
    this._hideAgentOverlay();
    liveBrowserViews.delete(this);
    // Recompute the window-level tab-strip lock for the remaining views.
    applyAgentControlToAll();
    this.clearLoadTimer();
    this.clearLoadingTimer();
    if (this._ro) {
      this._ro.disconnect();
      this._ro = null;
    }
    if (this._themeObserver) {
      this._themeObserver.disconnect();
      this._themeObserver = null;
    }
    if (this._visObserver) {
      this._visObserver.disconnect();
      this._visObserver = null;
    }
    if (this._credDrainTimer !== null) {
      window.clearInterval(this._credDrainTimer);
      this._credDrainTimer = null;
    }
    if (this._unsubLocale) {
      this._unsubLocale();
      this._unsubLocale = null;
    }
    // Leave the shortcut registry (see constructor).
    liveBrowserViews.delete(this);
    if (lastActiveBrowserView === this) lastActiveBrowserView = null;
    if (this._activityHandler) {
      try {
        this.container.removeEventListener("pointerdown", this._activityHandler, true);
        this.container.removeEventListener("focusin", this._activityHandler, true);
      } catch {}
      this._activityHandler = null;
    }
    if (this.loader) {
      this.loader.destroy();
      this.loader = null;
    }
    // Clean up CDP relay. Push an empty URL first so the backend drops the
    // stale endpoint immediately instead of retrying a dead port later.
    if (this._webContentsId > 0) {
      const api = (window as any).electronAPI;
      sendSetCdpUrl("");
      if (api?.unregisterCdpWebview) {
        api.unregisterCdpWebview(this._webContentsId).catch(() => {});
      }
    }
    try { this.webview.remove(); } catch {}
    this.container.innerHTML = "";
  }

  // ── Shortcut entry points (keybind dispatcher + guest relay) ───────────
  // The nav-bar click handlers below delegate to these same methods, so a
  // click and its Edge-parity shortcut behave IDENTICALLY, always.

  /** Gear: open the browser settings card (routed to the MAIN window from
   *  the ESD, exactly like clicking the gear). */
  /** Delegate a blank-tab request to the session manager (Ctrl+T). */
  requestNewBlankTab(): void {
    this._onNewBlankTab?.();
  }

  openBrowserSettings(): void {
    if (this._destroyed) return;
    const isChild = document.body.classList.contains("child-mode");
    if (isChild) {
      const api = (window as any).electronAPI;
      if (!api?.openSettings) {
        console.warn("[browser] electronAPI.openSettings unavailable in child window");
        return;
      }
      api.openSettings("assist-browser").catch((err: unknown) => {
        console.error("[browser] openSettings failed", err);
      });
    } else {
      window.dispatchEvent(new CustomEvent("open-settings-panel", { detail: { panel: "assist-browser" } }));
    }
  }

  /** Star: save/remove the current page (requires a real navigated URL). */
  toggleBookmark(): void {
    if (this._destroyed || this._showedError) return;
    const raw = this.getUrl();
    if (!raw || raw === "about:blank") return;
    const url = raw.replace(/\/+$/, "");
    const api = (window as any).electronAPI;
    if (!api) return;
    const refresh = () => this.loadBookmarks();
    if (this._isBookmarked(url)) {
      api.removeBookmark(url).then(refresh).catch((err: unknown) => {
        console.error("[browser] removeBookmark failed", err);
      });
    } else {
      const title = this.getTitle();
      // Pass the page's own favicon URL (page-favicon-updated) so main can
      // store the site's REAL icon instead of guessing at /favicon.ico.
      api.addBookmark({ url, title, faviconUrl: this._currentFavicon || undefined }).then(refresh).catch((err: unknown) => {
        console.error("[browser] addBookmark failed", err);
      });
    }
  }

  /** Bookmarks flyout: open it (or close it if already open). */
  toggleBookmarksFlyout(): void {
    if (this._destroyed) return;
    if (this._bookmarksMenu) {
      this._closeBookmarksMenu();
      return;
    }
    void this.loadBookmarks().then(() => this._openBookmarksMenu());
  }

  private _bindSettings(): void {
    this._settingsBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      // Same path as the Ctrl+Alt+, shortcut — one behaviour, two triggers.
      this.openBrowserSettings();
    });
  }

  private _bindStarButton(): void {
    this._starBtn.addEventListener("click", () => {
      // Same path as the Ctrl+D shortcut — one behaviour, two triggers.
      this.toggleBookmark();
    });
  }

  /** Toggle the bookmarks flyout. It lists saved WEB PAGES only (type "url"),
   *  flattened from both roots — folders are not drilled into. Clicking an
   *  entry navigates the active webview. */
  private _bindBookmarksButton(): void {
    this._bookmarksBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      // Same path as the Ctrl+Alt+B shortcut — one behaviour, two triggers.
      this.toggleBookmarksFlyout();
    });
  }

  private _openBookmarksMenu(): void {
    this._closeBookmarksMenu();
    // Only one toolbar flyout at a time: opening bookmarks dismisses downloads.
    this._closeDownloadsMenu();
    const menu = document.createElement("div");
    menu.className = "browser-bookmarks-menu";
    const entries: BookmarkEntry[] = [];
    if (this._bookmarks) {
      for (const root of [this._bookmarks.roots.bookmark_bar, this._bookmarks.roots.other]) {
        for (const child of root.children) {
          if (child.type === "url") entries.push(child);
        }
      }
    }
    if (entries.length === 0) {
      const empty = document.createElement("div");
      empty.className = "browser-bookmarks-empty";
      // `noBookmarks` lives under `settings`, not `browserNav` (the browserNav
      // object has no such key, so `t()` fell back to the English default and
      // the empty state read untranslated in every other locale).
      empty.textContent = t("settings.noBookmarks");
      menu.appendChild(empty);
    } else {
      for (const b of entries) {
        menu.appendChild(this._buildBookmarkItem(b));
      }
    }
    // Mount inside the nav bar so `position:absolute` anchors to the toolbar
    // (the container is a plain flex column with no positioning context).
    this._bookmarksBtn.closest(".browser-nav-bar")?.appendChild(menu);
    this._bookmarksMenu = menu;
    this._bookmarksDocClick = (ev: MouseEvent) => {
      if (!menu.contains(ev.target as Node)) this._closeBookmarksMenu();
    };
    document.addEventListener("click", this._bookmarksDocClick);
  }

  private _closeBookmarksMenu(): void {
    // The action sheet and edit form can live OUTSIDE the flyout (the sheet is
    // anchored to the nav bar to escape the flyout's overflow clipping), so
    // sweep them from the bar too or they'd outlive the panel.
    this._bookmarksMenu?.querySelector(".browser-bookmarks-ctx")?.remove();
    this._bookmarksMenu?.closest(".browser-nav-bar")?.querySelectorAll(".browser-bookmarks-ctx").forEach((el) => el.remove());
    this._bookmarksMenu?.remove();
    this._bookmarksMenu = null;
    if (this._bookmarksDocClick) {
      document.removeEventListener("click", this._bookmarksDocClick);
      this._bookmarksDocClick = null;
    }
  }

  // ── Downloads flyout (Edge-parity: next to the bookmarks button) ──────

  private _bindDownloadsButton(): void {
    this._downloadsBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      this.toggleDownloadsFlyout();
    });
  }

  /** Downloads flyout: open it (or close it if already open). */
  toggleDownloadsFlyout(): void {
    if (this._destroyed) return;
    if (this._downloadsMenu) {
      this._closeDownloadsMenu();
      return;
    }
    const api = window.electronAPI as any;
    void Promise.resolve(api?.getBrowserDownloads?.() ?? []).then((list: unknown) => {
      if (this._destroyed) return;
      const arr = Array.isArray(list) ? (list as DownloadRecord[]) : [];
      // Main annotates `exists`; guard records that somehow lack it (older data).
      for (const r of arr) if (typeof r.exists !== "boolean") r.exists = !!r.path;
      this._lastDownloadRecords = arr;
      this._openDownloadsMenu();
    });
  }

  private _openDownloadsMenu(): void {
    this._closeDownloadsMenu();
    // Only one toolbar flyout at a time: opening downloads dismisses bookmarks.
    this._closeBookmarksMenu();
    const menu = document.createElement("div");
    menu.className = "browser-downloads-menu";
    // Mount inside the nav bar so `position:absolute` anchors to the toolbar
    // (same reasoning as the bookmarks flyout).
    this._downloadsBtn.closest(".browser-nav-bar")?.appendChild(menu);
    this._downloadsMenu = menu;
    this._renderDownloadRows();
    this._downloadsDocClick = (ev: MouseEvent) => {
      if (!menu.contains(ev.target as Node)) this._closeDownloadsMenu();
    };
    document.addEventListener("click", this._downloadsDocClick);
    // Re-check file existence while the menu stays open (a row's file can be
    // deleted behind it); cleared in _closeDownloadsMenu / destroy.
    if (this._downloadsPollTimer === null) {
      this._downloadsPollTimer = window.setInterval(() => this._refreshDownloadExists(), 2500);
    }
  }

  private _closeDownloadsMenu(): void {
    this._downloadsMenu?.remove();
    this._downloadsMenu = null;
    if (this._downloadsDocClick) {
      document.removeEventListener("click", this._downloadsDocClick);
      this._downloadsDocClick = null;
    }
    if (this._downloadsPollTimer !== null) {
      window.clearInterval(this._downloadsPollTimer);
      this._downloadsPollTimer = null;
    }
  }

  /** Poll the main process while the flyout is open and update only the
   *  `exists` flags — a file deleted behind the menu strikes its row through
   *  without disturbing live progress pushes or the row order. */
  private _refreshDownloadExists(): void {
    if (this._destroyed) return;
    const api = window.electronAPI as any;
    void Promise.resolve(api?.getBrowserDownloads?.() ?? []).then((list: unknown) => {
      if (this._destroyed) return;
      const arr = Array.isArray(list) ? (list as DownloadRecord[]) : [];
      const byId = new Map(arr.map((r) => [r.id, r]));
      let changed = false;
      for (const rec of this._lastDownloadRecords) {
        const fetched = byId.get(rec.id);
        if (fetched && fetched.exists !== rec.exists) {
          rec.exists = fetched.exists;
          changed = true;
        }
      }
      if (changed) this._renderDownloadRows();
    });
  }

  /** Active-transfer count on the toolbar button — always-visible feedback
   *  even when the flyout is closed (Chrome's download-bubble badge). */
  private _updateDownloadsBadge(): void {
    const active = this._lastDownloadRecords.filter(
      (r) => r.state === "progress" || r.state === "paused",
    ).length;
    const badge = this._downloadsBtn.querySelector(".browser-dl-badge");
    if (!badge) return;
    badge.textContent = active > 9 ? "9+" : String(active);
    badge.toggleAttribute("hidden", active === 0);
  }

  /** Rebuild the flyout body from `_lastDownloadRecords`; called on every
   *  progress push so a live transfer animates in place without reopening. */
  private _renderDownloadRows(): void {
    const menu = this._downloadsMenu;
    if (!menu) return;
    menu.textContent = "";
    if (this._lastDownloadRecords.length === 0) {
      const empty = document.createElement("div");
      empty.className = "browser-bookmarks-empty";
      empty.textContent = t("browserNav.downloadsEmpty");
      menu.appendChild(empty);
      return;
    }
    for (const rec of this._lastDownloadRecords.slice(0, 50)) {
      menu.appendChild(this._buildDownloadItem(rec));
    }
  }

  /** One row: file-type tile + name + state/progress sub-line + transfer
   *  actions (pause/resume/retry) + folder + remove. A record whose file was
   *  moved/deleted from its recorded path keeps rendering (it is history) but
   *  gets a strikethrough + tooltip instead of an open action. */
  private _buildDownloadItem(rec: DownloadRecord): HTMLElement {
    const item = document.createElement("div");
    item.className = "browser-bookmarks-item browser-dl-item";
    item.tabIndex = 0;
    item.setAttribute("role", "button");
    // `exists:false` + a path = the file is no longer at its original spot.
    const missing = !!rec.path && rec.exists === false;
    if (missing) {
      item.classList.add("browser-dl-missing");
      item.title = t("browserNav.downloadMissing");
    }

    // The same resolver the file tree paints (features/files.ts): one icon
    // table for every surface, so a download never looks unlike the file it
    // became.
    const wrap = document.createElement("span");
    wrap.className = "browser-bookmarks-item-icon fallback browser-dl-tile";
    const icon = document.createElement("img");
    icon.src = getFileIcon(rec.filename || "");
    icon.alt = "";
    icon.style.width = "14px";
    icon.style.height = "14px";
    wrap.appendChild(icon);

    const col = document.createElement("span");
    col.className = "browser-dl-col";
    const label = document.createElement("span");
    label.className = "browser-bookmarks-item-link";
    label.textContent = rec.filename || rec.url || "";
    col.appendChild(label);

    const sub = document.createElement("span");
    sub.className = "browser-dl-sub";
    const pct = rec.totalBytes > 0 ? Math.min(100, Math.round((rec.receivedBytes / rec.totalBytes) * 100)) : 0;
    const isActive = rec.state === "progress" || rec.state === "paused";
    if (isActive) {
      if (rec.state === "paused") {
        sub.textContent = `${t("browserNav.downloadPaused")} · ${this._formatBytes(rec.receivedBytes)}`;
      } else if (pct > 0) {
        sub.textContent = `${pct}% · ${this._formatBytes(rec.receivedBytes)} / ${this._formatBytes(rec.totalBytes)}`;
      } else {
        sub.textContent = this._formatBytes(rec.receivedBytes);
      }
      if (rec.totalBytes <= 0 || rec.receivedBytes <= 0) {
        // Unknown size or just started: the unified loading ring stands in
        // for the progress fill.
        const spin = document.createElement("span");
        spin.className = "browser-dl-spinner";
        spin.innerHTML = spinnerHtml();
        col.appendChild(spin);
      } else {
        const bar = document.createElement("span");
        bar.className = "browser-dl-bar";
        const fill = document.createElement("span");
        fill.className = "browser-dl-bar-fill";
        fill.style.width = `${pct}%`;
        bar.appendChild(fill);
        col.appendChild(bar);
      }
    } else if (rec.state === "completed") {
      sub.textContent = this._formatBytes(rec.totalBytes || rec.receivedBytes);
    } else {
      sub.textContent = rec.state === "cancelled" ? t("browserNav.downloadCancelled") : t("browserNav.downloadFailed");
      col.classList.add("browser-dl-error");
    }
    col.appendChild(sub);

    const api = window.electronAPI as any;
    const mkBtn = (lucide: string, titleKey: string, fn: () => void): HTMLButtonElement => {
      const btn = document.createElement("button");
      btn.className = "browser-bookmarks-item-more";
      btn.type = "button";
      btn.setAttribute("data-i18n-title", titleKey);
      btn.innerHTML = `${lucideIcon(lucide)}`;
      (window as any).lucide?.createIcons?.({ root: btn });
      btn.addEventListener("click", (e) => { e.stopPropagation(); fn(); });
      return btn;
    };

    const actions: HTMLButtonElement[] = [];
    if (rec.state === "progress") {
      actions.push(mkBtn("pause", "browserNav.downloadPause", () => { void api?.browserDownloadPause?.(rec.id); }));
    } else if (rec.state === "paused") {
      actions.push(mkBtn("play", "browserNav.downloadResume", () => { void api?.browserDownloadResume?.(rec.id); }));
    } else if (rec.state === "interrupted" || rec.state === "cancelled" || rec.state === "completed") {
      // Retry re-issues the URL as a fresh transfer (Edge/Chrome Retry).
      actions.push(mkBtn("rotate-cw", "browserNav.downloadRetry", () => { void api?.browserDownloadRetry?.(rec.id); }));
    }
    actions.push(mkBtn("folder", "browserNav.showFolder", () => { void api?.browserDownloadShow?.(rec.id); }));
    actions.push(mkBtn("x", "browserNav.downloadRemove", () => {
      this._lastDownloadRecords = this._lastDownloadRecords.filter((r) => r.id !== rec.id);
      void api?.browserDownloadRemove?.(rec.id);
      this._updateDownloadsBadge();
      this._renderDownloadRows();
    }));

    const open = () => {
      // A missing file can't be opened — reveal its folder instead so the user
      // can see where it used to be (Edge does the same for stale rows).
      if (missing) {
        void api?.browserDownloadShow?.(rec.id);
      } else if (rec.state === "completed") {
        void api?.browserDownloadOpen?.(rec.id);
      } else if (rec.path) {
        void api?.browserDownloadShow?.(rec.id);
      }
    };
    item.addEventListener("click", open);
    item.addEventListener("keydown", (ev) => {
      if ((ev as KeyboardEvent).key === "Enter") open();
    });

    item.appendChild(wrap);
    item.appendChild(col);
    for (const a of actions) item.appendChild(a);
    return item;
  }

  private _formatBytes(n: number): string {
    if (!Number.isFinite(n) || n <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let v = n;
    let u = 0;
    while (v >= 1024 && u < units.length - 1) {
      v /= 1024;
      u++;
    }
    return `${v >= 100 ? Math.round(v) : v.toFixed(1).replace(/\.0$/, "")} ${units[u]}`;
  }

  /** The stored favicon. Icons are captured at SAVE time (main process fetches
   *  the page's own icon URL, then the origin's /favicon.ico) so the flyout
   *  never depends on a live favicon service — which is unreachable in some
   *  regions. Entries without a stored icon get the lettered-tile fallback,
   *  and a one-shot backfill swaps in the real icon as soon as main finds one.
   *  (Bookmarks saved before the real-icon capture keep no favicon; this lazy
   *  fill repairs them on first open.) */
  private _faviconEl(entry: BookmarkEntry): HTMLElement {
    const wrap = document.createElement("span");
    wrap.className = "browser-bookmarks-item-icon";
    if (entry.icon) {
      const img = document.createElement("img");
      img.src = entry.icon;
      img.alt = "";
      img.loading = "lazy";
      img.addEventListener("error", () => { img.remove(); wrap.classList.add("fallback"); });
      wrap.appendChild(img);
    } else {
      wrap.classList.add("fallback");
      // Backfill in the background; the row's letter tile stays until then.
      const api = window.electronAPI as any;
      if (typeof api?.backfillBookmarkIcon === "function" && entry.url && !this._backfilledIcons.has(entry.url)) {
        this._backfilledIcons.add(entry.url);
        api.backfillBookmarkIcon(entry.url).then((icon: string | null) => {
          if (!icon || this._destroyed) return;
          const img = document.createElement("img");
          img.src = icon;
          img.alt = "";
          img.loading = "lazy";
          img.addEventListener("error", () => { img.remove(); wrap.classList.add("fallback"); });
          wrap.classList.remove("fallback");
          wrap.appendChild(img);
        }).catch(() => { /* keep the fallback */ });
      }
    }
    return wrap;
  }

  /** One row: favicon + name + "⋯" trigger. The ⋯ opens a small action menu
   *  (edit name+url / rename / copy link / delete); right-click opens it too. */
  private _buildBookmarkItem(b: BookmarkEntry): HTMLElement {
    const item = document.createElement("div");
    item.className = "browser-bookmarks-item";
    item.tabIndex = 0;
    item.setAttribute("role", "button");

    const label = document.createElement("span");
    label.className = "browser-bookmarks-item-link";
    label.textContent = b.name || b.url || "";

    const more = document.createElement("button");
    more.className = "browser-bookmarks-item-more";
    more.type = "button";
    more.setAttribute("data-i18n-title", "browserNav.bookmarkActions");
    more.innerHTML = `${lucideIcon("ellipsis")}`;
    (window as any).lucide?.createIcons?.({ root: more });

    const open = (ev: Event) => {
      ev.stopPropagation();
      this._showBookmarkActions(b, more);
    };    more.addEventListener("click", open);
    item.addEventListener("contextmenu", open);

    item.addEventListener("click", (ev) => {
      if (ev.target === more || more.contains(ev.target as Node)) return;
      if (b.url) this.navigate(b.url);
      this._closeBookmarksMenu();
    });

    item.appendChild(this._faviconEl(b));
    item.appendChild(label);
    item.appendChild(more);
    return item;
  }

  /** Small action sheet anchored to the row's ⋯ button. Attached to the NAV
   *  BAR — not the flyout — because the flyout scrolls (`overflow-y:auto`),
   *  which clipped the sheet to its bottom edge. The bar only supplies the
   *  positioning context; the sheet floats over the webview.
   *  Same survival pattern as the flyout: explicit element plus one
   *  document-level click-away listener, torn down in _closeBookmarksMenu. */
  private _showBookmarkActions(b: BookmarkEntry, anchor: HTMLElement): void {
    const flyout = this._bookmarksMenu;
    if (!flyout) return;
    flyout.querySelector(".browser-bookmarks-ctx")?.remove();
    // Click-away listener registered below; declared early so row handlers
    // (copy feedback) can tear the sheet down themselves on completion.
    let dismiss = () => {};

    const ctx = document.createElement("div");
    ctx.className = "browser-bookmarks-ctx";

    // Inline stroke icons so the action sheet never depends on lucide being
    // loaded, and every action reads as a real menu row (icon + label).
    const ICONS: Record<string, string> = {
      edit: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
      copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
      trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
      check: '<path d="M20 6 9 17l-5-5"/>',
    };

    const add = (
      labelKey: string,
      icon: string,
      fn: () => void,
      danger = false,
    ): HTMLButtonElement => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = danger ? "danger" : "";
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.setAttribute("fill", "none");
      svg.setAttribute("stroke", "currentColor");
      svg.setAttribute("stroke-width", "2");
      svg.setAttribute("stroke-linecap", "round");
      svg.setAttribute("stroke-linejoin", "round");
      svg.innerHTML = icon;
      svg.setAttribute("data-check-row-icon", "");
      const label = document.createElement("span");
      label.textContent = t(labelKey);
      btn.appendChild(svg);
      btn.appendChild(label);
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        // Copy keeps the sheet open so the row can flash its checkmark;
        // every other row dismisses immediately.
        if (!labelKey.includes("copyLink")) ctx.remove();
        fn();
      });
      ctx.appendChild(btn);
      return btn;
    };

    add("browserNav.editBookmark", ICONS.edit, () => this._showBookmarkEdit(b));
    const copyRow = add("browserNav.copyLink", ICONS.copy, async () => {
      if (!b.url) {
        ctx.remove();
        return;
      }
      try {
        await navigator.clipboard.writeText(b.url);
        // The copy→check feedback happens ON THIS ROW inside the dropdown
        // (the user was explicit: not on the ⋯ trigger). The row keeps itself
        // open long enough to show the checkmark, then the sheet dismisses.
        this._flashCopyRow(copyRow, () => dismiss());
      } catch (err) {
        console.error("[browser] copyLink failed", err);
        ctx.remove();
        showToast(t("common.copyFailed"), "", "error", "Browser");
      }
    });
    add("common.delete", ICONS.trash, async () => {
      const ok = await Dialog.confirm(
        t("browserNav.deleteBookmark"),
        t("browserNav.deleteBookmarkConfirm", { name: b.name || b.url || "" }),
        { primary: t("common.delete"), secondary: t("common.cancel"), container: activeContentRoot() },
      );
      if (!ok) return;
      const api = (window as any).electronAPI;
      if (b.url && api?.removeBookmark) {
        try { await api.removeBookmark(b.url); await this.loadBookmarks(); } catch (err) { console.error("[browser] removeBookmark failed", err); }
      }
      // Rebuild the flyout so the deleted row disappears immediately.
      this._openBookmarksMenu();
    }, true);

    const navbar = flyout.closest(".browser-nav-bar") as HTMLElement | null;
    if (!navbar) return;
    const anchorRect = anchor.getBoundingClientRect();
    const barRect = navbar.getBoundingClientRect();
    ctx.style.top = `${anchorRect.bottom - barRect.top + 2}px`;
    ctx.style.right = `${barRect.right - anchorRect.right}px`;
    navbar.appendChild(ctx);

    // Click-away declared as a function declaration (hoisted) so `dismiss`
    // below can reference it before the definition point.
    function onDocClick(ev: MouseEvent) {
      if (ctx.contains(ev.target as Node)) return;
      // The copy row keeps the sheet open through its check phase.
      if (ctx.querySelector(".is-copied")) return;
      dismiss();
    }
    dismiss = () => {
      ctx.remove();
      document.removeEventListener("click", onDocClick);
    };
    document.addEventListener("click", onDocClick);
  }

  /** Copy feedback rendered INSIDE the dropdown, on the Copy Link menu row
   *  itself (the user was explicit that it must not appear on the row's ⋯
   *  trigger). Sequence: the row's copy glyph becomes a checkmark, the row
   *  stays open so the state is readable, then the whole menu dismisses.
   *  `onDone` tears the action sheet down so the transient state never
   *  lingers. */
  private _flashCopyRow(row: HTMLElement, onDone?: () => void): void {
    const icon = row.querySelector("[data-check-row-icon]") as SVGElement | null;
    const label = row.querySelector("span");
    if (icon) icon.innerHTML = CHECK_ICON;
    row.classList.add("is-copied");
    const copiedText = t("common.copied");
    if (label && copiedText && copiedText !== "common.copied") label.textContent = copiedText;
    setTimeout(() => { onDone?.(); }, 900);
  }

  /** Edit a bookmark: ONE dialog showing both the name and the URL fields
   *  together, so the two values can be edited in a single step. The separate
   *  rename action is folded into this edit.
   *
   *  `container: activeContentRoot()` keeps the editor docked in the active
   *  content view (chat/settings/automation/market); in the ESD child window
   *  it resolves to the visible window body because `#main-content` is
   *  `display:none` there. */
  private async _showBookmarkEdit(b: BookmarkEntry): Promise<void> {
    this._closeBookmarksMenu();
    const vals = await Dialog.promptFields(
      t("browserNav.editBookmark"),
      [
        { label: t("browserNav.bookmarkName"), value: b.name || "" },
        { label: t("common.url"), value: b.url || "" },
      ],
      {
        primary: t("common.save"),
        secondary: t("common.cancel"),
        container: activeContentRoot(),
      },
    );
    if (!vals) return;
    const [name, url] = vals;
    if (name.trim()) b.name = name.trim();
    if (url.trim()) b.url = url.trim();

    const api = (window as any).electronAPI;
    if (this._bookmarks && api?.setBookmarks) {
      try { await api.setBookmarks(this._bookmarks); await this.loadBookmarks(); } catch (err) { console.error("[browser] setBookmarks failed", err); }
    }
    this._openBookmarksMenu();
  }

  private _isBookmarked(url: string): boolean {
    if (!this._bookmarks) return false;
    const target = url.replace(/\/+$/, "");
    function search(children: BookmarkEntry[]): boolean {
      for (const c of children) {
        if (c.type === "url" && c.url && c.url.replace(/\/+$/, "") === target) return true;
        if (c.type === "folder" && c.children && search(c.children)) return true;
      }
      return false;
    }
    return search(this._bookmarks!.roots.bookmark_bar.children) || search(this._bookmarks!.roots.other.children);
  }

  private loadBookmarks(): Promise<void> {
    const api = (window as any).electronAPI;
    if (!api?.getBookmarks) return Promise.resolve();
    return api.getBookmarks().then((data: BookmarksData) => {
      this._bookmarks = data;
      this._updateStarButton();
    }).catch((err: unknown) => {
      console.error("[browser] loadBookmarks failed", err);
    });
  }

  private _updateStarButton(): void {
    const url = this.getUrl();
    const starred = Boolean(url && this._isBookmarked(url));
    // The star is an inline SVG now, so state is a class (and the `fill` the
    // CSS sets from it) rather than a swapped "★"/"☆" character — a text
    // glyph rendered dimmer and thinner than the neighbouring vector icons
    // at the subwindow's 0.85 zoom.
    this._starBtn.classList.toggle("starred", starred);
    this._starBtn.setAttribute("aria-pressed", starred ? "true" : "false");
  }

  private _addHistoryEntry(): void {
    // Never record a document that is actually the blank load-failure page.
    if (this._showedError) return;
    // Read per navigation: turning history off in Settings stops the very next
    // entry, without reopening the tab.
    if (!isEnabled(getState().settings.browser_record_history)) return;
    const url = this.getUrl();
    if (!url || url === "about:blank") return;
    const api = (window as any).electronAPI;
    if (api?.addHistoryEntry) {
      api.addHistoryEntry({ url, title: this.getTitle() });
    }
  }

  private esc(str: string): string {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  private bindEvents(): void {
    const wv = this.webview;

    wv.addEventListener("page-title-updated", (e: any) => {
      this._onTitleChange?.(e.title || "");
    });

    wv.addEventListener("page-favicon-updated", (e: any) => {
      if (e.favicons && e.favicons.length > 0) {
        this._currentFavicon = e.favicons[0];
        this._onFaviconChange?.(e.favicons[0]);
      }
    });

    // Drop the loading indicator as soon as the DOM is ready. did-finish-load
    // waits for every sub-resource (images / fonts / long-polling), while the
    // page is already visible — keeping the overlay up only makes it look like
    // "the page opened but I can't get in".
    wv.addEventListener("dom-ready", () => {
      // A failed main-frame load still commits Chromium's blank internal
      // document and fires dom-ready — never let it wipe the error screen.
      this._settleStatus();
      // Earliest point where the new document is live: drop any per-site zoom
      // Chromium remembered in this persistent partition from an earlier
      // Ctrl+wheel / Ctrl+± (that is what made one site open magnified while
      // the next opened normal). Resetting here avoids a visible snap later.
      this.applyZoom();
      // Navigation history is queryable — refresh the nav-button state.
      this._updateNavButtons();
    });

    wv.addEventListener("will-navigate", () => {
      this.explicitNav = false;
    });

    this.applyZoom();
    // Initial state: a fresh tab has nothing to go back/forward to.
    this._updateNavButtons();

    wv.addEventListener("did-start-loading", () => {
      // NO spinner scheduling here. did-start-loading fires for ANY loading
      // activity — background iframes, lazy images, trackers, long-polling
      // sockets — not just main-frame navigations. A page that already
      // painted keep starting background loads, which re-lit the spinner ON
      // TOP of a fully visible page (the "page is there but the loader is
      // still spinning" symptom), and did-stop-loading arrives only when ALL
      // of it settles, so the overlay could hang for up to LOAD_TIMEOUT_MS.
      // Main-frame navigation start is tracked below instead.
      this.clearLoadTimer();
      this.loadTimer = window.setTimeout(() => {
        // Timeout only retracts the indicator — it never raises an error
        // panel, because a slow page may still finish loading normally.
        this._settleStatus();
      }, LOAD_TIMEOUT_MS);
    });

    // Spinner rides MAIN-FRAME navigation only. `did-start-navigation`
    // carries `isMainFrame`, so background sub-frame / resource activity can
    // never flash the overlay over an already-rendered page.
    wv.addEventListener("did-start-navigation", (e: any) => {
      if (e && (e.isMainFrame === false || e.isSameDocument)) return;
      const navUrl = (e && e.url) || "";
      if (navUrl && navUrl !== "about:blank" && !navUrl.startsWith("chrome-error://")) {
        this._pendingUrl = navUrl;
        this.urlInput.value = this._toDisplayUrl(navUrl);
      }
      // A new main-frame navigation supersedes a previous load failure: clear
      // the error screen and arm the spinner again.
      this.hideStatus();
      this._setLoadingUi(true);
      this.scheduleLoading();
    });

    wv.addEventListener("did-stop-loading", () => {
      this.clearLoadTimer();
      this._setLoadingUi(false);
      this._settleStatus();
    });

    wv.addEventListener("did-finish-load", () => {
      this.clearLoadTimer();
      this.applyZoom();
      this._updateNavButtons();
      // A failed main-frame load still fires did-finish-load on Chromium's
      // blank internal document — keep the error screen mounted in that case.
      if (this._showedError) return;
      this.hideStatus();
      this._addHistoryEntry();
      this._updateStarButton();
    });

    // Single source of truth for load failures. Electron leaves the guest on a
    // blank internal document whose getURL() is still the requested URL, so
    // the event — never a URL check — decides whether the page failed.
    // did-fail-load fires before the blank document's dom-ready /
    // did-finish-load, whose guards above preserve the error screen.
    wv.addEventListener("did-fail-load", (e: any) => {
      if (e && e.isMainFrame === false) return;
      // ERR_ABORTED (-3) marks a superseded/redirected navigation, not a failure.
      if (e && e.errorCode === -3) return;
      this._setLoadingUi(false);
      this._failedUrl = (e && e.validatedURL) || this.getUrl() || this.urlInput.value.trim();
      this.showError();
    });

    wv.addEventListener("did-navigate", (e: any) => {
      const url = e.url || wv.getURL() || "";
      this.urlInput.value = this._toDisplayUrl(url);
      this.applyZoom();
      this._onUrlChange?.(url);
      this._addHistoryEntry();
      this._updateStarButton();
      this._updateNavButtons();
    });

    wv.addEventListener("did-navigate-in-page", (e: any) => {
      const url = e.url || "";
      this.urlInput.value = this._toDisplayUrl(url);
      this._onUrlChange?.(url);
      this._updateStarButton();
      this._updateNavButtons();
    });

    // Browser dialog events (alert, confirm, prompt, beforeunload)
    wv.addEventListener("dialog", (e: any) => {
      if (this._onDialog && e.detail) {
        e.preventDefault();
        this._onDialog(
          e.detail.type || "alert",
          e.detail.message || "",
          e.detail.defaultPromptText || "",
          (value: string | null) => { e.detail.response(value); },
        );
      }
    });

    // Permission request events
    wv.addEventListener("permission-request", (e: any) => {
      if (this._onPermissionRequest && e.request) {
        this._onPermissionRequest(
          e.request.permission || "",
          e.request.origin || "",
          e.request,
        );
      }
    });
  }

  private bindNavButtons(): void {
    this.container.querySelectorAll("[data-nav]").forEach(btn => {
      btn.addEventListener("click", () => {
        const action = btn.getAttribute("data-nav");
        // A ghosted button must not navigate — only the CSS fade would change
        // if we let the click through (the webview has nothing to go to).
        if ((btn as HTMLButtonElement).disabled) return;
        if (action === "back") { this.goBack(); this._updateNavButtons(); }
        else if (action === "forward") { this.goForward(); this._updateNavButtons(); }
        else if (action === "reload") {
          if (this._navLoading) this._stopLoading();
          else this.reload();
        }
      });
    });
  }

  private bindUrlInput(): void {
    this.urlInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        let url = this.urlInput.value.trim();
        if (!url) return;
        this.navigate(url);
      }
    });
  }

  /** Show the internal `encre-file://` scheme as the plain `file://` URL the
   *  user actually asked for (it only ever appears for unrenderable local
   *  files, which the main process serves as text). */
  private _toDisplayUrl(url: string): string {
    try {
      if (url && url.startsWith("encre-file://")) {
        return decodeURI("file://" + url.slice("encre-file://".length));
      }
      return decodeURI(url);
    } catch {
      return url;
    }
  }

  /**
   * Queue the loading indicator. It only appears after a short delay, so a
   * cache hit or a local file never flashes the spinner, and it is retracted
   * as soon as the DOM is ready (see the `dom-ready` handler in bindEvents).
   */
  private scheduleLoading(): void {
    if (this.loadingTimer !== null) return;
    this.loadingTimer = window.setTimeout(() => {
      this.loadingTimer = null;
      if (this._destroyed || this._showedError) return;
      this.showLoading();
    }, LOADING_INDICATOR_DELAY_MS);
  }

  private clearLoadingTimer(): void {
    if (this.loadingTimer !== null) {
      clearTimeout(this.loadingTimer);
      this.loadingTimer = null;
    }
  }

  private showLoading(): void {
    this.statusEl?.classList.remove("hidden");
    this.loadingEl?.classList.remove("hidden");
    this.errorEl?.classList.add("hidden");
    if (!this.loader && this.loadingEl) {
      this.loader = new EALoader(this.loadingEl);
    }
  }

  /** Mount the load-failure screen — the sole error entry point. Its copy is
   *  translated through the shared data-i18n pass, so locale switches update
   *  it without rebuilding the markup. */
  private showError(): void {
    this._showedError = true;
    this.clearLoadTimer();
    this.clearLoadingTimer();
    if (this.loader) { this.loader.destroy(); this.loader = null; }
    this.statusEl?.classList.remove("hidden");
    this.loadingEl?.classList.add("hidden");
    this.errorEl?.classList.remove("hidden");
  }

  /** Retract the status overlay unless the load-failure screen is mounted
   *  (dom-ready / did-finish-load / did-stop-loading all fire on the blank
   *  document a failed load commits, so they must not clear the error). */
  private _settleStatus(): void {
    if (!this._showedError) this.hideStatus();
  }

  private hideStatus(): void {
    this._showedError = false;
    this.clearLoadingTimer();
    if (this.loader) { this.loader.destroy(); this.loader = null; }
    this.statusEl?.classList.add("hidden");
    this.loadingEl?.classList.add("hidden");
    this.errorEl?.classList.add("hidden");
  }

  /**
   * Pin this webview to its configured zoom factor — the same policy the main
   * window and every child window already enforce (main.ts locks zoom to 1 and
   * swallows the Ctrl+/-/0 hotkeys).
   *
   * The factor is a fixed setting, never derived from the container width. A
   * width-derived factor would render the *same* page at ~30% inside the narrow
   * session sidebar and at 100% in the wide Encre Agent Desktop Subwindow (ESD) sub-app
   * tab, and would jump whenever the panel or window was resized (a
   * ResizeObserver re-deriving a new factor mid-animation). Content size must
   * never depend on how wide its container happens to be at that instant.
   */
  private applyZoom(): void {
    if (this._destroyed) return;
    const wv = this.webview;
    if (!wv) return;
    // Deliberately NOT guarded.  Chromium re-applies any per-site zoom it
    // remembered for this host when a new document commits, so every load /
    // navigation must actively clobber it back to the configured factor, not
    // just the first.
    // Skip while the setting has not arrived yet: a freshly spawned window
    // (the ESD sub-app) starts with an empty local settings snapshot, and
    // asserting the fallback factor here would clobber the correct factor
    // the main process already applied when it created this guest. Once the
    // snapshot lands, the module-level settings subscription re-applies for
    // every live view.
    if (getState().settings.browser_zoom_percent !== undefined) {
      try {
        wv.setZoomFactor(browserZoomFactor());
      } catch {}
    }
    // Belt and braces: refuse pinch / Ctrl+wheel visual zoom so a stray gesture
    // cannot rescale the guest. Idempotent and cheap, so no latch — an early
    // call before `dom-ready` throws and must be retried on the next event.
    try {
      const pending = wv.setVisualZoomLevelLimits?.(1, 1);
      if (pending && typeof pending.catch === "function") pending.catch(() => {});
    } catch {}
  }

  private clearLoadTimer(): void {
    if (this.loadTimer !== null) {
      clearTimeout(this.loadTimer);
      this.loadTimer = null;
    }
  }

  }