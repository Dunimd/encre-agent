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
 * Compile-time validator for plugin frontends.
 *
 * Pure string analysis (no DOM, no Node APIs) so it runs both inside the
 * renderer test suite and in a Node build step (`sdk/check.mjs`) before a
 * plugin bundle is produced. Every diagnostic carries a stable `code`, a
 * human-readable message and a `hint` telling the developer how to fix it.
 *
 * What it catches:
 *   - unknown `ea-ui-*` classes (with nearest-alias suggestion),
 *   - unknown EA-UI RPC names and RPCs blocked for iframe providers,
 *   - unknown slot ids passed to `setSlot`,
 *   - markup the host sanitizer would strip (`<script>`, inline `on*`,
 *     external URLs, CSS `url()` outside the plugin's own assets),
 *   - direct network/backend/storage primitives that the plugin sandbox
 *     blocks at runtime (`fetch`, XHR, WebSocket, `window.parent`, ...),
 *     pointing the author at `actions.send` / `request` / `call`.
 */

import {
  EA_UI_CLASS_MAP,
  EA_UI_IFRAME_RPC_ALLOWLIST,
  EA_UI_RPC_NAMES,
  PLUGIN_CONTRIBUTION_KINDS,
  PLUGIN_LOCATION_KINDS,
  PLUGIN_SLOTS,
} from "./contract.js";

export type DiagnosticSeverity = "error" | "warning";

export interface PluginDiagnostic {
  severity: DiagnosticSeverity;
  code: string;
  message: string;
  hint?: string;
  file?: string;
  line?: number;
  column?: number;
}

export interface ValidateOptions {
  /** File label attached to every diagnostic. */
  file?: string;
  /** Validate as an iframe provider (applies the iframe RPC allowlist). */
  iframe?: boolean;
  /** First line number of the analyzed fragment inside its file. */
  baseLine?: number;
}

/** Slot ids in declaration order. */
const SLOT_IDS: readonly string[] = Object.values(PLUGIN_SLOTS);
/** `ea-ui-*` class aliases sorted for stable suggestions. */
const CLASS_ALIASES: readonly string[] = Object.keys(EA_UI_CLASS_MAP);
/** RPC names sortable/listed once. */
const RPC_NAMES: readonly string[] = EA_UI_RPC_NAMES;
const IFRAME_RPC: readonly string[] = EA_UI_IFRAME_RPC_ALLOWLIST;

/**
 * Levenshtein distance capped to `limit` (cheap for short contract names).
 */
function editDistance(a: string, b: string, limit: number): number {
  if (Math.abs(a.length - b.length) > limit) return limit + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i += 1) {
    const cur = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      if (cur[j] < rowMin) rowMin = cur[j];
    }
    if (rowMin > limit) return limit + 1;
    prev = cur;
  }
  return prev[b.length];
}

/** Return the closest contract name, or "" when nothing is close enough. */
export function nearestName(input: string, candidates: readonly string[]): string {
  const needle = input.toLowerCase();
  let best = "";
  let bestDistance = Math.max(2, Math.floor(input.length / 3)) + 1;
  for (const candidate of candidates) {
    const distance = editDistance(needle, candidate.toLowerCase(), bestDistance - 1);
    if (distance < bestDistance) {
      bestDistance = distance;
      best = candidate;
    }
  }
  return best;
}

function lineColumnAt(text: string, offset: number): { line: number; column: number } {
  const clamped = Math.max(0, Math.min(offset, text.length));
  let line = 1;
  let lastNewline = -1;
  for (let i = 0; i < clamped; i += 1) {
    if (text.charCodeAt(i) === 10) {
      line += 1;
      lastNewline = i;
    }
  }
  return { line, column: clamped - lastNewline };
}

interface Sink {
  diagnostics: PluginDiagnostic[];
  file?: string;
  source: string;
  baseLine: number;
}

function add(
  sink: Sink,
  severity: DiagnosticSeverity,
  code: string,
  message: string,
  offset: number,
  hint?: string,
): void {
  const pos = lineColumnAt(sink.source, offset);
  sink.diagnostics.push({
    severity,
    code,
    message,
    hint,
    file: sink.file,
    line: pos.line + sink.baseLine - 1,
    column: pos.column,
  });
}

const SAFE_PLUGIN_URL = /^(?:#|plugin-asset:\/\/assets\/plugin-assets\/|\/plugin-assets\/)/i;
const SAFE_CSS_URL = /^plugin-asset:\/\/assets\/plugin-assets\/|^\/plugin-assets\//i;
const EXT_URL_ATTR = /(?<![\w-])(href|src|action|formaction|poster|srcset|ping|background)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi;
const INLINE_HANDLER = /\son[a-z]+\s*=/i;
const DANGEROUS_TAGS = /<\s*(script|iframe|frame|frameset|object|embed|applet|link|meta|base|form|noscript|template|svg|math)\b/i;
const DANGEROUS_CSS = /(@import\b|expression\s*\(|javascript\s*:|vbscript\s*:|-moz-binding|behavior\s*:)/i;
const CSS_URL = /url\s*\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi;
const CLASS_ATTR = /\bclass\s*=\s*(?:"([^"]*)"|'([^']*)')/gi;

/**
 * Validate a plugin HTML fragment or document against the host contract and
 * sanitizer rules.
 * @param html Markup string to analyze.
 * @param opts Optional file label, iframe flag and starting line offset.
 * @returns Diagnostics sorted in source order.
 */
export function validatePluginHtml(html: string, opts: ValidateOptions = {}): PluginDiagnostic[] {
  const diagnostics: PluginDiagnostic[] = [];
  if (!html) return diagnostics;
  const sink: Sink = {
    diagnostics,
    file: opts.file,
    source: html,
    baseLine: opts.baseLine ?? 1,
  };

  const dangerousTag = DANGEROUS_TAGS.exec(html);
  if (dangerousTag) {
    add(
      sink,
      "error",
      "markup/blocked-tag",
      `Tag <${dangerousTag[1].toLowerCase()}> is stripped by the host sanitizer.`,
      dangerousTag.index,
      "Build UI with the first-party ea-ui-* classes and <button data-eaui-action=\"...\">; plugin scripts belong in ui/plugin.js, not inline markup.",
    );
  }

  const inlineHandler = INLINE_HANDLER.exec(html);
  if (inlineHandler) {
    add(
      sink,
      "error",
      "markup/inline-handler",
      "Inline event handlers (on*=) are stripped by the host sanitizer.",
      inlineHandler.index,
      "Use data-eaui-action=\"<id>\" + data-eaui-payload and handle the click via definePluginUi({ onDom }) (worker) or an iframe click listener.",
    );
  }

  let classMatch: RegExpExecArray | null;
  const classRe = new RegExp(CLASS_ATTR.source, CLASS_ATTR.flags);
  while ((classMatch = classRe.exec(html)) !== null) {
    const tokens = (classMatch[1] ?? classMatch[2] ?? "").split(/\s+/).filter(Boolean);
    for (const token of tokens) {
      if (!token.startsWith("ea-ui-")) continue;
      if (Object.prototype.hasOwnProperty.call(EA_UI_CLASS_MAP, token)) continue;
      const near = nearestName(token, CLASS_ALIASES);
      add(
        sink,
        "error",
        "ui-class/unknown",
        `Unknown ea-ui class '${token}'.`,
        classMatch.index,
        near
          ? `Did you mean '${near}'? Run \`encre-plugin-check\` after editing; valid aliases are exported as EA_UI_CLASS_MAP.`
          : "Valid aliases are exported as EA_UI_CLASS_MAP; run `encre-plugin-check` to list them.",
      );
    }
  }

  let urlMatch: RegExpExecArray | null;
  const urlRe = new RegExp(EXT_URL_ATTR.source, EXT_URL_ATTR.flags);
  while ((urlMatch = urlRe.exec(html)) !== null) {
    const attr = urlMatch[1].toLowerCase();
    const value = (urlMatch[2] ?? urlMatch[3] ?? urlMatch[4] ?? "").trim();
    if (!value || value.startsWith("#")) continue;
    if (attr === "srcset" || attr === "ping") {
      add(
        sink,
        "error",
        "markup/url-attr",
        `Attribute '${attr}' can trigger network requests and is stripped by the host.`,
        urlMatch.index,
        "Reference plugin images through plugin-asset:// (exported by the SDK) or omit the attribute.",
      );
      continue;
    }
    if (!SAFE_PLUGIN_URL.test(value)) {
      add(
        sink,
        "error",
        "markup/external-url",
        `External URL '${value}' in '${attr}' is stripped by the host sanitizer.`,
        urlMatch.index,
        "Only '#' anchors and plugin-asset:// asset URLs are allowed; load remote data in the backend and send it with request()/actions.send().",
      );
    }
  }

  const cssRe = new RegExp(DANGEROUS_CSS.source, DANGEROUS_CSS.flags);
  const dangerousCss = cssRe.exec(html);
  if (dangerousCss) {
    add(
      sink,
      "error",
      "markup/dangerous-css",
      "Plugin CSS may not use @import/expression()/javascript:.",
      dangerousCss.index,
      "Use plain custom properties or classes; remote stylesheets are not allowed in plugin UI.",
    );
  }
  let cssUrlMatch: RegExpExecArray | null;
  const cssUrlRe = new RegExp(CSS_URL.source, CSS_URL.flags);
  while ((cssUrlMatch = cssUrlRe.exec(html)) !== null) {
    const target = (cssUrlMatch[1] ?? cssUrlMatch[2] ?? cssUrlMatch[3] ?? "").trim();
    if (!target || SAFE_CSS_URL.test(target)) continue;
    add(
      sink,
      "error",
      "markup/css-url",
      `CSS url('${target}') points outside the plugin asset root.`,
      cssUrlMatch.index,
      "Bundle images under ui/assets and reference them via plugin-asset://; remote URLs are blocked by the sandbox CSP.",
    );
  }
  return diagnostics;
}

interface LiteralSpan {
  start: number;
  end: number;
  value: string;
}

/** Extract quoted/template literals with unescaped simple escapes. */
function extractLiterals(source: string): LiteralSpan[] {
  const spans: LiteralSpan[] = [];
  let i = 0;
  const n = source.length;
  while (i < n) {
    const ch = source[i];
    if (ch === "/" && source[i + 1] === "/") {
      while (i < n && source[i] !== "\n") i += 1;
      continue;
    }
    if (ch === "/" && source[i + 1] === "*") {
      i += 2;
      while (i < n && !(source[i] === "*" && source[i + 1] === "/")) i += 1;
      i += 2;
      continue;
    }
    if (ch === "'" || ch === '"' || ch === "`") {
      const quote = ch;
      const start = i;
      i += 1;
      let value = "";
      while (i < n && source[i] !== quote) {
        if (source[i] === "\\" && i + 1 < n) {
          value += source[i] + source[i + 1];
          i += 2;
        } else {
          value += source[i];
          i += 1;
        }
      }
      i += 1;
      spans.push({ start, end: i, value });
      continue;
    }
    i += 1;
  }
  return spans;
}

/** Blank out comments and literal contents while preserving offsets. */
function maskCode(source: string): string {
  const chars = source.split("");
  const literals = extractLiterals(source);
  // Blank string/template bodies (keep the quote characters so syntax nearby
  // still reads naturally); code outside literals stays intact.
  for (const lit of literals) {
    for (let k = lit.start + 1; k < lit.end - 1; k += 1) chars[k] = " ";
  }
  // Blank comments (scanning outside strings).
  let i = 0;
  const inLiteral = new Uint8Array(source.length);
  for (const lit of literals) for (let k = lit.start; k < lit.end; k += 1) inLiteral[k] = 1;
  while (i < source.length) {
    if (inLiteral[i]) {
      i += 1;
      continue;
    }
    if (source[i] === "/" && source[i + 1] === "/" && !inLiteral[i]) {
      while (i < source.length && source[i] !== "\n") {
        chars[i] = " ";
        i += 1;
      }
      continue;
    }
    if (source[i] === "/" && source[i + 1] === "*") {
      chars[i] = " ";
      chars[i + 1] = " ";
      i += 2;
      while (i < source.length && !(source[i] === "*" && source[i + 1] === "/")) {
        if (source[i] !== "\n") chars[i] = " ";
        i += 1;
      }
      if (i < source.length) {
        chars[i] = " ";
        if (i + 1 < source.length) chars[i + 1] = " ";
        i += 2;
      }
      continue;
    }
    i += 1;
  }
  return chars.join("");
}

/** Blank comments only (literals kept: `call("name")` needs its argument). */
function stripComments(source: string): string {
  const literals = extractLiterals(source);
  const inLiteral = new Uint8Array(source.length);
  for (const lit of literals) for (let k = lit.start; k < lit.end; k += 1) inLiteral[k] = 1;
  const chars = source.split("");
  let i = 0;
  while (i < source.length) {
    if (inLiteral[i]) {
      i += 1;
      continue;
    }
    if (source[i] === "/" && source[i + 1] === "/") {
      while (i < source.length && source[i] !== "\n") {
        chars[i] = " ";
        i += 1;
      }
      continue;
    }
    if (source[i] === "/" && source[i + 1] === "*") {
      chars[i] = " ";
      chars[i + 1] = " ";
      i += 2;
      while (i < source.length && !(source[i] === "*" && source[i + 1] === "/")) {
        if (source[i] !== "\n") chars[i] = " ";
        i += 1;
      }
      if (i < source.length) {
        chars[i] = " ";
        if (i + 1 < source.length) chars[i + 1] = " ";
        i += 2;
      }
      continue;
    }
    i += 1;
  }
  return chars.join("");
}

const BANNED_PRIMITIVES: ReadonlyArray<{ re: RegExp; code: string; message: string; hint: string }> = [
  {
    re: /\bfetch\s*\(/,
    code: "sandbox/network",
    message: "Direct network access (fetch) is blocked by the plugin sandbox CSP.",
    hint: "Call the backend with actions.send()/request(); use call() for EA-UI helpers. The backend returns the data.",
  },
  {
    re: /\bXMLHttpRequest\b|\bWebSocket\b|\bEventSource\b|\bnavigator\.sendBeacon\b|\bimportScripts\s*\(/,
    code: "sandbox/network",
    message: "Network primitives (XHR/WebSocket/EventSource/sendBeacon/importScripts) are blocked in plugin frontend code.",
    hint: "Route backend work through actions.send()/request(); EA-UI helpers are available via call().",
  },
  {
    re: /\bwindow\.(?:parent|top)\b/,
    code: "sandbox/host-access",
    message: "Plugin code cannot reach the host window (window.parent/window.top).",
    hint: "Use the injected bridge: Encre/actions/request/call in worker modules, window.encre.post in iframe providers.",
  },
  {
    re: /\b(?:localStorage|sessionStorage|indexedDB)\b|\bdocument\.cookie\b/,
    code: "sandbox/storage",
    message: "Browser storage APIs are not available inside the sandboxed plugin runtime.",
    hint: "Persist state in the backend (request()/actions.send()) or context.state.",
  },
  {
    re: /\beval\s*\(|\bnew\s+Function\b/,
    code: "sandbox/eval",
    message: "Dynamic code evaluation (eval/new Function) is flagged in plugin frontend code.",
    hint: "Use SDK helpers (definePluginUi, ui.*) so the build can validate your code statically.",
  },
];

/**
 * Validate a TypeScript/JavaScript plugin frontend source file.
 * @param source Full file text.
 * @param opts File label and iframe-provider flag.
 * @returns Diagnostics sorted by line/column.
 */
export function validatePluginSource(source: string, opts: ValidateOptions = {}): PluginDiagnostic[] {
  const diagnostics: PluginDiagnostic[] = [];
  if (!source) return diagnostics;
  const base = opts.baseLine ?? 1;
  const sink: Sink = { diagnostics, file: opts.file, source, baseLine: base };
  const code = maskCode(source);
  const noComments = stripComments(source);

  for (const banned of BANNED_PRIMITIVES) {
    const match = banned.re.exec(code);
    if (!match) continue;
    add(sink, "error", banned.code, banned.message, match.index, banned.hint);
  }

  // call("...") / eaui.call("...")
  const callRe = /\b(?:call|eaui\.call)\s*\(\s*["']([^"']+)["']/g;
  let callMatch: RegExpExecArray | null;
  while ((callMatch = callRe.exec(noComments)) !== null) {
    const name = callMatch[1];
    if (!RPC_NAMES.includes(name)) {
      const near = nearestName(name, RPC_NAMES);
      add(
        sink,
        "error",
        "rpc/unknown",
        `Unknown EA-UI RPC method '${name}'.`,
        callMatch.index,
        near ? `Did you mean '${near}'?` : "Valid names are exported as EA_UI_RPC_NAMES.",
      );
      continue;
    }
    if (opts.iframe && !IFRAME_RPC.includes(name)) {
      add(
        sink,
        "error",
        "rpc/iframe-blocked",
        `EA-UI method '${name}' is not available to iframe providers.`,
        callMatch.index,
        "Move the work into the plugin backend handler (request()/actions.send()) or use an allowlisted method (EA_UI_IFRAME_RPC_ALLOWLIST).",
      );
    }
  }

  // setSlot("...")
  const slotRe = /\bsetSlot\s*\(\s*["']([^"']+)["']/g;
  let slotMatch: RegExpExecArray | null;
  while ((slotMatch = slotRe.exec(noComments)) !== null) {
    const slot = slotMatch[1];
    if (SLOT_IDS.includes(slot)) continue;
    const near = nearestName(slot, SLOT_IDS);
    add(
      sink,
      "error",
      "slot/unknown",
      `Unknown slot id '${slot}'.`,
      slotMatch.index,
      near ? `Did you mean '${near}'?` : `Valid slots: ${SLOT_IDS.join(", ")}.`,
    );
  }

  // Contribution kind strings written as kind: "..." in ui.* builders.
  const kindRe = /\bkind\s*:\s*["']([^"']+)["']/g;
  let kindMatch: RegExpExecArray | null;
  while ((kindMatch = kindRe.exec(noComments)) !== null) {
    const kind = kindMatch[1];
    const known =
      PLUGIN_CONTRIBUTION_KINDS.includes(kind as (typeof PLUGIN_CONTRIBUTION_KINDS)[number]) ||
      PLUGIN_LOCATION_KINDS.includes(kind as (typeof PLUGIN_LOCATION_KINDS)[number]);
    if (known) continue;
    const near = nearestName(kind, [...PLUGIN_CONTRIBUTION_KINDS, ...PLUGIN_LOCATION_KINDS]);
    add(
      sink,
      "warning",
      "contribution/unknown-kind",
      `Unknown contribution/location kind '${kind}'.`,
      kindMatch.index,
      near ? `Did you mean '${near}'?` : `Valid kinds: ${PLUGIN_CONTRIBUTION_KINDS.join(", ")}.`,
    );
  }

  // Validate markup carried in template/string literals: map fragment
  // diagnostics back into file coordinates.
  for (const lit of extractLiterals(source)) {
    const value = lit.value;
    if (!/<[a-z!/]|class\s*=/i.test(value)) continue;
    if (lit.value.includes("`") && value.includes("${")) {
      // Interpolated template: still scan, but strip `${...}` placeholders so
      // their contents do not look like attributes.
    }
    const cleaned = value.replace(/\$\{[^}]*\}/g, "x");
    const pos = lineColumnAt(source, lit.start + 1);
    const fragmentDiagnostics = validatePluginHtml(cleaned, {
      file: opts.file,
      iframe: opts.iframe,
      baseLine: pos.line + base - 1,
    });
    for (const diag of fragmentDiagnostics) {
      // First-line columns must be offset by the literal's opening position.
      if (diag.line === pos.line + base - 1 && diag.column !== undefined) {
        diag.column += pos.column;
      }
      diagnostics.push(diag);
    }
  }

  diagnostics.sort((a, b) => {
    const la = a.line ?? 0;
    const lb = b.line ?? 0;
    if (la !== lb) return la - lb;
    return (a.column ?? 0) - (b.column ?? 0);
  });
  return diagnostics;
}

/**
 * Validate a contribution object's kind and spec shape.
 * @param contribution Candidate contribution.
 * @returns Diagnostics (empty when valid).
 */
export function validateContribution(contribution: unknown): PluginDiagnostic[] {
  const diagnostics: PluginDiagnostic[] = [];
  if (!contribution || typeof contribution !== "object" || Array.isArray(contribution)) {
    diagnostics.push({ severity: "error", code: "contribution/shape", message: "Contribution must be an object with { kind, spec }.", hint: "Use the ui.* builders exported by the SDK." });
    return diagnostics;
  }
  const value = contribution as { kind?: unknown; spec?: unknown };
  if (typeof value.kind !== "string" || !PLUGIN_CONTRIBUTION_KINDS.includes(value.kind as (typeof PLUGIN_CONTRIBUTION_KINDS)[number])) {
    const near = typeof value.kind === "string" ? nearestName(value.kind, PLUGIN_CONTRIBUTION_KINDS) : "";
    diagnostics.push({
      severity: "error",
      code: "contribution/kind",
      message: `Unknown contribution kind '${String(value.kind)}'.`,
      hint: near ? `Did you mean '${near}'?` : `Valid kinds: ${PLUGIN_CONTRIBUTION_KINDS.join(", ")}.`,
    });
  }
  if (!value.spec || typeof value.spec !== "object" || Array.isArray(value.spec)) {
    diagnostics.push({ severity: "error", code: "contribution/spec", message: "Contribution spec must be an object.", hint: "Use ui.theme(), ui.settingsSection(), ui.contextMenu(), ui.searchMode(), ui.override() or ui.jsModule()." });
  } else if (value.kind === "theme" && typeof (value.spec as { css?: unknown }).css !== "string") {
    diagnostics.push({ severity: "error", code: "contribution/theme", message: "Theme contribution needs a `css` string.", hint: "Use ui.theme(\"--accent: #7c9aff;\")." });
  } else if (value.kind === "ui_override" && (!(value.spec as { slot?: unknown }).slot || !(value.spec as { template?: unknown }).template)) {
    diagnostics.push({ severity: "error", code: "contribution/override", message: "ui_override needs both `slot` and `template`.", hint: "Use ui.override({ slot: \"assist.board\", template })." });
  }
  return diagnostics;
}

/** Render diagnostics as a human-readable report grouped by file. */
export function formatDiagnostics(diagnostics: PluginDiagnostic[], rootDir?: string): string {
  if (!diagnostics.length) return "No issues found.";
  const lines: string[] = [];
  let currentFile = "";
  for (const diag of diagnostics) {
    const file = diag.file ? diag.file.replace(rootDir ? new RegExp(`^${rootDir.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}[/\\\\]?`) : /^$/, "") : "";
    if (file !== currentFile) {
      if (lines.length) lines.push("");
      currentFile = file;
      if (file) lines.push(file);
    }
    const loc = diag.line ? `  ${diag.line}:${diag.column ?? 1}  ` : "  ";
    lines.push(`${loc}${diag.severity}  ${diag.message} [${diag.code}]`);
    if (diag.hint) lines.push(`           hint: ${diag.hint}`);
  }
  const errors = diagnostics.filter((d) => d.severity === "error").length;
  const warnings = diagnostics.length - errors;
  lines.push("", `${errors} error(s), ${warnings} warning(s)`);
  return lines.join("\n");
}
