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
 * Monaco code editor integration.
 *
 * Loads the Monaco editor bundle lazily (on first file open), maps file
 * extensions to Monaco language ids, and defines the app's light/dark themes
 * from the current skin tokens so the editor blends into the panel. Keeps a
 * registry of live editors so theme/skin changes re-apply to all of them.
 */

let monacoReady: Promise<typeof monaco.editor> | null = null;
let monacoEditor: typeof monaco.editor | null = null;
let monacoReject: ((err: Error) => void) | null = null;
let loaderError: Error | null = null;
const editors = new Set<any>();
let themesDefined = false;

/** Reused 1×1 canvas used to normalise a computed CSS colour to hex. */
let colorProbe: CanvasRenderingContext2D | null = null;

/**
 * Reads an app theme custom property and converts it to a #RRGGBB / #RRGGBBAA
 * string.  Monaco parses theme colours with Color.fromHex, so `var(...)`,
 * `rgb()`, `hsl()` or `color-mix()` values would be dropped; the canvas probe
 * resolves whatever the skin currently computes into plain hex.  An invalid
 * value leaves the previously assigned fillStyle in place, which is why the
 * fallback is assigned first.
 */
function appThemeColor(token: string, fallback: string): string {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(token).trim();
  if (raw === "") return fallback;
  if (/^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$/.test(raw)) return raw.toUpperCase();
  if (!colorProbe) {
    const canvas = document.createElement("canvas");
    canvas.width = 1;
    canvas.height = 1;
    colorProbe = canvas.getContext("2d", { willReadFrequently: true });
  }
  if (!colorProbe) return fallback;
  colorProbe.fillStyle = fallback;
  colorProbe.fillStyle = raw;
  colorProbe.clearRect(0, 0, 1, 1);
  colorProbe.fillRect(0, 0, 1, 1);
  const data = colorProbe.getImageData(0, 0, 1, 1).data;
  const hex = (n: number | undefined): string => (n ?? 0).toString(16).padStart(2, "0").toUpperCase();
  const rgb = `#${hex(data[0])}${hex(data[1])}${hex(data[2])}`;
  const alpha = data[3] ?? 255;
  return alpha === 255 ? rgb : `${rgb}${hex(alpha)}`;
}

function defineEncreThemes() {
  if (themesDefined || !monacoEditor) return;
  themesDefined = true;

  // Theme colours must be #RRGGBB / #RRGGBBAA: Monaco parses them with
  // Color.fromHex, and an `rgba()` string is dropped, leaving the editor on a
  // default palette instead of the one defined here.
  const isDark = document.documentElement.getAttribute("data-theme") !== "light";

  // Selection surfaces follow the active skin (--selection-bg for the main
  // selection, --accent-light for the inactive/highlight washes), resolved to
  // hex by the same probe as the editor background below. A hardcoded colour
  // here would keep a stale mint green on every skin.
  const selectionColors = {
    "editor.selectionBackground": appThemeColor("--selection-bg", isDark ? "#B4B4B433" : "#64646429"),
    "editor.inactiveSelectionBackground": appThemeColor("--accent-light", isDark ? "#B4B4B424" : "#6464641A"),
    "editor.selectionHighlightBackground": appThemeColor("--accent-light", isDark ? "#B4B4B424" : "#6464641A"),
  };

  // Scrollbar thumbs sized to the app-wide 4px bar (see editorViewOptions):
  // subtle --border-like at rest, --text-muted-strength on hover/active.
  // The sticky-scroll separator and the unicode-ambiguity boxes are pinned to
  // transparent: the panel already has its own edge, and full-width CJK
  // punctuation in these files is ordinary text, not a warning.
  const chromeColors = {
    "scrollbar.shadow": "#00000000",
    "editorStickyScroll.border": "#00000000",
    "editorStickyScroll.shadow": "#00000000",
    "editorUnicodeHighlight.border": "#00000000",
    "editorUnicodeHighlight.background": "#00000000",
  };

  // The editor body tracks the app's editor surface (--editor-bg) instead of
  // Monaco's stock #1E1E1E plate, so the code tab blends into the sidebar.
  // The value is read again on every theme/skin change (see updateTheme), so
  // light and dark each get their own resolved colour instead of sharing the
  // one captured when the editor bundle first loaded.
  const editorBg = appThemeColor("--editor-bg", isDark ? "#0E0E0E" : "#FFFFFF");
  const surfaceColors = {
    "editor.background": editorBg,
    "editorGutter.background": editorBg,
    "editorStickyScroll.background": editorBg,
  };

  const darkColors = {
    ...selectionColors,
    ...chromeColors,
    ...surfaceColors,
    "scrollbarSlider.background": "#80808047",
    "scrollbarSlider.hoverBackground": "#A0A0A073",
    "scrollbarSlider.activeBackground": "#A0A0A099",
  };
  const lightColors = {
    ...selectionColors,
    ...chromeColors,
    ...surfaceColors,
    "scrollbarSlider.background": "#64646440",
    "scrollbarSlider.hoverBackground": "#64646473",
    "scrollbarSlider.activeBackground": "#64646499",
  };

  monacoEditor.defineTheme("encre-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [],
    colors: darkColors,
  });

  monacoEditor.defineTheme("encre-light", {
    base: "vs",
    inherit: true,
    rules: [],
    colors: lightColors,
  });
}

// True once the Monaco AMD loader script has been injected into the page.
let loaderInjected = false;

/**
 * Injects the Monaco AMD loader script (monaco/vs/loader.js) and kicks off
 * the download of the full editor bundle. The bundle is loaded lazily: it is
 * only fetched when the first code file is opened, rather than parsed at
 * startup, so it does not delay first paint.
 */
function ensureMonacoLoader(): void {
  const win = window as any;
  if (loaderInjected || (win.require && typeof win.require.config === "function")) return;
  loaderInjected = true;
  const script = document.createElement("script");
  script.src = "monaco/vs/loader.js";
  script.onload = () => {
    if (win.require && typeof win.require.config === "function") {
      win.require.config({ paths: { vs: "monaco/vs" } });
      win.require(["vs/editor/editor.main"], () => {});
    }
  };
  // A silent loader failure would leave the polling loop in getMonaco below
  // spinning until its timeout and the code tab a blank rectangle; surface it
  // immediately instead.
  script.onerror = () => {
    loaderError = new Error("Failed to load Monaco loader (monaco/vs/loader.js)");
    console.error("[monaco]", loaderError.message);
    monacoReject?.(loaderError);
  };
  document.head.appendChild(script);
}

export function getMonaco(): Promise<typeof monaco.editor> {
  if (loaderError) return Promise.reject(loaderError);
  if (monacoReady) return monacoReady;
  monacoReady = new Promise((resolve, reject) => {
    monacoReject = reject;
    const win = window as any;
    let waitedMs = 0;
    if (win.monaco && win.monaco.editor) {
      monacoEditor = win.monaco.editor;
      defineEncreThemes();
      resolve(monacoEditor);
      return;
    }
    ensureMonacoLoader();
    const check = () => {
      if (win.monaco && win.monaco.editor) {
        monacoEditor = win.monaco.editor;
        defineEncreThemes();
        resolve(monacoEditor);
      } else if (waitedMs >= 15000) {
        // The editor bundle was requested but never materialised: give up
        // rather than polling forever behind a blank panel.
        const err = new Error("Timed out waiting for the Monaco editor bundle");
        console.error("[monaco]", err.message);
        monacoReject?.(err);
      } else {
        waitedMs += 50;
        setTimeout(check, 50);
      }
    };
    check();
  });
  return monacoReady;
}

export function registerEditor(editor: any) {
  editors.add(editor);
}

export function unregisterEditor(editor: any) {
  editors.delete(editor);
}

function updateTheme() {
  const isDark = document.documentElement.getAttribute("data-theme") !== "light";
  // Re-resolve the skin tokens for the new mode, then re-apply: the editor
  // surface must match the panel in BOTH light and dark, and the captured
  // value from the first load belongs to whichever mode was active then.
  if (monacoEditor) {
    themesDefined = false;
    defineEncreThemes();
  }
  for (const ed of editors) {
    ed.updateOptions({ theme: isDark ? "encre-dark" : "encre-light" });
  }
}

const observer = new MutationObserver(() => updateTheme());
observer.observe(document.documentElement, {
  attributes: true,
  attributeFilter: ["data-theme", "data-skin"],
});

const langMap: Record<string, string> = {
  js: "javascript", jsx: "javascript", mjs: "javascript", cjs: "javascript",
  ts: "typescript", tsx: "typescript", mts: "typescript", cts: "typescript",
  py: "python", pyw: "python", ipynb: "python",
  rs: "rust", go: "go", mod: "go",
  java: "java", class: "java",
  c: "c", cpp: "cpp", cxx: "cpp", h: "c", hpp: "cpp", cs: "csharp",
  swift: "swift", kt: "kotlin", scala: "scala",
  php: "php", rb: "ruby", rbs: "ruby",
  dart: "dart", lua: "lua", r: "r", rmd: "r",
  html: "html", htm: "html", css: "css", scss: "scss", sass: "scss", less: "less",
  json: "json", jsonc: "json", xml: "xml", svg: "xml",
  yaml: "yaml", yml: "yaml", toml: "yaml",
  md: "markdown", mdx: "markdown", txt: "plaintext", rtf: "plaintext",
  pdf: "plaintext",
  sh: "shell", bash: "shell", zsh: "shell", fish: "shell", ps1: "powershell", bat: "bat",
  sql: "sql", sqlite: "sql", db: "sql",
  dockerfile: "dockerfile", dockerignore: "plaintext",
  env: "plaintext", editorconfig: "ini",
  gitignore: "plaintext", gitattributes: "ini",
  png: "plaintext", jpg: "plaintext", jpeg: "plaintext",
  gif: "plaintext", webp: "plaintext", ico: "plaintext",
  zip: "plaintext", tar: "plaintext", gz: "plaintext", rar: "plaintext",
  mp3: "plaintext", mp4: "plaintext", wav: "plaintext",
  csv: "plaintext", xlsx: "plaintext", xls: "plaintext",
};

export function monacoLang(ext: string): string {
  return langMap[ext] || "plaintext";
}