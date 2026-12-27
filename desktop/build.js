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
 * Encre Agent Desktop build script.
 *
 * Uses esbuild to bundle the three entry points (main process, preload script
 * and React renderer) into the `dist`/`renderer` output folders, then copies
 * third-party assets (Monaco editor, xterm.css) and generates the tray icon.
 * Run with `node desktop/build.js` (or the package.json build script).
 */

const esbuild = require("esbuild");
const path = require("path");
const fs = require("fs");

// Absolute path of this script's directory (the desktop package root).
const desktop = __dirname;

// ---------------------------------------------------------------------------
// Sync the Rust native extension into the Python source tree.
//
// `npm start` runs the unpackaged app whose backend is the in-repo Python
// source (`python -m encre_agent.server.app`); that backend imports the compiled
// Rust extension from harness/encre/_native.<pyd|so>.  Copy the freshest
// cargo release artifact over BEFORE the frontend build so a dev run can
// never start with a stale (or missing) native module -- the extension is a
// mandatory runtime component (all permission decisions live in Rust).  When
// no release artifact exists yet, build it with cargo first.
// ---------------------------------------------------------------------------
const repoRoot = path.resolve(desktop, "..");

// ---------------------------------------------------------------------------
// Mode icon contract (hard gate).
//
// The goal/spec glyphs are defined in THREE places that must stay in sync:
// the renderer's builtin table, the Python builtin table shipped to the
// renderer, and normalizeServerCommand (which preserves the server-provided
// icon instead of substituting its own).  The glyph geometry for both names
// is drawn in-house in renderer/src/ui/primitives.ts (`CUSTOM_ICON_SVGS`).
// A build with any of those out of sync fails loudly instead of shipping a
// regression.
// ---------------------------------------------------------------------------
function assertModeIconContract() {
  const expected = { goal: "mode-goal", spec: "mode-plan" };
  const tsPath = path.join(desktop, "renderer", "src", "ui", "slash-commands.ts");
  const modesPath = path.join(desktop, "renderer", "src", "ui", "session-modes.ts");
  const modesPyPath = path.join(repoRoot, "harness", "encre", "session_modes.py");
  const pyPath = path.join(repoRoot, "harness", "encre", "slash_commands.py");
  const cssEntry = path.join(desktop, "renderer", "styles.css");
  const cssDir = path.join(desktop, "renderer", "styles");
  const ts = fs.readFileSync(tsPath, "utf8");
  const modesTs = fs.readFileSync(modesPath, "utf8");
  const py = fs.readFileSync(pyPath, "utf8");
  const modesPy = fs.readFileSync(modesPyPath, "utf8");
  const entryCss = fs.readFileSync(cssEntry, "utf8");
  const partials = fs
    .readdirSync(cssDir)
    .filter((name) => name.endsWith(".css"))
    .sort();
  const imported = [...entryCss.matchAll(/@import\s+"styles\/([^"]+\.css)";/g)].map(
    (match) => match[1],
  );
  if (
    imported.length !== partials.length ||
    imported.some((name, index) => name !== partials[index])
  ) {
    throw new Error(
      "[styles] renderer/styles.css must import every renderer/styles/*.css exactly once, " +
        `in lexical order.\nimports: ${imported.join(", ")}\nfiles: ${partials.join(", ")}`,
    );
  }
  const css = [
    entryCss,
    ...partials.map((name) => fs.readFileSync(path.join(cssDir, name), "utf8")),
  ].join("\n");

  for (const [id, icon] of Object.entries(expected)) {
    const modeBlock = new RegExp(`SessionModeDef\\(\\s*name="${id}"[\\s\\S]*?icon\\s*[=:]\\s*"([^"]+)"`).exec(modesPy);
    if (!modeBlock || modeBlock[1] !== icon) {
      throw new Error(
        `[icon-contract] backend session mode "${id}" icon must be "${icon}", got "${modeBlock ? modeBlock[1] : "<missing>"}"`,
      );
    }
  }
  if (/const\s+BUILTIN_SLASH_COMMANDS/.test(ts) || !/applyUnifiedCommands/.test(ts)) {
    throw new Error(
      "[icon-contract] renderer slash-commands.ts must consume the backend unified catalogue, not a local builtin table",
    );
  }
  if (/sessionMode/.test(ts)) {
    throw new Error(
      "[icon-contract] renderer slash-commands.ts must not carry session-mode entries (Goal/Spec live in session-modes.ts)",
    );
  }
  if (!/applySessionModes/.test(modesTs) || !/parseSessionModeInput/.test(modesTs)) {
    throw new Error(
      "[icon-contract] renderer session-modes.ts must own the session-mode catalogue and slash triggers",
    );
  }
  const primitives = fs.readFileSync(
    path.join(desktop, "renderer", "src", "ui", "primitives.ts"),
    "utf8",
  );
  for (const icon of Object.values(expected)) {
    if (!primitives.includes(`"${icon}":`)) {
      throw new Error(
        `[icon-contract] renderer ui/primitives.ts is missing the in-house glyph "${icon}" (CUSTOM_ICON_SVGS)`,
      );
    }
  }

  const normalize = /function normalizeServerCommand[\s\S]*?\n\}/.exec(ts);
  if (!normalize || !/icon:\s*s\.icon\s*\|\|\s*"wand-2"/.test(normalize[0])) {
    throw new Error(
      "[icon-contract] normalizeServerCommand must preserve the server icon (`icon: s.icon || \"wand-2\"`); a hardcoded icon silently overwrites goal/spec",
    );
  }
  if (/data-input-mode="plan"|data-mode="plan"/.test(css)) {
    throw new Error("[icon-contract] main styles still key a mode accent to the deleted plan mode");
  }
  if (!/--mode-accent:\s*var\(--accent\)/.test(css)) {
    throw new Error("[icon-contract] mode accents must follow the theme accent token");
  }
  if (!/_RESERVED_COMMAND_NAMES/.test(py) || !/is_builtin_command_name/.test(py)) {
    throw new Error("[icon-contract] built-in command names must stay reserved against user overrides");
  }
  console.log("mode icon contract: ok");
}
assertModeIconContract();
const nativeReleaseDir = path.join(repoRoot, "native", "target", "release");
const harnessPkg = path.join(repoRoot, "harness", "encre");
const isWin = process.platform === "win32";
const nativeExt = isWin ? ".pyd" : ".so";
const artifactExts = [".dll", ".pyd", ".so", ".dylib"];

function findNativeArtifact() {
  if (!fs.existsSync(nativeReleaseDir)) return null;
  for (const name of fs.readdirSync(nativeReleaseDir)) {
    // Skip auxiliary files (.d/.exp/.lib/.pdb); accept the cdylib itself.
    // Cargo prefixes Unix cdylib output with "lib" (lib_native.so /
    // lib_native.dylib) but leaves Windows bare (_native.dll).
    if (!name.toLowerCase().includes("native")) continue;
    if (!artifactExts.includes(path.extname(name).toLowerCase())) continue;
    const stem = path.basename(name, path.extname(name));
    if (stem === "_native" || stem === "lib_native") {
      return path.join(nativeReleaseDir, name);
    }
  }
  return null;
}

let nativeArtifact = findNativeArtifact();

// A release artifact that predates the Rust sources is stale: `cargo build`
// was skipped on an earlier run, so a newly added PyO3 symbol is missing even
// though the file exists.  Rebuild whenever any `.rs`/`.toml`/`Cargo.lock`
// under `native/` is newer than the artifact.
function newestRustSourceMtime(root) {
  let newest = 0;
  const stack = [root];
  while (stack.length > 0) {
    const current = stack.pop();
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      if (entry.name === "target" || entry.name === "node_modules") continue;
      const full = path.join(current, entry.name);
      if (entry.isDirectory()) {
        stack.push(full);
      } else if (/\.(rs|toml)$/.test(entry.name) || entry.name === "Cargo.lock") {
        newest = Math.max(newest, fs.statSync(full).mtimeMs);
      }
    }
  }
  return newest;
}

const rustSourceMtime = newestRustSourceMtime(path.join(repoRoot, "native"));
const artifactMtime = nativeArtifact ? fs.statSync(nativeArtifact).mtimeMs : 0;
if (nativeArtifact && artifactMtime < rustSourceMtime) {
  // Stale but present.  `python build.py` is the single compilation point, so
  // the desktop build refuses to compile Rust on its own side rather than
  // risking two different permission engines; it warns and stages what exists.
  console.warn(
    "native: release artifact is older than the Rust sources. Run `python build.py` " +
    "to rebuild it; staging the existing artifact for now."
  );
}

if (!nativeArtifact) {
  // `python build.py` is the single compilation point for the native module;
  // the desktop build only stages the artifact it produced.  Compiling here as
  // well meant two independent cargo invocations with different flags, which is
  // exactly how a desktop build ends up shipping a different permission engine
  // than the Python build.
  console.error(
    "FATAL: no native release artifact found. Run `python build.py` (or " +
    "`cargo build --release -p encre-py` in native/) first; the desktop build " +
    "deliberately does not compile Rust itself so there is one build owner."
  );
  process.exit(1);
}
const nativeDst = path.join(harnessPkg, `_native${nativeExt}`);
// SKIP_NATIVE_SYNC=1 bypasses the copy entirely (for frontend-only rebuilds).
// A locked destination that ALREADY exists is also non-fatal: the running
// instance holds the .pyd, but a previously-synced copy is still valid, so we
// warn and continue to the frontend bundle instead of aborting the whole build.
if (process.env.SKIP_NATIVE_SYNC) {
  console.log("native: SKIP_NATIVE_SYNC set -> skipping native extension sync");
} else {
  try {
    // Replace atomically.  A running backend (npm start) may have the current
    // native module mapped, and truncating it in place would corrupt those
    // pages and crash that process at exit.  rename() swaps the inode instead,
    // so an already-mapped copy stays valid.
    const staging = `${nativeDst}.staging-${process.pid}`;
    fs.copyFileSync(nativeArtifact, staging);
    try {
      fs.renameSync(staging, nativeDst);
    } catch (renameErr) {
      fs.rmSync(staging, { force: true });
      throw renameErr;
    }
    console.log(
      `native: synced ${path.basename(nativeArtifact)} -> harness/encre/_native${nativeExt}`
    );
    // Drop stale ABI-tagged copies (e.g. _native.cp314-win_amd64.pyd) left by
    // an older build_ext: Python loads those before the generic _native.pyd/.so.
    // A running process may still hold one, so deletion is best-effort.
    for (const name of fs.readdirSync(harnessPkg)) {
      if (!name.startsWith("_native.") || name === path.basename(nativeDst)) continue;
      if (name.endsWith(".pyi") || name.endsWith(".py") || name.endsWith(".json")) continue;
      const stale = path.join(harnessPkg, name);
      try {
        fs.rmSync(stale, { force: true });
        console.log(`native: removed stale shadow copy ${name}`);
      } catch (staleErr) {
        console.warn(
          `native: stale shadow copy ${name} could not be removed (${staleErr.message}); ` +
          "close any running Encre instance and re-run the build so it cannot shadow _native" + nativeExt
        );
      }
    }
  } catch (err) {
    if (fs.existsSync(nativeDst)) {
      console.warn(
        `native: could not sync (${err.message}) but ${path.basename(nativeDst)} ` +
        "already exists — a running Encre instance likely holds it. " +
        "Continuing with the frontend build; the existing native module stays in place."
      );
    } else {
      console.error(
        `FATAL: could not sync native extension (${err.message}) and no existing ` +
        `${path.basename(nativeDst)} is present. Close any running Encre instance, then retry.`
      );
      process.exit(1);
    }
  }
}

// Locale filter passed from build.py via LOCALES env var (comma-separated).
// When empty or unset, all locales are included.
const localeEnv = process.env.LOCALES || "";
const buildLocales = localeEnv
  ? localeEnv.split(",").map((s) => s.trim()).filter(Boolean)
  : ["zh", "en", "zh-Hant", "ja", "ko", "de", "es", "pt", "tr", "ar", "he"];

// Bundle the Electron main process (keeps electron/node-pty external).
// Main process
esbuild.buildSync({
  entryPoints: [path.join(desktop, "main.ts")],
  bundle: true,
  platform: "node",
  target: "node20",
  outfile: path.join(desktop, "dist", "main.js"),
  external: ["electron", "node-pty", "ws"],
});

// Bundle the preload script (electron stays external for security).
// Preload
esbuild.buildSync({
  entryPoints: [path.join(desktop, "preload.ts")],
  bundle: true,
  platform: "node",
  target: "node20",
  outfile: path.join(desktop, "dist", "preload.js"),
  external: ["electron"],
});

// Bundle the React renderer (browser target, automatic JSX runtime).
// - format "esm" + splitting: dynamic import() of heavy on-demand libraries
//   (xlsx/mammoth/pptx/xterm/chart.js, plus the lazy locale tables and the
//   Material file-icon set) is split into separate chunk files that are only
//   fetched when the feature is first used.
// - minify: shrinks the entry bundle by ~55% (6.7MB -> ~3MB before
//   splitting; much smaller after heavy libs move to lazy chunks).
// - define:BUILD_LOCALES — compile-time locale list; only matched locales
//   are kept in the bundle via tree-shaking.
// esbuild only ever *adds* hashed chunk files, so stale chunks from earlier
// builds accumulate in the output directory. Clear it first so the renderer
// only ships chunks the current entry actually references.
const chunksDir = path.join(desktop, "renderer", "chunks");
if (fs.existsSync(chunksDir)) {
  fs.rmSync(chunksDir, { recursive: true, force: true });
  console.log("chunks/ cleared.");
}
const rendererResult = esbuild.buildSync({
  entryPoints: [path.join(desktop, "renderer", "src", "app.ts")],
  bundle: true,
  platform: "browser",
  target: "es2022",
  outdir: path.join(desktop, "renderer"),
  entryNames: "bundle",
  chunkNames: "chunks/[name]-[hash]",
  jsx: "automatic",
  jsxImportSource: "react",
  format: "esm",
  splitting: true,
  minify: true,
  legalComments: "inline",
  metafile: true,
  define: {
    BUILD_LOCALES_LIST: JSON.stringify(buildLocales),
  },
});

// Inject <link rel="modulepreload"> tags for the entry bundle and every chunk
// it STATICALLY imports (metafile "import-statement" kind only -- lazy
// dynamic-import chunks must not be preloaded). This overlaps the bundle's
// disk reads / antivirus scans with the stylesheet/lucide work in <head>
// instead of queueing behind the full DOM parse. Idempotent: the tag block is
// rebuilt between the modulepreload:start/end markers on every build.
const MARK_START = "<!--modulepreload:start-->";
const MARK_END = "<!--modulepreload:end-->";
try {
  const indexHtmlPath = path.join(desktop, "renderer", "index.html");
  const outputs = (rendererResult.metafile && rendererResult.metafile.outputs) || {};
  const entry = Object.values(outputs).find(
    (o) => o.entryPoint && o.entryPoint.replace(/\\/g, "/").endsWith("renderer/src/app.ts")
  );
  if (!entry) {
    console.warn("modulepreload: entry output not found in metafile; skipped.");
  } else {
    const hrefs = ["bundle.js"];
    for (const imp of entry.imports || []) {
      if (imp.kind !== "import-statement") continue;
      const p = String(imp.path).replace(/\\/g, "/");
      if (!p.endsWith(".js")) continue;
      if (p.includes("/chunks/")) hrefs.push("chunks/" + path.basename(p));
    }
    const block = hrefs.map((h) => `  <link rel="modulepreload" href="${h}" />`).join("\n");
    let html = fs.readFileSync(indexHtmlPath, "utf8");
    const s = html.indexOf(MARK_START);
    const e = html.indexOf(MARK_END);
    if (s !== -1 && e !== -1 && s < e) {
      html = html.slice(0, s + MARK_START.length) + "\n" + block + "\n  " + html.slice(e);
      fs.writeFileSync(indexHtmlPath, html);
      console.log(`modulepreload: injected ${hrefs.length} tag(s).`);
    } else {
      console.warn("modulepreload: markers missing in renderer/index.html; skipped.");
    }
  }
} catch (err) {
  console.warn("modulepreload: injection failed:", err && err.message);
}

// Copy xterm CSS
const xtermCssSrc = path.join(desktop, "node_modules", "@xterm", "xterm", "css", "xterm.css");
const xtermCssDst = path.join(desktop, "renderer", "xterm.css");
if (fs.existsSync(xtermCssSrc)) {
  fs.copyFileSync(xtermCssSrc, xtermCssDst);
  console.log("xterm.css copied.");
}

// Copy codicon CSS + fonts
const codiconCss = path.join(desktop, "node_modules", "@vscode", "codicons", "dist", "codicon.css");
const codiconCssDst = path.join(desktop, "renderer", "codicon.css");
if (fs.existsSync(codiconCss)) {
  fs.copyFileSync(codiconCss, codiconCssDst);
  console.log("codicon.css copied.");
}
const codiconFont = path.join(desktop, "node_modules", "@vscode", "codicons", "dist", "codicon.ttf");
const codiconFontDst = path.join(desktop, "renderer", "codicon.ttf");
if (fs.existsSync(codiconFont)) {
  fs.copyFileSync(codiconFont, codiconFontDst);
  console.log("codicon.ttf copied.");
}

// Copy KaTeX CSS + woff2 fonts. The stylesheet's `url(fonts/…)` is rewritten to
// `katex-fonts/` because `renderer/fonts/**` is excluded from the packaged app
// (dead devicon files live there). Only woff2 is shipped: Chromium always picks
// the woff2 source, and the woff/ttf fallbacks would add ~700 KB for nothing.
const katexCssSrc = path.join(desktop, "node_modules", "katex", "dist", "katex.min.css");
const katexCssDst = path.join(desktop, "renderer", "katex.css");
if (fs.existsSync(katexCssSrc)) {
  const css = fs.readFileSync(katexCssSrc, "utf8").replace(/url\(fonts\//g, "url(katex-fonts/");
  fs.writeFileSync(katexCssDst, css);
  console.log("katex.css copied.");
}
const katexFontsSrc = path.join(desktop, "node_modules", "katex", "dist", "fonts");
const katexFontsDst = path.join(desktop, "renderer", "katex-fonts");
if (fs.existsSync(katexFontsSrc)) {
  fs.rmSync(katexFontsDst, { recursive: true, force: true });
  fs.mkdirSync(katexFontsDst, { recursive: true });
  let n = 0;
  for (const f of fs.readdirSync(katexFontsSrc)) {
    if (!f.endsWith(".woff2")) continue;
    fs.copyFileSync(path.join(katexFontsSrc, f), path.join(katexFontsDst, f));
    n++;
  }
  console.log(`katex fonts copied (${n} woff2).`);
}

// Copy Monaco Editor
const monacoVs = path.join(desktop, "node_modules", "monaco-editor", "min", "vs");
const monacoVsDst = path.join(desktop, "renderer", "monaco", "vs");
if (fs.existsSync(monacoVs)) {
  copyRecursive(monacoVs, monacoVsDst);
  console.log("monaco editor copied.");
}

/**
 * Recursively copies a directory tree from `src` to `dst`.
 * @param {string} src - Source directory.
 * @param {string} dst - Destination directory (created if missing).
 */
function copyRecursive(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  const entries = fs.readdirSync(src, { withFileTypes: true });
  for (const entry of entries) {
    const srcPath = path.join(src, entry.name);
    const dstPath = path.join(dst, entry.name);
    if (entry.isDirectory()) {
      copyRecursive(srcPath, dstPath);
    } else {
      fs.copyFileSync(srcPath, dstPath);
    }
  }
}

// Generate tray icon
require("./scripts/gen_icon.js");

// ---------------------------------------------------------------------------
// Developer-run taskbar icon.
//
// An unpackaged run launches electron.exe, and Windows paints the taskbar
// button from the executable's EMBEDDED icon -- BrowserWindow.icon and
// win.setIcon() only reach the window frame / Alt+Tab, so a dev build showed
// Electron's atom logo on the taskbar no matter what the app set at runtime.
// Rewrite the embedded icon once so `npm start` matches the branded experience
// a packaged build gets from electron-builder (`win.icon`).
//
// Idempotent: the resource directory is compared before rcedit runs, and every
// failure is a warning -- a dev launch must never be blocked by cosmetics. A
// fresh `npm install` restores Electron's own binary, and the next build
// re-applies the icon.
// ---------------------------------------------------------------------------
function ensureDevExeIcon() {
  if (!isWin) return;
  const electronExe = path.join(desktop, "node_modules", "electron", "dist", "electron.exe");
  const iconPath = path.join(desktop, "renderer", "assets", "Encre.ico");
  if (!fs.existsSync(electronExe) || !fs.existsSync(iconPath)) return;

  // Marker written beside the exe by a previous successful patch. Comparing
  // the icon asset's size+mtime catches both "never patched" (no marker) and
  // "asset changed since patching" (marker mismatch).
  const markerPath = electronExe + ".encre-icon";
  const stamp = (() => {
    const st = fs.statSync(iconPath);
    return `${st.size}:${Math.round(st.mtimeMs)}`;
  })();
  try {
    if (fs.readFileSync(markerPath, "utf8").trim() === stamp) return;
  } catch { /* no marker -> patch below */ }

  // electron-winstaller vendors rcedit; fall back to a PATH copy.
  const rceditCandidates = [
    path.join(desktop, "node_modules", "electron-winstaller", "vendor", "rcedit.exe"),
    "rcedit",
  ];
  const rcedit = rceditCandidates.find(
    (p) => p === "rcedit" || fs.existsSync(p)
  );
  if (!rcedit) {
    console.warn("exe-icon: rcedit unavailable; taskbar will show Electron's icon in dev runs.");
    return;
  }
  try {
    // A running instance holds a lock on electron.exe; the shell would then
    // show the old icon until the next build. Warn instead of failing.
    require("child_process").execFileSync(rcedit, [electronExe, "--set-icon", iconPath], {
      stdio: "pipe",
      timeout: 60000,
    });
    fs.writeFileSync(markerPath, stamp);
    console.log("exe-icon: embedded renderer/assets/Encre.ico into electron.exe.");
  } catch (err) {
    console.warn(
      `exe-icon: could not patch electron.exe (${err && err.message}). ` +
      "Close any running Encre instance and rebuild to fix the dev taskbar icon."
    );
  }
}

ensureDevExeIcon();

console.log("Build complete.");
