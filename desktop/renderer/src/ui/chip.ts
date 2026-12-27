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
 * Shared helpers for composer chips (mode / command / attachment / toolbar).
 *
 * Two problems are solved here once for every chip kind:
 *
 * 1. Caret overlap — Chromium paints a collapsed caret flush against an
 *    adjacent non-editable inline element, visually overlapping the chip
 *    border.  Every chip is therefore followed by a separator space text
 *    node and the caret is placed after that space.  getPlainText() trims
 *    the stray space away on send, so serialization is unaffected.
 *
 * 2. Broken close buttons — lucide.createIcons() swaps the inner
 *    <i data-lucide class="chip-icon"> for an <svg>, which destroys any
 *    listener bound to the icon element.  Close handlers are therefore
 *    delegated onto the chip element itself (never replaced) and probe the
 *    event target with closest(".chip-icon").
 */

import { lucideIcon } from "./primitives.js";

/** True when the node is the exact single-space separator this module inserts. */
export function isChipSeparator(node: Node | null | undefined): boolean {
  return !!node && node.nodeType === Node.TEXT_NODE && node.textContent === " ";
}

/** Removes a chip and swallows the separator space that follows it
 * (exact single-space match only — typed prompt text is never touched). */
export function removeChipWithSeparator(chip: Element): void {
  // Chips are bracketed by zero-width sentinels, so the visible separator may
  // sit after the trailing sentinel rather than immediately after the chip.
  // Drop the sentinels and the separator with the chip so replacing a mode
  // chip cannot leave stray spaces/cells behind.
  const isSentinelNode = (node: Node | null): boolean =>
    !!node && node.nodeType === Node.TEXT_NODE && node.textContent === CHIP_ZWSP;
  let after: Node | null = chip.nextSibling;
  while (isSentinelNode(after)) {
    const next = after!.nextSibling;
    after!.parentNode?.removeChild(after!);
    after = next;
  }
  if (isChipSeparator(after)) after!.parentNode?.removeChild(after!);
  if (isSentinelNode(chip.previousSibling)) chip.previousSibling!.parentNode?.removeChild(chip.previousSibling!);
  chip.parentNode?.removeChild(chip);
}

/** Last caret/selection remembered inside the composer.  Clicking the More
 * panel or opening a native picker moves DOM focus/selection elsewhere; without
 * this snapshot an added chip could not return to where the user was typing. */
let lastComposerRange: Range | null = null;

/** Remember the current composer selection whenever focus/caret is inside it. */
export function rememberComposerCaret(input: HTMLElement): void {
  const sel = window.getSelection();
  if (!sel || sel.rangeCount === 0) return;
  const range = sel.getRangeAt(0);
  if (!input.contains(range.startContainer) || !input.contains(range.endContainer)) return;
  lastComposerRange = range.cloneRange();
}

/** Clone of the composer caret remembered when focus moved away (e.g. the
 *  user clicked the More button).  Returns null when nothing valid is stored. */
export function rememberedComposerRange(input: HTMLElement): Range | null {
  const range = composerRange(input);
  return range ? range.cloneRange() : null;
}

function composerRange(input: HTMLElement): Range | null {
  const sel = window.getSelection();
  if (sel && sel.rangeCount > 0) {
    const live = sel.getRangeAt(0);
    if (input.contains(live.startContainer) && input.contains(live.endContainer)) return live;
  }
  if (lastComposerRange
    && input.contains(lastComposerRange.startContainer)
    && input.contains(lastComposerRange.endContainer)) {
    return lastComposerRange;
  }
  return null;
}

/**
 * Where a chip belongs in the composer.  All three kinds share the exact same
 * insertion pipeline (caret capture, separator, pruning, caret restore); only
 * this placement policy differs:
 * - "mode":    composer group #1 (replaces an existing mode chip)
 * - "command": composer group #2, after mode + command chips
 * - "caret":   at the user's caret (attachments / resources / skills / rules /
 *              sub-agents / connectors / library items)
 */
export type ChipPlacement = "mode" | "command" | "caret";

export interface ChipInsertOptions {
  /** Placement mode (required). */
  placement: ChipPlacement;
  /** For "command": chips that belong to the leading command group. */
  isLeadingChip?: (el: Element) => boolean;
  /** Selector(s) of the mutually exclusive chip(s) in the same group to
   *  remove first. Accepts several groups for independently exclusive families. */
  replaceSelector?: string | string[];
  /** Optional text inserted right after the chip and its separator. */
  trailingText?: string;
}

const INSERT_MARKER = "\uFEFF";

/** Resource chip families (`skill:` / `subagent:` / `rule:` / `connector:` /
 *  `doc:`).  Multiple items of the same family coexist; the only exclusion is
 *  selecting the exact same resource twice, matching attachments deduped by
 *  path. */
export const RESOURCE_CHIP_KINDS = ["skill", "subagent", "rule", "connector", "doc"] as const;

/** Selector for the exact resource chip already carrying `commandId`. */
export function resourceChipSelectorForCommand(commandId: string): string {
  const kind = commandId.split(":")[0];
  if (!(RESOURCE_CHIP_KINDS as readonly string[]).includes(kind)) return "";
  const escaped = commandId.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  return `.command-chip[data-command="${escaped}"]`;
}

/** Keeps only the last chip for each exact resource command id; different
 *  skills/sub-agents/rules/connectors/docs remain side by side. */
export function pruneResourceChips(input: HTMLElement): void {
  const seen = new Set<string>();
  const chips = Array.from(input.querySelectorAll<HTMLElement>(".command-chip[data-command]"));
  for (let i = chips.length - 1; i >= 0; i -= 1) {
    const id = chips[i].getAttribute("data-command") || "";
    const kind = id.split(":")[0];
    if (!(RESOURCE_CHIP_KINDS as readonly string[]).includes(kind)) continue;
    if (seen.has(id)) removeChipWithSeparator(chips[i]);
    else seen.add(id);
  }
}

/** Single source for the mutually exclusive session-mode chip group:
 *  current `command-chip` representation plus legacy `.mode-chip[data-mode]`
 *  drafts, converted during restore/repair. */
export const MODE_CHIP_SELECTOR = '.command-chip[data-session-mode], .mode-chip[data-mode]';

/** Keeps only the last chip of a mutually exclusive group (DOM order, i.e.
 *  the most recently inserted/restored one) and removes every earlier one
 *  together with its separator/sentinels.  Used by every restore/paste path
 *  that rebuilds chips in bulk outside the live insertion pipeline. */
export function pruneExclusiveChips(input: HTMLElement, selector = MODE_CHIP_SELECTOR): void {
  const chips = Array.from(input.querySelectorAll(selector));
  for (let i = 0; i < chips.length - 1; i += 1) removeChipWithSeparator(chips[i]);
}

/** Single insertion entry point for every chip kind. */
export function insertChips(
  input: HTMLElement,
  chips: HTMLElement[],
  options: ChipInsertOptions,
): void {
  if (chips.length === 0) return;
  // Mutual exclusion applies before placement: removing the previous chip first
  // keeps its caret/sentinel cells out of the insertion reference walk, and
  // works for every placement (mode, command, caret).
  if (options.replaceSelector) {
    const selectors = Array.isArray(options.replaceSelector) ? options.replaceSelector : [options.replaceSelector];
    for (const selector of selectors) {
      if (!selector) continue;
      input.querySelectorAll(selector).forEach((old) => removeChipWithSeparator(old));
    }
  }
  if (options.placement === "caret") {
    insertChipsAtCaret(input, chips);
    return;
  }

  const sel = window.getSelection();
  const range = composerRange(input);
  let marker: Text | null = null;
  if (range) {
    const probe = range.cloneRange();
    probe.collapse(true);
    marker = document.createTextNode(INSERT_MARKER);
    try {
      probe.insertNode(marker);
    } catch {
      marker = null;
    }
  }

  let ref: ChildNode | null;
  if (options.placement === "mode") {
    ref = input.firstChild;
  } else {
    ref = input.firstChild;
    while (ref) {
      if (ref.nodeType === Node.ELEMENT_NODE && options.isLeadingChip?.(ref as Element)) {
        ref = ref.nextSibling;
        continue;
      }
      if (ref.nodeType === Node.TEXT_NODE && (ref.textContent || "").replace(/\u200B/g, "").trim() === "") {
        ref = ref.nextSibling;
        continue;
      }
      break;
    }
  }

  const sep = document.createTextNode(" ");
  for (const chip of chips) input.insertBefore(chip, ref);
  input.insertBefore(sep, ref);
  let trailingNode: Text | null = null;
  if (options.trailingText) {
    trailingNode = document.createTextNode(options.trailingText);
    input.insertBefore(trailingNode, ref);
  }

  pruneChipSeparators(input);

  if (trailingNode) {
    if (marker?.isConnected) marker.remove();
    setCaret(trailingNode, trailingNode.textContent?.length || 0);
    rememberComposerCaret(input);
    return;
  }

  if (marker && marker.isConnected && input.contains(marker)) {
    const parent = marker.parentNode!;
    const index = Array.prototype.indexOf.call(parent.childNodes, marker);
    marker.remove();
    setCaret(parent, index);
  } else {
    setCaret(sep, sep.textContent?.length || 0);
  }
  rememberComposerCaret(input);
}

function setCaret(node: Node, offset: number): void {
  const sel = window.getSelection();
  if (!sel) return;
  const range = document.createRange();
  range.setStart(node, Math.min(offset, node.textContent?.length || 0));
  range.collapse(true);
  sel.removeAllRanges();
  sel.addRange(range);
}

/** Inserts chips at the live/remembered caret (used by "caret" placement). */
function insertChipsAtCaret(input: HTMLElement, chips: HTMLElement[]): void {
  const sel = window.getSelection();
  const inInput = sel && sel.rangeCount > 0 && input.contains(sel.getRangeAt(0).startContainer) && input.contains(sel.getRangeAt(0).endContainer);
  const range = composerRange(input);
  const frag = document.createDocumentFragment();
  for (const chip of chips) frag.appendChild(chip);
  frag.appendChild(document.createTextNode(" "));
  if (range) {
    if (inInput && !sel!.getRangeAt(0).collapsed) sel!.getRangeAt(0).deleteContents();
    range.insertNode(frag);
    range.collapse(false);
    if (sel) {
      sel.removeAllRanges();
      sel.addRange(range);
    }
    lastComposerRange = range.cloneRange();
  } else {
    input.appendChild(frag);
    const after = document.createRange();
    after.selectNodeContents(input);
    after.collapse(false);
    if (sel) {
      sel.removeAllRanges();
      sel.addRange(after);
    }
    lastComposerRange = after.cloneRange();
  }
  pruneChipSeparators(input);
}

/** Remove auto-inserted single-space separators that sit between two adjacent
 *  chips with no real user text between them.  The caret cells (ZWSP
 *  sentinels) remain, and the separator after the last chip stays so typing
 *  continues after the chip. */
export function pruneChipSeparators(input: HTMLElement): void {
  const CHIPS = ".command-chip, .mode-chip, [data-attach]";
  for (const chip of Array.from(input.querySelectorAll(CHIPS))) {
    let sep: Node | null = null;
    let node = chip.nextSibling;
    while (node) {
      if (node.nodeType === Node.TEXT_NODE) {
        const cleaned = (node.textContent || "").replace(/\u200B/g, "");
        if (cleaned === "") { node = node.nextSibling; continue; }
        if (cleaned === " ") { sep = sep ?? node; node = node.nextSibling; continue; }
        break;
      }
      if (node.nodeType === Node.ELEMENT_NODE) {
        if ((node as Element).matches(CHIPS) && sep) sep.parentNode?.removeChild(sep);
        break;
      }
      break;
    }
  }
}

/** Inserts a single chip using the shared unified placement pipeline. */
export function insertChip(
  input: HTMLElement,
  chip: HTMLElement,
  options: ChipInsertOptions,
): void {
  insertChips(input, [chip], options);
}

/**
 * Wires the chip's close affordance (× on hover) via event delegation on the
 * chip element itself — see the module doc for why the icon element cannot
 * carry the listener.  Also covers the <img class="chip-icon"> variant.
 */
export function wireChipClose(chip: HTMLElement, onClose: () => void): void {
  // Pressing the close icon must never let mousedown move the caret into the
  // non-editable chip (which would later collapse onto the previous chip).
  chip.addEventListener("mousedown", (e) => {
    if ((e.target as Element)?.closest?.(".chip-icon")) e.preventDefault();
  });
  chip.addEventListener("click", (e) => {
    if ((e.target as Element)?.closest?.(".chip-icon")) {
      e.stopPropagation();
      // Stop the browser's default click-to-caret placement: otherwise it
      // runs after our handler and drops the caret back onto the removed
      // chip's boundary (visually glued to the preceding chip).
      e.preventDefault();
      // Capture the caret context before the close path removes the chip:
      // clicking the non-editable chip normally leaves the selection on (or
      // inside) the chip itself, which then collapses onto the preceding chip
      // border once the element is gone.
      const input = chip.closest("#prompt-input") as HTMLElement | null;
      const { prevChip, nextVisible } = chipCaretNeighbors(chip);
      onClose();
      if (input) restoreComposerCaretAfterClose(input, prevChip, nextVisible);
    }
  });
}

/** Previous chip that directly touches `chip`, crossing only sentinel cells
 * and the single-space separator.  Any real prompt text between them means
 * the native caret belongs in that text, not after the older chip. */
function adjacentChipBefore(chip: Element): Element | null {
  let node: Node | null = chip.previousSibling;
  while (node) {
    if (node.nodeType === Node.TEXT_NODE) {
      const text = (node.textContent || "").split(CHIP_ZWSP).join("");
      if (text === "" || text === " ") {
        node = node.previousSibling;
        continue;
      }
      return null;
    }
    if (node.nodeType === Node.ELEMENT_NODE) {
      const el = node as Element;
      return el.matches(".mode-chip, .command-chip") ? el : null;
    }
    return null;
  }
  return null;
}

function nextVisibleSiblingAfter(chip: Element): Node | null {
  let node: Node | null = chip.nextSibling;
  while (node) {
    if (node.nodeType === Node.TEXT_NODE) {
      const text = (node.textContent || "").split(CHIP_ZWSP).join("");
      if (text.trim() === "") {
        node = node.nextSibling;
        continue;
      }
    }
    return node;
  }
  return null;
}

/** Snapshot the caret targets around a chip before it is removed. */
export function chipCaretNeighbors(chip: Element): { prevChip: Element | null; nextVisible: Node | null } {
  return { prevChip: adjacentChipBefore(chip), nextVisible: nextVisibleSiblingAfter(chip) };
}

/** After a chip is closed, keep the caret out of the preceding chip's edge:
 * place it after a real separator space following that chip.  With no
 * adjacent preceding chip, park it at the next surviving node (or the end). */
export function restoreComposerCaretAfterClose(
  input: HTMLElement,
  prevChip: Element | null,
  nextVisible: Node | null,
): void {
  input.focus();
  const sel = window.getSelection();
  if (!sel) return;
  const range = document.createRange();

  if (prevChip && input.contains(prevChip)) {
    let anchor: Node | null = prevChip.nextSibling;
    while (anchor && isZwsp(anchor)) anchor = anchor.nextSibling;
    if (anchor && anchor.nodeType === Node.TEXT_NODE) {
      const text = anchor.textContent || "";
      if (!text.startsWith(" ")) anchor.textContent = " " + text;
      range.setStart(anchor, 1);
    } else {
      const space = document.createTextNode(" ");
      if (anchor && anchor.parentNode) {
        anchor.parentNode.insertBefore(space, anchor);
      } else if (prevChip.parentNode) {
        prevChip.parentNode.insertBefore(space, prevChip.nextSibling);
      } else {
        return;
      }
      range.setStart(space, 1);
    }
  } else if (nextVisible && input.contains(nextVisible)) {
    if (nextVisible.nodeType === Node.TEXT_NODE) range.setStart(nextVisible, 0);
    else range.setStartBefore(nextVisible);
  } else {
    range.selectNodeContents(input);
    range.collapse(false);
  }

  range.collapse(true);
  sel.removeAllRanges();
  sel.addRange(range);
  rememberComposerCaret(input);
}

/* ── Chip builders ──────────────────────────────────────────────────────
 * One source for the inner markup and the element construction shared by
 * every chip kind (mode / command / attachment / restored chips and the
 * display-only badges in the chat transcript).  Callers keep ownership of
 * class names, data attributes and escaping; the icon/label skeleton and
 * the 12px chip-icon sizing live here and only here. */

/** Leading icon of a chip: a lucide glyph by name, or an `<img>` when the
 * icon is a data URI (attachment folder/terminal/file icons).  Empty string
 * when neither is given — a chip with no resolvable glyph renders label
 * only.  Label callers pre-escape their text. */
export function chipIconHtml(icon?: string, iconSrc?: string): string {
  if (iconSrc) return `<img src="${iconSrc}" class="chip-icon" style="width:12px;height:12px;margin:0 2px 0 0">`;
  if (!icon) return "";
  return lucideIcon(icon, "chip-icon", "width:12px;height:12px;");
}

/** Inner body shared by every chip: optional icon followed by the label
 * span.  `label` is interpolated verbatim — escape at the call site. */
export function chipBodyHtml(icon?: string, label = "", iconSrc?: string): string {
  return `${chipIconHtml(icon, iconSrc)}<span>${label}</span>`;
}

export interface ChipSpec {
  /** Chip class, e.g. "mode-chip" / "command-chip". */
  className: string;
  /** Optional icon (lucide name) and/or icon data-URI source. */
  icon?: string;
  iconSrc?: string;
  /** Label text interpolated verbatim — pre-escaped by the caller. */
  label: string;
  /** Extra attributes: `data-mode`, `data-command`, `data-path`, … */
  attrs?: Record<string, string>;
}

/** Builds one non-editable chip element (span, contentEditable=false) from
 * a spec.  The caller wires the close affordance (wireChipClose) and inserts
 * it through the single shared pipeline `insertChips(input, chips, options)`
 * with the placement policy ("mode" / "command" / "caret"). */
export function buildChip(spec: ChipSpec): HTMLElement {
  const chip = document.createElement("span");
  chip.contentEditable = "false";
  chip.className = spec.className;
  if (spec.attrs) {
    for (const [k, v] of Object.entries(spec.attrs)) chip.setAttribute(k, v);
  }
  chip.innerHTML = chipBodyHtml(spec.icon, spec.label, spec.iconSrc);
  return chip;
}

/** Returns the zero-width sentinel text node immediately before `chip`,
 * creating it (and the trailing one) if missing.  Its offset 0 is the
 * canonical "cell in front of the chip" caret position. */
export function chipLeadingSentinel(chip: Element): Text {
  ensureChipSentinels(chip);
  return chip.previousSibling as Text;
}

/** Guarantees the single-space separator after `chip` (inserts one only
 * when the next sibling is not already a separator) so the caret never
 * sits flush against the chip border. */
export function ensureChipSeparator(chip: Element): void {
  if (!isChipSeparator(chip.nextSibling)) chip.after(document.createTextNode(" "));
}

/** Zero-width space used as an atomic-node caret sentinel — the same
 *  technique Lexical/ProseMirror apply around non-editable inline nodes. */
export const CHIP_ZWSP = "\u200B";

function isZwsp(n: Node | null): boolean {
  return !!n && n.nodeType === Node.TEXT_NODE && n.textContent === CHIP_ZWSP;
}

/** Brackets `chip` with zero-width text sentinels on both sides.  Every
 * caret position adjacent to the chip then lives inside a real text node,
 * so Chromium never has to paint the degenerate element-boundary caret
 * flush on the chip border, and arrow navigation steps through natural
 * text cells instead of hopping over the chip.  Cheap to call repeatedly;
 * sentinels are stripped from serialization by getPlainText.  Never insert
 * a real space in front of a chip for caret placement — the sentinel cell
 * is the only "cell before the chip"; visible leading spaces would otherwise
 * be re-added by the caret guard after deletion, producing an undeletable
 * phantom cell at the composer's start. */
export function ensureChipSentinels(chip: Element): void {
  if (!isZwsp(chip.previousSibling)) {
    chip.before(document.createTextNode(CHIP_ZWSP));
  }
  if (!isZwsp(chip.nextSibling)) {
    chip.after(document.createTextNode(CHIP_ZWSP));
  }
}
