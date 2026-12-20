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
import { getState, setCustomCommands, setTheme, setThemePreference, showToast, isEnabled, subscribe } from "../core/state.js";
import { createMemoryGraph } from "../components/MemoryGraph.js";
import { send } from "../core/ws.js";
import { runScheduledRenderNow, runRenderPhase } from "../core/render_scheduler.js";
import type {
  ModelConfigMeta,
  MCPServerConfig,
  SkillInfo,
  ModelCatalog,
  McpCatalog,
  McpProviderEntry,
  ProviderEntry,
  ProfileData,
  CustomCommand,
  UsageStatsData,
  UsageStatsSessionEntry,
} from "../core/types.js";
import { defaultSearchFilter } from "../core/types.js";
import { Dialog } from "../ui/dialog.js";
import type { ConnectorAuthConfigStage } from "../ui/connector_auth.js";
import { openConnectorAuth } from "../ui/connector_auth.js";
import { registerSurface, unregisterSurface } from "../core/scope.js";
import { findPluginByProvide, pluginProvides, pluginProviderReady } from "../core/plugin_info.js";
import { createPanelEditorGuard, mountPanelEditor, serializePanelEditorControls, type PanelEditorOptions } from "../ui/panel_editor.js";
import {
  showAdapterConfigDialogImpl,
  qrAreaHtmlImpl,
  adapterFieldRowsHtmlImpl,
  bindQrScanStageImpl,
  cleanupQrStageImpl,
  adapterConfigStageImpl,
  adapterUnbindKeysImpl,
} from "./adapter-dialog.js";
import { renderModelPoolSettingsDialogImpl } from "./pool-dialog.js";
import {
  _libIconImpl,
  _libDisplayNameImpl,
  _libFormatSizeImpl,
  _libChildrenMapImpl,
  _libTargetParentIdImpl,
  renderLibraryImpl,
  _libNewItemsImpl,
  _renderLibTreeHtmlImpl,
  _renderLibCrumbsImpl,
  _renderLibCrumbActionsImpl,
  _renderLibContentImpl,
  _renderLibPaneImpl,
  _libSelectImpl,
  _libScheduleSaveImpl,
  _libCollectSheetImpl,
  _bindLibraryInteractionsImpl,
  _libHandleNewImpl,
  refreshLibraryTreeImpl,
  refreshLibraryContentImpl,
  _showDocNameDialogImpl,
  _showDocUrlDialogImpl,
} from "./library.js";
import {
  renderFirmianaPanelImpl,
  _loadEvolutionConfigImpl,
  _saveEvolutionConfigImpl,
  _openEvolutionEditorImpl,
  _renderEvolutionTraceImpl,
} from "./firmiana.js";
import { renderHooksPanelImpl, requestModeHooksImpl } from "./hooks-panel.js";
import { renderWorkspacePanelImpl } from "./workspace-panel.js";
import {
  renderAssistPanelImpl,
  _openAssistTilesEditorImpl,
  _renderAssistTilesBodyImpl,
  _bindAssistTilesControlsImpl,
  _boardCellAtImpl,
  _highlightBoardCellImpl,
  _clearBoardHoverImpl,
  _pinTileCellsImpl,
  _applyBoardPageMoveImpl,
  _applyBoardDropImpl,
  _resizeShapeImpl,
  _spanCellsImpl,
  _tileFitsImpl,
  _applyResizeShapeImpl,
  _assistToggleRowImpl,
  _assistNumberRowImpl,
  _assistDropdownRowImpl,
  _assistTextRowImpl,
  _assistPathRowImpl,
  _bindAssistPanelControlsImpl,
  _assistNum,
  _assistFloat,
} from "./assist.js";
import { renderAssistSurfaceImpl, _renderBrowserImportIntoImpl, _exportAllBrowserDataImpl } from "./browser-surface.js";
import {
  _renderUsageSectionImpl,
  _metricHtmlImpl,
  _setMetricValueImpl,
  _computeUsageChartModelImpl,
  _applyUsageGroupingImpl,
  _channelDisplayNameImpl,
  _formatDayKeyImpl,
  _renderUnifiedDailyBarChartImpl,
  _shortDayImpl,
  _renderUsageHeatmapImpl,
  _renderSvgLineChartImpl,
  _renderSvgDonutChartImpl,
  _renderSvgToolBarImpl,
  _formatSessionDateImpl,
  _formatNumberImpl,
  _formatCacheRateImpl,
} from "./usage.js";
import { formatTimestamp } from "../core/format.js";
import { t, initLocale, type Locale } from "../features/i18n.js";
import { removeAnimated } from "../ui/animate.js";
import { openPluginAddEditor, type PluginAddType } from "../features/plugin_add.js";
import { EALoader } from "../features/ealoader.js";
import { applyServerCommands } from "../ui/slash-commands.js";
import { renderMarkdown } from "../chat/chat.js";
import { handleMarkdownContentClick } from "../chat/chat_markdown.js";
import { mcpMarkHtml } from "../ui/icons.js";
import { iconButton } from "../ui/icon-button.js";
import { formatShortcut } from "../ui/shortcut-display.js";
import { initSettingsDomEvents } from "./events_bind.js";
import { renderModelImpl, renderGatewayImpl } from "./model-panels.js";
import {
  modeHintImpl,
  openDevicePermissionsEditorImpl,
  openNetworkProxyEditorImpl,
  renderGeneralImpl,
  renderFlowImpl,
  renderShortcutsImpl,
  shortcutsRowsHtmlImpl,
  bindShortcutsCardImpl,
  openShortcutsEditorImpl,
  refreshOpenShortcutsEditorImpl,
  saveSettingImpl,
  saveThemeImpl,
  saveSkinImpl,
  escImpl,
  _maxTokensDefaultImpl,
} from "./general.js";
import { renderAccountImpl } from "./account.js";
import { renderPersonalizationImpl, applyInterfaceSizeImpl } from "./personalization.js";
import { renderDropdownImpl, bindDropdownImpl, type DropdownOption, type DropdownVariant } from "../ui/dropdown.js";
import { permissionModeGroup } from "../core/permission_mode.js";
import { permissionPickerHtml, bindPermissionPicker } from "../ui/permission_picker.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import { type AssistTileCfg } from "../session/session_inner.js";
import { mountPluginSettingPages } from "../features/plugin_contributions.js";
import {
  emptyCenter,
  emptyTitle,
  loadingCenter,
  lucideIcon,
  settingsCard,
  settingsItemDivider,
  settingsItemInfo,
  settingsItemRow,
  modelFormRow,
  modelFormLabel,
  subagentGlyph,
} from "../ui/primitives.js";
import { CONTRIBUTIONS_CHANGED } from "../core/plugin_events.js";
import { isDataLoading, dataArrived } from "../core/data-load.js";
import { renderPluginPanelImpl } from "./plugin-panels.js";
import { renderProviderDialogImpl } from "./provider-dialog.js";
import {
  bindVersionTapUnlockImpl,
  loadVersionsImpl,
  handleAgentTapImpl,
  handleDesktopTapImpl,
  openImpl,
  openModelCreateImpl,
  updateSidebarNavImpl,
  closeImpl,
  _cleanupTransientOverlaysImpl,
  focusSearchImpl,
  onSearchInputImpl,
  filterNavItemsImpl,
  _updateDividerVisibilityImpl,
  highlightInPanelImpl,
  isHighlightableImpl,
  clearHighlightsImpl,
  refreshCurrentPanelImpl,
  switchPanelImpl,
  showSkillDetailImpl,
  showSkillListImpl,
  showMcpCreateImpl,
  showMcpListImpl,
  showAgentCreateImpl,
  showAgentListImpl,
  showProviderCreateImpl,
  showProviderEditImpl,
  renderAllImpl,
} from "./lifecycle.js";
import { attachInputExpand } from "../ui/input-expand.js";
import { searchSettingsNavItems, SEARCH_FILTER_META, SETTINGS_NAV_ITEMS } from "../features/search.js";
import { setSearchFilter } from "../core/state.js";
import { isDemoMode, demoModelName, demoItemName, demoDescText } from "../features/demo_mode.js";
import { renderDeveloperImpl, renderStorageImpl, renderAboutImpl, renderGitImpl, renderWorktreesImpl } from "./meta-panels.js";
initLocale();
export const APP_VERSION = "0.5.1";
/**
 * Sub-agent glyph — the same broken square the chat strip and the settings
 * sidebar use (`subagentGlyph()` in `ui/primitives.ts`), so the agent panel
 * never drifts to a second icon.
 */
const SUB_AGENT_GLYPH = subagentGlyph();
export type PanelId =
  | "account"
  | "general"
  | "personalization"
  | "flow"
  | "usage"
  | "shortcuts"
  | "storage"
  | "workspace"
  | "model"
  | "gateway"
  | "library"
  | "skills"
  | "hooks"
  | "plugins"
  | "mcp"
  | "git"
  | "worktrees"
  | "agent"
  | "about"
  | "developer"
  | "firmiana"
  | "assist";
const DEV_MODE_STORAGE_KEY = "encre-dev-mode";
const DEV_TAP_THRESHOLD = 7;
const DEV_TAP_RESET_MS = 2500;
let _devTapCount = 0;
let _devTapTimer: number = 0;
const EE_TAP_THRESHOLD = 5;
const EE_TAP_RESET_MS = 3000;
let _eeTapCount = 0;
let _eeTapTimer: number = 0;
function isDevModeEnabled(): boolean {
  try {
    return localStorage.getItem(DEV_MODE_STORAGE_KEY) === "1";
  }
  catch {
    return false;
  }
}
export function setDevModeEnabled(enabled: boolean): void {
  try {
    if (enabled)
      localStorage.setItem(DEV_MODE_STORAGE_KEY, "1");
    else
      localStorage.removeItem(DEV_MODE_STORAGE_KEY);
  }
  catch {
    // localStorage unavailable —fail silently
  }
}
const PERMISSION_OPTIONS = ["default", "auto", "bypass", "custom"];
/**
 * The four auxiliary session surfaces the Assist panel launches into.
 */
export type AssistKind = "terminal" | "editor" | "review" | "browser";
/**
 * xterm's default word separators. A named constant because the value
 * contains both a double quote and a backtick, which is exactly the kind of
 * literal that breaks when it is written inline inside a template string.
 */
/** Options for {@link Settings._showFormDialog}: shared chrome rules plus an
 *  optional close hook used by nested dialogs (e.g. workspace settings) to
 *  clear their own handle when the shared guard closes the card. */
interface SettingsFormDialogOptions extends PanelEditorOptions {
  onClose?: () => void;
}

/** Handle returned by both dialog flavours, including the shared exit guard. */
interface SettingsFormDialogHandle {
  overlay: HTMLElement;
  close: (repaint?: boolean) => void;
  isDirty: () => boolean;
  rebaseline: () => void;
  requestClose: () => Promise<boolean>;
  registerDirtyProbe: (probe: () => string) => void;
}

export const DEFAULT_TERM_WORD_SEPARATORS = "  ()[]{}\",`";
export class Settings {
  private nav: HTMLElement;
  private currentPanel: PanelId = "general";
  /** Panels that have been on screen at least once. A panel nobody has opened
   *  has no DOM the reader can see, so `renderAll` skips it and `switchPanel`
   *  paints it on first activation (see `renderAllImpl`). */
  private _paintedPanels = new Set<string>();
  private panels: Record<PanelId, HTMLElement>;
  private searchInput: HTMLInputElement;
  private searchTimer: number = 0;
  private _versions: {
    desktop: string;
    agent: string;
  } | null = null;
  private _usageBarChart: import("chart.js").Chart | null = null;
  private _usageBarChartData: {
    labels: string[];
    datasets: any[];
  } | null = null;
  private _usageGroupBy: "model" | "channel" = "model";
  // Reentrancy guard for the async usage render. Because _renderUsageSection
  // awaits `import("chart.js")`, concurrent triggers (refresh callback + tab
  // switch + autorun on usageStats change) stack multiple
  // Chart.js instances onto the canvas that innerHTML just replaced unless
  // they are guarded.  // Overlapping triggers are coalesced into a single re-run via
  // _usageRenderPending.
  private _usageRendering: boolean = false;
  private _usageRenderPending: boolean = false;
  // Render-dedup: state replaces the usageStats object on every push, so
  // reference equality is an exact "did the data change" test. Panel
  // switches re-enter _renderUsageSection constantly; this check lets a
  // visit with unchanged data skip the loading state entirely.
  private _lastUsageStatsRendered: UsageStatsData | null | undefined = undefined;
  private _lastUsageMutedRendered: string | null = null;
  private _lastUsageGroupByRendered: "model" | "channel" | null = null;
  private _lastUsageLocaleRendered: Locale | null = null;
  private _recordingShortcutId: string | null = null;
  private _captureHandler: ((ev: KeyboardEvent) => void) | null = null;
  private _recordingTimer: ReturnType<typeof setInterval> | null = null;
  private _timePreviewTimer: ReturnType<typeof setInterval> | null = null;
  private _recordingDeadline: number | null = null;
/**
   * The `.settings-card` inside an open shortcuts editor card
   * (Personalization →Shortcuts), kept so an in-place repaint during
   * recording stays live.
   */
private _shortcutsEditorCard: HTMLElement | null = null;
/**
   * Clear the 20s recording countdown timer. Safe to call repeatedly.
   */
private _stopShortcutCountdown(): void {
    if (this._recordingTimer !== null) {
      clearInterval(this._recordingTimer);
      this._recordingTimer = null;
    }
    this._recordingDeadline = null;
  }
  constructor() {
    this.nav = document.querySelector(".sidebar-settings-items")!;
    this.panels = {
      account: document.getElementById("panel-account")!,
      general: document.getElementById("panel-general")!,
      personalization: document.getElementById("panel-personalization")!,
      flow: document.getElementById("panel-flow")!,
      usage: document.getElementById("panel-usage")!,
      shortcuts: document.getElementById("panel-shortcuts")!,
      storage: document.getElementById("panel-storage")!,
      workspace: document.getElementById("panel-workspace")!,
      model: document.getElementById("panel-model")!,
      gateway: document.getElementById("panel-gateway")!,
      library: document.getElementById("panel-library")!,
      skills: document.getElementById("panel-skills")!,
      hooks: document.getElementById("panel-hooks")!,
      plugins: document.getElementById("panel-plugins")!,
      assist: document.getElementById("panel-assist")!,
      mcp: document.getElementById("panel-mcp")!,
      git: document.getElementById("panel-git")!,
      worktrees: document.getElementById("panel-worktrees")!,
      agent: document.getElementById("panel-agent")!,
      about: document.getElementById("panel-about")!,
      developer: document.getElementById("panel-developer")!,
      firmiana: document.getElementById("panel-firmiana")!,
    };
    this.searchInput = document.querySelector(".sidebar-settings-search-input") as HTMLInputElement;
    this.searchInput?.addEventListener("input", () => this.onSearchInput());
    document.getElementById("btn-settings-back")?.addEventListener("click", () => this.close());
    this.bindVersionTapUnlock();
    this.loadVersions();
    this.nav.addEventListener("click", (e) => {
      const target = (e.target as HTMLElement).closest(".settings-nav-item") as HTMLElement | null;
      if (!target) return;
      const panel = target.getAttribute("data-panel") as PanelId;
      if (panel) this.switchPanel(panel);
    });
    // Plugin-contributed pages and rows reuse the view's own dropdown and
    // saveSetting machinery, so they look and persist exactly like the
    // first-party settings.  They are re-mounted whenever the contribution set
    // changes (plugin_ui_sync / hot reload).
    const pluginHelpers = {
      saveSetting: (key: string, value: string) => this.saveSetting(key, value),
    };
    mountPluginSettingPages(pluginHelpers);
    window.addEventListener(CONTRIBUTIONS_CHANGED, () => mountPluginSettingPages(pluginHelpers));
    initSettingsDomEvents.call(this);
  }
  private bindVersionTapUnlock(): void {
    bindVersionTapUnlockImpl.call(this);
  }
  private async loadVersions(): Promise<void> {
    return loadVersionsImpl.call(this);
  }
  private handleAgentTap(): void {
    handleAgentTapImpl.call(this);
  }
  private handleDesktopTap(): void {
    handleDesktopTapImpl.call(this);
  }
  open(): void {
    openImpl.call(this);
  }
  public openModelCreate(): void {
    openModelCreateImpl.call(this);
  }
  /**
   * Open settings on the self-evolution panel and show the requested memory
   * in the editor card's reader sub-page. Used by the summary panel's memory
   * reference rows.
   */

  public openFirmianaMemoryDetail(path: string): void {
    this.open();
    this.switchPanel("firmiana");
    this._openMemoryEditor(path);
  }
  private updateSidebarNav(): void {
    updateSidebarNavImpl.call(this);
  }
  close(): void {
    void closeImpl.call(this);
  }
  private _cleanupTransientOverlays(): void {
    _cleanupTransientOverlaysImpl.call(this);
  }
  focusSearch(): void {
    focusSearchImpl.call(this);
  }
  private onSearchInput(): void {
    onSearchInputImpl.call(this);
  }
  private filterNavItems(q: string): void {
    filterNavItemsImpl.call(this, q);
  }
  private _updateDividerVisibility(): void {
    _updateDividerVisibilityImpl.call(this);
  }
  private highlightInPanel(panelId: PanelId, query: string): void {
    highlightInPanelImpl.call(this, panelId, query);
  }
  private isHighlightable(el: HTMLElement, panel: HTMLElement): boolean {
    return isHighlightableImpl(el, panel);
  }
  private clearHighlights(): void {
    clearHighlightsImpl();
  }
  private modelCreateActive = false;
  private refreshCurrentPanel(): void {
    refreshCurrentPanelImpl.call(this);
  }
  switchPanel(id: PanelId): void {
    switchPanelImpl.call(this, id);
  }
  /**
   * Jump straight to one auxiliary-surface card inside the Assist panel.
   * There is no standalone `"browser"` panel id —every auxiliary-surface
   * entry point (including the browser toolbar's gear) lands on
   * Assist →<surface>.
   */

  openAssistSurface(kind: AssistKind): void {
    this.switchPanel("assist");
    void this.renderAssistSurface(kind);
  }
  private showSkillDetail(skillName: string, isEdit = false): void {
    showSkillDetailImpl.call(this, skillName, isEdit);
  }
  private showSkillList(): void {
    showSkillListImpl.call(this);
  }
  private showMcpCreate(editIdx?: number): void {
    showMcpCreateImpl.call(this, editIdx);
  }
  private showMcpList(): void {
    showMcpListImpl.call(this);
  }
  private showAgentCreate(existing?: import("../core/types.js").SubAgentConfig): void {
    showAgentCreateImpl.call(this, existing);
  }
  private showAgentList(): void {
    showAgentListImpl.call(this);
  }
  private showProviderCreate(): void {
    showProviderCreateImpl.call(this);
  }
  private showProviderEdit(idx: number): void {
    showProviderEditImpl.call(this, idx);
  }
  private showModelPoolSettings(idx: number): void {
    this._renderModelPoolSettingsDialog(idx);
  }
  renderAll(): void {
    renderAllImpl.call(this);
  }
  renderPlugins(): void {
    renderPluginPanelImpl.call(this);
  }
  private renderDropdown(
    id: string, options: DropdownOption[], currentId: string, onChange: (val: string) => void,
    variant?: DropdownVariant,
  ): string {
    return renderDropdownImpl.call(this, id, options, currentId, onChange, undefined, variant);
  }
  private modeHint(modeKey: string): string {
    return modeHintImpl.call(this, modeKey);
  }
  private bindDropdown(id: string, onChange: (val: string) => void): void {
    bindDropdownImpl.call(this, id, onChange);
  }
  private renderAccount(): void {
    renderAccountImpl.call(this);
  }
  private renderGeneral(): void {
    renderGeneralImpl.call(this);
  }
  private renderPersonalization(): void {
    renderPersonalizationImpl.call(this);
  }
  private applyInterfaceSize(size: string): void {
    applyInterfaceSizeImpl.call(this, size);
  }
  private renderFlow(): void {
    renderFlowImpl.call(this);
  }
  /**
   * System network-proxy sub-page —opens as an inline panel editor so it
   * survives panel hops exactly like the assist cards.
   */

  private _openNetworkProxyEditor(): void {
    openNetworkProxyEditorImpl.call(this);
  }
  /**
   * Device-permissions sub-page — the app-wide master switch and every
   * category switch, hosted in the same inline panel editor as the proxy.
   */

  private _openDevicePermissionsEditor(): void {
    openDevicePermissionsEditorImpl.call(this);
  }
  private renderShortcuts(): void {
    renderShortcutsImpl.call(this);
  }
  /**
   * The Personalization panel's Shortcuts row opens the keybinds as an
   * inline editor card (same shape as the Assist panel's rows).
   */

  private openShortcutsEditor(): void {
    openShortcutsEditorImpl.call(this);
  }
  private shortcutsRowsHtml(): string {
    return shortcutsRowsHtmlImpl.call(this);
  }
  private bindShortcutsCard(card: HTMLElement): void {
    bindShortcutsCardImpl.call(this, card);
  }
  private refreshOpenShortcutsEditor(): void {
    refreshOpenShortcutsEditorImpl.call(this);
  }
  private saveSetting(key: string, value: string): void {
    saveSettingImpl.call(this, key, value);
  }
  private saveTheme(value: string): void {
    saveThemeImpl.call(this, value);
  }
  private saveSkin(value: string): void {
    saveSkinImpl.call(this, value);
  }
  private esc(s: string): string {
    return escImpl(s);
  }
  private _maxTokensDefault(backendType: string, context?: number): number {
    return _maxTokensDefaultImpl(backendType, context);
  } // Every panel-list render below bails out while that panel holds an inline
  // editor draft: re-painting the list would wipe the form the user is filling
  // in (and lose the caret) on every state push.  The panel repaints itself
  // once the editor closes (`_renderPanelBody`).
  private renderModel(): void {
    if (this._panelEditorActive("model")) return;
    renderModelImpl.call(this);
  }
  private renderGateway(): void {
    if (this._panelEditorActive("gateway")) return;
    renderGatewayImpl.call(this);
  }
  private renderGit(): void {
    renderGitImpl.call(this);
  }

  private renderWorktrees(): void {
    renderWorktreesImpl.call(this);
  }
  /**
   * Open the connector surface (unified shell) for any adapter.
   *
   * One surface serves both cases —the connector's whole life lives here:
   * - Not configured yet: the auth preview (the "start configuration" stage)
   * shows first, then the go-to-configuration action swaps the permission
   * slot for the real config surface.
   * - Already configured: the preview is skipped entirely (startAtConfig);
   * the surface lands straight in the edit surface —the same stage-2
   * content, no re-consent on every visit.
   * Either way the same `_adapterConfigStage` builder produces the config
   * surface, and the overlay is scoped to `#main-content` (never the app).
   */

  private _showAdapterConfigDialog(defId: string): void {
    showAdapterConfigDialogImpl.call(this, defId);
  }
  /**
   * Shared QR-scan area markup (first-config auth surface + re-edit dialog).
   * Reuses the global `#dlg-weixin-qr-*` ids —only one connector surface is
   * open at a time, so the scan-result handler in events_bind stays valid.
   */

  private _qrAreaHtml(defId: string): string {
    return qrAreaHtmlImpl.call(this, defId);
  }
  /**
   * Shared credential-field rows (first-config auth surface + re-edit
   * dialog). Inputs carry both `id="dlg-<id>-<key>"` (dialog save path) and
   * `data-connector-key="<key>"` (auth-surface save collection).
   */

  private _adapterFieldRowsHtml(defId: string, fields: {
    key: string;
    labelKey: string;
    type: "text" | "password" | "number" | "textarea";
    placeholderKey?: string;
  }[]): string {
    return adapterFieldRowsHtmlImpl.call(this, defId, fields);
  }
  /**
   * Start a QR scan stage inside `root` (auth-surface slot or a dialog body):
   * flags the scan-result handler to accept events, fetches the QR, binds the
   * refresh overlay, and registers the close callback so the handler can
   * dismiss the surface once the phone confirms.
   */

  private _bindQrScanStage(defId: string, root: HTMLElement, close: () => void): void {
    bindQrScanStageImpl.call(this, defId, root, close);
  }
  /**
   * Reset QR-scan state after the surface closes (countdown timer + flags).
   */

  private _cleanupQrStage(): void {
    cleanupQrStageImpl.call(this);
  }
  /**
   * Build the stage-2 config surface for a connector (shared by first-config
   * and edit: both run on the unified auth shell). `getClose` supplies the
   * surface's programmatic close handle for the QR scan stage (assigned by
   * the time the go-to-configuration action mounts it).
   */

  private _adapterConfigStage(defId: string, getClose?: () => (() => void) | undefined): ConnectorAuthConfigStage {
    return adapterConfigStageImpl.call(this, defId, getClose);
  }
  /**
   * Reset keys for a QR adapter's unbind action (per-platform).
   */

  private _adapterUnbindKeys(defId: string): Record<string, any> {
    return adapterUnbindKeysImpl.call(this, defId);
  }
  private _getCatalog(): ModelCatalog {
    return getState().modelCatalog;
  }
  private _findProvider(providerId: string): ProviderEntry | undefined {
    return this._getCatalog().providers.find(p => p.id === providerId);
  }
  private _providerLabel(backendType: string): string {
    return this._findProvider(backendType)?.label || backendType || "?";
  }
  /**
   * Display name of a configured provider: custom providers use their
   * user-defined name, built-in ones their official catalog label.
   */

  private _providerDisplayName(p?: {
    backend_type: string;
    name?: string;
  }): string {
    if (!p) return "?";
    if (p.backend_type === "openai_compatible") return p.name?.trim() || this._providerLabel(p.backend_type);
    return this._providerLabel(p.backend_type);
  }
  private _renderProviderDialog(editIdx?: number): void {
    renderProviderDialogImpl.call(this, editIdx);
  }
  private _renderModelPoolSettingsDialog(_idx: number): void {
    renderModelPoolSettingsDialogImpl.call(this, _idx);
  } // ── Knowledge library (space →folder →typed leaves) ─────────────
/**
   * Library UI state: current selection, expanded branch ids, save timer.
   */
private _libSelectedId = "";
  private _libExpanded: Set<string> | null = null;
  private _libSaveTimer: ReturnType<typeof setTimeout> | null = null;
/**
   * Markdown leaf working buffer + view mode for the edit/preview toggle.
   */
private _libMdText = "";
  private _libMdMode: "preview" | "edit" = "preview";
  private _libIcon(type: string): string {
    return _libIconImpl.call(this, type);
  }
  private _libDisplayName(n: import("../core/types.js").LibraryNode): string {
    return _libDisplayNameImpl.call(this, n);
  }
  private _libFormatSize(size: number | undefined): string {
    return _libFormatSizeImpl.call(this, size);
  }
  private _libChildrenMap(
    nodes: import("../core/types.js").LibraryNode[],
  ): Map<string, import("../core/types.js").LibraryNode[]> {
    return _libChildrenMapImpl.call(this, nodes);
  }
  private _libTargetParentId(): string {
    return _libTargetParentIdImpl.call(this);
  }
  private renderLibrary(): void {
    renderLibraryImpl.call(this);
  }
  private _libNewItems(tFn: any): Array<{
    action: string;
    icon: string;
    label: string;
  }> {
    return _libNewItemsImpl.call(this, tFn);
  }
  private _renderLibTreeHtml(
    children: Map<string, import("../core/types.js").LibraryNode[]>, parentId: string, depth: number,
  ): string {
    return _renderLibTreeHtmlImpl.call(this, children, parentId, depth);
  }
  private _renderLibCrumbs(sel: import("../core/types.js").LibraryNode | null): string {
    return _renderLibCrumbsImpl.call(this, sel);
  }
  private _renderLibCrumbActions(sel: import("../core/types.js").LibraryNode | null, tFn: any): string {
    return _renderLibCrumbActionsImpl.call(this, sel, tFn);
  }
  private _renderLibContent(
    sel: import("../core/types.js").LibraryNode | null,
    children: Map<string, import("../core/types.js").LibraryNode[]>,
  ): string {
    return _renderLibContentImpl.call(this, sel, children);
  }
  private _renderLibPane(): void {
    _renderLibPaneImpl.call(this);
  }
  private _libSelect(nodeId: string): void {
    _libSelectImpl.call(this, nodeId);
  }
  private _libScheduleSave(nodeId: string, content: string): void {
    _libScheduleSaveImpl.call(this, nodeId, content);
  }
  private _libCollectSheet(): string[][] {
    return _libCollectSheetImpl.call(this);
  }
  private _bindLibraryInteractions(): void {
    _bindLibraryInteractionsImpl.call(this);
  }
  private _libHandleNew(action: string): void {
    _libHandleNewImpl.call(this, action);
  }
  public refreshLibraryTree(): void {
    refreshLibraryTreeImpl.call(this);
  }
  public refreshLibraryContent(): void {
    refreshLibraryContentImpl.call(this);
  }
  private _showDocNameDialog(defaultName: string, onConfirm: (name: string) => void, tFn: any): void {
    _showDocNameDialogImpl.call(this, defaultName, onConfirm, tFn);
  }
  private _showDocUrlDialog(parentId: string): void {
    _showDocUrlDialogImpl.call(this, parentId);
  }
  private _escapeHtml(str: string): string {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }
  /**
   * Settings panels whose create/edit forms are rendered as a floating card
   * over the settings content area (`.panel-editor` on `#main-content`, the
   * same mount pattern as `.encre-dialog-overlay`) instead of a full-screen
   * modal, so the settings sidebar stays usable and every panel keeps its own
   * isolated draft.
   */

  private static readonly INLINE_EDITOR_PANELS = new Set<string>([
    "general",
    "model",
    "agent",
    "mcp",
    "skills",
    "hooks",
    "gateway",
    "library",
    "firmiana",
    "assist",
    "workspace",
    "git",
    "worktrees",
    "personalization",
    "storage",
  ]);
/**
   * Fingerprint captured when a panel editor mounts. Keyed by the editor
   * node (WeakMap) so a torn-down draft's snapshot is reclaimed with it.
   */
private _editorBaselines = new WeakMap<HTMLElement, string>();
/**
   * The panel that should host an inline editor right now, or null when a
   * modal is still the right container (settings closed, or a panel that is
   * not a form host).
   */
private _inlineEditorHost(): {
    id: string;
    el: HTMLElement;
  } | null {
    if (!document.getElementById("app")?.classList.contains("settings-mode")) return null;
    const id = this.currentPanel as string;
    if (!Settings.INLINE_EDITOR_PANELS.has(id)) return null;
    const el = (this.panels as unknown as Record<string, HTMLElement>)[id];
    return el ? {
      id, el
    } : null;
  }
  /**
   * True while `panelId` holds an editor: its list render is skipped so the
   * draft (and the caret) survives a hop to another panel and back.
   */

  private _panelEditorActive(panelId: string): boolean {
    return !!this._editorHost()?.querySelector(`:scope > .panel-editor[data-panel="${panelId}"]`);
  }
  /**
   * The stable, non-scrolling, positioned element the inline editors mount
   * on —same approach as `Dialog` appending an `.encre-dialog-overlay` to
   * its container, so the backdrop never inherits anchors/transforms from
   * panel content.
   */

  private _editorHost(): HTMLElement | null {
    return document.getElementById("main-content");
  }
  /**
   * Order-stable fingerprint of every editable control inside an editor.
   * Delegates to the shared implementation (`ui/panel_editor.ts`) —the
   * class keeps the name so view-level rebaseline calls keep working.
   */

  private _serializePanelEditor(root: HTMLElement): string {
    return serializePanelEditorControls(root);
  }
  /**
   * Assist-style editors persist every control the moment it changes (the
   * shared `saveSetting` path), so the shell's dirty check must never fire on
   * them: re-snapshot the baseline after each edit and the back arrow closes
   * straight away instead of asking about changes that are already saved.
   */

  private _keepPanelEditorClean(editor: HTMLElement): void {
    const rebaseline = () => {
      this._editorBaselines.set(editor, this._serializePanelEditor(editor));
    };
    editor.addEventListener("change", rebaseline);
    editor.addEventListener("input", rebaseline);
    rebaseline();
  }
  /**
   * Every panel that currently owns an inline editor.
   */

  private _openPanelEditors(): Array<{
    id: string;
    panel: HTMLElement;
    editor: HTMLElement;
  }> {
    const out: Array<{
      id: string;
      panel: HTMLElement;
      editor: HTMLElement;
    }> = [];
    const panels = this.panels as unknown as Record<string, HTMLElement>;
    this._editorHost()?.querySelectorAll<HTMLElement>(":scope > .panel-editor").forEach((editor) => {
      const id = editor.dataset.panel || "";
      if (id && panels[id])
        out.push({
          id, panel: panels[id], editor
        });
    });
    return out;
  }
  /**
   * Re-paint a panel's list/landing content once its editor is gone.
   */

  private _renderPanelBody(panelId: string): void {
    // One failing settings panel keeps its previous DOM and must not abort
    // the panel switch or any other surface. Immediate mode of the single
    // render scheduler, so settings paints share the same path.
    runScheduledRenderNow(`settings:${panelId}`, () => runRenderPhase("settings-panel", panelId, () => {
      switch (panelId) {
        case "model":
          this.renderModel();
          break;
        case "skills":
          this.renderSkills();
          break;
        case "gateway":
          this.renderGateway();
          break;
        case "mcp":
          this.renderMcpList();
          break;
        case "agent":
          this.renderAgent();
          break;
        case "firmiana":
          this.renderFirmianaPanel();
          break;
        case "assist":
          this.renderAssistPanel();
          break;
        case "library":
          this.renderLibrary();
          break;
        case "workspace":
          this.renderWorkspacePanel();
          break;
        case "git":
          this.renderGit();
          break;
        case "worktrees":
          this.renderWorktrees();
          break;
      }
    }));
  }
  /**
   * Unmount an inline editor and give its panel the list back. The editor
   * fades out as one unit (backdrop + card + controls share the same exit
   * animation), so the card never snaps away while its controls linger.
   */

  private _disposePanelEditor(editor: HTMLElement, repaint: boolean): void {
    unregisterSurface(editor);
    removeAnimated(editor, () => {
      this._editorBaselines.delete(editor);
      // The memory editor owns live singletons (graph control, detail loader)
      // outside the editor node —tear them down with the card so a stale
      // handle is never fed updates or blocks resubscription.
      if (editor.dataset.panel === "firmiana") {
        this._memoryGraphCtl?.destroy();
        this._memoryGraphCtl = null;
        this._destroyMemoryDetailLoader();
      }
      if (!repaint) return;
      const id = editor.dataset.panel || "";
      if (id && (this.panels as unknown as Record<string, HTMLElement>)[id]) this._renderPanelBody(id);
    }, "closing");
  }
  /**
   * Leaving the settings view: if a panel still holds a modified draft, ask
   * before discarding it. `false` means the user chose to stay.
   */

  private async _confirmDiscardEditors(): Promise<boolean> {
    const open = this._openPanelEditors();
    if (open.length === 0) return true;
    const dirty = open.filter(({ editor }) => {
      const baseline = this._editorBaselines.get(editor);
      return baseline !== undefined && this._serializePanelEditor(editor) !== baseline;
    });
    if (dirty.length > 0) {
      const name = dirty[0].editor.querySelector(".panel-editor-title-text")?.textContent || "";
      const ok = await Dialog.confirm(t("sessionInner.closeUnsavedTitle"), t("sessionInner.closeUnsavedMessage", {
        name
      }), {
        primary: t("sessionInner.discardChanges")
      });
      if (!ok) return false;
    }
    open.forEach(({ editor }) => this._disposePanelEditor(editor, false));
    return true;
  }
  /**
   * Chrome options shared by both dialog flavours —defined in the shared
   * module `ui/panel_editor.ts` ({@link PanelEditorOptions}).
   */
/**
 * Entry point for every settings create/edit form.
 *
 * Inside settings the form becomes a floating card anchored to the owning
 * panel (`_showPanelEditor`), so the sidebar stays clickable and each panel
 * keeps an isolated draft. Anywhere else —or for panels that are not form
 * hosts —it stays the classic full-screen modal.
 *
 * Both flavours return `overlay`, which is what keeps every dialog body
 * untouched: they all resolve their controls via `overlay.querySelector`.
 */

  private _showFormDialog(title: string, bodyHtml: string, wide: boolean = false, opts?: SettingsFormDialogOptions): SettingsFormDialogHandle {
    const host = this._inlineEditorHost();
    if (host) return this._showPanelEditor(host.id, host.el, title, bodyHtml, wide, opts);
    return this._showModalFormDialog(title, bodyHtml, wide, opts);
  }
  /**
   * Full-screen modal flavour —a centered `.toast-dialog` overlay,
   * honouring `footer: "none"` to drop the footer row (the modal has no
   * back arrow).
   */

  private _showModalFormDialog(title: string, bodyHtml: string, wide: boolean = false, opts?: SettingsFormDialogOptions): SettingsFormDialogHandle {
    const overlay = document.createElement("div");
    overlay.className = "toast-overlay";
    overlay.innerHTML = `      <div class="toast-dialog ${wide ? 'dialog-wide' : ''}">
        <div class="toast-title">${this._escapeHtml(title)}</div>
        <div class="dialog-body" style="display:flex;flex-direction:column;width:100%;flex:1 1 auto;min-height:0;box-sizing:border-box">${bodyHtml}</div>
        <div class="dialog-footer">
          <button class="btn" id="dialog-form-cancel">${t("common.cancel")}</button>
          <button class="btn btn--primary" id="dialog-form-ok">${t("common.confirm")}</button>
        </div>
      </div>`;
    document.body.appendChild(overlay);
    // Real-time pages (`footer: "none"`) drop the footer row entirely: the
    // modal has no back arrow, so the caller's own exit owns closing.
    if (opts?.footer === "none")
      overlay.querySelector(".dialog-footer")?.remove();
    // Same wiring as the in-panel flavour: any `.input-wrapper--dialog` holding
    // a multi-line textarea gets the composer's expand toggle (top-right,
    // hover-revealed).  New dialogs built on this entry get it for free.
    attachInputExpand(overlay);
    overlay.querySelectorAll("textarea").forEach((ta) => {
      let raf = 0;
      const autoResize = () => {
        if (raf) return;
        raf = requestAnimationFrame(() => {
          raf = 0;
          ta.style.height = "auto";
          ta.style.height = Math.min(ta.scrollHeight, 300) + "px";
        });
      };
      ta.addEventListener("input", autoResize);
      autoResize();
    });
    // Auto-resize contenteditable prompt-inputs in dialogs
    overlay.querySelectorAll(".prompt-input[contenteditable]").forEach((el) => {
      const ph = el.parentElement?.querySelector(".prompt-placeholder") as HTMLElement;
      let raf = 0;
      const update = () => {
        if (raf) return;
        raf = requestAnimationFrame(() => {
          raf = 0;
          (el as HTMLElement).style.height = "auto";
          (el as HTMLElement).style.height = Math.min((el as HTMLElement).scrollHeight, 300) + "px";
          if (ph) {
            ph.classList.toggle("hidden", (el.textContent || "").trim().length > 0);
          }
        });
      };
      el.addEventListener("input", update);
      update();
    });
    // A settings form that has to use the full-screen flavour still belongs to
    // the panel that opened it: the host shelves it while another panel is up,
    // instead of leaving it floating over the chat once settings closes.
    let closed = false;
    const dispose = () => {
      if (closed) return;
      closed = true;
      unregisterSurface(overlay);
      removeAnimated(overlay);
      opts?.onClose?.();
    };
    const guard = createPanelEditorGuard(overlay, {
      title,
      prompt: opts?.footer !== "none",
      onClose: dispose,
    });
    registerSurface(overlay, {
      scope: "panel", panelKey: this.currentPanel as string, onClose: () => dispose(),
    });
    overlay.querySelector("#dialog-form-cancel")?.addEventListener("click", () => {
      void guard.requestClose();
    });
    const close = () => dispose();
    // No "click outside to dismiss" -- the form has unsaved edits and the
    // user has to deliberately press Cancel to discard them.  Also avoids
    // accidental dismissal when the user clicks on dropdown menus that
    // temporarily extend beyond the dialog bounds.
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: overlay
      });
    }
    return {
      overlay,
      close,
      isDirty: guard.isDirty,
      rebaseline: guard.rebaseline,
      requestClose: guard.requestClose,
      registerDirtyProbe: guard.registerDirtyProbe,
    };
  }
  /**
   * In-panel flavour of {@link _showFormDialog}.
   *
   * The form is a floating card over the settings content area: exactly like
   * `Dialog` mounting an `.encre-dialog-overlay`, the dimmed, blurred
   * backdrop is appended directly to a stable positioned container
   * (`#main-content`) —never inside panel content, where animations and
   * transforms would steal the anchoring. The settings sidebar keeps
   * working, and the draft is owned by one panel alone (keyed by
   * `data-panel`): hopping to another panel merely shelves it
   * (`.panel-editor-off`), and coming back re-shows it exactly as it was
   * left. Only an explicit close (Back / Cancel) or leaving settings can
   * throw the draft away, and both ask first when it was modified.
   *
   * The card reuses the `.toast-dialog` markup shell purely as a form hook
   * (`.model-form-*` rules, expand toggle, footer buttons); the floating-card
   * chrome (backdrop, background / border / radius / shadow) comes from the
   * `.panel-editor` CSS, mirroring `.encre-dialog-overlay`.
   */

  private _showPanelEditor(
    panelId: string, panel: HTMLElement, title: string, bodyHtml: string, wide: boolean, opts?: SettingsFormDialogOptions,
  ): SettingsFormDialogHandle {
    const host = this._editorHost() ?? panel;
    // One editor per panel: mounting a second replaces the first, so a panel
    // can never show two competing drafts.
    host.querySelectorAll(`:scope > .panel-editor[data-panel="${panelId}"]`).forEach((el) => el.remove());
    // The markup, chrome rules (arrow visibility / footer / exit guard), dirty
    // fingerprint and input auto-grow live in one shared implementation,
    // `ui/panel_editor.ts`.  Here we only tag the editor with its panel id and
    // wire the scope-host shelving lifecycle around it.
    let editor: HTMLElement | null = null;
    const dispose = (repaint: boolean) => {
      if (editor) this._disposePanelEditor(editor, repaint);
    };
    const handle = mountPanelEditor(host, {
      title, bodyHtml, wide, chrome: opts, baselines: this._editorBaselines,
      onClose: () => {
        opts?.onClose?.();
        dispose(true);
      },
    });
    editor = handle.editor;
    editor.dataset.panel = panelId;
    // Only the current panel's editor is visible; every other panel's draft
    // stays mounted but shelved via `panel-editor-off` (display:none —the
    // subtree leaves rendering entirely, so no control can outlive the shell).
    // Re-showing replays the enter animations from zero: backdrop, card and
    // controls appear as one synchronized surface.  Draft state survives —
    // the DOM nodes are only taken out of rendering, not destroyed.
    //
    // The editor declares itself to the scope host as panel-owned and
    // self-shelving: switching panels is the host's job, so no hand-written
    // sweep of `#main-content` is left to remember this node.
    registerSurface(editor, {
      scope: "panel",
      panelKey: panelId,
      mode: "self",
      onHide: () => editor!.classList.add("panel-editor-off"),
      onShow: () => editor!.classList.remove("panel-editor-off"),
      onClose: () => dispose(true),
    });
    // `repaint` defaults to true (form dialogs repaint their panel list on
    // close); view-only dialogs (e.g. the memory detail reader) pass false --
    // repainting would rebuild the panel and reset the graph view, which
    // would read to the user like the page spontaneously refreshed.
    const close = (repaint = true) => dispose(repaint);
    return {
      overlay: editor,
      close,
      isDirty: handle.isDirty,
      rebaseline: handle.rebaseline,
      requestClose: handle.requestClose,
      registerDirtyProbe: handle.registerDirtyProbe,
    };
  }
  private _chooseImportMode(): Promise<"overwrite" | "replace" | "skip" | null> {
    // Reuse the standard form dialog + the project's settings-dropdown widget
    // so the picker matches the rest of the app.  The destructive "replace"
    // option still triggers a second, high-priority confirmation.
    return new Promise((done) => {
      const modeOptions: DropdownOption[] = [{
          id: "overwrite", label: t("settings.storageImportModeOverwrite")
        }, {
          id: "replace", label: t("settings.storageImportModeReplace")
        }, {
          id: "skip", label: t("settings.storageImportModeSkip")
        },];
      const bodyHtml = `        ${modelFormRow(`${modelFormLabel("")}${this.esc(t("settings.storageImportModeDesc"))}</label>
          <div class="model-form-dropdown-row">
            ${this.renderDropdown("import-mode", modeOptions, "overwrite", () => {
      })}
          </div>
          <div class="model-form-hint" id="import-mode-desc">${this.esc(t("settings.storageImportModeOverwriteDesc"))}</div>
        `, ` style="flex-direction:column;align-items:stretch"`)}`;
      let resolved = false;
      // `onClose` covers every exit path through the shared guard (Cancel /
      // Back): only an unconfirmed caller still waiting resolves with `null`.
      const { overlay, close } = this._showFormDialog(
        t("settings.storageImportTitle"), bodyHtml, false, {
          onClose: () => {
            if (!resolved) {
              resolved = true;
              done(null);
            }
          },
        },
      );
      const modeDescriptions: Record<string, string> = {
        overwrite: t("settings.storageImportModeOverwriteDesc"),
        replace: t("settings.storageImportModeReplaceDesc"),
        skip: t("settings.storageImportModeSkipDesc"),
      };
      let selected: "overwrite" | "replace" | "skip" = "overwrite";
      this.bindDropdown("import-mode", (val) => {
        selected = (val as "overwrite" | "replace" | "skip") || "overwrite";
        const desc = overlay.querySelector("#import-mode-desc") as HTMLElement;
        if (desc)
          desc.textContent = modeDescriptions[selected] || "";
      });
      const finish = (v: "overwrite" | "replace" | "skip" | null) => {
        if (resolved) return;
        resolved = true;
        close(false);
        done(v);
      };
      const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
      okBtn.addEventListener("click", async () => {
        if (selected === "replace") {
          const sure = await Dialog.confirm(
            t("settings.storageImportReplaceTitle"), t("settings.storageImportReplaceConfirm"), {
              priority: "high", scope: "app"
            },
          );
          if (!sure) return;
        }
        finish(selected);
      });
      // Cancel is wired by the shared panel-editor guard (or the modal guard);
      // its `onClose` above resolves this promise with `null` after confirming.
    });
  }
  private renderSkills(): void {
    if (this._panelEditorActive("skills")) return;
    const st = getState();
    const skills: SkillInfo[] = [...st.skillsList].sort((a, b) => a.name.localeCompare(b.name, undefined, {
      sensitivity: "base", numeric: true
    }));
    const enabled = new Set(st.enabledSkills);
    let rowsHtml = "";
    for (const sk of skills) {
      const isOn = enabled.has(sk.name);
      const isUser = sk.source === "user" || sk.source === "project";
      const canDelete = sk.source !== "bundled" && sk.source !== "managed";
      const demo = isDemoMode();
      const skillLabel = demo ? demoItemName("Skill", sk.name) : sk.name;
      const skillDesc = demo ? demoDescText(sk.name) : sk.description;
      rowsHtml += `        <div class="model-table-row" data-skill="${this.esc(sk.name)}">
          <div class="model-table-cell model-cell-name">
            <span class="model-name-text">${this.esc(skillLabel)}</span>
          </div>
          <div class="model-table-cell model-cell-provider">
            <span class="skill-desc-text"${skillDesc ? ` data-tooltip="${this.esc(skillDesc)}"` : ""}>${this.esc(skillDesc)}</span>
          </div>
          <div class="model-table-cell model-cell-actions">
            <button class="btn-icon" data-action="view-skill" data-name="${this.esc(sk.name)}" data-tooltip="${t("settings.view")}">
              ${lucideIcon("arrow-up-right")}
            </button>
            ${isUser ? `<button class="btn-icon" data-action="edit-skill" data-name="${this.esc(sk.name)}" data-tooltip="${t("settings.edit")}">
              ${lucideIcon("pencil")}
            </button>` : ""}
            ${canDelete ? iconButton({
        attrs: {
          "data-action": "delete-skill", "data-name": this.esc(sk.name)
        }, tooltip: t("settings.delete")
      }) : ""}
            <label class="toggle-switch toggle-sm">
              <input type="checkbox" class="skill-toggle" data-skill="${this.esc(sk.name)}" ${isOn ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </label>
          </div>
        </div>`;
    }
    const skillsContentHtml = isDataLoading("config", skills.length > 0)
      ? loadingCenter("data-settings-section-empty")
      : skills.length === 0
        ? emptyCenter(lucideIcon("wand-2") + emptyTitle(t("settings.noSkills")), 'data-settings-section-empty')
        : settingsCard() + `        <div class="model-table">
          <div class="model-table-header">
            <div class="model-table-cell model-cell-name">${t("settings.skillName")}</div>
            <div class="model-table-cell model-cell-provider">${t("settings.skillDescription")}</div>
            <div class="model-table-cell model-cell-actions">${t("settings.actions")}</div>
          </div>
          ${rowsHtml}
        </div>` + "</div>";
    const commandsHtml = this.renderCommandsHTML();
    this.panels.skills.innerHTML = `      <div class="settings-section-title">
        ${lucideIcon("wand-2", "lucide section-title-icon")} ${t("settings.skillsManagement")}
        <button type="button" class="btn-icon flex-spacer" id="btn-install-skill" data-tooltip="${t("settings.addSkill")}">
          ${lucideIcon("plus")}
        </button>
      </div>
      ${skillsContentHtml}
      <div class="settings-section-title">
        ${lucideIcon("terminal", "lucide section-title-icon")} ${t("settings.slashCommands")}
        <button type="button" class="btn-icon flex-spacer" id="btn-add-command" data-tooltip="${t("settings.addCommand")}">
          ${lucideIcon("plus")}
        </button>
      </div>
      ${commandsHtml}
      <div id="skills-rules-host"></div>`;
    // The global-rules table renders inline, in the same section-heading +
    // framed-card shape as the two sections above —no sub-page hop.
    this._rulesEditorHost = this.panels.skills.querySelector("#skills-rules-host") as HTMLElement | null;
    this.renderRules();
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: this.panels.skills
      });
    }
  }
  private renderCommandsHTML(): string {
    const st = getState();
    const cmds = [...st.customCommands].sort((a, b) => a.name.localeCompare(b.name, undefined, {
      sensitivity: "base", numeric: true
    }));
    if (isDataLoading("config", cmds.length > 0)) {
      return loadingCenter("data-settings-section-empty");
    }
    if (cmds.length === 0) {
      return emptyCenter(
        lucideIcon("terminal") + emptyTitle(t("settings.noCommands")),
        'data-settings-section-empty',
      );
    }
    let rowsHtml = "";
    for (const cmd of cmds) {
      const demo = isDemoMode();
      const cmdLabel = demo ? demoItemName("Command", cmd.name) : cmd.name;
      const cmdTitle = demo ? demoDescText(cmd.name) : cmd.title;
      rowsHtml += `        <div class="model-table-row" data-command="${this.esc(cmd.name)}">
          <div class="model-table-cell model-cell-name">
            <span class="model-name-text">/${this.esc(cmdLabel)}</span>
          </div>
          <div class="model-table-cell model-cell-provider">
            <span class="skill-desc-text">${this.esc(cmdTitle)}</span>
          </div>
          <div class="model-table-cell model-cell-actions">
            <button class="btn-icon" data-action="edit-command" data-name="${this.esc(cmd.name)}" data-tooltip="${t("settings.edit")}">
              ${lucideIcon("pencil")}
            </button>
            ${iconButton({
        attrs: {
          "data-action": "delete-command", "data-name": this.esc(cmd.name)
        }, tooltip: t("settings.delete")
      })}
          </div>
        </div>`;
    }
    return settingsCard() + `      <div class="model-table">
        <div class="model-table-header">
          <div class="model-table-cell model-cell-name">${t("settings.commandName")}</div>
          <div class="model-table-cell model-cell-provider">${t("settings.commandTitle")}</div>
          <div class="model-table-cell model-cell-actions">${t("settings.actions")}</div>
        </div>
        ${rowsHtml}
      </div>` + "</div>";
  }
  private showCommandCreate(editName?: string): void {
    this._renderCommandCreateDialog(editName);
  }
  private _renderCommandCreateDialog(editName?: string): void {
    const st = getState();
    const existing = editName ? st.customCommands.find(c => c.name === editName) : null;
    const isEdit = !!existing;
    const bodyHtml = `      ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.commandName")}</label>
        <input type="text" id="cmd-name" class="model-form-input" value="${this.esc(existing?.name || "")}" placeholder="${t("settings.commandNamePlaceholder")}" ${isEdit ? "readonly" : ""} />
      `)}
      ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.commandTitle")}</label>
        <input type="text" id="cmd-title" class="model-form-input" value="${this.esc(existing?.title || "")}" placeholder="${t("settings.commandTitlePlaceholder")}" />
      `)}
      ${modelFormRow(`${modelFormLabel("")}${t("settings.commandDescription")}</label>
        <input type="text" id="cmd-description" class="model-form-input" value="${this.esc(existing?.description || "")}" placeholder="${t("settings.commandDescriptionPlaceholder")}" />
      `)}
      ${modelFormRow(`${modelFormLabel("")}${t("settings.commandPrompt")}</label>
        <div class="input-wrapper input-wrapper--dialog">
          <textarea id="cmd-prompt" class="setting-rich-text" placeholder="${t("settings.commandPromptPlaceholder")}">${this.esc(existing?.prompt || "")}</textarea>
        </div>
      `)}`;
    const title = isEdit ? `Command : ${this.esc(existing?.name || "")}` : "Command";
    const { overlay, close } = this._showFormDialog(title, bodyHtml, true);
    const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
    okBtn.textContent = isEdit ? t("settings.saveChanges") : t("settings.createCommand");
    okBtn.addEventListener("click", () => {
      const name = (document.getElementById("cmd-name") as HTMLInputElement)?.value?.trim();
      if (!name) {
        Dialog.alert(t("settings.error"), t("settings.commandNamePlaceholder"));
        return;
      }
      if (!/^[a-zA-Z0-9][a-zA-Z0-9-]*$/.test(name)) {
        Dialog.alert(t("settings.error"), t("settings.invalidCommandName"));
        return;
      }
      const newCmd: CustomCommand = {
        name,
        title: (document.getElementById("cmd-title") as HTMLInputElement)?.value?.trim() || name,
        description: (document.getElementById("cmd-description") as HTMLInputElement)?.value?.trim() || "",
        icon: "wand-2",
        prompt: (document.getElementById("cmd-prompt") as HTMLTextAreaElement)?.value?.trim() || undefined,
      };
      if (isEdit) {
        const updated = st.customCommands.map(c => c.name === editName ? newCmd : c);
        this.saveCustomCommands(updated);
      }
      else {
        if (st.customCommands.some(c => c.name === name)) {
          Dialog.alert(t("settings.error"), t("settings.invalidCommandName"));
          return;
        }
        const updated = [...st.customCommands, newCmd];
        this.saveCustomCommands(updated);
      }
      close();
      this.renderSkills();
    });
  }
  private saveCustomCommands(commands: CustomCommand[]): void {
    setCustomCommands(commands);
    send({
      type: "configure", config: {
        custom_slash_commands: commands
      },
    } as any);
    applyServerCommands(commands);
    window.dispatchEvent(new CustomEvent("slash-commands-updated"));
  }
  private removeCustomCommand(name: string): void {
    const st = getState();
    const updated = st.customCommands.filter(c => c.name !== name);
    this.saveCustomCommands(updated);
    this.renderSkills();
  }
  private _renderSkillDetailDialog(skillName: string, isEdit = false): void {
    const st = getState();
    const sk = st.skillsList.find((s) => s.name === skillName);
    if (!sk) return;
    const isUser = sk.source === "user";
    const canEdit = isUser && isEdit;
    const content = sk.body || "";
    let frontmatter = `---\nname: ${sk.name}\ndescription: ${sk.description}`;
    if (sk.aliases && sk.aliases.length > 0)
      frontmatter += `\naliases: ${sk.aliases.join(", ")}`;
    if (sk.license)
      frontmatter += `\nlicense: ${sk.license}`;
    if (sk.compatibility)
      frontmatter += `\ncompatibility: ${sk.compatibility}`;
    if (sk.argument_hint)
      frontmatter += `\nargument_hint: ${sk.argument_hint}`;
    if (sk.allowed_tools && sk.allowed_tools.length > 0)
      frontmatter += `\nallowed_tools: ${sk.allowed_tools.join(", ")}`;
    if (sk.when_to_use)
      frontmatter += `\nwhen_to_use: ${sk.when_to_use}`;
    if (sk.context)
      frontmatter += `\ncontext: ${sk.context}`;
    if (sk.model)
      frontmatter += `\nmodel: ${sk.model}`;
    frontmatter += `\nuser_invocable: ${sk.user_invocable ? "true" : "false"}`;
    frontmatter += `\ndisable_model_invocation: ${sk.disable_model_invocation ? "true" : "false"}`;
    frontmatter += `\nsource: ${sk.source}`;
    if (sk.metadata && Object.keys(sk.metadata).length > 0) {
      frontmatter += `\nmetadata:`;
      for (const [k, v] of Object.entries(sk.metadata)) {
        frontmatter += `\n  ${k}: ${v}`;
      }
    }
    frontmatter += `\n---`;
    const fullContent = `${frontmatter}\n\n${content}`;
    let extraFields = "";
    if (sk.license)
      extraFields += `${modelFormRow(`${modelFormLabel("")}${t("settings.license")}</label>
        <input type="text" class="model-form-input" value="${this.esc(sk.license)}" readonly />
      `)}`;
    if (sk.compatibility)
      extraFields += `${modelFormRow(`${modelFormLabel("")}${t("settings.compatibility")}</label>
        <input type="text" class="model-form-input" value="${this.esc(sk.compatibility)}" readonly />
      `)}`;
    if (sk.argument_hint)
      extraFields += `${modelFormRow(`${modelFormLabel("")}${t("settings.argumentHint")}</label>
        <input type="text" class="model-form-input" value="${this.esc(sk.argument_hint)}" readonly />
      `)}`;
    if (sk.when_to_use)
      extraFields += `${modelFormRow(`${modelFormLabel("")}${t("settings.whenToUse")}</label>
        <input type="text" class="model-form-input" value="${this.esc(sk.when_to_use)}" readonly />
      `)}`;
    const bodyHtml = canEdit ? `${modelFormRow(`${modelFormLabel("")}${t("settings.skillName")}</label>
        <input type="text" class="model-form-input" value="${this.esc(sk.name)}" readonly />
      `)}
      ${extraFields}
      ${modelFormRow(`${modelFormLabel("")}${t("settings.skillContent")}</label>
        <div class="input-wrapper input-wrapper--dialog"><textarea id="skill-content-editor" class="setting-rich-text setting-rich-text--lg">${this.esc(fullContent)}</textarea></div>
      `)}` // Read-only: the meta rows ride inside the single scroll track, so the
      // whole card body scrolls as one (unified md-reader kit).
      : `<div class="msg-text md-reader-content">${extraFields}${renderMarkdown(content)}</div>`;
    const title = `Skill : ${sk.name}`;
    const { overlay, close } = this._showFormDialog(title, bodyHtml, true);
    if (canEdit) {
      const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
      okBtn.textContent = t("settings.saveChanges");
      okBtn.addEventListener("click", () => {
        const newContent = (overlay.querySelector("#skill-content-editor") as HTMLTextAreaElement)?.value || "";
        send({
          type: "update_skill", name: sk.name, content: newContent
        });
        close();
      });
    }
    else {
      // Read-only preview, unified markdown reader kit: the body carries no
      // frame, the meta rows + markdown share one scroll track, the cancel
      // button disappears and the OK button becomes Close.
      const body = overlay.querySelector(".toast-dialog > .dialog-body") as HTMLElement | null;
      if (body)
        body.classList.add("md-reader");
      // Same delegated interactions as every other markdown surface: code
      // copy, in-place anchors, external links.
      const contentEl = overlay.querySelector(".md-reader-content") as HTMLElement | null;
      if (contentEl) {
        contentEl.addEventListener("click", (e) => {
          handleMarkdownContentClick(contentEl, e as MouseEvent, {});
        });
      }
      const cancelBtn = overlay.querySelector("#dialog-form-cancel") as HTMLElement | null;
      if (cancelBtn)
        cancelBtn.style.display = "none";
      const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
      okBtn.textContent = t("header.close");
      okBtn.addEventListener("click", () => close());
    }
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: overlay
      });
    }
  }
  /** Open the shared add-plugin editor for one settings panel (fixed type,
   *  type dropdown hidden, method dropdown visible). */
  private openPluginAdd(type: PluginAddType, panelKey: string, refresh: () => void): void {
    openPluginAddEditor({ type, panelKey, onClosed: refresh });
  }
  private renderMcpList(): void {
    if (this._panelEditorActive("mcp")) return;
    const st = getState();
    // Deterministic A→Z order regardless of plugin load timing; keep the
    // array index so edit/delete/toggle still address the right server.
    const servers = (st.mcpServers || []).map((srv, i) => ({
      srv, i
    })).sort((x, y) => x.srv.name.localeCompare(y.srv.name, undefined, {
      sensitivity: "base", numeric: true
    }));
    let rowsHtml = "";
    for (let k = 0; k < servers.length; k++) {
      const { srv, i } = servers[k];
      const isHttp = srv.type === "http";
      const transportTag = isHttp ? t("settings.transportTagHttp") : t("settings.transportTagStdio");
      const isDisabled = srv.disabled === true;
      const sourceLabel = srv.source === "model" ? "model" : "user";
      rowsHtml += `        <div class="model-table-row" data-mcp-idx="${i}">
          <div class="model-table-cell model-cell-name">
            <span class="model-name-text">${this.esc(isDemoMode() ? demoItemName("Server", srv.name) : srv.name)}</span>
          </div>
          <div class="model-table-cell model-cell-provider">
            <span class="mcp-transport-tag">${transportTag}</span>
          </div>
          <div class="model-table-cell model-cell-actions">
            <button class="btn-icon" data-action="edit-mcp" data-idx="${i}" data-tooltip="${t("settings.edit")}">
              ${lucideIcon("pencil")}
            </button>
            ${iconButton({
        attrs: {
          "data-action": "delete-mcp", "data-idx": String(i)
        }, tooltip: t("settings.removeServer")
      })}            <label class="toggle-switch toggle-sm">
              <input type="checkbox" class="mcp-enable-toggle" data-idx="${i}" ${isDisabled ? "" : "checked"} />
              <span class="toggle-slider"></span>
            </label>
          </div>
        </div>`;
    }
    const tableHtml = `        <div class="model-table">
          <div class="model-table-header">
            <div class="model-table-cell model-cell-name">${t("settings.serverName")}</div>
            <div class="model-table-cell model-cell-provider">${t("settings.type")}</div>
            <div class="model-table-cell model-cell-actions">${t("settings.actions")}</div>
          </div>
          ${rowsHtml}
        </div>`;
    const contentHtml = isDataLoading("config", servers.length > 0)
      ? loadingCenter()
      : servers.length === 0
        ? emptyCenter(mcpMarkHtml("lucide") + emptyTitle(t("settings.noMcpServers")))
        : settingsCard() + tableHtml + "</div>";
    this.panels.mcp.innerHTML = `      <div class="settings-section-title">
        ${mcpMarkHtml("lucide section-title-icon")} ${t("settings.mcpServers")}
        <button type="button" class="btn-icon flex-spacer" id="btn-goto-create-mcp" data-tooltip="${t("settings.addMcpServer")}">
          ${lucideIcon("plus")}
        </button>
      </div>
      ${contentHtml}`;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: this.panels.mcp
      });
    }
  } // ── MCP JSON import helpers ───────────────────────────────────────────
/**
   * Serialize a single ``MCPServerConfig`` back to standard JSON string.
   */
private _serverConfigToJson(srv: MCPServerConfig): string {
    const obj: Record<string, any> = {};
    if (srv.type === "http") {
      obj.url = srv.url || "";
      obj.timeout = srv.timeout ?? 60;
      if (srv.headers && Object.keys(srv.headers).length > 0)
        obj.headers = srv.headers;
    }
    else {
      obj.command = srv.command || "";
      if (srv.args && srv.args.length > 0)
        obj.args = srv.args;
      if (srv.cwd)
        obj.cwd = srv.cwd;
    }
    obj.type = srv.type;
    if (srv.env && Object.keys(srv.env).length > 0)
      obj.env = srv.env;
    if (srv.disabled)
      obj.disabled = true;
    const wrapper: Record<string, any> = {};
    wrapper[srv.name] = obj;
    return JSON.stringify(wrapper, null, 2);
  }
  /**
   * Try to detect whether *obj* is a map of MCP server configs (as opposed to some
   * arbitrary object).
   */

  private _isMcpServerMap(obj: Record<string, unknown>): boolean {
    return Object.values(obj).some(
      (v) =>
        v &&
        typeof v === "object" &&
        !Array.isArray(v) &&
        (typeof (v as any).command === "string" || typeof (v as any).url === "string"),
    );
  }
  /**
   * Normalize a single raw config entry into an ``MCPServerConfig``.
   */

  private _normalizeMcpServerConfig(name: string, cfg: any): MCPServerConfig {
    const type: "stdio" | "http" = (cfg.type === "http" || cfg.transport === "http") ? "http" : "stdio";
    const result: MCPServerConfig = {
      name, type
    };
    if (type === "http") {
      result.url = cfg.url || "";
      result.timeout = cfg.timeout ?? cfg.http_timeout ?? 60;
      result.headers = cfg.headers || {};
    }
    else {
      result.command = cfg.command || "";
      result.args = Array.isArray(cfg.args) ? cfg.args : [];
      result.cwd = cfg.cwd || "";
    }
    if (cfg.env && typeof cfg.env === "object" && !Array.isArray(cfg.env)) {
      result.env = cfg.env;
    }
    if (cfg.disabled)
      result.disabled = true;
    return result;
  }
  /**
   * Parse standard MCP JSON into ``MCPServerConfig[]``.
   */

  private _parseMcpJsonToServers(parsed: any): MCPServerConfig[] {
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return [];
    let map: Record<string, unknown> | null = null;
    // Format 1: { mcpServers: { name: { ... } } } —the official Claude Code format
    if (parsed.mcpServers && typeof parsed.mcpServers === "object" && !Array.isArray(parsed.mcpServers)) {
      map = parsed.mcpServers;
    } // Format 2: { name: { command: "...", ... } } —a single server config object
    else if (parsed.command || parsed.url) {
      return [this._normalizeMcpServerConfig("mcp-server", parsed)];
    } // Format 3: { name: { ... }, name2: { ... } } —bare server map
    else if (this._isMcpServerMap(parsed)) {
      map = parsed;
    }
    if (!map) return [];
    return Object.entries(map).map(([name, cfg]) => this._normalizeMcpServerConfig(name, cfg));
  } // ── MCP JSON Import Dialog ────────────────────────────────────────────
  private _renderMcpImportDialog(editIdx?: number): void {
    if (editIdx === undefined) {
      this.openPluginAdd("mcp", "mcp", () => this.renderMcpList());
      return;
    }
    const isEdit = editIdx !== undefined;
    const servers = getState().mcpServers || [];
    const existing = isEdit ? servers[editIdx!] : undefined;
    const title = isEdit ? `MCP Server : ${this.esc(existing?.name || "")}` : "MCP Server";
    const initialName = existing?.name || "";
    const initialType: "stdio" | "http" = existing?.type === "http" ? "http" : "stdio";
    const initialCommand = existing?.command || "";
    const initialArgs = (existing?.args || []).join(" ");
    const initialUrl = existing?.url || "";
    const initialEnv = existing?.env || {};
    const envRowHtml = (k: string, v: string): string => `      <div class="mcp-env-row">
        <input type="text" class="model-form-input mcp-env-key" placeholder="${t("settings.mcpEnvKey")}" value="${this.esc(k)}" />
        <input type="text" class="model-form-input mcp-env-value" placeholder="${t("settings.mcpEnvValue")}" value="${this.esc(v)}" />
        ${iconButton({
      extraClass: "mcp-env-remove", tooltip: t("settings.remove")
    })}
      </div>`;
    const envRowsHtml = (obj: Record<string, string>): string =>
      Object.entries(obj).map(([k, v]) => envRowHtml(k, v)).join("");
    const transportOptions: DropdownOption[] = [{
        id: "stdio", label: t("settings.transportTagStdio")
      }, {
        id: "http", label: t("settings.transportTagHttp")
      },];
    const bodyHtml = `      ${modelFormRow(`${modelFormLabel("mcp-name")}<span class="model-form-required">*</span>${t("settings.serverName")}</label>
        <input type="text" id="mcp-name" class="model-form-input" value="${this.esc(initialName)}" placeholder="${t("settings.mcpNamePlaceholder")}" />
      `)}
      ${modelFormRow(`${modelFormLabel("mcp-transport")}${t("settings.mcpTransport")}</label>
        <div class="model-form-dropdown-row">
          ${this.renderDropdown("mcp-transport", transportOptions, initialType, () => {
    })}
        </div>
      `)}
      <div id="mcp-stdio-fields" class="mcp-transport-fields" ${initialType === "http" ? 'style="display:none"' : ""}>
        ${modelFormRow(`${modelFormLabel("mcp-command")}<span class="model-form-required">*</span>${t("settings.mcpCommand")}</label>
          <input type="text" id="mcp-command" class="model-form-input" value="${this.esc(initialCommand)}" placeholder="${t("settings.mcpCommandPlaceholder")}" />
        `)}
        ${modelFormRow(`${modelFormLabel("mcp-args")}${t("settings.mcpArgs")}</label>
          <input type="text" id="mcp-args" class="model-form-input" value="${this.esc(initialArgs)}" placeholder="${t("settings.mcpArgsPlaceholder")}" />
        `)}
      </div>
      <div id="mcp-http-fields" class="mcp-transport-fields" ${initialType === "stdio" ? 'style="display:none"' : ""}>
        ${modelFormRow(`${modelFormLabel("mcp-url")}<span class="model-form-required">*</span>${t("settings.mcpUrl")}</label>
          <input type="text" id="mcp-url" class="model-form-input" value="${this.esc(initialUrl)}" placeholder="${t("settings.mcpUrlPlaceholder")}" />
        `)}
      </div>
      <div class="model-form-row" style="flex-direction:column;align-items:stretch">
        <div class="mcp-env-label-row">
          ${modelFormLabel("")}${t("settings.mcpEnvVars")}</label>
          <button type="button" class="btn-icon" id="mcp-add-env" data-tooltip="${t("settings.mcpAddEnv")}">
            ${lucideIcon("plus")}
          </button>
        </div>
        <div id="mcp-env-list">${envRowsHtml(initialEnv)}</div>
      </div>`;
    // The MCP add/edit surface keeps its own long form + footer Cancel/Save
    // look; only the success moment is reused from the connector auth surface
    // (green check + config-success message), flashing briefly before the
    // dialog closes.
    let currentType: "stdio" | "http" = initialType;
    const { overlay, close } = this._showFormDialog(title, bodyHtml, true);
    const okBtn = overlay.querySelector<HTMLButtonElement>("#dialog-form-ok");
    if (okBtn)
      okBtn.textContent = isEdit ? t("common.save") : t("settings.addMcpServer");
    this.bindDropdown("mcp-transport", (val) => {
      currentType = (val as "stdio" | "http") || initialType;
      const stdioEl = overlay.querySelector("#mcp-stdio-fields") as HTMLElement | null;
      const httpEl = overlay.querySelector("#mcp-http-fields") as HTMLElement | null;
      if (stdioEl)
        stdioEl.style.display = currentType === "http" ? "none" : "";
      if (httpEl)
        httpEl.style.display = currentType === "http" ? "" : "none";
    });
    const envList = overlay.querySelector("#mcp-env-list") as HTMLElement | null;
    overlay.querySelector("#mcp-add-env")?.addEventListener("click", () => {
      if (!envList) return;
      const row = document.createElement("div");
      row.className = "mcp-env-row";
      row.innerHTML = `        <input type="text" class="model-form-input mcp-env-key" placeholder="${t("settings.mcpEnvKey")}" />
        <input type="text" class="model-form-input mcp-env-value" placeholder="${t("settings.mcpEnvValue")}" />
        ${iconButton({
        extraClass: "mcp-env-remove", tooltip: t("settings.remove")
      })}`;
      envList.appendChild(row);
      row.querySelector<HTMLInputElement>(".mcp-env-key")?.focus();
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({
          root: row
        });
      }
    });
    envList?.addEventListener("click", (e) => {
      const btn = (e.target as HTMLElement).closest(".mcp-env-remove");
      if (btn)
        (btn.closest(".mcp-env-row") as HTMLElement | null)?.remove();
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: overlay
      });
    }
    okBtn?.addEventListener("click", () => {
      const name = (overlay.querySelector("#mcp-name") as HTMLInputElement)?.value?.trim();
      if (!name) {
        showToast(t("settings.mcpNameRequired"), "", "error", "Settings");
        return;
      }
      const newServer: MCPServerConfig = {
        name, type: currentType
      };
      if (currentType === "http") {
        const url = (overlay.querySelector("#mcp-url") as HTMLInputElement)?.value?.trim() || "";
        if (!url) {
          showToast(t("settings.mcpUrlRequired"), "", "error", "Settings");
          return;
        }
        newServer.url = url;
        newServer.timeout = 60;
        if (existing?.headers)
          newServer.headers = existing.headers;
      }
      else {
        const command = (overlay.querySelector("#mcp-command") as HTMLInputElement)?.value?.trim() || "";
        if (!command) {
          showToast(t("settings.mcpCommandRequired"), "", "error", "Settings");
          return;
        }
        newServer.command = command;
        const argsRaw = (overlay.querySelector("#mcp-args") as HTMLInputElement)?.value?.trim() || "";
        newServer.args = argsRaw ? argsRaw.split(/\s+/) : [];
        if (existing?.cwd)
          newServer.cwd = existing.cwd;
      } // Same rule as the provider headers: a row without a key is dropped
      // (an unnamed variable cannot be addressed), an empty value is kept
      // because a variable that exists but is unset is meaningful.
      const env: Record<string, string> = {};
      overlay.querySelectorAll(".mcp-env-row").forEach((row) => {
        const k = (row.querySelector(".mcp-env-key") as HTMLInputElement)?.value?.trim();
        const v = (row.querySelector(".mcp-env-value") as HTMLInputElement)?.value || "";
        if (k)
          env[k] = v;
      });
      if (Object.keys(env).length > 0)
        newServer.env = env;
      const current = [...(getState().mcpServers || [])];
      if (isEdit && editIdx! < current.length) {
        if (current[editIdx!].source)
          newServer.source = current[editIdx!].source;
        if (current[editIdx!].disabled)
          newServer.disabled = true;
        current[editIdx!] = newServer;
      }
      else {
        newServer.source = "user";
        current.push(newServer);
      }
      // Unified plugin pipeline: each MCP server is its own standard plugin
      // package.  A rename removes the old package first so no orphan stays.
      if (isEdit && existing && existing.name !== name) {
        const oldPlugin = findPluginByProvide("mcp", existing.name);
        if (oldPlugin)
          send({ type: "plugin_uninstall", name: oldPlugin });
      }
      const serverPayload: Record<string, unknown> = { ...(newServer as unknown as Record<string, unknown>) };
      delete serverPayload.name;
      send({ type: "plugin_install_mcp", name, server: serverPayload });
      // Success: close the form and hand over to the connector-auth card —
      // the big container (icons + title + green check + config-success
      // message), not a floating check over the form.  The card closes
      // itself after 3s.
      if (okBtn)
        okBtn.disabled = true;
      close();
      openConnectorAuth({
        connectorName: "MCP",
        connectorIconHtml: mcpMarkHtml(), // Same app tile the adapter dialog shows on the right of the ">>>".
        permissions: [],
        startAtConfig: true,
        config: {
          html: "", successOnMount: true,
        },
      });
    });
  }
  /**
   * Host element of the open rules editor card (see {@link renderRules}).
   */

  private _rulesEditorHost: HTMLElement | null = null;
/**
   * The Personalization panel's Rules row opens the global rules list as an
   * inline editor card (same shape as the Assist panel's rows). Re-runnable
   * on its own: the rules subscription calls it without touching the card
   * shell.
   */
  private renderRules(): void {
    const host = this._rulesEditorHost && this._rulesEditorHost.isConnected ? this._rulesEditorHost : null;
    if (!host) return;
    const st = getState();
    // Rules are plugin contributions only: show the rule documents contributed
    // by installed, enabled and activated plugins. They are read-only here --
    // adding, editing or deleting hand-written markdown rule files is gone.
    const rules = (st.globalRules || []).filter(
      (r) => !!r.name && pluginProvides("rules", r.name) && pluginProviderReady("rules", r.name),
    );
    let rowsHtml = "";
    for (const r of rules) {
      const plugin = r.plugin || "";
      const hint = (r.description || "").replace(/\s+/g, " ").trim();
      rowsHtml += `        <div class="model-table-row" data-rule="${this._escapeHtml(r.name)}">
          <div class="model-table-cell model-cell-name">
            <span class="model-name-text">${this._escapeHtml(r.name)}</span>${hint ? ` <span class="mention-hint">${this._escapeHtml(hint)}</span>` : ""}
          </div>
          <div class="model-table-cell model-cell-provider">${this._escapeHtml(plugin)}</div>
          <div class="model-table-cell model-cell-provider">
            ${formatTimestamp(r.modified * 1000) || (r.modified ? new Date(r.modified * 1000).toLocaleString() : "")}
          </div>
        </div>`;
    }
    const tableHtml = `        <div class="model-table">
          <div class="model-table-header">
            <div class="model-table-cell model-cell-name">${t("settings.ruleSource")}</div>
            <div class="model-table-cell model-cell-provider">${t("settings.source")}</div>
            <div class="model-table-cell model-cell-provider">${t("settings.memoryTime")}</div>
          </div>
          ${rowsHtml}
        </div>`;
    const contentHtml = isDataLoading("globalRules", rules.length > 0)
      ? loadingCenter("data-settings-section-empty")
      : rules.length === 0
        ? emptyCenter(lucideIcon("list-checks") + emptyTitle(t("settings.noGlobalRules")), 'data-settings-section-empty')
        : settingsCard() + tableHtml + "</div>";
    host.innerHTML = `      <div class="settings-section-title">
        ${lucideIcon("list-checks", "lucide section-title-icon")} ${t("settings.globalRules")}
      </div>
      ${contentHtml}`;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: host
      });
    }
  }
  /**
   * Open the plugin-contributed rules list as an inline read-only card --the
   * same shell the Assist panel and the Memory rows use.
   */
  private _openRulesEditor(): void {
    const { overlay } = this._showFormDialog(t("settings.globalRules"), `<div id="rules-editor-host"></div>`, true, {
      footer: "none"
    });
    this._rulesEditorHost = overlay.querySelector("#rules-editor-host") as HTMLElement | null;
    this.renderRules();
    this._keepPanelEditorClean(overlay);
  }
  private renderMcp(): void {
    this.renderMcpList();
  }
  private renderAgent(): void {
    if (this._panelEditorActive("agent")) return;
    const agents = (getState().subAgents || []).map((a, i) => ({
      a, i
    })).sort((x, y) => x.a.name.localeCompare(y.a.name, undefined, {
      sensitivity: "base", numeric: true
    }));
    const tableContent = `        <div class="model-table">
          <div class="model-table-header">
            <div class="model-table-cell model-cell-name">${t("settings.subAgent")}</div>
            <div class="model-table-cell model-cell-provider">${t("settings.description")}</div>
            <div class="model-table-cell model-cell-actions">${t("settings.actions")}</div>
          </div>
          ${agents.map(({ a, i }) => {
      const sourceLabel = a.source === "model" ? "model" : "user";
      const demo = isDemoMode();
      const agentLabel = demo ? demoItemName("Agent", a.name) : a.name;
      const agentDesc = demo ? demoDescText(a.name) : (a.description || "-");
      return `            <div class="model-table-row">
              <div class="model-table-cell model-cell-name">
                <span class="model-name-text">${this.esc(agentLabel)}</span>
              </div>
              <div class="model-table-cell model-cell-provider">
                <span class="skill-desc-text">${this.esc(agentDesc)}</span>
              </div>
              <div class="model-table-cell model-cell-actions">
                <button class="btn-icon" data-action="edit" data-index="${i}" data-tooltip="${t("settings.edit")}">
                  ${lucideIcon("pencil", "lucide icon-sm")}
                </button>
                ${iconButton({
        attrs: {
          "data-action": "delete", "data-index": String(i)
        }, tooltip: t("settings.delete")
      })}              </div>            </div>`;
    }).join("")}        </div>`;
    const contentHtml = isDataLoading("config", agents.length > 0)
      ? loadingCenter()
      : agents.length === 0
        ? emptyCenter(SUB_AGENT_GLYPH + emptyTitle(t("settings.noSubAgentsYet")))
        : settingsCard() + tableContent + "</div>";
    this.panels.agent.innerHTML = `      <div class="settings-section-title">
        ${SUB_AGENT_GLYPH} ${t("settings.agentManagement")}
        <button type="button" class="btn-icon flex-spacer" id="btn-create-agent" data-tooltip="${t("settings.addSubAgent")}">
          ${lucideIcon("plus")}
        </button>
      </div>
      ${contentHtml}`;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: this.panels.agent
      });
    }
  }
  private _renderAgentCreateDialog(existing?: import("../core/types.js").SubAgentConfig): void {
    if (!existing) {
      this.openPluginAdd("agent", "agent", () => this.renderAgent());
      return;
    }
    const isEdit = !!existing;
    // Execution model + permission mode: the same dropdown pair the market's
    // "add plugin" agent form shows —enabled models only (ids are flat
    // modelConfigs indexes), the permission picker mirrors the four chat modes.
    const allModels = getState().modelConfigs || [];
    const enabledModels = allModels.filter((m) => m.enabled !== false);
    const modelOptions: DropdownOption[] = enabledModels.map((m) => ({
      id: String(allModels.indexOf(m)),
      label: isDemoMode() ? demoModelName(m.model_id) : m.name,
      hint: modelProviderDisplayNameImpl.call(null, allModels.indexOf(m)),
    }));
    const initModelIndex = (() => {
      const idx = existing?.model_index ?? getState().activeModelIndex;
      if (allModels[idx] && allModels[idx].enabled !== false) return idx;
      const first = allModels.findIndex((m) => m.enabled !== false);
      return first >= 0 ? first : idx;
    })();
    const bodyHtml = `      ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.subAgentName")}</label>
        <input type="text" id="agent-name" class="model-form-input" value="${this.esc(existing?.name || "")}" placeholder="${t("settings.subAgentNamePlaceholder")}" />
      `)}
      ${modelFormRow(`${modelFormLabel("")}${t("settings.description")}</label>
        <input type="text" id="agent-description" class="model-form-input" value="${this.esc(existing?.description || "")}" placeholder="${t("settings.subAgentDescPlaceholder")}" />
      `)}
      <div class="model-form-row auto-model-perm-row">
        <div class="auto-model-perm-col">
          ${modelFormLabel("")}${t("automation.modelLabel")}</label>
          <div class="model-form-dropdown-row">
            ${renderDropdownImpl("agent-model-dd", modelOptions, String(initModelIndex), () => {
    })}
          </div>
        </div>
        <div class="auto-model-perm-col">
          ${modelFormLabel("")}${t("input.permissionMode")}</label>
          <div class="model-form-dropdown-row">
            ${permissionPickerHtml("agent-perm", permissionModeGroup(existing?.permission_mode || "auto"))}
          </div>
        </div>
      </div>
      ${modelFormRow(`${modelFormLabel("")}<span class="model-form-required">*</span>${t("settings.systemPrompt")}</label>
        <div class="input-wrapper input-wrapper--dialog"><textarea id="agent-system-prompt" class="setting-rich-text" placeholder="${t("settings.subAgentSystemPromptPlaceholder")}">${this.esc(existing?.system_prompt || "")}</textarea></div>
      `)}`;
    const title = isEdit ? t("agents.subAgentEdit", {
      name: this.esc(existing?.name || "")
    }) : t("agents.subAgent");
    const { overlay, close } = this._showFormDialog(title, bodyHtml, true);
    let selectedModelIndex = initModelIndex;
    bindDropdownImpl("agent-model-dd", (val) => {
      const idx = parseInt(val);
      if (!Number.isNaN(idx)) selectedModelIndex = idx;
    });
    // Permission mode: the shared picker every surface uses (same four modes,
    // icons, group normalisation and guarded "bypass" switch).
    let selectedPermission = permissionModeGroup(existing?.permission_mode || "auto");
    bindPermissionPicker(overlay, "agent-perm", selectedPermission, {
      onChange: (value) => {
        selectedPermission = permissionModeGroup(value);
      },
    });
    const okBtn = overlay.querySelector("#dialog-form-ok") as HTMLButtonElement;
    okBtn.textContent = isEdit ? t("settings.saveChanges") : t("settings.addSubAgent");
    okBtn.addEventListener("click", () => {
      const name = (document.getElementById("agent-name") as HTMLInputElement)?.value?.trim();
      if (!name) {
        Dialog.alert(t("settings.subAgentNameRequired"), "");
        return;
      }
      const agents = getState().subAgents || [];
      const description = (document.getElementById("agent-description") as HTMLInputElement)?.value?.trim() || "";
      const systemPrompt = (document.getElementById("agent-system-prompt") as HTMLTextAreaElement)?.value || "";
      if (!systemPrompt.trim()) {
        Dialog.alert(t("settings.subAgentPromptRequired"), "");
        return;
      }
      const newAgent = {
        name,
        description,
        system_prompt: systemPrompt,
        model_index: selectedModelIndex,
        permission_mode: selectedPermission,
      };
      if (isEdit && existing) {
        const idx = agents.findIndex(a => a.name === existing.name);
        if (idx >= 0) {
          agents[idx] = newAgent;
        }
      }
      else {
        agents.push(newAgent);
      }
      // Unified plugin pipeline: each sub-agent is its own standard plugin
      // package.  A rename removes the old package first so no orphan stays.
      if (isEdit && existing && existing.name !== name) {
        const oldPlugin = findPluginByProvide("agents", existing.name);
        if (oldPlugin)
          send({ type: "plugin_uninstall", name: oldPlugin });
      }
      send({ type: "plugin_install_agent", agent: newAgent });
      close();
    });
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({
        root: overlay
      });
    }
  }
  private _memoryGraphCtl: import("../components/MemoryGraph.js").MemoryGraphHandle | null = null;
/**
   * Cached evolution tree payload (prefetched on panel load) so the
   * evolution card paints instantly instead of waiting on a fetch.
   */
private _evolutionTreeCache: Record<string, any> | null = null;
  private _memoryDetailLoader: EALoader | null = null;
/**
   * The self-evolution panel: a configuration page like every other settings
   * panel. The controls persist through the agent backend's admin endpoint
   * (``/evolution/config``, GET with query keys to merge-write) —the same
   * GET-with-query transport the git routes use. Until the fetch resolves
   * the rows show the backend defaults.
   */
private _evolutionConfig: Record<string, any> = {};
  private renderFirmianaPanel(): void {
    renderFirmianaPanelImpl.call(this);
  }
  private renderHooks(): void {
    renderHooksPanelImpl.call(this);
  }
  private renderWorkspacePanel(): void {
    renderWorkspacePanelImpl.call(this);
  }
  private requestModeHooks(): void {
    requestModeHooksImpl.call(this);
  }
  /**
   * Fetch the evolution config from the backend and reconcile the rows.
   */

  private async _loadEvolutionConfig(panel: HTMLElement): Promise<void> {
    return _loadEvolutionConfigImpl.call(this, panel);
  }
  /**
   * Merge-write one evolution key through the admin endpoint; resolves false
   * when the backend refused the value (the previous value is restored).
   */

  private _saveEvolutionConfig(key: string, value: unknown): Promise<boolean> {
    return _saveEvolutionConfigImpl.call(this, key, value);
  }
  /**
   * The evolution-graph editor card: a living tree of the memory corpus's
   * evolution -- supersede lineages, in-place revisions and confidence
   * moves -- fed by ``/evolution/tree``. Botanical style, like a real
   * tree: the root memory sprouts at the bottom centre, every subtree
   * claims an angular sector proportional to its leaf count and fans
   * upward, branches shorten, thin and curve with depth, and seeded
   * jitter keeps the silhouette organic yet stable across redraws.
   * Replaced memories read as dead branches (dashed, struck labels).
   * The whole tree is one scaled SVG, so any size fits the card.
   * Opened from the self-evolution panel's evolution-graph row.
   */

  private _openEvolutionEditor(): void {
    _openEvolutionEditorImpl.call(this);
  }
  /**
   * One node's evolution trace (the produced →arbitrated →consolidated →
   * referenced drawer).
   */

  private _renderEvolutionTrace(panel: HTMLElement, node: Record<string, any>): void {
    _renderEvolutionTraceImpl.call(this, panel, node);
  }
  /**
   * The memory editor card: the model-management container applied as-is to
   * the memory graph —main view = relationship graph, detail sub-page =
   * the memory's markdown reader. Same workspace-settings style container
   * as the provider dialog —one card, swapped views. Opened from the
   * self-evolution panel's memory-graph row (arrow button).
   */

  private _openMemoryEditor(initialPath?: string, initialTitle?: string): void {
    // The graph fills the card edge to edge -- no framing settings-card box:
    // the canvas is the memory surface, chrome only blurs that read.  The
    // host is absolutely positioned inside a flex-grow wrapper so its height
    // can never collapse with the card's height chain (a collapsed host made
    // the SVG letterbox into the top half of the card).
    const bodyHtml = `      <div id="mem-graph-view" style="position:relative;flex:1 1 auto;min-height:0">
        <div id="memory-graph-host" style="position:absolute;inset:0"></div>
      </div>
      <div id="mem-detail-view" style="display:none;flex-direction:column;flex:1 1 auto;min-height:0">
        <div id="memory-detail-content" class="msg-text md-reader-content"></div>
      </div>`;
    const { overlay, close } = this._showFormDialog("Memory", bodyHtml, true, {
      footer: "none"
    });
    // Unified markdown reader kit: the card hosts the graph and the reader as
    // two views; md-reader hands the reader's content the full remaining
    // height and makes it the one scroll track.
    const body = overlay.querySelector(".toast-dialog > .dialog-body") as HTMLElement | null;
    body?.classList.add("md-reader");
    // This card has exactly one exit —the top-bar back arrow —on both views.
    // Nothing here is saved, so the shared contract does the wiring: the
    // footer row is dropped and the arrow ships revealed; on the graph view
    // the shell's own wiring closes the card, and the capture listener below
    // re-routes it to "back to the graph" while the reader is open.
    const graphView = overlay.querySelector("#mem-graph-view") as HTMLElement;
    const detailView = overlay.querySelector("#mem-detail-view") as HTMLElement;
    const titleEl = overlay.querySelector(".panel-editor-title-text") as HTMLElement | null;
    const currentShownGraph = () => {
      const graph = getState().memoryGraph || {
        nodes: [], edges: []
      };
      // Demo mode: mask node titles on a shallow copy (same as the panel view).
      return isDemoMode() ? {
        ...graph, nodes: graph.nodes.map((nd) => nd.title ? {
          ...nd, title: demoItemName("Memory", nd.id || nd.title)
        } : nd),
      } : graph;
    };
    let inDetail = false;
    const showGraphView = () => {
      this._destroyMemoryDetailLoader();
      detailView.style.display = "none";
      detailView.innerHTML = "";
      graphView.style.display = "";
      if (titleEl)
        titleEl.textContent = "Memory";
      inDetail = false;
      // Updates received while the reader sub-page was open were skipped;
      // apply the latest payload now that the canvas is visible again.
      this._memoryGraphCtl?.update(currentShownGraph());
    };
    // The reader fills the body as a bare markdown surface with the branded
    // loader shown while the frame is in flight.  Content arrival is the
    // memoryDetail subscription in events_bind (id-based).
    const showDetailView = (path: string, nodeTitle?: string) => {
      graphView.style.display = "none";
      detailView.style.display = "flex";
      detailView.innerHTML = `<div id="memory-detail-content" class="msg-text md-reader-content"></div>`;
      const contentEl = detailView.querySelector("#memory-detail-content") as HTMLElement;
      contentEl.addEventListener("click", (e) => {
        handleMarkdownContentClick(contentEl, e as MouseEvent, {});
      });
      this._showMemoryDetailLoading(contentEl);
      if (titleEl)
        titleEl.textContent = nodeTitle ? `Memory : ${nodeTitle}` : "Memory";
      inDetail = true;
      send({
        type: "get_memory_detail", path
      });
    };
    // Capture-phase routing while the reader is open: the top-bar arrow means
    // "back to the graph" and must not trigger the editor-level close wired
    // on the same button.  On the graph view the arrow keeps its editor-close
    // meaning.  Same two-level pattern as the provider model sub-page.
    overlay.addEventListener("click", (e) => {
      if (!inDetail) return;
      if ((e.target as HTMLElement).closest(".panel-editor-back")) {
        e.stopPropagation();
        e.preventDefault();
        showGraphView();
      }
    }, true);
    const host = overlay.querySelector("#memory-graph-host") as HTMLElement | null;
    if (host) {
      const mountGraph = () => {
        const shownGraph = currentShownGraph();
        this._memoryGraphCtl?.destroy();
        this._memoryGraphCtl = createMemoryGraph(host, shownGraph, {
          // Dragged node positions persist across card close/reopen.
          storageKey: "encre.memoryGraphLayout", // Entity hubs are pure index nodes (no markdown behind them); only
          // content-bearing node types open the detail sub-page.
          onSelect: (node) => {
            if (node.type === "entity") return;
            showDetailView(`node:${node.id}`, node.title);
          },
        });
      };
      if (!getState().memoryGraph && isDataLoading("memoryGraph")) {
        host.innerHTML = loadingCenter('style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center"');
        const unsub = subscribe(() => {
          if (!overlay.isConnected) {
            unsub();
            return;
          }
          if (!dataArrived("memoryGraph")) return;
          unsub();
          host.innerHTML = "";
          mountGraph();
        }, ["memoryGraph"]);
      }
      else {
        mountGraph();
      }
    }
    else {
      // Modal fallback (settings closed mid-hop): nothing to paint.
      close();
      return;
    }
    if (initialPath)
      showDetailView(initialPath, initialTitle);
  }
  /**
   * The memory reader as a sub-page card (Firmiana panel →node →reader).
   * One exit only: the top-bar back arrow. Content arrival is the id-based
   * memoryDetail subscription in events_bind.
   */

  private _openMemoryDetail(path: string, nodeTitle?: string): void {
    // Sub-page reader over the Firmiana panel: the unified contract keeps the
    // back arrow on and drops the footer, since nothing here is saved.
    const { overlay } = this._showFormDialog(
      nodeTitle ? `Memory : ${nodeTitle}` : "Memory",
      `<div id="memory-detail-content" class="msg-text md-reader-content"></div>`,
      true,
      {
      footer: "none", subPage: true
    });
    // Unified markdown reader kit: the body carries no frame and the content
    // element is the card's single scroll track (flush on all four edges).
    const body = overlay.querySelector(".toast-dialog > .dialog-body") as HTMLElement | null;
    body?.classList.add("md-reader");
    const contentEl = overlay.querySelector("#memory-detail-content") as HTMLElement | null;
    if (contentEl) {
      contentEl.addEventListener("click", (e) => {
        handleMarkdownContentClick(contentEl, e as MouseEvent, {});
      });
      this._showMemoryDetailLoading(contentEl);
    }
    send({
      type: "get_memory_detail", path
    });
  }
  /**
   * Renders the unified EALoader as the memory detail loading state.
   */

  private _showMemoryDetailLoading(contentEl: HTMLElement): void {
    this._destroyMemoryDetailLoader();
    contentEl.innerHTML = "";
    // Reserve breathing room so the loader is vertically centred inside the
    // auto-height dialog body, not glued to the title bar.
    contentEl.style.minHeight = "220px";
    this._memoryDetailLoader = EALoader.mountCentered(contentEl);
  }
  /**
   * Tears down the memory detail loader (observer + DOM), if any.
   */

  private _destroyMemoryDetailLoader(): void {
    this._memoryDetailLoader?.destroy();
    this._memoryDetailLoader = null;
    const el = document.getElementById("memory-detail-content");
    if (el) el.style.minHeight = "";
  }
  private async _renderUsageSection(): Promise<void> {
    return _renderUsageSectionImpl.call(this);
  }
  private _metricHtml(id: string, value: string | number, labelKey: string): string {
    return _metricHtmlImpl.call(this, id, value, labelKey);
  }
  private _setMetricValue(root: HTMLElement, id: string, value: string): void {
    _setMetricValueImpl.call(this, root, id, value);
  }
  private _computeUsageChartModel(sessions: UsageStatsSessionEntry[], groupBy: "model" | "channel"): {
    days: string[];
    groupOrder: string[];
    cellMap: Record<string, Record<string, {
      tokens: number;
      count: number;
      turns: number;
      tools: number;
    }>>;
    groupColor: Record<string, string>;
    groupTotals: Record<string, {
      tokens: number;
      status?: string;
    }>;
    truncated: boolean;
    labels: string[];
    datasets: any[];
    legendHtml: string;
  } {
    return _computeUsageChartModelImpl.call(this, sessions, groupBy);
  }
  private _applyUsageGrouping(mode: "model" | "channel"): void {
    _applyUsageGroupingImpl.call(this, mode);
  }
  private _channelDisplayName(channel: string): string {
    return _channelDisplayNameImpl.call(this, channel);
  }
  /**
   * Bind reveal-eye toggles for every password field inside *root*.
   * Each button with `data-eye-target="some-input-id"` toggles the
   * referred input between `password` / `text` type on click.
   * For the WeChat token field, revealing the token also activates a
   * secure anti-copy mode that blocks all keyboard shortcuts and
   * clipboard operations until the dialog is dismissed.
   */

  private _bindEyeToggles(root: HTMLElement): void {
    root.querySelectorAll<HTMLButtonElement>(".model-form-eye-btn").forEach((btn) => {
      const targetId = btn.getAttribute("data-eye-target");
      if (!targetId) return;
      const input = root.querySelector<HTMLInputElement>(`#${CSS.escape(targetId)}`);
      if (!input) return;
      const isWeixinToken = input.id === "dlg-weixin-token-input";
      let visible = false;
      let secureCleanup: (() => void) | null = null;
      btn.addEventListener("click", () => {
        visible = !visible;
        input.type = visible ? "text" : "password";
        // Re-create the <i> element because Lucide replaces it with an SVG,
        // so `btn.querySelector("i")` returns null after the first render.
        btn.innerHTML = `<i data-lucide="${visible ? "eye-off" : "eye"}"></i>`;
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({
            root: btn
          });
        } // WeChat token reveal →lock down clipboard & shortcuts
        if (visible && isWeixinToken && !secureCleanup) {
          secureCleanup = this._enableSecureMode();
          // Auto-release when the dialog is removed from the DOM.
          const observer = new MutationObserver(() => {
            if (!root.isConnected) {
              if (secureCleanup)
                secureCleanup();
              secureCleanup = null;
              observer.disconnect();
            }
          });
          observer.observe(document.body, {
            childList: true, subtree: true
          });
        }
      });
    });
  }
  /**
   * Activate anti-copy / anti-shortcut lockdown for the entire document.
   * Blocks every keyboard event and clipboard operation.
   * Returns a cleanup function to restore normal behaviour.
   */

  private _enableSecureMode(): () => void {
    const onKey = (e: KeyboardEvent) => {
      e.preventDefault();
      e.stopPropagation();
    };
    const onClip = (e: ClipboardEvent) => {
      e.preventDefault();
    };
    const onCtx = (e: MouseEvent) => {
      e.preventDefault();
    };
    const onSelect = (e: Event) => {
      e.preventDefault();
    };
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("copy", onClip, true);
    document.addEventListener("cut", onClip, true);
    document.addEventListener("contextmenu", onCtx, true);
    document.addEventListener("selectstart", onSelect, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      document.removeEventListener("copy", onClip, true);
      document.removeEventListener("cut", onClip, true);
      document.removeEventListener("contextmenu", onCtx, true);
      document.removeEventListener("selectstart", onSelect, true);
    };
  }
  private _formatDayKey(timestamp: number): string {
    return _formatDayKeyImpl.call(this, timestamp);
  }
  private _renderUnifiedDailyBarChart(model: {
    days: string[];
    groupOrder: string[];
    truncated: boolean;
    legendHtml: string;
  }, groupBy: "model" | "channel" = "model", muted: string = ""): string {
    return _renderUnifiedDailyBarChartImpl.call(this, model, groupBy, muted);
  }
  private _shortDay(iso: string): string {
    return _shortDayImpl.call(this, iso);
  }
  private _renderUsageHeatmap(sessions: UsageStatsSessionEntry[], muted: string): string {
    return _renderUsageHeatmapImpl.call(this, sessions, muted);
  } /* ── SVG Chart Helpers ─────────────────────────────────────────── */
  static readonly CHART_COLORS = [
    "#22c55e", "#3b82f6", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899",
    "#14b8a6", "#f97316", "#6366f1", "#84cc16", "#06b6d4", "#d946ef",
    "#0ea5e9", "#eab308", "#10b981",
  ];
  private _renderSvgLineChart(sessions: UsageStatsSessionEntry[], accent: string, muted: string): string {
    return _renderSvgLineChartImpl.call(this, sessions, accent, muted);
  }
  private _renderSvgDonutChart(entries: [
    string,
    {
      total_tokens: number;
    }
  ][], accent: string): string {
    return _renderSvgDonutChartImpl.call(this, entries, accent);
  }
  private _renderSvgToolBar(entries: [
    string,
    number
  ][], secondary: string): string {
    return _renderSvgToolBarImpl.call(this, entries, secondary);
  }
  private _formatSessionDate(timestamp: number): string {
    return _formatSessionDateImpl.call(this, timestamp);
  }
  private _formatNumber(n: number): string {
    return _formatNumberImpl.call(this, n);
  }
  private _formatCacheRate(rate: number | undefined): string {
    return _formatCacheRateImpl.call(this, rate);
  }
  private renderDeveloper(): void {
    renderDeveloperImpl.call(this);
  }
  private renderStorage(): void {
    renderStorageImpl.call(this);
  }
  /**
   * One auxiliary surface's whole configuration, opened as a sub-page card
   * over the Assist Panels landing list (the four surfaces —Terminal /
   * Editor / Review / Browser —have no sidebar entries of their own), in
   * the same shape as the General panel: a section heading above each framed
   * card of rows. Every control persists through `saveSetting` the moment it
   * changes, so there is nothing to confirm and nothing to discard.
   */

  private async renderAssistSurface(kind: AssistKind): Promise<void> {
    return renderAssistSurfaceImpl.call(this, kind);
  }
  /**
   * The Assist Panels landing list: one "Data Center" control per auxiliary
   * surface (Terminal / Explorer / Review / Browser), copied from the storage
   * page —title + description on the left, a persistent top-right
   * `btn-icon` arrow on the right that opens the surface's editor card.
   * The section header matches every other panel (usage, general, firmiana—:
   * section title icon + label, and the gear button on the same row (same
   * spot as the model panel's) opens the home-board tile manager.
   */

  private renderAssistPanel(): void {
    renderAssistPanelImpl.call(this);
  }
  /**
   * Working copy of the home-board tile list while the tile manager is
   * open; null means no manager session (every change persists straight
   * through `saveSetting("assist_tiles", ...)`).
   */

  private _tileCfg: AssistTileCfg[] | null = null;
/**
   * Tile (by id) currently selected on the preview board; its editor row
   * is the only one shown below the board.
   */
private _activeTileId: string | null = null;
/**
   * Preview board page currently shown (0 = first). The board paginates
   * exactly like the real home screen: one 3×3 page per full nine cells.
   */
private _tilePage = 0;
/**
   * The home-board tile manager, opened as a model-edit-style sub-page card
   * over the Assist Panels list: top-bar back arrow, no footer (every edit
   * persists instantly), a live 3×3 preview board —HTML5 drag to move /
   * swap tiles, hover a corner for the window-style resize cursor and drag
   * to reshape the tile (1×1, 2×1, 1×2 or 2×2), click to select —and below
   * it the selected tile's editor card only (name, icon grid, visibility,
   * delete), plus add / reset actions in the section-title row.
   */
private _openAssistTilesEditor(): void {
    _openAssistTilesEditorImpl.call(this);
  }
  /**
   * Row markup of the tile manager card: a live drag-and-drop preview board
   * (always the free 3×3 grid, same packing rules as the real home page) on
   * top, and below it the editor card of the currently selected tile only
   * (click a tile on the board to select it). Rebuilt after every change.
   */

  private _renderAssistTilesBody(): string {
    return _renderAssistTilesBodyImpl.call(this);
  }
  /**
   * Wire the tile manager: header actions, the drag-and-drop preview board
   * (HTML5 drag to move / swap, hover-corner + drag to resize with a live
   * preview, click to select) and the selected tile's editor card. Called
   * again after every structural rebuild.
   */

  private _bindAssistTilesControls(overlay: HTMLElement): void {
    _bindAssistTilesControlsImpl.call(this, overlay);
  }
  /**
   * Cell index (0..8) under the pointer on the preview board, or -1.
   */

  private _boardCellAt(board: HTMLElement, x: number, y: number): number {
    return _boardCellAtImpl.call(this, board, x, y);
  }
  /**
   * Highlight whichever cell (tile main cell or empty slot) sits under the
   * dragged tile.
   */

  private _highlightBoardCell(board: HTMLElement, e: DragEvent): void {
    _highlightBoardCellImpl.call(this, board, e);
  }
  private _clearBoardHover(board: HTMLElement): void {
    _clearBoardHoverImpl.call(this, board);
  }
  /**
   * Pin every placed tile (hidden ones included —the manager lays them out
   * greyed out) to the page and main cell it currently occupies, so a later
   * layout run can never reshuffle tiles the user did not touch. Call it
   * before mutating the dragged / resized tile, so the pin records where
   * everything else already sits —later pages included, so a freed earlier
   * page no longer pulls overflow tiles back.
   */

  private _pinTileCells(): void {
    _pinTileCellsImpl.call(this);
  }
  /**
   * Move a tile to another preview page (`targetPage` may be one past the
   * last page = brand-new page). The tile lands on the first free spot of
   * the target page; returns false (data untouched) when that page has no
   * room for its shape. Dropping on the tile's own page is a silent no-op.
   */

  private _applyBoardPageMove(srcIdx: number, targetPage: number): boolean {
    return _applyBoardPageMoveImpl.call(this, srcIdx, targetPage);
  }
  /**
   * Drop a dragged tile onto cell `cell` of the preview page currently
   * shown. Returns false (data untouched) when the move cannot fit.
   * Landing on another tile swaps their main cells —only when both
   * tiles keep their own shape inside the grid and clear of every other
   * tile; landing on an empty cell claims it with the tile's own shape.
   */

  private _applyBoardDrop(srcIdx: number, cell: number): boolean {
    return _applyBoardDropImpl.call(this, srcIdx, cell);
  }
  /**
   * Shape (top-left cell + spans) of the block when the grabbed tile side
   * follows the pointer cell (pr, pc). Corner handles resize both axes with
   * the opposite corner anchored at (ar, ac); edge handles ("n"/"s"/"e"/"w")
   * resize a single axis and keep the other dimension at its original
   * (r0, c0, w0, h0) block. Spans clamp to 1..3 (the board edge).
   */

  private _resizeShape(
    handle: "tl" | "tr" | "bl" | "br" | "n" | "s" | "e" | "w",
    r0: number, c0: number, w0: number, h0: number, ar: number, ac: number, pr: number, pc: number,
  ): {
    r: number;
    c: number;
    w: number;
    h: number;
  } {
    return _resizeShapeImpl.call(this, handle, r0, c0, w0, h0, ar, ac, pr, pc);
  }
  /**
   * Grid cells (page-0 indices) covered by a block with its top-left at
   * (r, c) and spans (w, h).
   */

  private _spanCells(r: number, c: number, w: number, h: number): number[] {
    return _spanCellsImpl.call(this, r, c, w, h);
  }
  /**
   * Whether a block with its top-left at (r, c) and spans (w, h) can host
   * tile `idx`: inside the 3×3 grid, with no other tile of the preview page
   * currently shown overlapping the block.
   */

  private _tileFits(idx: number, r: number, c: number, w: number, h: number): boolean {
    return _tileFitsImpl.call(this, idx, r, c, w, h);
  }
  /**
   * Commit a handle-drag resize (corner or edge): the tile takes the
   * dragged shape. The size code derives from the spans (2×1 →"w",
   * 1×2 →"h", 2×2 →"m", else "s"). Returns false (data untouched) when
   * the shape cannot fit.
   */

  private _applyResizeShape(idx: number, shape: {
    r: number;
    c: number;
    w: number;
    h: number;
  }): boolean {
    return _applyResizeShapeImpl.call(this, idx, shape);
  }
  /**
   * Reads an auxiliary-panel numeric setting. Values arrive from the backend
   * both as numbers and as strings (the WS `configure` path is stringly
   * typed), so every read goes through the same coercion.
   */

  private _assistToggleRow(id: string, titleKey: string, descKey: string, value: unknown, def: boolean): string {
    return _assistToggleRowImpl.call(this, id, titleKey, descKey, value, def);
  }
  private _assistNumberRow(
    id: string, titleKey: string, descKey: string, value: number, min: number, max: number, step = 1,
  ): string {
    return _assistNumberRowImpl.call(this, id, titleKey, descKey, value, min, max, step);
  }
  /**
   * A "pick one" row for the assist cards. `renderDropdown` only returns
   * markup -- the callback is wired by `bindDropdown` once the node is in the
   * document -- so the caller collects `(id, key)` pairs and binds them after
   * the card mounts.
   */

  private _assistDropdownRow(
    id: string, titleKey: string, descKey: string, options: DropdownOption[], current: string,
  ): string {
    return _assistDropdownRowImpl.call(this, id, titleKey, descKey, options, current);
  }
  /**
   * A free-text row. Commits on every keystroke (the caller wires `input`),
   * because these cards are instant-save -- there is no Save to press.
   */

  private _assistTextRow(id: string, titleKey: string, descKey: string, value: string): string {
    return _assistTextRowImpl.call(this, id, titleKey, descKey, value);
  }
  /**
   * A read-only path row with a folder picker. The value is a filesystem
   * path a user picks rather than types, so the field is never editable and
   * only the button can write it. The box renders a "none" placeholder until
   * a folder has been picked (the caller resolves the effective OS default
   * into it asynchronously —see the browser download-dir binding).
   */

  private _assistPathRow(id: string, titleKey: string, descKey: string, value: string): string {
    return _assistPathRowImpl.call(this, id, titleKey, descKey, value);
  }
  /**
   * Wires the terminal / editor / review rows inside an assist editor card.
   * Each control writes one `EncreConfig` field through the shared
   * {@link saveSetting} path, so they persist alongside every other UI
   * setting and are picked up by the session panels on their next open.
   */

  private _bindAssistPanelControls(root: HTMLElement): void {
    _bindAssistPanelControlsImpl.call(this, root);
  }
  /**
   * The import view rendered inside the browser-settings card: the card's
   * body swaps in place (no second overlay) and this fills the
   * `#browser-import-view` container; its inline back control restores
   * the settings rows.
   */

  private async _renderBrowserImportInto(root: HTMLElement, onDone?: () => void): Promise<void> {
    return _renderBrowserImportIntoImpl.call(this, root, onDone);
  }
  private _exportAllBrowserData(): void {
    _exportAllBrowserDataImpl.call(this);
  }
  private renderAbout(): void {
    renderAboutImpl.call(this);
  }
}
