/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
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
 * Session mode catalogue and slash triggers.
 *
 * Goal and Spec are persistent session modes, not slash commands. Their
 * definitions arrive in the config snapshot's `session_modes` field; this
 * module resolves mode ids/slash triggers independently from SLASH_COMMANDS so
 * the command lists never contain mode entries.
 */

import { t } from "../features/i18n.js";

export interface SessionMode {
  id: "goal" | "spec" | string;
  name: string;
  slash: string;
  title: string;
  description: string;
  icon: string;
}

export interface ServerSessionMode {
  name: string;
  slash?: string;
  title: string;
  description: string;
  icon: string;
}

function localizedCopy(id: string): { title?: string; description?: string } {
  if (id === "goal") return { title: t("slashCommands.goalEntry"), description: t("slashCommands.goalDesc") };
  if (id === "spec") return { title: t("slashCommands.specEntry"), description: t("slashCommands.specDesc") };
  return {};
}

export let SESSION_MODES: SessionMode[] = [];

export function applySessionModes(serverModes: ServerSessionMode[]): void {
  SESSION_MODES = (Array.isArray(serverModes) ? serverModes : [])
    .filter((m) => !!m && !!m.name)
    .map((m) => {
      const copy = localizedCopy(m.name);
      const slash = (m.slash || m.name).toLowerCase();
      return {
        id: m.name,
        name: m.name,
        slash,
        title: copy.title || m.title || m.name,
        description: copy.description || m.description || "",
        icon: m.icon || (m.name === "spec" ? "mode-plan" : "mode-goal"),
      };
    });
}

export function findSessionMode(name: string): SessionMode | undefined {
  const normalized = (name || "").toLowerCase().replace(/^\//, "");
  return SESSION_MODES.find((m) => m.id === normalized || m.name === normalized || m.slash === normalized);
}

export function parseSessionModeInput(text: string): { mode: SessionMode; rest: string; exact: boolean } | null {
  const trimmed = text.trimStart();
  if (!trimmed.startsWith("/")) return null;
  const match = /^\/([^\s/]+)(?:\s+([\s\S]*))?$/.exec(trimmed);
  if (!match) return null;
  const mode = findSessionMode(match[1]);
  if (!mode) return null;
  return { mode, rest: match[2] || "", exact: trimmed === `/${mode.slash}` };
}

/** Short localized label for mode chips and sent-message badges. */
export function modeChipLabel(mode: string): string {
  if (mode === "goal") return t("slashCommands.goalEntry");
  if (mode === "spec") return t("slashCommands.specEntry");
  return findSessionMode(mode)?.title || mode;
}