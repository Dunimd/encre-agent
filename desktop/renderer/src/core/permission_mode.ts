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
 * Shared permission-mode catalogue and the one guarded switch path.
 *
 * Every surface that lets the user pick a permission mode (model switcher,
 * automation job dialog, plugin UI, adapter configuration) renders its own
 * controls but MUST route the actual switch through `guardPermissionMode`,
 * so the dangerous-mode gate behaves identically everywhere: safe modes
 * apply immediately, while "bypass" (full access) needs an explicit danger
 * confirmation — anything else rejects the switch and keeps the old mode.
 *
 * The confirmer is injected, which keeps this module usable from any layer:
 * the desktop renderer passes `dialogPermissionConfirm` (shared Dialog), a
 * backend / adapter / CLI surface passes its own prompt. Only the label
 * lookup touches i18n; nothing here depends on the DOM.
 */

import { t } from "../features/i18n.js";
import { Dialog } from "../ui/dialog.js";

/** The four user-facing mode groups. Raw stored session values
 *  (accept_edits, plan, ...) collapse onto their closest card via
 *  `permissionModeGroup`, so any value maps to a renderable group. */
export type PermissionModeId = "default" | "auto" | "bypass" | "custom";

/** Danger-emphasis tokens shared by every permission-mode picker surface.
 *  "warning" resolves through the theme-aware `--warning` colour, so the
 *  yellow full-access glyph adapts automatically between light and dark. */
export type PermissionModeTone = "default" | "warning";

export interface PermissionModeDef {
  id: PermissionModeId;
  labelKey: string;
  /** Lucide icon name — every mode-listing surface renders these. */
  icon: string;
  /** Semantic glyph tone; "bypass" carries the yellow warning emphasis. */
  tone: PermissionModeTone;
}

export const PERMISSION_MODES: readonly PermissionModeDef[] = [
  { id: "default", labelKey: "permissions.modes.manual", icon: "user-check", tone: "default" },
  { id: "auto", labelKey: "permissions.modes.auto", icon: "shield-check", tone: "default" },
  { id: "bypass", labelKey: "permissions.modes.full", icon: "shield-off", tone: "warning" },
  { id: "custom", labelKey: "permissions.modes.custom", icon: "sliders-horizontal", tone: "default" },
];

/** Collapse any stored mode value (including legacy values) onto one of the
 *  four user-facing groups. */
export function permissionModeGroup(m: string): PermissionModeId {
  return m === "auto" ? "auto" : m === "bypass" ? "bypass" : m === "custom" ? "custom" : "default";
}

/** Localized display name of a mode group. */
export function permissionModeLabel(m: string): string {
  const found = PERMISSION_MODES.find((x) => x.id === permissionModeGroup(m));
  return found ? t(found.labelKey) : m;
}

/** Lucide icon of a mode group — triggers / collapsed rows show the CURRENT
 *  mode's icon so the compact view matches the icon-bearing mode lists. */
export function permissionModeIcon(m: string): string {
  const found = PERMISSION_MODES.find((x) => x.id === permissionModeGroup(m));
  return found ? found.icon : "user-check";
}

/** Semantic icon tone of a mode group, consumed by the shared mode-icon
 *  renderer so every surface gives "full access" the same warning yellow. */
export function permissionModeTone(m: string): PermissionModeTone {
  const found = PERMISSION_MODES.find((x) => x.id === permissionModeGroup(m));
  return found ? found.tone : "default";
}

/** True for modes whose switch must pass the danger gate. */
export function isDangerousMode(m: string): boolean {
  return permissionModeGroup(m) === "bypass";
}

/** Payload handed to a confirmer — intentionally surface-agnostic so a
 *  non-DOM implementation can render it however it needs to. */
export interface PermissionSwitchConfirm {
  mode: PermissionModeId;
  title: string;
  body: string;
  primary: string;
}

function bypassConfirmInfo(mode: PermissionModeId): PermissionSwitchConfirm {
  return {
    mode,
    title: t("permissions.bypassConfirmTitle"),
    body: t("permissions.bypassConfirmBody"),
    primary: t("permissions.bypassConfirmPrimary"),
  };
}

/** Front-end confirmer built on the shared Dialog system. Any DOM surface
 *  can pass this as the gate's confirmer; non-DOM surfaces inject their own. */
export async function dialogPermissionConfirm(info: PermissionSwitchConfirm): Promise<boolean> {
  return Dialog.confirm(info.title, info.body, { primary: info.primary });
}

/**
 * The guarded switch path. Returns the mode to apply, or `null` when the
 * switch is REJECTED (the user dismissed the danger warning for "bypass").
 * Safe modes pass straight through without any prompt, and re-picking the
 * mode the session is ALREADY in never re-prompts (even for "bypass").
 *
 * Every mode-selection UI must apply its change only when this resolves with
 * a mode — never write the mode on rejection.
 */
export async function guardPermissionMode(
  next: string,
  confirm: (info: PermissionSwitchConfirm) => Promise<boolean>,
  current = "",
): Promise<PermissionModeId | null> {
  const mode = permissionModeGroup(next);
  if (current && permissionModeGroup(current) === mode) return mode;
  if (!isDangerousMode(mode)) return mode;
  return (await confirm(bypassConfirmInfo(mode))) ? mode : null;
}
