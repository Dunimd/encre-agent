#!/usr/bin/env node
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
 * Compile-time checker for Encre plugin frontends (`encre-plugin-check`).
 *
 * Usage:
 *   encre-plugin-check [plugin-dir] [--iframe] [--json] [--no-tsc] [--list]
 *
 * It scans `ui/src` (and any `ui/*.html`) against the host UI contract and
 * the sandbox rules, runs the plugin's TypeScript project when a tsconfig is
 * present, and prints actionable diagnostics with file:line:column plus a
 * hint for every problem. Exit code 1 means at least one error — wire this
 * before bundling/packaging so broken plugins never produce a wheel.
 */

import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, extname, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));

function parseArgs(argv) {
  const opts = { root: process.cwd(), iframe: false, json: false, tsc: true, list: false };
  for (const arg of argv) {
    if (arg === "--iframe") opts.iframe = true;
    else if (arg === "--json") opts.json = true;
    else if (arg === "--no-tsc") opts.tsc = false;
    else if (arg === "--list") opts.list = true;
    else if (arg === "-h" || arg === "--help") opts.help = true;
    else if (!arg.startsWith("-")) opts.root = resolve(arg);
  }
  return opts;
}

const opts = parseArgs(process.argv.slice(2));
if (opts.help) {
  console.log(
    [
      "Usage: encre-plugin-check [plugin-dir] [options]",
      "",
      "  --iframe    treat sources as iframe-provider code (applies iframe RPC allowlist)",
      "  --json      machine-readable diagnostics",
      "  --no-tsc    skip the TypeScript compiler pass",
      "  --list      print the valid classes / RPCs / slots and exit",
      "",
      "Checks: unknown ea-ui-* classes, unknown or iframe-blocked EA-UI RPCs, unknown",
      "slots, markup the sanitizer would strip, and direct network/host/storage APIs",
      "the plugin sandbox blocks. Wire it before `encre-plugin build`.",
    ].join("\n"),
  );
  process.exit(0);
}

const sdkDir = existsSync(resolve(here, "validate.js")) ? here : resolve(here, "dist");
const validatePath = resolve(sdkDir, "validate.js");
if (!existsSync(validatePath)) {
  console.error(
    "encre-plugin-check: SDK validator not built.\n" +
      "  hint: run `node sdk/build.mjs` in the Encre repository first.",
  );
  process.exit(2);
}
const contractPath = resolve(sdkDir, "index.js");
const validator = await import(pathToFileURL(validatePath).href);
const sdk = await import(pathToFileURL(contractPath).href);

if (opts.list) {
  console.log("ea-ui classes :", Object.keys(sdk.EA_UI_CLASS_MAP).join(", "));
  console.log("EA-UI RPCs    :", sdk.EA_UI_RPC_NAMES.join(", "));
  console.log("iframe RPCs   :", sdk.EA_UI_IFRAME_RPC_ALLOWLIST.join(", "));
  console.log("slots         :", Object.values(sdk.PLUGIN_SLOTS).join(", "));
  console.log("contributions :", sdk.PLUGIN_CONTRIBUTION_KINDS.join(", "));
  process.exit(0);
}

const SOURCE_EXTS = new Set([".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"]);
const HTML_EXTS = new Set([".html", ".htm"]);
const SKIP_DIRS = new Set(["node_modules", "vendor", "dist", ".git", "__pycache__"]);

function walk(dir, out) {
  if (!existsSync(dir)) return;
  for (const entry of readdirSync(dir)) {
    const full = resolve(dir, entry);
    let stat;
    try {
      stat = statSync(full);
    } catch {
      continue;
    }
    if (stat.isDirectory()) {
      if (!SKIP_DIRS.has(entry)) walk(full, out);
    } else if (SOURCE_EXTS.has(extname(entry)) || HTML_EXTS.has(extname(entry))) {
      out.push(full);
    }
  }
}

function collectFiles(root) {
  const files = [];
  walk(resolve(root, "ui", "src"), files);
  const uiDir = resolve(root, "ui");
  if (existsSync(uiDir)) {
    for (const entry of readdirSync(uiDir)) {
      const full = resolve(uiDir, entry);
      try {
        if (statSync(full).isFile() && HTML_EXTS.has(extname(entry))) files.push(full);
      } catch {
        // ignore unreadable entries
      }
    }
  }
  return files;
}

function findTsc(root) {
  const candidates = [
    process.env.ENCRE_TSC,
    resolve(root, "node_modules", "typescript", "bin", "tsc"),
    resolve(root, "ui", "node_modules", "typescript", "bin", "tsc"),
    resolve(here, "..", "desktop", "node_modules", "typescript", "bin", "tsc"),
    resolve(here, "..", "..", "desktop", "node_modules", "typescript", "bin", "tsc"),
    resolve(here, "node_modules", "typescript", "bin", "tsc"),
  ].filter(Boolean);
  return candidates.find((candidate) => existsSync(candidate)) || null;
}

function runTsc(root, diagnostics) {
  if (!opts.tsc) return;
  const tsconfig = [
    resolve(root, "ui", "tsconfig.json"),
    resolve(root, "tsconfig.json"),
  ].find((candidate) => existsSync(candidate));
  if (!tsconfig) {
    diagnostics.push({
      severity: "warning",
      code: "tsc/missing-config",
      message: "No tsconfig.json found; TypeScript compile-time checks were skipped.",
      hint: "Add ui/tsconfig.json with strict: true and lib DOM/ES2020 so tsc validates your plugin UI before bundling.",
      file: "tsconfig.json",
    });
    return;
  }
  const tsc = findTsc(root);
  if (!tsc) {
    diagnostics.push({
      severity: "warning",
      code: "tsc/missing-compiler",
      message: "TypeScript compiler not found; skipped the type-check pass.",
      hint: "Install typescript locally (npm i -D typescript) or run inside the Encre repository where desktop/node_modules has it.",
      file: relative(root, tsconfig),
    });
    return;
  }
  const result = spawnSync(
    process.execPath,
    [tsc, "--noEmit", "--pretty", "false", "-p", tsconfig],
    { cwd: root, encoding: "utf8", timeout: 120000 },
  );
  const output = `${result.stdout || ""}\n${result.stderr || ""}`;
  const lineRe = /^(.+?)\((\d+),(\d+)\):\s*(error|warning)\s+(TS\d+):\s*(.+)$/gm;
  let match;
  while ((match = lineRe.exec(output)) !== null) {
    diagnostics.push({
      severity: match[4] === "error" ? "error" : "warning",
      code: `tsc/${match[5]}`,
      message: match[6].trim(),
      hint: "Fix the TypeScript error; the SDK exports the exact contract types (EaUiRpcName, EaUiIframeRpcName, PluginSlotId, PluginContribution).",
      file: match[1],
      line: Number(match[2]),
      column: Number(match[3]),
    });
  }
  if (result.error && result.error.code !== "ETIMEDOUT") {
    diagnostics.push({
      severity: "warning",
      code: "tsc/failed",
      message: `TypeScript compiler failed to run: ${result.error.message}`,
      hint: "Run tsc manually with the same tsconfig to see full output.",
      file: relative(root, tsconfig),
    });
  }
}

const files = collectFiles(opts.root);
const diagnostics = [];
for (const file of files) {
  let text;
  try {
    text = readFileSync(file, "utf8");
  } catch (err) {
    diagnostics.push({
      severity: "error",
      code: "io/read",
      message: `Cannot read file: ${err.message}`,
      file: relative(opts.root, file),
    });
    continue;
  }
  const rel = relative(opts.root, file);
  if (HTML_EXTS.has(extname(file))) {
    diagnostics.push(...validator.validatePluginHtml(text, { file: rel, iframe: opts.iframe }));
  } else {
    diagnostics.push(...validator.validatePluginSource(text, { file: rel, iframe: opts.iframe }));
  }
}
runTsc(opts.root, diagnostics);

diagnostics.sort((a, b) => {
  if ((a.file || "") !== (b.file || "")) return (a.file || "").localeCompare(b.file || "");
  if ((a.line || 0) !== (b.line || 0)) return (a.line || 0) - (b.line || 0);
  return (a.column || 0) - (b.column || 0);
});

const errors = diagnostics.filter((d) => d.severity === "error").length;
const warnings = diagnostics.length - errors;
if (opts.json) {
  console.log(JSON.stringify({ ok: errors === 0, files: files.length, errors, warnings, diagnostics }, null, 2));
} else {
  console.log(`encre-plugin-check: ${files.length} file(s) scanned${opts.iframe ? " (iframe provider)" : ""}`);
  if (diagnostics.length === 0) {
    console.log("No issues found.");
  } else {
    console.log(validator.formatDiagnostics(diagnostics, opts.root));
  }
}
process.exit(errors === 0 ? 0 : 1);
