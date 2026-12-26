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
 * Plugin UI contract — the single source of truth for every surface a
 * plugin may reach.  The renderer registries (`ui/ea_ui.ts`,
 * `ui/components.ts`) and the distributable SDK are generated/validated
 * against this file; do not add a second alias list anywhere else.
 */

export const PLUGIN_SDK_VERSION = "0.5.1";
export const PLUGIN_UI_CONTRACT_VERSION = 1;

/** External `ea-ui-*` class -> first-party class(es). */
export const EA_UI_CLASS_MAP = {
  "ea-ui-card": "settings-card",
  "ea-ui-panel": "settings-panel",
  "ea-ui-row": "settings-item-row",
  "ea-ui-row-info": "settings-item-info",
  "ea-ui-row-title": "settings-item-title",
  "ea-ui-row-desc": "settings-item-desc",
  "ea-ui-row-control": "settings-item-control",
  "ea-ui-section-title": "settings-section-title",
  "ea-ui-nav-item": "settings-nav-item",
  "ea-ui-divider": "settings-item-divider",
  "ea-ui-dropdown": "settings-dropdown-wrap",
  "ea-ui-dropdown-wrap": "settings-dropdown-wrap",
  "ea-ui-dropdown-trigger": "settings-dropdown-trigger",
  "ea-ui-dropdown-menu": "settings-dropdown",
  "ea-ui-dropdown-item": "settings-dropdown-item",
  "ea-ui-dropdown-chevron": "settings-dropdown-chevron",
  "ea-ui-input": "settings-text-input",
  "ea-ui-textarea": "setting-rich-text",
  "ea-ui-color-picker": "settings-color-picker-wrap",
  "ea-ui-color-picker-trigger": "settings-color-picker-trigger",
  "ea-ui-color-picker-dot": "settings-color-picker-dot",
  "ea-ui-color-picker-value": "settings-color-picker-value",
  "ea-ui-color-picker-panel": "settings-color-picker-panel",
  "ea-ui-color-picker-sv": "settings-color-picker-sv",
  "ea-ui-color-picker-cursor": "settings-color-picker-cursor",
  "ea-ui-color-picker-hue": "settings-color-picker-hue",
  "ea-ui-color-picker-hue-thumb": "settings-color-picker-hue-thumb",
  "ea-ui-color-picker-rgb": "settings-color-picker-rgb",
  "ea-ui-color-picker-chan": "settings-color-picker-chan",
  "ea-ui-color-picker-hex": "settings-text-input settings-color-picker-hex",
  "ea-ui-switch": "toggle-switch",
  "ea-ui-switch-slider": "toggle-slider",
  "ea-ui-switch-sm": "toggle-switch toggle-sm",
  "ea-ui-button": "btn",
  "ea-ui-button-sm": "btn btn-sm",
  "ea-ui-icon-button": "btn-icon",
  "ea-ui-button-danger": "btn-icon btn-icon--danger",
} as const;
export type EaUiClassAlias = keyof typeof EA_UI_CLASS_MAP;

/** Module-level controls exposed through `EA_UI_MODULES`. */
export const EA_UI_MODULE_NAMES = [
  "ea-ui-animate",
  "ea-ui-breadcrumbs",
  "ea-ui-context-menu",
  "ea-ui-dialog",
  "ea-ui-error-card",
  "ea-ui-icon",
  "ea-ui-info-widget",
  "ea-ui-input-expand",
  "ea-ui-log-view",
  "ea-ui-permission",
  "ea-ui-progress",
  "ea-ui-scrollbar",
  "ea-ui-select",
  "ea-ui-shortcut",
  "ea-ui-slash-commands",
  "ea-ui-splash",
  "ea-ui-tab-tooltip",
  "ea-ui-toast",
  "ea-ui-tool-body",
  "ea-ui-tool-meta",
  "ea-ui-tooltip",
  "ea-ui-transition",
  "ea-ui-view",
] as const;
export type EaUiModuleName = (typeof EA_UI_MODULE_NAMES)[number];

/** JSON-safe RPC methods a plugin worker may invoke. */
export const EA_UI_RPC_NAMES = [
  "context-menu.show",
  "context-menu.close",
  "context-menu.render-items",
  "context-menu.item-html",
  "dialog.confirm",
  "dialog.prompt",
  "dialog.alert",
  "dialog.progress.open",
  "dialog.progress.update",
  "dialog.progress.set-message",
  "dialog.progress.set-sub-message",
  "dialog.progress.succeed",
  "dialog.progress.fail",
  "dialog.progress.cancel",
  "tooltip.set-model",
  "tooltip.show-at",
  "tooltip.hide",
  "tab-tooltip.format-file-size",
  "tab-tooltip.format-timestamp",
  "tab-tooltip.build",
  "tab-tooltip.apply",
  "toast.show",
  "permission.show",
  "icon.platform-html",
  "icon.platform-src",
  "icon.search-engine-src",
  "icon.asset-html",
  "view.switch-to",
  "view.current",
  "transition.step",
  "transition.default-duration",
  "splash.hide",
  "tool-body.diff",
  "tool-body.terminal",
  "tool-body.web-results",
  "tool-body.web-fetched",
  "tool-body.pre",
  "tool-meta.for",
  "tool-meta.label",
  "tool-meta.icon",
  "tool-meta.source",
  "tool-meta.is-plugin",
  "tool-meta.is-hidden",
  "tool-meta.count",
  "shortcut.format",
  "shortcut.lookup",
  "shortcut.augment-title",
  "shortcut.platform-label",
  "slash-commands.find",
  "slash-commands.parse",
  "slash-commands.matching",
  "error-card.render",
  "select.render",
  "select.bind",
  "progress.bar",
  "log-view.mount",
  "log-view.destroy",
  "crumbs.render",
  "input-expand.attach",
  "scrollbar.init",
  "animate.show",
  "animate.hide",
  "animate.remove",
  "animate.show-view",
  "animate.hide-view",
  "info-widget.chip",
  "info-widget.card",
  "color-picker.render",
  "color-picker.bind",
  "widget.render",
] as const;
export type EaUiRpcName = (typeof EA_UI_RPC_NAMES)[number];

/** RPC methods safe to expose to an iframe (no parent-DOM selectors). */
export const EA_UI_IFRAME_RPC_ALLOWLIST = [
  "dialog.confirm",
  "dialog.prompt",
  "dialog.alert",
  "tab-tooltip.format-file-size",
  "tab-tooltip.format-timestamp",
  "tab-tooltip.build",
  "toast.show",
  "permission.show",
  "icon.platform-html",
  "icon.platform-src",
  "icon.search-engine-src",
  "icon.asset-html",
  "view.switch-to",
  "view.current",
  "splash.hide",
  "tool-body.diff",
  "tool-body.terminal",
  "tool-body.web-results",
  "tool-body.web-fetched",
  "tool-body.pre",
  "tool-meta.for",
  "tool-meta.label",
  "tool-meta.icon",
  "tool-meta.source",
  "tool-meta.is-plugin",
  "tool-meta.is-hidden",
  "tool-meta.count",
  "shortcut.format",
  "shortcut.lookup",
  "shortcut.augment-title",
  "shortcut.platform-label",
  "slash-commands.find",
  "slash-commands.parse",
  "slash-commands.matching",
  "select.render",
  "progress.bar",
  "crumbs.render",
  "info-widget.chip",
  "info-widget.card",
  "widget.render",
] as const;
export type EaUiIframeRpcName = (typeof EA_UI_IFRAME_RPC_ALLOWLIST)[number];

/** Stable slot ids a plugin may override declaratively or dynamically. */
export const PLUGIN_SLOTS = {
  sessionRow: "session.row",
  modelProviderRow: "model.provider-row",
  assistBoard: "assist.board",
  marketCard: "market.card",
  marketDetail: "market.detail",
  chatToolCard: "chat.tool.card",
} as const;
export type PluginSlotId = (typeof PLUGIN_SLOTS)[keyof typeof PLUGIN_SLOTS];

/** Contribution kinds accepted by the backend and renderer. */
export const PLUGIN_CONTRIBUTION_KINDS = [
  "theme",
  "settings",
  "context_menu",
  "search_mode",
  "ui_override",
  "js_module",
] as const;
export type PluginContributionKind = (typeof PLUGIN_CONTRIBUTION_KINDS)[number];

/** Kinds of additive UI locations.  Anchors themselves are NOT enumerated:
 *  a plugin declares any anchor id, or a CSS selector, and the renderer
 *  mounts it there — no host-side case is needed for a new position. */
export const PLUGIN_LOCATION_KINDS = [
  "inline",
  "section",
  "tab",
  "menu-item",
  "panel",
] as const;
export type PluginLocationKind = (typeof PLUGIN_LOCATION_KINDS)[number];

/** Where a fragment is inserted relative to its anchor container. */
export const PLUGIN_LOCATION_POSITIONS = [
  "append",
  "prepend",
  "before",
  "after",
  "replace",
] as const;
export type PluginLocationPosition = (typeof PLUGIN_LOCATION_POSITIONS)[number];

/**
 * The single source of truth for EVERY first-party UI control.
 *
 * Each template is the exact fragment the renderer emits; `{token}` slots are
 * filled verbatim (callers escape their own values, exactly like the existing
 * container helpers).  `extraCls` / `attrs` / `extra` / `style` are the
 * supported customisation points: omitting them yields the untouched
 * first-party look, supplying them lets a plugin restyle or extend a control
 * without inventing a parallel component library.
 *
 * `ui/widgets.ts` renders these in the renderer; the distributable SDK
 * mirrors the same table.  `tmp/check_widgets.mjs` compares both outputs
 * byte-for-byte so the two can never drift.
 */
export const EA_UI_WIDGETS: Record<string, { tpl: string; label: string }> = {
  "card": { tpl: '<div class="settings-card{extraCls}"{extra}>', label: "Settings card" },
  "panel": { tpl: '<div class="settings-panel{extraCls}"{extra}>', label: "Settings panel" },
  "divider": { tpl: '<div class="settings-item-divider"></div>', label: "Row divider" },
  "row": { tpl: '<div class="settings-item-row{extraCls}"{attrs}>{info}{control}</div>', label: "Settings row" },
  "row-info": { tpl: '<div class="settings-item-info"><div class="settings-item-title">{title}</div>{descHtml}</div>', label: "Row info column" },
  "row-title": { tpl: '<div class="settings-item-title">{text}</div>', label: "Row title" },
  "row-desc": { tpl: '<div class="settings-item-desc">{text}</div>', label: "Row description" },
  "row-control": { tpl: '<div class="settings-item-control{extraCls}"{attrs}>', label: "Row control column" },
  "section-title": { tpl: '<div class="settings-section-title{extraCls}"{extra}>{text}</div>', label: "Section title" },
  "nav-item": { tpl: '<div class="settings-nav-item{extraCls}"{extra}>{text}</div>', label: "Settings nav item" },
  "form-row": { tpl: '<div class="model-form-row"{attrs}>{inner}</div>', label: "Model form row" },
  "form-label": { tpl: '<label class="model-form-label{variant}"{forAttr}{extra}>', label: "Model form label" },
  "table-cell": { tpl: '<div class="model-table-cell model-cell-{kind}">', label: "Model table cell" },
  "empty-center": { tpl: '<div class="si-empty-center"{a}>{inner}</div>', label: "Empty state center" },
  "empty-title": { tpl: '<span class="si-empty-title">{text}</span>', label: "Empty state title" },
  "empty-sub": { tpl: '<div class="si-empty-sub">{text}</div>', label: "Empty state subtitle (block)" },
  "empty-sub-span": { tpl: '<span class="si-empty-sub">{text}</span>', label: "Empty state subtitle (inline)" },
  "model-empty": { tpl: '<div class="model-empty">{text}</div>', label: "Model list empty" },
  "chip": { tpl: '<span class="{className}">{text}</span>', label: "Chip" },
  "section-header": { tpl: '<div class="{className}">{text}</div>', label: "Section header" },
  "lucide-icon": { tpl: '<i data-lucide="{name}"{cls}{st}></i>', label: "Lucide icon" },
  "si-panel": { tpl: '<div class="si-panel">\n        {header}\n        <div class="si-panel-body{hiddenCls}">\n          <div class="si-panel-inner">\n            {content}\n          </div>\n        </div>\n      </div>', label: "Collapsible side panel" },
  "switch": { tpl: '<label class="toggle-switch{extraCls}"{extra}><input type="checkbox"{checked}{attrs} /><span class="toggle-slider"></span></label>', label: "Toggle switch" },
  "switch-sm": { tpl: '<label class="toggle-switch toggle-sm{extraCls}"{extra}><input type="checkbox"{checked}{attrs} /><span class="toggle-slider"></span></label>', label: "Small toggle switch" },
  "button": { tpl: '<button type="button" class="btn{extraCls}"{attrs}>{text}</button>', label: "Button" },
  "button-sm": { tpl: '<button type="button" class="btn btn-sm{extraCls}"{attrs}>{text}</button>', label: "Small button" },
  "icon-button": { tpl: '<button type="button" class="btn-icon{extraCls}"{attrs}>{icon}</button>', label: "Icon button" },
  "button-danger": { tpl: '<button type="button" class="btn-icon btn-icon--danger{extraCls}"{attrs}>{icon}</button>', label: "Danger icon button" },
  "input": { tpl: '<input class="settings-text-input{extraCls}"{attrs} />', label: "Text input" },
  "textarea": { tpl: '<textarea class="setting-rich-text{extraCls}"{attrs}>{text}</textarea>', label: "Textarea" },
  "dropdown": { tpl: '<div class="settings-dropdown-wrap{extraCls}"{attrs}>{inner}</div>', label: "Dropdown wrap" },
  "dropdown-trigger": { tpl: '<button type="button" class="settings-dropdown-trigger{extraCls}"{attrs}>{text}</button>', label: "Dropdown trigger" },
  "dropdown-menu": { tpl: '<div class="settings-dropdown{extraCls}"{attrs}>{inner}</div>', label: "Dropdown menu" },
  "dropdown-item": { tpl: '<div class="settings-dropdown-item{extraCls}"{attrs}>{text}</div>', label: "Dropdown item" },
  "color-picker": { tpl: '<div class="settings-color-picker-wrap{extraCls}"{attrs}>{inner}</div>', label: "Color picker" },
  "dropdown-chevron": { tpl: '<span class="settings-dropdown-chevron{extraCls}"{attrs}>{inner}</span>', label: "Dropdown chevron" },
  "color-picker-trigger": { tpl: '<button type="button" class="settings-color-picker-trigger{extraCls}"{attrs}>{inner}</button>', label: "Color picker trigger" },
  "color-picker-dot": { tpl: '<span class="settings-color-picker-dot{extraCls}"{attrs}></span>', label: "Color picker dot" },
  "color-picker-value": { tpl: '<span class="settings-color-picker-value{extraCls}"{attrs}>{text}</span>', label: "Color picker value" },
  "color-picker-panel": { tpl: '<div class="settings-color-picker-panel{extraCls}"{attrs}>{inner}</div>', label: "Color picker panel" },
  "color-picker-sv": { tpl: '<div class="settings-color-picker-sv{extraCls}"{attrs}>{inner}</div>', label: "Color picker saturation/value" },
  "color-picker-cursor": { tpl: '<span class="settings-color-picker-cursor{extraCls}"{attrs}></span>', label: "Color picker cursor" },
  "color-picker-hue": { tpl: '<div class="settings-color-picker-hue{extraCls}"{attrs}>{inner}</div>', label: "Color picker hue strip" },
  "color-picker-hue-thumb": { tpl: '<span class="settings-color-picker-hue-thumb{extraCls}"{attrs}></span>', label: "Color picker hue thumb" },
  "color-picker-rgb": { tpl: '<div class="settings-color-picker-rgb{extraCls}"{attrs}>{inner}</div>', label: "Color picker RGB row" },
  "color-picker-chan": { tpl: '<label class="settings-color-picker-chan{extraCls}"{attrs}>{inner}</label>', label: "Color picker channel" },
  "color-picker-hex": { tpl: '<input class="settings-text-input settings-color-picker-hex{extraCls}"{attrs} />', label: "Color picker hex input" },
};

