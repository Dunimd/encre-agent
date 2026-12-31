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
 * The Encre Agent Desktop Subwindow's (ESD) own views — everything that is
 * neither a web page nor a file, so no file-pipeline tab type covers it:
 * jurisdiction-aware legal documents, the license text, the data center and
 * the nebula easter egg.
 *
 * The unified tab layer (`session_inner`) owns the tab strip and the panel
 * skeleton.  This module only paints inside the host element it is handed and
 * always returns a teardown, so closing a tab leaves no listener, poller or
 * animation frame behind.
 */

import { t } from "./i18n.js";
import { openRoutedLink } from "../core/state.js";
import { MarkdownPreviewView } from "../chat/markdown_preview.js";
import { EALoader } from "./ealoader.js";
import { mountDataCenter } from "./datacenter/index.js";
import { mountEasterEgg } from "./easter-egg.js";
import { bindDropdownImpl, renderDropdownImpl, type DropdownOption } from "../ui/dropdown.js";

/** Views routed here instead of to a URL. Must stay in sync with
 *  `LEGAL_DOC_FILES` in main.ts; `thanks` has no per-region variants but
 *  reuses the same viewer. */
const SUBAPP_VIEWS: ReadonlySet<string> = new Set([
  "license",
  "privacy",
  "terms",
  "agreement",
  "content-rules",
  "minors",
  "data-rules",
  "thanks",
  "data-center",
  "easter-egg",
]);

/** The glyph the app already uses for each view (the About rows list the same
 *  legal documents with these icons), so an ESD tab matches its entry point. */
const SUBAPP_TAB_ICONS: Record<string, string> = {
  license: "file-text",
  privacy: "shield",
  terms: "scroll",
  agreement: "file-signature",
  "content-rules": "book-open-check",
  thanks: "heart",
  "data-rules": "database",
  minors: "shield",
  "data-center": "hard-drive",
  "easter-egg": "sparkles",
};

/** Every jurisdiction the legal documents ship for, with its label key. */
const DOC_REGION_LABEL_KEYS: Record<string, string> = {
  // Americas
  us: "settings.aboutRegionUs",
  ca: "settings.aboutRegionCa",
  mx: "settings.aboutRegionMx",
  br: "settings.aboutRegionBr",
  // Europe
  eu: "settings.aboutRegionEu",
  uk: "settings.aboutRegionUk",
  ch: "settings.aboutRegionCh",
  tr: "settings.aboutRegionTr",
  // Asia-Pacific
  cn: "settings.aboutRegionCn",
  jp: "settings.aboutRegionJp",
  kr: "settings.aboutRegionKr",
  tw: "settings.aboutRegionTw",
  hk: "settings.aboutRegionHk",
  mo: "settings.aboutRegionMo",
  sg: "settings.aboutRegionSg",
  in: "settings.aboutRegionIn",
  // Middle East & Africa
  ae: "settings.aboutRegionAe",
  sa: "settings.aboutRegionSa",
  il: "settings.aboutRegionIl",
  za: "settings.aboutRegionZa",
  ng: "settings.aboutRegionNg",
  ke: "settings.aboutRegionKe",
  eg: "settings.aboutRegionEg",
  // Oceania
  au: "settings.aboutRegionAu",
  nz: "settings.aboutRegionNz",
};

export function isSubappView(view: string): boolean {
  return SUBAPP_VIEWS.has(view);
}

export function subappTabIcon(view: string): string {
  return SUBAPP_TAB_ICONS[view] || "square";
}

/** The region the open documents use. Main owns the single deterministic
 *  resolution (stable auto-detection or explicit user choice); this cache only
 *  mirrors it for the current window. */
let _region = "";

async function resolveDocRegion(): Promise<string> {
  if (_region) return _region;
  try {
    const saved = window.electronAPI ? await window.electronAPI.getDocRegion() : "";
    if (saved && DOC_REGION_LABEL_KEYS[saved]) _region = saved;
  } catch {}
  return _region;
}

const PANEL_STYLE = "display:flex;flex-direction:column;flex:1;min-height:0;height:100%;";

/** Paint `view` inside `panel` (a `.tab-panel`). Returns its teardown.
 *  The panel's own `display` is left alone on purpose: `.tab-panel` /
 *  `.tab-panel.active` is what shows and hides tabs, and an inline style here
 *  would keep an inactive view painted on top of the active one. */
export function mountSubappView(view: string, panel: HTMLElement): () => void {
  const host = document.createElement("div");
  host.style.cssText = PANEL_STYLE;
  panel.appendChild(host);
  if (view === "easter-egg") return mountEasterEgg(host);
  if (view === "data-center") {
    const handle = mountDataCenter(host);
    return () => handle.destroy();
  }
  if (view === "license") return mountLicense(host);
  return mountLegalDoc(view, host);
}

function mountLicense(host: HTMLElement): () => void {
  const scroll = document.createElement("div");
  scroll.className = "child-view-content";
  const pre = document.createElement("pre");
  pre.className = "child-raw-text";
  scroll.appendChild(pre);
  host.appendChild(scroll);
  EALoader.mountCentered(scroll);
  const api = window.electronAPI;
  if (api) {
    void api.getLicenseContent().then((content) => {
      EALoader.destroyMounted(scroll);
      pre.textContent = content;
    });
  }
  return () => {
    EALoader.destroyMounted(scroll);
    scroll.remove();
  };
}

function mountLegalDoc(view: string, host: HTMLElement): () => void {
  const wrap = document.createElement("div");
  wrap.className = "child-doc-container";
  wrap.innerHTML = `
    <div class="child-doc-toolbar"></div>
    <div class="child-doc-body"></div>`;
  host.appendChild(wrap);

  const bodyHost = wrap.querySelector<HTMLElement>(".child-doc-body")!;
  const toolbar = wrap.querySelector<HTMLElement>(".child-doc-toolbar")!;
  const preview = new MarkdownPreviewView(bodyHost, "", { onOpenLink: openRoutedLink });
  const mdBody = bodyHost.querySelector<HTMLElement>(".markdown-preview-body")!;
  EALoader.mountCentered(mdBody);

  // Each document gets its own dropdown id: several legal tabs are open at the
  // same time in one window and the dropdown helpers address elements by id.
  const dropdownId = `doc-region-${view.replace(/[^a-z0-9-]/gi, "-")}`;
  const options: DropdownOption[] = Object.entries(DOC_REGION_LABEL_KEYS).map(([id, key]) => ({ id, label: t(key) }));
  let disposed = false;
  let loadToken = 0;
  let mountedRegion = "";

  const renderToolbar = (region: string) => {
    mountedRegion = region;
    toolbar.innerHTML = renderDropdownImpl(dropdownId, options, region, onRegion);
    bindDropdownImpl(dropdownId, onRegion);
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: toolbar });
    }
  };

  const load = (region: string) => {
    if (disposed) return;
    const token = ++loadToken;
    EALoader.mountCentered(mdBody);
    const api = window.electronAPI;
    if (!api) return;
    void api.getDocumentContent(view, region).then((content) => {
      if (disposed || token !== loadToken) return;
      preview.setContent(content);
    });
  };

  const applyRegion = (region: string) => {
    if (!DOC_REGION_LABEL_KEYS[region]) return;
    _region = region;
    if (mountedRegion !== region) renderToolbar(region);
    load(region);
  };

  const onRegion = (region: string) => {
    _region = region;
    void window.electronAPI?.setDocRegion?.(region);
    load(region);
  };

  const unsubscribeRegion = window.electronAPI?.onDocRegionChanged?.((region) => {
    if (disposed) return;
    applyRegion(region);
  });

  void resolveDocRegion().then((region) => {
    if (disposed) return;
    if (DOC_REGION_LABEL_KEYS[region]) {
      renderToolbar(region);
      load(region);
    }
  });

  return () => {
    disposed = true;
    unsubscribeRegion?.();
    preview.destroy();
    wrap.remove();
  };
}
