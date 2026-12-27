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
 * Composer selection serialization for chip-aware copy/paste.
 *
 * The composer DOM holds three chip groups (mode / command / attachments and
 * resources).  The backend only ever receives their plain-text tokens, so the
 * clipboard carries the same tokens in text/plain plus a structured MIME
 * payload that lets this app rebuild the exact chips on paste without parsing
 * arbitrary user text.
 */

export const COMPOSER_CLIPBOARD_MIME = "application/x-encre-composer-chips";

export const COMPOSER_CHIP_SELECTOR = ".command-chip, .mode-chip, [data-attach]";

export interface ClipboardChipRecord {
  kind: "mode" | "command" | "attach";
  attrs: Record<string, string>;
}

export type ComposerClipboardSegment =
  | { type: "text"; text: string }
  | { type: "chip"; chip: ClipboardChipRecord };

export interface SerializedComposerSelection {
  segments: ComposerClipboardSegment[];
  plain: string;
  range: Range;
}

function escapeAttachName(name: string): string {
  return name.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
}

function pushText(segments: ComposerClipboardSegment[], text: string): void {
  const clean = text.replace(/[\u200B\uFEFF]/g, "");
  if (!clean) return;
  const last = segments[segments.length - 1];
  if (last && last.type === "text") last.text += clean;
  else segments.push({ type: "text", text: clean });
}

function chipRecord(chip: Element, resolveAttachment?: (path: string) => Record<string, string> | undefined): ClipboardChipRecord {
  if (chip.hasAttribute("data-attach")) {
    const path = chip.getAttribute("data-path") || "";
    const attrs: Record<string, string> = {
      name: chip.getAttribute("data-name") || "",
      path,
    };
    const fromState = path ? resolveAttachment?.(path) : undefined;
    if (fromState) Object.assign(attrs, fromState);
    for (const key of ["mime_type", "size", "is_binary", "content"]) {
      const v = chip.getAttribute(`data-${key}`);
      if (v != null && attrs[key] == null) attrs[key] = v;
    }
    return { kind: "attach", attrs };
  }
  const sessionMode = chip.getAttribute("data-session-mode");
  if (sessionMode) {
    return { kind: "mode", attrs: { mode: sessionMode } };
  }
  const attrs: Record<string, string> = { id: chip.getAttribute("data-command") || "" };
  const rest = chip.getAttribute("data-command-rest");
  if (rest) attrs.rest = rest;
  return { kind: "command", attrs };
}

function tokenForChip(record: ClipboardChipRecord): string {
  if (record.kind === "mode") return `<mode>${record.attrs.mode || ""}</mode>`;
  if (record.kind === "attach") {
    return `<attach n="${escapeAttachName(record.attrs.name || "")}" />`;
  }
  return `<command>${record.attrs.id || ""}</command>`;
}

function walkFragment(
  node: Node,
  segments: ComposerClipboardSegment[],
  resolveAttachment?: (path: string) => Record<string, string> | undefined,
): void {
  if (node.nodeType === Node.TEXT_NODE) {
    pushText(segments, node.textContent || "");
    return;
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return;
  const el = node as Element;
  if (el.matches(COMPOSER_CHIP_SELECTOR)) {
    segments.push({ type: "chip", chip: chipRecord(el, resolveAttachment) });
    return;
  }
  const tag = el.tagName.toLowerCase();
  if (tag === "br") {
    pushText(segments, "\n");
    return;
  }
  if (tag === "div" || tag === "p") {
    if (segments.length > 0) pushText(segments, "\n");
    for (const child of Array.from(el.childNodes)) walkFragment(child, segments, resolveAttachment);
    return;
  }
  for (const child of Array.from(el.childNodes)) walkFragment(child, segments, resolveAttachment);
}

function plainFromSegments(segments: ComposerClipboardSegment[]): string {
  let out = "";
  for (const seg of segments) {
    if (seg.type === "text") out += seg.text;
    else out += tokenForChip(seg.chip);
  }
  return out;
}

/** Serializes the selected composer content and expands any chip touched by
 *  the selection to the whole chip, so dragging across a chip never copies a
 *  half label. */
export function serializeComposerSelection(
  input: HTMLElement,
  rawRange: Range,
  resolveAttachment?: (path: string) => Record<string, string> | undefined,
): SerializedComposerSelection | null {
  const range = rawRange.cloneRange();
  const chips = Array.from(input.querySelectorAll(COMPOSER_CHIP_SELECTOR));
  for (const chip of chips) {
    if (!range.intersectsNode(chip)) continue;
    if (chip.contains(range.startContainer)) range.setStartBefore(chip);
    if (chip.contains(range.endContainer)) range.setEndAfter(chip);
  }
  const fragment = range.cloneContents();
  const segments: ComposerClipboardSegment[] = [];
  for (const child of Array.from(fragment.childNodes)) walkFragment(child, segments, resolveAttachment);
  return { segments, plain: plainFromSegments(segments), range };
}

export function parseComposerClipboard(raw: string): ComposerClipboardSegment[] | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return null;
    const out: ComposerClipboardSegment[] = [];
    for (const item of parsed) {
      if (!item || typeof item !== "object") return null;
      if (item.type === "text" && typeof item.text === "string") {
        out.push({ type: "text", text: item.text });
      } else if (
        item.type === "chip" && item.chip &&
        (item.chip.kind === "mode" || item.chip.kind === "command" || item.chip.kind === "attach") &&
        item.chip.attrs && typeof item.chip.attrs === "object"
      ) {
        const attrs: Record<string, string> = {};
        for (const [k, v] of Object.entries(item.chip.attrs)) {
          if (typeof v === "string") attrs[k] = v;
        }
        out.push({ type: "chip", chip: { kind: item.chip.kind, attrs } });
      } else {
        return null;
      }
    }
    return out;
  } catch {
    return null;
  }
}