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

import { setPendingPermission } from "../core/state.js";
import { t } from "../features/i18n.js";
import { Dialog } from "./dialog.js";

/**
 * Runtime permission prompting.
 *
 * Implements the renderer-side "ask the user" branch of Encre's tool-permission
 * policy.  Static allow/deny decisions are resolved once by the Rust backend
 * and never reach this layer; this module only handles the interactive prompt
 * that appears when a tool invocation needs explicit user consent, recording
 * the decision back into the backend policy table so later calls are silent.
 */
export interface PermissionShowOptions {
  /** True when the tool asked for a one-shot sandbox escalation. */
  escalation?: boolean;
  /** The model's stated reason for the escalation, shown verbatim. */
  justification?: string;
}

export class Permissions {
  private active = false;

  /**
   * Shows the permission prompt for a tool invocation.
   *
   * @param toolName - Name of the tool requesting access.
   * @param reason   - Human-readable justification shown to the user.
   * @param cb       - Callback invoked with `"allow"` (one-off),
   *                   `"allow_session"` (remember for this session) or `"deny"`.
   * @param container - Optional mount container for the dialog.
   * @param options  - Escalation metadata (sandbox justification).
   *
   * Reuses the standard Dialog.tripleConfirm shell (same overlay/card/buttons
   * as the right-click "Delete" confirmation), keeping a single design language
   * across the app.
   */
  show(
    toolName: string,
    reason: string,
    cb: (decision: "allow" | "allow_session" | "deny") => void,
    container?: HTMLElement,
    options?: PermissionShowOptions,
  ): void {
    if (this.active) {
      cb("deny");
      return;
    }
    this.active = true;
    setPendingPermission({ tool: toolName, reason });

    const title = t("permissions.title", { name: toolName });
    const justification = (options?.justification || "").trim();
    const descKey = `permissions.settings.desc.${toolName}`;
    const translatedDesc = t(descKey as any);
    const description = translatedDesc === descKey ? reason : translatedDesc;
    const body = options?.escalation === true && justification
      ? t("permissions.sandboxEscalationBody", { name: toolName, justification })
      : t("permissions.body", { name: toolName, description });

    Dialog.tripleConfirm(
      title,
      body,
      {
        primary: t("permissions.allowOnce"),
        tertiary: t("permissions.allowSession"),
        secondary: t("permissions.deny"),
        priority: "critical",
        container,
      },
    )
      .then((choice) => {
        this.active = false;
        setPendingPermission(null);
        cb(choice === "primary" ? "allow" : choice === "tertiary" ? "allow_session" : "deny");
      })
      .catch(() => {
        this.active = false;
        setPendingPermission(null);
        cb("deny");
      });
  }

  /**
   * Dismisses any pending permission prompt and clears the pending state.
   */
  hide(): void {
    setPendingPermission(null);
    this.active = false;
  }
}
