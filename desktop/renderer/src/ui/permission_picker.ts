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
 * Permission-mode picker shared by every dialog that lets the user choose an
 * approval mode (automation jobs, workspace defaults).
 *
 * One implementation keeps the four shared modes, their icons, the
 * "bypass needs confirmation" gate and the optional "inherit" entry identical
 * on every surface.  Callers render `permissionPickerHtml(id)`, then bind it
 * with `bindPermissionPicker(root, id, current, options)`.
 */

import {
  PERMISSION_MODES,
  SANDBOX_POSTURES,
  permissionModeIcon,
  permissionModeTone,
  sandboxPostureIcon,
  sandboxPostureTone,
  guardPermissionMode,
  dialogPermissionConfirm,
  guardSandboxPosture,
  dialogSandboxPostureConfirm,
} from "../core/permission_mode.js";
import type { PermissionModeTone } from "../core/permission_mode.js";
import { t } from "../features/i18n.js";
import { escapeHtml } from "../core/text.js";
import { lucideIcon } from "./primitives.js";

/**
 * Shared permission-mode glyph markup for EVERY surface that renders the four
 * approval modes (settings pickers, model-switcher sub-page, triggers, rows).
 * Keeping the class + tone wiring here is what keeps the icons identical
 * everywhere — including the yellow, theme-adaptive "full access" glyph.
 */
function postureIconHtml(icon: string, tone: PermissionModeTone): string {
  const toneClass = tone === "warning" ? " permission-mode-icon--warning" : "";
  return lucideIcon(icon, `lucide permission-mode-icon${toneClass}`);
}

export function permissionModeIconHtml(mode: string): string {
  return postureIconHtml(permissionModeIcon(mode), permissionModeTone(mode));
}

/** Shared glyph markup for sandbox confinement postures. */
export function sandboxPostureIconHtml(posture: string): string {
  return postureIconHtml(sandboxPostureIcon(posture), sandboxPostureTone(posture));
}

/** An extra selectable entry beside the shared modes (e.g. "inherit global"). */
export interface PermissionPickerExtra {
  id: string;
  labelKey: string;
  icon: string;
}

export interface PermissionPickerOptions {
  extra?: PermissionPickerExtra[];
  /** Which shared posture catalogue fills the option list. */
  kind?: "permission" | "sandbox";
  /** Fired with the applied value: a shared mode id or an extra entry id. */
  onChange?: (value: string) => void;
}

/** Trigger + option list for a permission picker. The list is filled on open.
 *  `initial` is echoed onto the trigger's `data-value`, which is what lets a
 *  caller read the current choice back from the DOM after a re-render. */
export function permissionPickerHtml(id: string, initial = ""): string {
  return `<div class="settings-dropdown-wrap" id="${id}-wrap">
    <button class="settings-dropdown-trigger" id="${id}-trigger" type="button" data-value="${escapeHtml(initial)}">
      <span class="auto-perm-mode-content">
        <span class="auto-perm-mode-icon"></span>
        <span class="auto-perm-mode-label"></span>
      </span>
      ${lucideIcon("chevron-down", "lucide settings-dropdown-chevron")}
    </button>
    <div class="settings-dropdown" id="${id}-dropdown"></div>
  </div>`;
}

/** Wire the picker after its markup is in the DOM. */
export function bindPermissionPicker(
  root: HTMLElement,
  id: string,
  initial = "",
  options: PermissionPickerOptions = {},
): void {
  const trigger = root.querySelector<HTMLElement>(`#${id}-trigger`);
  const dropdown = root.querySelector<HTMLElement>(`#${id}-dropdown`);
  if (!trigger || !dropdown) return;
  const extra = options.extra ?? [];
  const kind = options.kind ?? "permission";
  const catalogEntries = kind === "sandbox"
    ? SANDBOX_POSTURES.map((m) => ({ id: m.id as string, label: t(m.labelKey), iconHtml: sandboxPostureIconHtml(m.id) }))
    : PERMISSION_MODES.map((m) => ({ id: m.id as string, label: t(m.labelKey), iconHtml: permissionModeIconHtml(m.id) }));
  const entries = [
    ...extra.map((e) => ({ id: e.id, label: t(e.labelKey), iconHtml: lucideIcon(e.icon, "lucide permission-mode-icon") })),
    ...catalogEntries,
  ];
  const isExtra = (value: string): boolean => extra.some((e) => e.id === value);
  const wanted = initial || trigger.dataset.value || "";
  const fallback = kind === "sandbox" ? "workspace-write" : "auto";
  let selected = entries.some((e) => e.id === wanted) ? wanted : fallback;

  const labelEl = trigger.querySelector<HTMLElement>(".auto-perm-mode-label");
  const iconEl = trigger.querySelector<HTMLElement>(".auto-perm-mode-icon");
  const paint = (): void => {
    trigger.dataset.value = selected;
    const current = entries.find((e) => e.id === selected);
    if (!current || !labelEl || !iconEl) return;
    labelEl.textContent = current.label;
    iconEl.innerHTML = current.iconHtml;
    (window as any).lucide?.createIcons({ root: iconEl });
  };
  paint();

  const build = (): void => {
    dropdown.innerHTML = entries.map((entry) =>
      `<div class="settings-dropdown-item${entry.id === selected ? " selected" : ""}" data-value="${escapeHtml(entry.id)}">${entry.iconHtml}<span class="permission-mode-label">${escapeHtml(entry.label)}</span></div>`
    ).join("");
    (window as any).lucide?.createIcons({ root: dropdown });
    dropdown.querySelectorAll<HTMLElement>(".settings-dropdown-item").forEach((item) => {
      item.addEventListener("click", (e) => {
        e.stopPropagation();
        const value = item.getAttribute("data-value") || "";
        void (async () => {
          // Shared guarded path: dangerous permission modes / sandbox
          // postures ask for confirmation only when it is a real switch;
          // extra entries, safe values and the current value apply immediately.
          const applied = isExtra(value)
            ? value
            : kind === "sandbox"
              ? await guardSandboxPosture(value, dialogSandboxPostureConfirm, selected)
              : await guardPermissionMode(value, dialogPermissionConfirm, selected);
          dropdown.classList.remove("open");
          if (applied === null) return;
          selected = applied;
          dropdown.querySelectorAll(".settings-dropdown-item").forEach((el) => el.classList.remove("selected"));
          item.classList.add("selected");
          paint();
          options.onChange?.(applied);
        })();
      });
    });
  };

  trigger.addEventListener("click", (e) => {
    e.stopPropagation();
    if (dropdown.classList.contains("open")) {
      dropdown.classList.remove("open");
      return;
    }
    document.querySelectorAll(".settings-dropdown.open").forEach((dd) => dd.classList.remove("open"));
    build();
    dropdown.classList.add("open");
  });
}
