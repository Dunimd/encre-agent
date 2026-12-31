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
 * Demo mode: a presentation-safe rendering layer.
 *
 * When `settings.demo_mode` is enabled the renderer:
 *   1. Forces the English locale and the light theme (locked until disabled).
 *   2. Replaces every user-identifying display string with a neutral label
 *      ("Task N", "Model N", "Workspace N", "file N.ext", generic demo
 *      sentences for message bodies).
 *
 * All replacements happen at render time only — real data in state, in
 * localStorage and on the backend is never touched, and chatting keeps
 * working normally while the demo substitutions are in effect.
 */
import { getState, isEnabled } from "../core/state.js";

/** Returns `true` when demo mode is currently enabled. */
export function isDemoMode(): boolean {
  try {
    return isEnabled(getState().settings.demo_mode);
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// Stable per-key numbering: the first time a real key is seen it is assigned
// the next free number for its category, so labels stay consistent across
// re-renders within a renderer session.
// ---------------------------------------------------------------------------

const counters = new Map<string, Map<string, number>>();

function labelFor(prefix: string, key: string): string {
  if (!key) key = "\u0000";
  let byKey = counters.get(prefix);
  if (!byKey) {
    byKey = new Map();
    counters.set(prefix, byKey);
  }
  let n = byKey.get(key);
  if (n === undefined) {
    n = byKey.size + 1;
    byKey.set(key, n);
  }
  return `${prefix} ${n}`;
}

/** Session / task display name → "Task N" (stable per session id). */
export function demoTaskName(sessionId: string): string {
  return labelFor("Task", sessionId);
}

/** Model display name → "Model N" (stable per model id). */
export function demoModelName(modelId: string): string {
  return labelFor("Model", modelId);
}

/** Workspace display name → "Workspace N". */
export function demoWorkspaceName(key: string): string {
  return labelFor("Workspace", key);
}

/** Agent-ish display name (skills, sub-agents, MCP servers) → "Agent N". */
export function demoAgentName(key: string): string {
  return labelFor("Agent", key);
}

/** Provider display name (user-defined for custom compatible backends) → "Provider N". */
export function demoProviderName(key: string): string {
  return labelFor("Provider", key);
}

/** File name → "file N.<ext>" (extension preserved, stem hidden). */
export function demoFileName(name: string): string {
  if (!name) return labelFor("file", "");
  const dot = name.lastIndexOf(".");
  const ext = dot > 0 ? name.slice(dot) : "";
  return labelFor("file", name.toLowerCase()) + ext;
}

/** Generic catalog item name with an explicit category prefix → "<prefix> N"
 *  (skills, commands, MCP servers, plugins, memory nodes, connectors…). */
export function demoItemName(prefix: string, key: string): string {
  return labelFor(prefix, key);
}

// ---------------------------------------------------------------------------
// Generic demo sentences, rotated deterministically by a hash of the seed so
// repeated renders of the same message always pick the same variant.
// ---------------------------------------------------------------------------

const DEMO_PREVIEW_LINES = [
  "Demo session preview",
  "Sample conversation excerpt",
  "Demo task summary",
];

const DEMO_DESC_LINES = [
  "A demo entry created for presentation purposes.",
  "Sample description shown while demo mode is on.",
  "Placeholder description for the demo catalog.",
];

function pick(lines: string[], seed: string): string {
  let h = 0;
  for (let i = 0; i < seed.length; i++) {
    h = (h * 31 + seed.charCodeAt(i)) | 0;
  }
  return lines[Math.abs(h) % lines.length];
}

/** Mask a session preview / snippet excerpt. */
export function demoPreviewText(seed: string): string {
  return pick(DEMO_PREVIEW_LINES, seed);
}

/** Mask a catalog description (skills, plugins, connectors, sub-agents…). */
export function demoDescText(seed: string): string {
  return pick(DEMO_DESC_LINES, seed);
}

/**
 * Clears the numbering tables. Called when demo mode is toggled so counters
 * restart cleanly (e.g. Task 1 maps to the first session seen after the
 * toggle instead of keeping stale assignments).
 */
export function resetDemoLabels(): void {
  counters.clear();
}
