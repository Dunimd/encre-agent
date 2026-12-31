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
 * File features: icons, attachment chips and composer restoration.
 *
 * Resolves the seti/codicon glyph for a file or folder path, encodes/decodes
 * inline attachment placeholders (`<attach n="..."/>`) and renders them as
 * chips, and rebuilds the composer (with its attachment chips at their inline
 * positions) after a message edit or rollback. The placeholder regex and name
 * helpers are shared with the chat renderers.
 */

import { insertChips, wireChipClose, chipIconHtml, buildChip, removeChipWithSeparator, pruneChipSeparators } from "../ui/chip.js";
import { terminalIconDataUri } from "../ui/icons.js";
import { dropHintHtml } from "../ui/primitives.js";
import { finishDragVisual } from "../ui/drag.js";
import { safeCreateIcons } from "../core/ui_boundary.js";
import {
  SETI_DEFAULT_ICON,
  SETI_FILE_EXTS,
  SETI_FILE_NAMES,
  SETI_FOLDER_GLYPHS,
  SETI_ICONS,
  SETI_LIGHT_FILE_EXTS,
  SETI_LIGHT_FILE_NAMES,
  SETI_PATHS,
} from "./seti_icons.js";

/**
 * File & attachment handling for the composer.
 *
 * Owns the composer's attachment surface: drag-and-drop, paste and file/folder
 * pickers feed into `AttachmentMeta` records stored in app state. Every file
 * or image brought in from outside the session (or the active workspace) is
 * first staged under `<session files dir>/tmp/`, and the attachment carries
 * that session-owned path. Attachments are rendered as read-only "chips"
 * inserted at the caret or appended to the input, and kept in sync with state
 * via a subscription.
 */

import { AttachmentMeta } from "../core/types.js";
import { addAttachments, clearAttachments, removeAttachment, getState, subscribe, attachmentPathKey } from "../core/state.js";
import { send } from "../core/ws.js";
import { t } from "./i18n.js";

const MAX_SINGLE_SIZE = 10 * 1024 * 1024;
const BATCH_SIZE = 5;

/** Shared directory-listing data layer used by both the file explorer sidebar
 *  and the workspace attachment browser: one IPC entry point, one sort order,
 *  and in-flight deduplication so both surfaces asking for the same folder at
 *  the same time share a single round trip. */
const _dirInflight = new Map<string, Promise<DirEntry[]>>();

/** Sorts directory entries the way every explorer surface expects: folders
 *  first, then case-aware name order (the same comparator the sidebar tree
 *  has always used). */
export function sortDirectoryEntries(entries: DirEntry[]): DirEntry[] {
  return entries
    .filter((e) => !!e?.name)
    .sort((a, b) => {
      if (a.isDirectory !== b.isDirectory) return a.isDirectory ? -1 : 1;
      return a.name.localeCompare(b.name);
    });
}

/** Fetches and sorts one directory through the shared `listDirectory` IPC. */
export async function fetchDirectoryEntries(dirPath: string): Promise<DirEntry[]> {
  if (!dirPath) return [];
  const api = window.electronAPI;
  if (!api?.listDirectory) return [];
  const key = dirPath.toLowerCase();
  const pending = _dirInflight.get(key);
  if (pending) return pending;
  const request = api.listDirectory(dirPath)
    .then((entries) => sortDirectoryEntries(Array.isArray(entries) ? entries : []))
    .catch(() => [])
    .finally(() => { _dirInflight.delete(key); });
  _dirInflight.set(key, request);
  return request;
}

// ── Inline attachment placeholder grammar ────────────────────────────────
// A chip inside the composer serializes to `<attach n="name" />` at its
// exact position in the text.  The same grammar is used by the message
// bubble renderer (chip back at its inline position) and by the rollback
// editor (chip rebuilt where the placeholder sits), so a chip added mid
// sentence stays mid sentence through the whole round trip.

/** Matches an inline `<attach n="..." />` placeholder (the `c` count form
 *  emitted for attachment-only submits is tolerated for compatibility). */
export const ATTACH_PLACEHOLDER_RE = /<attach\s+n="([^"]*)"(?:\s+c="\d+")?\s*\/>/g;

/** Encodes a file name into the placeholder attribute value. */
export function encodeAttachName(name: string): string {
  return name.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
}

/** Decodes the placeholder attribute value back into the file name. */
export function decodeAttachName(raw: string): string {
  return raw.replace(/&quot;/g, '"').replace(/&amp;/g, "&");
}

/** Builds the inline placeholder for a chip at its current text position. */
export function attachPlaceholder(name: string): string {
  return `<attach n="${encodeAttachName(name)}" />`;
}

function readBatch<T, R>(items: T[], fn: (item: T) => Promise<R>, size: number): Promise<R[]> {
  const results: R[] = [];
  const run = async (): Promise<R[]> => {
    for (let i = 0; i < items.length; i += size) {
      const batch = items.slice(i, i + size);
      results.push(...await Promise.all(batch.map(fn)));
    }
    return results;
  };
  return run();
}

// ── Session attachment staging ───────────────────────────────────────────

/** Comparable form of a filesystem path (forward slashes, no trailing slash,
 *  case-folded like `attachmentPathKey`). */
function comparePath(p: string): string {
  return (p || "").replace(/\\/g, "/").replace(/\/+/g, "/").replace(/\/+$/, "").toLowerCase();
}

/** True when `child` is `parent` itself or lives beneath it. */
function pathWithin(child: string, parent: string): boolean {
  const c = comparePath(child);
  const p = comparePath(parent);
  return !!c && !!p && (c === p || c.startsWith(p + "/"));
}

/** `<filesDir>/tmp` using the same separator style as the session files dir. */
function sessionTmpDir(filesDir: string): string {
  const sep = filesDir.includes("\\") ? "\\" : "/";
  return filesDir.replace(/[\\/]+$/, "") + sep + "tmp";
}

let _sessionFilesDirWait: { sid: string; promise: Promise<string> } | null = null;

/** Resolves the active session's files dir, requesting it from the backend
 *  when it has not arrived yet (new sessions carry it in session_ready, and
 *  `get_session_files_dir` covers races for older backends). */
export async function ensureSessionFilesDir(): Promise<string> {
  const st = getState();
  const sid = st.sessionId || "";
  if (!sid) return "";
  const cached = st.sessionFilesDirs[sid];
  if (cached) return cached;
  if (_sessionFilesDirWait && _sessionFilesDirWait.sid === sid) return _sessionFilesDirWait.promise;
  const promise = new Promise<string>((resolve) => {
    let settled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let unsub: (() => void) | null = null;
    const finish = (dir: string): void => {
      if (settled) return;
      settled = true;
      unsub?.();
      if (timer) clearTimeout(timer);
      resolve(dir || "");
    };
    unsub = subscribe(() => {
      const dir = getState().sessionFilesDirs[sid];
      if (dir) finish(dir);
    }, ["sessionFilesDirs", "sessionId"]);
    timer = setTimeout(() => finish(getState().sessionFilesDirs[sid] || ""), 3000);
    send({ type: "get_session_files_dir", session_id: sid } as any);
  }).finally(() => {
    if (_sessionFilesDirWait?.sid === sid) _sessionFilesDirWait = null;
  });
  _sessionFilesDirWait = { sid, promise };
  return promise;
}

/** Builds an AttachmentMeta from a staged/read record. */
function attachmentFromRecord(record: {
  name?: string; path?: string; content?: string; mime_type?: string; size?: number; is_binary?: boolean;
}): AttachmentMeta | null {
  if (!record?.path) return null;
  return {
    name: record.name || baseNameOf(record.path),
    path: record.path,
    content: record.content ?? "",
    mime_type: record.mime_type || "",
    size: record.size ?? 0,
    is_binary: !!record.is_binary,
  };
}

export interface PreparedAttachment {
  attachment: AttachmentMeta | null;
  reason?: "too_large" | "failed";
}

/**
 * Canonical single-path attach entry. Folders become directory attachments;
 * files already inside the session files dir or active workspace attach in
 * place; every other file/image is copied into `<session files dir>/tmp/`
 * first and the attachment points at that staged copy.
 */
export async function prepareFileAttachment(sourcePath: string): Promise<PreparedAttachment> {
  const api = window.electronAPI;
  if (!api || !sourcePath) return { attachment: null, reason: "failed" };
  const stat = await api.statFile(sourcePath);
  if (!stat) return { attachment: null, reason: "failed" };
  if (stat.isDirectory) {
    const dir = await api.readDirectory(sourcePath);
    if (!dir) return { attachment: null, reason: "failed" };
    return {
      attachment: { name: dir.name, path: dir.path, content: "", mime_type: "text/x-directory", size: 0, is_binary: false },
    };
  }
  if (stat.size > MAX_SINGLE_SIZE) return { attachment: null, reason: "too_large" };
  const st = getState();
  const filesDir = await ensureSessionFilesDir();
  const inPlace = (!!filesDir && pathWithin(sourcePath, filesDir))
    || (!!st.activeWorkspace && pathWithin(sourcePath, st.activeWorkspace));
  if (inPlace || !filesDir) {
    const result = await api.readFile(sourcePath);
    if (!result) return { attachment: null, reason: "failed" };
    return {
      attachment: attachmentFromRecord({ ...result, path: sourcePath, name: baseNameOf(sourcePath) }),
    };
  }
  const staged = await api.stageAttachment({ dir: sessionTmpDir(filesDir), sourcePath });
  if (!staged?.ok) return { attachment: null, reason: "failed" };
  return { attachment: attachmentFromRecord(staged) };
}

/** Prepares and registers a list of paths; returns the attachments that were
 *  actually added (duplicates already in state are skipped). */
export async function attachFilePaths(paths: string[]): Promise<{ attached: AttachmentMeta[]; tooLarge: boolean; failed: boolean }> {
  if (!paths.length) return { attached: [], tooLarge: false, failed: false };
  const prepared = await readBatch(paths, (p) => prepareFileAttachment(p), BATCH_SIZE);
  const atts = prepared.map((p) => p.attachment).filter((a): a is AttachmentMeta => !!a);
  const attached = atts.length > 0 ? addAttachments(atts) : [];
  return {
    attached,
    tooLarge: prepared.some((p) => p.reason === "too_large"),
    failed: prepared.some((p) => p.reason === "failed"),
  };
}

/** Stages inline text (editor buffer) into the session tmp dir and registers it. */
export async function attachTextContent(name: string, content: string, mimeType = "text/plain"): Promise<AttachmentMeta | null> {
  const api = window.electronAPI;
  const filesDir = await ensureSessionFilesDir();
  if (!api || !filesDir) return null;
  const staged = await api.stageAttachment({ dir: sessionTmpDir(filesDir), textContent: content, name });
  if (!staged?.ok) return null;
  const att = attachmentFromRecord({ ...staged, mime_type: staged.mime_type || mimeType });
  if (!att) return null;
  return addAttachments([att])[0] || null;
}

// ── File icon resolution ─────────────────────────────────────────────
// Icons are the Seti set that ships with Visual Studio Code (its default
// file icon theme), pre-flattened to SVG paths in `seti_icons.ts`.  Lookup
// mirrors VS Code exactly: exact file name first, then progressively longer
// dotted suffixes (`file.tar.gz` → `tar.gz` → `gz` → generic file).  Only the
// glyph colour differs per mode, so one data URI per glyph+colour is cached.
//
// The Microsoft 365 types (Word / Excel / PowerPoint / OneNote / Outlook /
// Access / Visio / Project / Publisher) resolve through the same id lookup but
// paint the official full-colour app tiles kept as plain SVG files in
// `assets/file-icons/`: the Seti font has no PowerPoint glyph at all, so those
// files used to fall back to the generic page and read as "unknown file".

/** Folder holding the Microsoft 365 app tiles (plain SVG files). */
const OFFICE_ICON_BASE = "assets/file-icons";

/** Office icon id → asset file stem inside `OFFICE_ICON_BASE`. */
const OFFICE_ICON_FILES: Record<string, string> = {
  _office_word: "word",
  _office_excel: "excel",
  _office_powerpoint: "powerpoint",
  _office_onenote: "onenote",
  _office_outlook: "outlook",
  _office_access: "access",
  _office_visio: "visio",
  _office_project: "project",
  // Microsoft ships no Publisher app tile any more; the generic Office mark
  // is the only modern artwork available for `.pub`.
  _office_publisher: "office",
};

/** Basename of a path, tolerating both separators. */
function baseNameOf(name: string): string {
  return name.split(/[/\\]/).pop() ?? name;
}

/** True while the app paints on its light palette. */
function lightSurface(): boolean {
  return document.documentElement.getAttribute("data-theme") === "light";
}

/** Resolves the Seti icon id for a file name (see makeSetiLookup). */
function setiIconId(name: string, light: boolean): string {
  const base = baseNameOf(name).toLowerCase();
  const nameHit = (light ? SETI_LIGHT_FILE_NAMES[base] : undefined) ?? SETI_FILE_NAMES[base];
  if (nameHit) return nameHit;
  let dot = base.lastIndexOf(".");
  while (dot >= 0) {
    const ext = base.slice(dot + 1);
    const extHit = (light ? SETI_LIGHT_FILE_EXTS[ext] : undefined) ?? SETI_FILE_EXTS[ext];
    if (extHit) return extHit;
    // A leading dot (`.coverage`, `.env`) is not a separator: looking up a
    // dot before index 0 clamps to 0 and would loop on the same dot forever.
    if (dot === 0) break;
    dot = base.lastIndexOf(".", dot - 1);
  }
  return SETI_DEFAULT_ICON;
}

/** Encodes SVG markup into a data URI, escaping only what breaks HTML/URLs. */
function svgDataUri(svg: string): string {
  return "data:image/svg+xml," + svg
    .replace(/%/g, "%25")
    .replace(/#/g, "%23")
    .replace(/</g, "%3C")
    .replace(/>/g, "%3E")
    .replace(/"/g, "%22")
    .replace(/\s+/g, " ");
}

const iconUriCache = new Map<string, string>();

/** Builds (and memoises) the data URI for one glyph painted in one colour. */
function glyphUri(glyphKey: string, color: string): string {
  const cacheKey = `${glyphKey}|${color}`;
  const cached = iconUriCache.get(cacheKey);
  if (cached !== undefined) return cached;
  const d = SETI_PATHS[glyphKey] ?? "";
  // Font glyphs are laid out with Y pointing up; SVG points it down.  The
  // group flips the outline back so the ink lands inside the viewBox instead
  // of being drawn entirely outside it (which renders as a blank icon).
  // The window is tighter than the em box (1000 units) so a 14px <img> shows
  // the glyph at roughly the size VS Code paints it at 150% of a 13px line.
  const uri = svgDataUri(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="60 -940 880 880"><g transform="scale(1,-1)"><path fill="${color}" d="${d}"/></g></svg>`,
  );
  iconUriCache.set(cacheKey, uri);
  return uri;
}

/**
 * Returns the Microsoft 365 app tile for one Office icon id, or "" when the id
 * is not an Office type.  The tiles are real SVG files in
 * `assets/file-icons/`, so nothing is rebuilt at runtime.
 */
function officeIconUri(iconId: string): string {
  const stem = OFFICE_ICON_FILES[iconId];
  return stem ? `${OFFICE_ICON_BASE}/${stem}.svg` : "";
}

/** Returns the Seti file icon (SVG data URI) for `name`. */
export function getFileIcon(name: string): string {
  const light = lightSurface();
  const id = setiIconId(name, light);
  // Microsoft 365 types carry complete colour artwork rather than one
  // recolourable outline; they are keyed by the very same icon id.
  const office = officeIconUri(id);
  if (office) return office;
  const icon = SETI_ICONS[id] ?? SETI_ICONS[SETI_DEFAULT_ICON];
  if (!icon) return "";
  return glyphUri(icon.g, light ? icon.light : icon.dark);
}

/** Returns the VS Code folder icon (codicon glyph) for a directory.  The
 *  Seti theme defines no folder glyphs, so VS Code falls back to these. */
export function getFolderIcon(_name: string, open?: boolean): string {
  const glyph = SETI_FOLDER_GLYPHS[open ? "folder-open" : "folder"];
  if (!glyph) return "";
  return glyphUri(glyph, lightSurface() ? "#3b3b3b" : "#cccccc");
}

/** Manages composer attachments (drag/drop, paste, picker) and their chips. */
export class Files {
  private input: HTMLElement;

  /**
   * Constructor: wires drag/drop/paste listeners and a state subscription.
   *
   * @param input - The content-editable composer element that hosts chips.
   */
  constructor(input: HTMLElement) {
    this.input = input;

    // Drag routing lives on the document in the capture phase: the composer is
    // a contenteditable nested inside several positioned layers, so a
    // decorative child (placeholder, chip, toolbar icon) can become the event
    // target and swallow the drop.  Capture-phase routing guarantees the
    // composer sees every drag that lands on it, whatever the exact target.
    document.addEventListener("dragover", this.onDragOver, true);
    document.addEventListener("dragleave", this.onDragLeave, true);
    document.addEventListener("drop", this.onDrop, true);

    this.input.addEventListener("paste", async (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (items) {
        const pasteFiles: File[] = [];
        for (const item of items) {
          if (item.kind === "file") {
            const file = item.getAsFile();
            if (file) pasteFiles.push(file);
          }
        }
        if (pasteFiles.length > 0) {
          e.preventDefault();
          await this.readDroppedFiles(pasteFiles);
        }
      }
    });

    subscribe(() => {
      const attachments = getState().attachments;
      const existingPaths = new Set<string>();
      let changed = false;
      this.input.querySelectorAll('[data-attach]').forEach(el => {
        const path = el.getAttribute('data-path');
        if (path) {
          const key = attachmentPathKey(path);
          if (attachments.some(a => attachmentPathKey(a.path) === key) && !existingPaths.has(key)) {
            existingPaths.add(key);
          } else {
            removeChipWithSeparator(el);
            changed = true;
          }
        }
      });
      const toAdd: AttachmentMeta[] = [];
      for (const a of attachments) {
        const key = attachmentPathKey(a.path || "");
        if (key && existingPaths.has(key)) continue;
        if (key) existingPaths.add(key);
        toAdd.push(a);
      }
      if (toAdd.length > 0) {
        const frag = document.createDocumentFragment();
        for (const a of toAdd) {
          frag.appendChild(this.makeChip(a));
        }
        this.input.appendChild(frag);
        this.input.appendChild(document.createTextNode(""));
        changed = true;
        if ((window as any).lucide) {
          (window as any).lucide.createIcons({ nodes: [this.input] });
        }
      }
      // Visibility of the composer placeholder is derived from the content,
      // never tracked per mutation: the same call hides it when a chip lands
      // and brings it back when the last chip is removed.  Hiding it only on
      // insert left it gone forever after a chip delete.
      (window as any).__app?.updatePlaceholder?.();
      if (changed) {
        pruneChipSeparators(this.input);
        (window as any).__app?.persistComposerDraft?.();
      }
    }, ["attachments"]);
  }

  /** True when a drag event lands anywhere inside the composer (the input or
   *  its wrapper).  The dock row above it keeps its own reorder drop surface,
   *  so anything inside `#dock-root` is excluded. */
  private isComposerTarget(node: EventTarget | null): boolean {
    const el = node as HTMLElement | null;
    if (!el || typeof el.closest !== "function") return false;
    if (el.closest("#dock-root")) return false;
    return el.closest("#prompt-input, .input-wrapper") !== null;
  }

  /** The whole composer box (text row + toolbar), which is the visual drop
   *  surface.  Falls back to the input when the wrapper is absent. */
  private composerBox(): HTMLElement {
    return (this.input.closest(".input-wrapper") as HTMLElement | null) ?? this.input;
  }

  /** True for a drag coming from outside the app (OS files/folders).  The
   *  explorer's own drags carry `application/x-encre-path` and are excluded so
   *  they keep their move semantics and never raise the window drop hint. */
  private isExternalFileDrag(dt: DataTransfer | null): boolean {
    if (!dt) return false;
    const types = Array.from(dt.types ?? []);
    if (types.includes("application/x-encre-path")) return false;
    return types.includes("Files");
  }

  /** In-box drop hint: painted inside the composer itself while the pointer
   *  hovers it, so the instruction appears exactly where the files will land.
   *  The composer is the ONLY file drop surface — nothing is shown or accepted
   *  when an OS drag hovers the transcript/content area. */
  private composerHint(): HTMLElement {
    const box = this.composerBox();
    let el = box.querySelector<HTMLElement>(".composer-drop-inline");
    if (el) return el;
    el = document.createElement("div");
    el.className = "composer-drop-inline";
    el.innerHTML = dropHintHtml({
      variant: "files",
      title: t("files.dropHint"),
      subtitle: t("files.dropHintSub"),
      extra: "ea-drop-hint--compact",
    });
    safeCreateIcons(el);
    box.appendChild(el);
    return el;
  }

  private onDragOver = (e: DragEvent): void => {
    // Only the composer accepts file drops; the content area never reacts.
    if (this.isExternalFileDrag(e.dataTransfer)) {
      e.preventDefault();
      const inComposer = this.isComposerTarget(e.target);
      if (e.dataTransfer) e.dataTransfer.dropEffect = inComposer ? "copy" : "none";
      if (inComposer) {
        this.composerHint();
        this.composerBox().classList.add("drop-target");
      } else {
        this.composerBox().classList.remove("drop-target");
      }
      return;
    }
    if (!this.isComposerTarget(e.target)) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    this.composerHint();
    this.composerBox().classList.add("drop-target");
  };

  private onDragLeave = (e: DragEvent): void => {
    const related = e.relatedTarget as Node | null;
    if (related && this.isComposerTarget(related)) return;
    this.composerBox().classList.remove("drop-target");
  };

  private onDrop = async (e: DragEvent): Promise<void> => {
    const dt = e.dataTransfer;
    if (this.isExternalFileDrag(dt)) {
      e.preventDefault();
      this.composerBox().classList.remove("drop-target");
      // Only a drop on the composer attaches files; drops on the content
      // area are swallowed (no navigation, no attachment).
      if (!this.isComposerTarget(e.target)) return;
      if (dt && dt.files.length > 0) await this.readDroppedFiles(dt.files);
      return;
    }
    if (!this.isComposerTarget(e.target)) return;
    e.preventDefault();
    finishDragVisual(null);
    this.composerBox().classList.remove("drop-target");
    if (!dt) return;
    // File-tree entries drag a plain absolute path; attach it directly
    // instead of relying on the OS File object.
    const treePath = dt.getData("application/x-encre-path");
    if (treePath) {
      const paths = treePath.split("\n").map((p) => p.trim()).filter(Boolean);
      if (paths.length > 0) {
        await this.readPaths(paths);
        return;
      }
    }
    const files = dt.files;
    if (files && files.length > 0) {
      await this.readDroppedFiles(files);
    }
  };

  /** Opens the native attachment picker immediately and attaches whatever the
   *  OS returns — files or directories — through the shared readPaths flow. */
  async promptForAttachments(): Promise<void> {
    if (!window.electronAPI) return;
    const paths = await window.electronAPI.pickAttachments();
    if (paths.length === 0) return;
    await this.readPaths(paths);
  }

  /**
   * Attaches one absolute path picked from the workspace attachment browser.
   *
   * Directories are attached as directory attachments; files go through the
   * same shared `attachFilePaths` flow (size guard, session tmp staging).
   * Returns ``"too_large"`` when the file exceeds ``MAX_SINGLE_SIZE`` so the
   * caller can surface feedback instead of failing silently.
   */
  async attachWorkspacePath(targetPath: string): Promise<"attached" | "too_large" | "failed"> {
    if (!window.electronAPI || !targetPath) return "failed";
    const { attached, tooLarge, failed } = await attachFilePaths([targetPath]);
    if (tooLarge) return "too_large";
    if (failed) return "failed";
    if (attached.length > 0) this.batchInsertChips(attached);
    return "attached";
  }

  /** Reads dropped File objects.  OS folders surface as zero-byte `File`
   *  entries, so every entry is first resolved to its absolute path and then
   *  routed through `readPaths`, which can tell a folder from a file. */
  private async readDroppedFiles(files: FileList | File[]): Promise<void> {
    const api = window.electronAPI;
    const resolved: string[] = [];
    const fallback: File[] = [];
    for (const file of Array.from(files)) {
      // The sandboxed renderer does not populate `File.path`; the preload
      // bridge resolves the absolute path through Electron's webUtils so the
      // attachment keeps a stable, deduplicable identity.
      const filePath = api?.getPathForFile?.(file) || ((file as any).path as string | undefined) || "";
      if (filePath) resolved.push(filePath);
      else fallback.push(file);
    }
    if (resolved.length > 0) await this.readPaths(resolved);
    if (fallback.length === 0) return;
    const attachments = await readBatch(
      fallback,
      (file) => this.stageDroppedFile(file),
      BATCH_SIZE,
    );
    const valid = attachments.filter((a): a is AttachmentMeta => a !== null);
    if (valid.length === 0) return;
    const attached = addAttachments(valid);
    if (attached.length > 0) this.batchInsertChips(attached);
  }

  /** Stages a path-less dropped/pasted File (clipboard image) into the session
   *  tmp dir and builds its attachment record. */
  private async stageDroppedFile(file: File): Promise<AttachmentMeta | null> {
    const api = window.electronAPI;
    if (!api || file.size > MAX_SINGLE_SIZE) return null;
    const filesDir = await ensureSessionFilesDir();
    if (!filesDir) return null;
    const dataBase64 = await this.fileToBase64(file);
    const staged = await api.stageAttachment({
      dir: sessionTmpDir(filesDir),
      dataBase64,
      name: file.name || "attachment",
    });
    if (!staged?.ok) return null;
    return attachmentFromRecord({ ...staged, mime_type: staged.mime_type || file.type || "" });
  }

  /** Reads files and folders from absolute paths via the Electron bridge. */
  private async readPaths(paths: string[]): Promise<void> {
    const { attached } = await attachFilePaths(paths);
    if (attached.length > 0) this.batchInsertChips(attached);
  }

  private fileToBase64(file: File): Promise<string> {
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = reader.result as string;
        const base64 = result.split(",")[1] || result;
        resolve(base64);
      };
      reader.readAsDataURL(file);
    });
  }

  private batchInsertChips(attachments: AttachmentMeta[]): void {
    try {
      const fragChips = attachments.map((a) => this.makeChip(a));
      // Inserts at the caret (or appends) with a trailing separator space so
      // the caret stays off the chip border — see ui/chip.ts.
      insertChips(this.input, fragChips, { placement: "caret" });
      if ((window as any).lucide) {
        (window as any).lucide.createIcons({ nodes: [this.input] });
      }
      (window as any).__app?.persistComposerDraft?.();
    } catch (e) {
      console.error("[Files] batchInsertChips error:", e);
    }
  }

  /** Builds a read-only attachment chip element and wires its remove button. */
  private makeChip(att: AttachmentMeta): HTMLSpanElement {
    return buildAttachChip(att);
  }
}

/** Builds a read-only attachment chip element (composer + bubble + rollback
 *  editor all render the same visual).  Wires the remove button, which is
 *  inert outside the composer because `removeAttachment` finds nothing. */
export function buildAttachChip(att: AttachmentMeta): HTMLSpanElement {
  const chip = document.createElement("span");
  chip.contentEditable = "false";
  chip.className = "mode-chip";
  chip.setAttribute("data-attach", "true");
  chip.setAttribute("data-path", att.path);
  chip.setAttribute("data-name", att.name);
  chip.title = att.name;
  const isDir = att.mime_type === "text/x-directory";
  const isTerminal = att.mime_type === "text/x-terminal";
  const label = att.name;
  const icon = isDir
    ? getFolderIcon(att.name)
    : isTerminal
      ? terminalIconDataUri()
      : getFileIcon(att.name);
  // Folder and file chips carry their glyph and name only: a "folder" word or
  // a byte size next to the name is noise.  Terminal chips keep their captured
  // line count, which is the one thing the name cannot convey.
  const summary = isTerminal ? t("files.lineSummary", { count: att.size }) : "";
  const iconHtml = icon
    ? chipIconHtml(undefined, icon)
    : chipIconHtml("paperclip");
  const summaryHtml = summary ? `<span class="mode-card-summary">${summary}</span>` : "";
  chip.innerHTML = `${iconHtml}<span class="mode-card-label">${label}</span>${summaryHtml}`;

  // Close affordance via shared delegation (lucide swaps <i class="chip-icon">
  // for an <svg>, killing listeners bound to the icon element).  Also covers
  // the <img class="chip-icon"> variant via closest().
  wireChipClose(chip, () => removeAttachment(att.path));

  return chip;
}

/**
 * Rebuilds composer content for the rollback editor: plain text goes back as
 * text nodes and every inline `<attach ... />` placeholder is replaced by a
 * real chip at that exact position.  Terminal chips have no path-backed
 * attachment to rebuild from, so they are restored as literal text.
 * Rebuilt attachments are also pushed back into app state (the Files
 * subscription sees their chips already in the DOM and skips them).
 */
export function restoreComposerWithChips(
  input: HTMLElement,
  text: string,
  refs: { name: string; size: number; icon: string; path?: string; mime_type?: string }[] | undefined,
): void {
  input.textContent = "";
  const frag = document.createDocumentFragment();
  const atts: AttachmentMeta[] = [];
  const restoredPaths = new Set<string>();
  const consumed = new Set<number>();
  let last = 0;
  const chipRe = /<attach\s+n="([^"]*)"(?:\s+c="\d+")?\s*\/>|<command>([^<]+)<\/command>/g;
  let m: RegExpExecArray | null;
  while ((m = chipRe.exec(text)) !== null) {
    if (m.index > last) frag.appendChild(document.createTextNode(text.slice(last, m.index)));
    if (m[2]) {
      // Command/resource chip: rebuild at the exact inline position it was
      // sent from, using the same catalog/resource resolver as the composer.
      const id = m[2];
      const app = (window as any).__app;
      const cmd = app?.resolveCommandChipMeta?.(id);
      const chip = buildChip({
        className: "command-chip",
        attrs: { "data-command": id },
        icon: cmd?.icon || "wand-2",
        label: cmd?.title || id,
      });
      wireChipClose(chip, () => app?.deactivateCommandChip?.(chip));
      frag.appendChild(chip);
      frag.appendChild(document.createTextNode(" "));
    } else {
      const name = decodeAttachName(m[1]);
      const idx = refs ? refs.findIndex((r, i) => !consumed.has(i) && r.name === name) : -1;
      const ref = idx >= 0 ? refs![idx] : undefined;
      if (ref && ref.path && ref.mime_type !== "text/x-terminal") {
        consumed.add(idx);
        const pathKey = attachmentPathKey(ref.path);
        // Duplicate placeholder for the same path: one chip is enough.
        if (!restoredPaths.has(pathKey)) {
          restoredPaths.add(pathKey);
          const att: AttachmentMeta = {
            name: ref.name,
            path: ref.path,
            content: "",
            mime_type: ref.mime_type || "",
            size: ref.size,
            is_binary: false,
          };
          atts.push(att);
          frag.appendChild(buildAttachChip(att));
        }
      } else {
        // No restorable reference (terminal chip or refs unavailable): keep
        // the placeholder as literal text so nothing disappears.
        frag.appendChild(document.createTextNode(m[0]));
      }
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
  input.appendChild(frag);
  // Replace, never append: stale chips from an earlier rollback must not
  // survive into the restored composer, or the next text-only send would
  // silently carry the stale attachment again.
  clearAttachments();
  if (atts.length > 0) addAttachments(atts);
  // Restored prompt-bearing command chips must resync the backend slot.
  (window as any).__app?.syncActiveCommands?.();
}
