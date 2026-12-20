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
 * Assist panel surface cards: the terminal / editor / review / browser
 * configuration sub-pages opened as instant-save panel editors over the
 * assist landing list, plus the browser data import sub-page (source
 * picker + importable data types) and the export-all browser data action.
 *
 * Every function receives the settings panel instance as `this` and reads
 * its shared helpers (dropdown rendering, the panel editor shell,
 * `saveSetting`, the assist row builders) from it.
 */
import { getState, showToast } from "../core/state.js";
import { Dialog } from "../ui/dialog.js";
import type { DropdownOption } from "../ui/dropdown.js";
import { t } from "../features/i18n.js";
import { SEARCH_ENGINES } from "../features/browser.js";
import { searchEngineIconSrc } from "../ui/icons.js";
import { lucideIcon, settingsCard, settingsItemDivider, settingsItemInfo, settingsItemRow, settingsItemControl, modelEmpty, spinnerHtml } from "../ui/primitives.js";
import { iconButton } from "../ui/icon-button.js";
import { DEFAULT_TERM_WORD_SEPARATORS, type AssistKind } from "./settings.js";
import { _assistNum, _assistFloat } from "./assist.js";

/** One auxiliary surface's whole configuration, opened as a sub-page card
 *  over the Assist panel landing list (the four surfaces — Terminal /
 *  Editor / Review / Browser — no longer own sidebar entries), in the same shape as the
 *  General panel: a section heading above each framed card of rows.  Every
 *  control persists through `saveSetting` the moment it changes, so there is
 *  nothing to confirm and nothing to discard. */
export async function renderAssistSurfaceImpl(this: any, kind: AssistKind): Promise<void> {
    const s = getState().settings;
    const tFn = t;
    let title = "";
    let bodyHtml = "";
    /** `(dropdown id, onChange)` pairs collected while building the body and
     *  bound once the card is in the document. */
    const dropdowns: Array<[string, (v: string) => void]> = [];
    const str = (key: string, fallback: string): string => {
      const v = s[key];
      return typeof v === "string" && v.trim() !== "" ? v : fallback;
    };
    /** A dropdown row that saves straight through `saveSetting`. */
    const dd = (id: string, key: string, options: DropdownOption[], current: string, titleKey: string, descKey: string): string => {
      dropdowns.push([id, (v) => this.saveSetting(key, v)]);
      return this._assistDropdownRow(id, titleKey, descKey, options, current);
    };

    // Every card is laid out like the General panel: a section heading above
    // above each framed card of rows.  Without the heading the card's own top
    // border sat directly under the dialog header's rule — two parallel lines
    // reading as one stray duplicated divider.
    if (kind === "terminal") {
      title = tFn("settings.terminalPanel");
      let shells: Array<{ name: string; path: string }> = [];
      try {
        shells = (await (window as any).electronAPI?.terminalListShells?.()) || [];
      } catch {
        shells = [];
      }
      const currentShell = str("terminal_shell", "auto");
      const shellOptions: DropdownOption[] = [
        { id: "auto", label: tFn("settings.optAuto") },
        ...shells.map((x) => ({ id: x.path, label: x.name })),
      ];
      const fontOptions: DropdownOption[] = [
        { id: "default", label: tFn("settings.optDefault") },
        { id: "cascadia", label: "Cascadia Code" },
        { id: "jetbrains", label: "JetBrains Mono" },
        { id: "firacode", label: "Fira Code" },
        { id: "sourcecode", label: "Source Code Pro" },
        { id: "consolas", label: "Consolas" },
        { id: "menlo", label: "Menlo" },
        { id: "courier", label: "Courier New" },
      ];
      const cursorOptions: DropdownOption[] = [
        { id: "bar", label: tFn("settings.optBar") },
        { id: "block", label: tFn("settings.optBlock") },
        { id: "underline", label: tFn("settings.optUnderline") },
      ];
      const inactiveOptions: DropdownOption[] = [
        { id: "outline", label: tFn("settings.optOutline") },
        { id: "block", label: tFn("settings.optBlock") },
        { id: "bar", label: tFn("settings.optBar") },
        { id: "underline", label: tFn("settings.optUnderline") },
        { id: "none", label: tFn("settings.optNone") },
      ];
      bodyHtml = `
        <div class="settings-section-title">${lucideIcon("settings", "lucide section-title-icon")} ${tFn("settings.basicSettings")}</div>
        ${settingsCard()}
          ${this._assistNumberRow("terminal-font-size", "settings.terminalFontSize", "settings.terminalFontSizeDesc", _assistNum(s.terminal_font_size, 13), 9, 32)}
          ${settingsItemDivider()}
          ${dd("dd-terminal-font", "terminal_font_family", fontOptions, str("terminal_font_family", "default"), "settings.terminalFontFamily", "settings.terminalFontFamilyDesc")}
          ${settingsItemDivider()}
          ${this._assistNumberRow("terminal-line-height", "settings.terminalLineHeight", "settings.terminalLineHeightDesc", _assistFloat(s.terminal_line_height, 1.3), 0.8, 2, 0.05)}
          ${settingsItemDivider()}
          ${this._assistNumberRow("terminal-scrollback", "settings.terminalScrollback", "settings.terminalScrollbackDesc", _assistNum(s.terminal_scrollback, 10000), 1000, 200000, 1000)}
        </div>

        <div class="settings-section-title">${lucideIcon("text-cursor-input", "lucide section-title-icon")} ${tFn("settings.sectionCursor")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("terminal-cursor-blink", "settings.terminalCursorBlink", "settings.terminalCursorBlinkDesc", s.terminal_cursor_blink, true)}
          ${settingsItemDivider()}
          ${dd("dd-terminal-cursor", "terminal_cursor_style", cursorOptions, str("terminal_cursor_style", "bar"), "settings.terminalCursorStyle", "settings.terminalCursorStyleDesc")}
          ${settingsItemDivider()}
          ${dd("dd-terminal-cursor-inactive", "terminal_cursor_inactive", inactiveOptions, str("terminal_cursor_inactive", "outline"), "settings.terminalCursorInactive", "settings.terminalCursorInactiveDesc")}
          ${settingsItemDivider()}
          ${dd("dd-terminal-cursor-width", "terminal_cursor_width", [
            { id: "1", label: "1" },
            { id: "2", label: "2" },
          ], String(_assistNum(s.terminal_cursor_width, 1)), "settings.terminalCursorWidth", "settings.terminalCursorWidthDesc")}
        </div>

        <div class="settings-section-title">${lucideIcon("palette", "lucide section-title-icon")} ${tFn("settings.sectionAppearance")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("terminal-bold-bright", "settings.terminalBoldBright", "settings.terminalBoldBrightDesc", s.terminal_bold_bright, true)}
          ${settingsItemDivider()}
          ${dd("dd-terminal-font-weight", "terminal_font_weight", [
            { id: "normal", label: tFn("settings.optDefault") },
            { id: "bold", label: tFn("settings.optBold") },
          ], str("terminal_font_weight", "normal"), "settings.terminalFontWeight", "settings.terminalFontWeightDesc")}
          ${settingsItemDivider()}
          ${this._assistNumberRow("terminal-letter-spacing", "settings.terminalLetterSpacing", "settings.terminalLetterSpacingDesc", _assistNum(s.terminal_letter_spacing, 0), -5, 10)}
          ${settingsItemDivider()}
          ${this._assistNumberRow("terminal-min-contrast", "settings.terminalMinContrast", "settings.terminalMinContrastDesc", _assistNum(s.terminal_min_contrast, 1), 1, 21, 0.5)}
        </div>

        <div class="settings-section-title">${lucideIcon("mouse-pointer-click", "lucide section-title-icon")} ${tFn("settings.sectionBehavior")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("terminal-copy-on-select", "settings.terminalCopyOnSelect", "settings.terminalCopyOnSelectDesc", s.terminal_copy_on_select, false)}
          ${settingsItemDivider()}
          ${dd("dd-terminal-right-click", "terminal_right_click", [
            { id: "menu", label: tFn("settings.optMenu") },
            { id: "paste", label: tFn("settings.optPaste") },
            { id: "word", label: tFn("settings.optWord") },
          ], str("terminal_right_click", "menu"), "settings.terminalRightClick", "settings.terminalRightClickDesc")}
          ${settingsItemDivider()}
          ${dd("dd-terminal-bell", "terminal_bell", [
            { id: "visual", label: tFn("settings.optVisual") },
            { id: "none", label: tFn("settings.optNone") },
          ], str("terminal_bell", "visual"), "settings.terminalBell", "settings.terminalBellDesc")}
          ${settingsItemDivider()}
          ${dd("dd-terminal-cols", "terminal_cols_mode", [
            { id: "auto", label: tFn("settings.optFit") },
            { id: "80", label: "80" },
            { id: "120", label: "120" },
          ], str("terminal_cols_mode", "auto"), "settings.terminalColsMode", "settings.terminalColsModeDesc")}
          ${settingsItemDivider()}
          ${this._assistToggleRow("terminal-convert-eol", "settings.terminalConvertEol", "settings.terminalConvertEolDesc", s.terminal_convert_eol, false)}
          ${settingsItemDivider()}
          ${this._assistTextRow("terminal-word-separator", "settings.terminalWordSeparator", "settings.terminalWordSeparatorDesc", str("terminal_word_separator", DEFAULT_TERM_WORD_SEPARATORS))}
        </div>

        <div class="settings-section-title">${lucideIcon("terminal-square", "lucide section-title-icon")} ${tFn("settings.sectionShell")}</div>
        ${settingsCard()}
          ${dd("dd-terminal-shell", "terminal_shell", shellOptions, currentShell, "settings.terminalShell", "settings.terminalShellDesc")}
          ${settingsItemDivider()}
          ${dd("dd-terminal-start-dir", "terminal_start_dir", [
            { id: "home", label: tFn("settings.optHome") },
            { id: "workspace", label: tFn("settings.optWorkspace") },
          ], str("terminal_start_dir", "home"), "settings.terminalStartDir", "settings.terminalStartDirDesc")}
        </div>`;
    } else if (kind === "editor") {
      title = tFn("settings.editorPanel");
      const whitespaceOptions: DropdownOption[] = [
        { id: "none", label: tFn("settings.optWhitespaceNever") },
        { id: "boundary", label: tFn("settings.optWhitespaceBoundary") },
        { id: "selection", label: tFn("settings.optWhitespaceSelection") },
        { id: "all", label: tFn("settings.optWhitespaceAll") },
      ];
      bodyHtml = `
        <div class="settings-section-title">${lucideIcon("settings", "lucide section-title-icon")} ${tFn("settings.basicSettings")}</div>
        ${settingsCard()}
          ${this._assistNumberRow("editor-font-size", "settings.editorFontSize", "settings.editorFontSizeDesc", _assistNum(s.editor_font_size, 13), 9, 32)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-line-numbers", "settings.editorLineNumbers", "settings.editorLineNumbersDesc", s.editor_line_numbers, true)}
          ${settingsItemDivider()}
          ${dd("dd-editor-tab-size", "editor_tab_size", [
            { id: "2", label: "2" },
            { id: "4", label: "4" },
            { id: "8", label: "8" },
          ], String(_assistNum(s.editor_tab_size, 4)), "settings.editorTabSize", "settings.editorTabSizeDesc")}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-detect-indentation", "settings.editorDetectIndentation", "settings.editorDetectIndentationDesc", s.editor_detect_indentation, true)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-use-spaces", "settings.editorUseSpaces", "settings.editorUseSpacesDesc", s.editor_use_spaces, true)}
          ${settingsItemDivider()}
          ${dd("dd-editor-tab-indent", "editor_tab_indent", [
            { id: "none", label: tFn("settings.optIndentKeep") },
            { id: "indent", label: tFn("settings.optIndentIndent") },
            { id: "indentOutdent", label: tFn("settings.optIndentIndentOutdent") },
            { id: "outdent", label: tFn("settings.optIndentOutdent") },
          ], str("editor_tab_indent", "indent"), "settings.editorIndentWithTab", "settings.editorIndentWithTabDesc")}
          ${settingsItemDivider()}
          ${this._assistNumberRow("editor-wrap-column", "settings.editorWrapColumn", "settings.editorWrapColumnDesc", _assistNum(s.editor_word_wrap_column, 80), 20, 200)}
        </div>

        <div class="settings-section-title">${lucideIcon("palette", "lucide section-title-icon")} ${tFn("settings.sectionAppearance")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("editor-word-wrap", "settings.editorWordWrap", "settings.editorWordWrapDesc", s.editor_word_wrap, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-minimap", "settings.editorMinimap", "settings.editorMinimapDesc", s.editor_minimap, false)}
          ${settingsItemDivider()}
          ${dd("dd-editor-render-whitespace", "editor_render_whitespace", whitespaceOptions, str("editor_render_whitespace", "selection"), "settings.editorRenderWhitespace", "settings.editorRenderWhitespaceDesc")}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-font-ligatures", "settings.editorFontLigatures", "settings.editorFontLigaturesDesc", s.editor_font_ligatures, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-sticky-scroll", "settings.editorStickyScroll", "settings.editorStickyScrollDesc", s.editor_sticky_scroll, true)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-folding", "settings.editorFolding", "settings.editorFoldingDesc", s.editor_folding, true)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-glyph-margin", "settings.editorGlyphMargin", "settings.editorGlyphMarginDesc", s.editor_glyph_margin, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-rulers", "settings.editorRulers", "settings.editorRulersDesc", s.editor_rulers, true)}
        </div>

        <div class="settings-section-title">${lucideIcon("mouse-pointer-click", "lucide section-title-icon")} ${tFn("settings.sectionBehavior")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("editor-cursor-blink", "settings.editorCursorBlink", "settings.editorCursorBlinkDesc", s.editor_cursor_blink, true)}
          ${settingsItemDivider()}
          ${dd("dd-editor-cursor-style", "editor_cursor_style", [
            { id: "line", label: tFn("settings.optCursorLine") },
            { id: "line-thin", label: tFn("settings.optCursorLineThin") },
            { id: "underline", label: tFn("settings.optCursorUnderline") },
            { id: "underline-thin", label: tFn("settings.optCursorUnderlineThin") },
            { id: "block", label: tFn("settings.optCursorBlock") },
            { id: "block-outline", label: tFn("settings.optCursorBlockOutline") },
          ], str("editor_cursor_style", "line"), "settings.editorCursorStyle", "settings.editorCursorStyleDesc")}
          ${settingsItemDivider()}
          ${dd("dd-editor-cursor-blinking", "editor_cursor_blinking", [
            { id: "smooth", label: tFn("settings.optBlinkSmooth") },
            { id: "phase", label: tFn("settings.optBlinkPhase") },
            { id: "solid", label: tFn("settings.optBlinkSolid") },
            { id: "expand", label: tFn("settings.optBlinkExpand") },
            { id: "blink", label: tFn("settings.optBlinkBlink") },
          ], str("editor_cursor_blinking", "smooth"), "settings.editorCursorBlinking", "settings.editorCursorBlinkingDesc")}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-format-on-paste", "settings.editorFormatOnPaste", "settings.editorFormatOnPasteDesc", s.editor_format_on_paste, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("editor-auto-save", "settings.editorAutoSave", "settings.editorAutoSaveDesc", s.editor_auto_save, false)}
        </div>`;
    } else if (kind === "review") {
      title = tFn("settings.reviewPanel");
      bodyHtml = `
        <div class="settings-section-title">${lucideIcon("settings", "lucide section-title-icon")} ${tFn("settings.basicSettings")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("review-split-view", "settings.reviewSplitView", "settings.reviewSplitViewDesc", s.review_split_view, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("review-collapse-unified", "settings.reviewCollapseUnified", "settings.reviewCollapseUnifiedDesc", s.review_collapse_unified, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("review-word-diff", "settings.reviewWordDiff", "settings.reviewWordDiffDesc", s.review_word_diff, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("review-hide-whitespace", "settings.reviewHideWhitespace", "settings.reviewHideWhitespaceDesc", s.review_hide_whitespace, false)}
        </div>

        <div class="settings-section-title">${lucideIcon("wrap-text", "lucide section-title-icon")} ${tFn("settings.sectionDiff")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("review-wrap", "settings.reviewWrap", "settings.reviewWrapDesc", s.review_wrap, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("review-full-file", "settings.reviewFullFile", "settings.reviewFullFileDesc", s.review_full_file, true)}
          ${settingsItemDivider()}
          ${this._assistNumberRow("review-max-lines", "settings.reviewMaxLines", "settings.reviewMaxLinesDesc", _assistNum(s.review_max_lines, 4000), 200, 100000, 100)}
          ${settingsItemDivider()}
          ${dd("dd-review-default-filter", "review_default_filter", [
            { id: "all", label: tFn("settings.optDiffAll") },
            { id: "unstaged", label: tFn("settings.optDiffUnstaged") },
            { id: "staged", label: tFn("settings.optDiffStaged") },
            { id: "branch", label: tFn("settings.optDiffBranch") },
            { id: "lastRound", label: tFn("settings.optDiffLastRound") },
          ], str("review_default_filter", "all"), "settings.reviewDefaultFilter", "settings.reviewDefaultFilterDesc")}
        </div>`;
    } else {
      title = tFn("settings.browserPanel");
      const currentSearchEngine = (s.default_search_engine as string) || "bing";
      const searchEngineOptions: DropdownOption[] = SEARCH_ENGINES.map(e => ({ id: e.id, label: e.name, icon: searchEngineIconSrc(e.id) }));
      // Two sibling views in ONE card — the exact per-model-detail grammar
      // from the provider dialog: the settings rows stay mounted while the
      // import sub-view shows; the top-bar back arrow routes between them.
      bodyHtml = `
        <div id="browser-main-view">
        <div class="settings-section-title">${lucideIcon("settings", "lucide section-title-icon")} ${tFn("settings.basicSettings")}</div>
        ${settingsCard()}
          ${settingsItemRow(settingsItemInfo(`${tFn("settings.defaultSearchEngine")}`, `${tFn("settings.defaultSearchEngineDesc")}`), `
            ${settingsItemControl()}
              ${this.renderDropdown("dd-search-engine", searchEngineOptions, currentSearchEngine, () => {})}
            </div>`)}
          ${settingsItemDivider()}
          ${dd("dd-browser-homepage", "browser_homepage", [
            { id: "search", label: tFn("settings.optFollowEngine") },
            { id: "about:blank", label: tFn("settings.optBlankPage") },
          ], str("browser_homepage", "search"), "settings.browserHomepage", "settings.browserHomepageDesc")}
          ${settingsItemDivider()}
          ${settingsItemRow(settingsItemInfo(`${tFn("settings.browserData")}`, `${tFn("settings.browserDataDesc")}`), `
            ${settingsItemControl()}
              ${iconButton({ attrs: { id: "browser-clear-data" }, tooltip: tFn("settings.clear") })}
            </div>`)}
        </div>

        <div class="settings-section-title">${lucideIcon("shield", "lucide section-title-icon")} ${tFn("settings.sectionPrivacy")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("browser-record-history", "settings.browserRecordHistory", "settings.browserRecordHistoryDesc", s.browser_record_history, true)}
          ${settingsItemDivider()}
          ${dd("dd-browser-history-limit", "browser_history_limit", [
            { id: "500", label: "500" },
            { id: "2000", label: "2000" },
            { id: "5000", label: "5000" },
            { id: "20000", label: "20000" },
          ], String(_assistNum(s.browser_history_limit, 5000)), "settings.browserHistoryLimit", "settings.browserHistoryLimitDesc")}
          ${settingsItemDivider()}
          ${this._assistToggleRow("browser-do-not-track", "settings.browserDoNotTrack", "settings.browserDoNotTrackDesc", s.browser_do_not_track, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("browser-block-third-party-cookies", "settings.browserBlockThirdPartyCookies", "settings.browserBlockThirdPartyCookiesDesc", s.browser_block_third_party_cookies, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("browser-deny-permissions", "settings.browserDenyPermissions", "settings.browserDenyPermissionsDesc", s.browser_deny_site_permissions, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("browser-block-popups", "settings.browserBlockPopups", "settings.browserBlockPopupsDesc", s.browser_block_popups, false)}
          ${settingsItemDivider()}
          ${this._assistToggleRow("browser-fresh-session", "settings.browserFreshSession", "settings.browserFreshSessionDesc", s.browser_fresh_session, false)}
        </div>

        <div class="settings-section-title">${lucideIcon("key-round", "lucide section-title-icon")} ${tFn("settings.sectionPasswords")}</div>
        ${settingsCard()}
          ${this._assistToggleRow("browser-autosave-credentials", "settings.browserAutosave", "settings.browserAutosaveDesc", !(s.browser_autosave_credentials === "false" || s.browser_autosave_credentials === false), true)}
        </div>

        <div class="settings-section-title">${lucideIcon("download", "lucide section-title-icon")} ${tFn("settings.sectionDownloads")}</div>
        ${settingsCard()}
          ${this._assistPathRow("browser-download-dir", "settings.browserDownloadDir", "settings.browserDownloadDirDesc", str("browser_download_dir", "default"))}
        </div>

        <div class="settings-section-title">${lucideIcon("palette", "lucide section-title-icon")} ${tFn("settings.sectionAppearance")}</div>
        ${settingsCard()}
          ${dd("dd-browser-zoom", "browser_zoom_percent", [
            { id: "75", label: "75%" },
            { id: "90", label: "90%" },
            { id: "110", label: "110%" },
            { id: "125", label: "125%" },
            { id: "150", label: "150%" },
            { id: "100", label: "100%" },
          ], String(_assistNum(s.browser_zoom_percent, 75)), "settings.browserZoom", "settings.browserZoomDesc")}
          ${settingsItemDivider()}
          ${this._assistToggleRow("browser-force-light", "settings.browserForceLight", "settings.browserForceLightDesc", s.browser_force_light_page, true)}
          ${settingsItemDivider()}
          ${dd("dd-browser-identity", "browser_identity", [
            { id: "desktop", label: tFn("settings.optDesktop") },
            { id: "mobile", label: tFn("settings.optPhone") },
          ], str("browser_identity", "desktop"), "settings.browserIdentity", "settings.browserIdentityDesc")}
        </div>

        <div class="settings-section-title">${lucideIcon("refresh-cw", "lucide section-title-icon")} ${tFn("settings.importExport")}</div>
        ${settingsCard()}
          ${settingsItemRow(settingsItemInfo(`${tFn("settings.importBrowserData")}`, `${tFn("settings.importBrowserDataDesc")}`), `
            ${settingsItemControl()}
              <button class="btn-icon" id="browser-import-entry" data-tooltip="${tFn("settings.import")}">${lucideIcon("arrow-up-right")}</button>
            </div>`)}
          ${settingsItemDivider()}
          ${settingsItemRow(settingsItemInfo(`${tFn("settings.exportAllBrowserData")}`, `${tFn("settings.exportAllBrowserDataDesc")}`), `
            ${settingsItemControl()}
              <button class="btn-icon" id="browser-export-all" data-tooltip="${tFn("settings.export")}">${lucideIcon("arrow-up-right")}</button>
            </div>`)}
        </div>
        </div>
        <div id="browser-import-view" style="display:none"></div>`;
    }

    // The surface opens as a model-edit-style sub-page card: the same
    // container grammar as the per-model detail view inside the provider
    // dialog — a floating card over the assist panel, top-bar back arrow,
    // footer hidden (every control persists through `saveSetting` the moment
    // it changes, so Cancel/Confirm would be dead weight).
    const panel = this.panels.assist as HTMLElement;
    if (!panel) return;
    const pageTitle = tFn("settings.assistEditTitle", { name: title });
    const { overlay } = this._showPanelEditor("assist", panel, pageTitle, bodyHtml, true, { footer: "none" }) as { overlay: HTMLElement; close: () => void };
    // Assist-style editors save instantly: the shared contract drops the
    // footer, keeps the back arrow up, and `footer: "none"` makes the shell
    // close silently — this rebaseline is belt-and-braces so leaves-settings
    // never nags either.
    this._keepPanelEditorClean(overlay);

    const root = overlay;
    this._bindAssistPanelControls(root);
    dropdowns.forEach(([id, cb]) => this.bindDropdown(id, cb));

    if (kind === "browser") {
      this.bindDropdown("dd-search-engine", (v: string) => {
        this.saveSetting("default_search_engine", v);
        const engine = SEARCH_ENGINES.find(e => e.id === v);
        if (engine) this.saveSetting("default_search_engine_url", engine.searchUrl);
      });

      root.querySelector("#browser-clear-data")?.addEventListener("click", async () => {
        const ok = await Dialog.confirm(t("settings.confirmClearBrowserDataTitle"), t("settings.confirmClearBrowserData"), { priority: "high", scope: "app" });
        if (ok) window.electronAPI?.browserClearData?.();
      });
      // Per-model-detail grammar (same as the provider dialog): the entry
      // row swaps the two sibling views INSIDE this card, retitles the top
      // bar, and the shared back arrow routes back to the main view via a
      // capture-phase listener that suppresses the shell's close wiring.
      const mainView = root.querySelector("#browser-main-view") as HTMLElement | null;
      const importView = root.querySelector("#browser-import-view") as HTMLElement | null;
      const titleEl = root.querySelector(".panel-editor-title-text") as HTMLElement | null;
      const mainTitle = titleEl?.textContent || "";
      let inImport = false;
      const exitImport = (): void => {
        if (!inImport) return;
        inImport = false;
        if (importView) { importView.innerHTML = ""; importView.style.display = "none"; }
        if (mainView) mainView.style.display = "";
        if (titleEl) titleEl.textContent = mainTitle;
      };
      const enterImport = (): void => {
        if (!mainView || !importView || inImport) return;
        inImport = true;
        mainView.style.display = "none";
        importView.style.display = "";
        if (titleEl) titleEl.textContent = t("settings.importBrowserData");
        void this._renderBrowserImportInto(importView, exitImport);
      };
      root.addEventListener("click", (e: Event) => {
        if (!inImport) return;
        const target = e.target as HTMLElement;
        if (target.closest?.(".panel-editor-back")) {
          e.stopPropagation();
          e.preventDefault();
          exitImport();
        }
      }, true);
      const importEntry = root.querySelector("#browser-import-entry") as HTMLElement | null;
      importEntry?.addEventListener("click", enterImport);
      root.querySelector("#browser-export-all")?.addEventListener("click", () => this._exportAllBrowserData());

      // The folder is picked, never typed, so an invalid path cannot be saved.
      // Nothing displays until a folder is picked; the box then shows the path.
      root.querySelector("#browser-download-dir-pick")?.addEventListener("click", async () => {
        const dir = await window.electronAPI?.pickDirectory?.();
        if (!dir) return;
        this.saveSetting("browser_download_dir", dir);
        const box = root.querySelector<HTMLElement>("#browser-download-dir");
        if (box) {
          box.dataset.empty = "0";
          box.title = dir;
          const text = box.querySelector<HTMLElement>(".settings-path-text");
          if (text) text.textContent = dir;
        }
      });

      // While the download dir is unset the box would read "None" — meaningless,
      // since downloads actually land in the OS Downloads folder. Resolve the
      // effective default from the main process and show that instead.
      void window.electronAPI?.getDownloadsPath?.().then((p: string) => {
        const box = root.querySelector<HTMLElement>("#browser-download-dir");
        if (!p || !box || box.dataset.empty !== "1") return;
        box.title = p;
        const text = box.querySelector<HTMLElement>(".settings-path-text");
        if (text) text.textContent = p;
      });
    }
}

/** The import sub-view, rendered into the `#browser-import-view` container
 *  that already lives inside the browser-settings card (per-model-detail
 *  grammar: the caller owns view swapping and the top-bar back arrow).
 *  `onDone` runs after a successful import — it restores the main view. */
export async function _renderBrowserImportIntoImpl(this: any, root: HTMLElement, onDone?: () => void): Promise<void> {
    const api = (window as any).electronAPI;
    if (!api || !root) return;

    type Detected = { id: string; name: string; profilePath: string; hasBookmarks: boolean; hasCookies: boolean; hasHistory: boolean; hasPasswords: boolean };
    let browsers: Detected[] = [];
    try {
      browsers = (await api.detectBrowsers()) || [];
    } catch {
      browsers = [];
    }

    /** Importable data types on a detected browser. */
    const hasType = (b: Detected, ty: string): boolean =>
      ty === "bookmarks" ? b.hasBookmarks
        : ty === "history" ? b.hasHistory
        : ty === "cookies" ? b.hasCookies
        : ty === "passwords" ? b.hasPasswords
        : false;
    const typeRows: Array<[string, string]> = [
      ["bookmarks", "settings.bookmarks"],
      ["history", "settings.history"],
      ["cookies", "settings.cookies"],
      ["passwords", "settings.passwords"],
    ];

    const sourceOptions: DropdownOption[] = browsers.map((b) => ({ id: b.id, label: b.name }));

    /** One shared per-row import routine: fetches the source's data, keeps
     *  ONLY the requested type (everything else is stripped by passing
     *  null/empty), and saves. Buttons manage their own busy state. */
    let selectedSource = browsers[0]?.id || "";
    const importOne = async (b: Detected, ty: string, btn: HTMLButtonElement): Promise<void> => {
      const label = t("settings.import");
      btn.disabled = true;
      btn.classList.add("is-busy");
      btn.innerHTML = `${spinnerHtml()} ${t("settings.importing")}`;
      try {
        const res = await api.importBrowserData(b.id, b.profilePath);
        if (res.success && res.data) {
          await api.saveImportedBrowserData({
            bookmarks: ty === "bookmarks" ? (res.data.bookmarks || null) : null,
            history: ty === "history" ? (res.data.history || []) : [],
            cookies: ty === "cookies" ? (res.data.cookies || []) : [],
            passwords: ty === "passwords" ? (res.data.passwords || []) : [],
          });
          showToast(t("settings.importSuccess"), "success");
        } else {
          showToast(t("settings.importFailed") + (res.error ? ": " + res.error : ""), "error");
        }
      } catch (e: any) {
        showToast(t("settings.importFailed") + (e?.message ? ": " + e.message : ""), "error");
      }
      btn.disabled = false;
      btn.classList.remove("is-busy");
      btn.innerHTML = label;
    };

    /** The items card: ONE settings-row card (same grammar as the source
     *  dropdown row) listing the importable items of the SELECTED browser;
     *  each row carries its own Import button on the right — no checkboxes. */
    const itemsCardHtml = (): string => {
      const b = browsers.find((x) => x.id === selectedSource);
      if (!b) return "";
      const rows = typeRows
        .filter(([ty]) => hasType(b, ty))
        .map(([ty, key]) =>
          settingsItemRow(settingsItemInfo(`${t(key)}`), `
            ${settingsItemControl()}
              <button type="button" class="btn browser-import-one" data-type="${ty}">${t("settings.import")}</button>
            </div>`));
      return `${settingsCard()}${rows.join(settingsItemDivider())}</div>`;
    };

    const bodyHtml = browsers.length === 0
      ? modelEmpty(lucideIcon("globe") + `<span>${t("settings.noBrowsersFound")}</span>`)
      : `
        ${settingsCard()}
          ${this._assistDropdownRow("browser-import-source", "settings.importSource", "settings.importBrowserDataDesc", sourceOptions, sourceOptions[0]?.id || "")}
        </div>

        <div class="settings-section-title">${lucideIcon("list-checks", "lucide section-title-icon")} ${t("settings.importDataTypes")}</div>
        <div id="browser-import-items-slot">${itemsCardHtml()}</div>`;

    // Mount into the caller-provided container (already visible inside the
    // browser-settings card). All handlers below resolve through it.
    const view = root;
    view.innerHTML = bodyHtml;
    // The injected markup carries raw `<i data-lucide>` placeholders (the
    // dropdown chevron, the empty-state globe); the panel editor only ran
    // createIcons at ITS mount, so refresh inside this view too.
    (window as any).lucide?.createIcons?.({ root: view });
    const overlay = view;

    /** Wire the per-row Import buttons of the CURRENT items card. Re-run after
     *  every re-render so fresh buttons get fresh listeners. */
    const bindItemButtons = (): void => {
      overlay.querySelectorAll<HTMLButtonElement>(".browser-import-one").forEach((btn) => {
        if (btn.dataset.bound === "1") return;
        btn.dataset.bound = "1";
        btn.addEventListener("click", () => {
          const b = browsers.find((x) => x.id === selectedSource);
          const ty = btn.dataset.type || "";
          if (b && ty) void importOne(b, ty, btn);
        });
      });
    };

    // The items card follows the dropdown: switching the source re-renders
    // the item rows to what that browser actually has.
    const itemsSlot = overlay.querySelector("#browser-import-items-slot") as HTMLElement | null;
    const syncItems = (): void => {
      if (!itemsSlot) return;
      itemsSlot.innerHTML = itemsCardHtml();
      (window as any).lucide?.createIcons?.({ root: itemsSlot });
      bindItemButtons();
    };
    this.bindDropdown("browser-import-source", (v: string) => {
      if (!v || v === selectedSource) return;
      selectedSource = v;
      syncItems();
    });
    bindItemButtons();
}

export function _exportAllBrowserDataImpl(this: any): void {
    const api = (window as any).electronAPI;
    if (!api?.exportAllBrowserData) return;
    api.exportAllBrowserData().then((res: any) => {
      if (res.success) {
        showToast(t("settings.exportSuccess"), "success");
      } else if (res.error !== "canceled") {
        showToast(t("settings.exportFailed") + (res.error ? ": " + res.error : ""), "error");
      }
    });
}
