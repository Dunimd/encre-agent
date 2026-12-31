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
 * What data *does* exist right now — served by core over the WebSocket.
 *
 * The pages never read data directly; they ask a {@link DataProvider}, and
 * this implementation asks the **core server** through the unified protocol
 * (`datacenter_survey` / `datacenter_module` / `datacenter_session` client
 * messages, answered by the `DataCenterHandlers` domain). All scanning and
 * statistics live in `core/encre/server/datacenter.py`: the renderer only
 * formats what core reports, and never touches the filesystem itself.
 *
 * Each request is a fire-and-forget `send` whose reply arrives as the
 * `encre-datacenter-*` DOM signal (dispatched by `stream.ts`); the pending
 * promise resolves on the first matching reply or after a timeout. Until
 * `load()` resolves the getters return zeros — the page mounts immediately
 * and repaints once the survey lands. If core is unreachable (backend still
 * booting, dev-server preview) the page stays at zero rather than inventing
 * numbers.
 */

import { send } from "../../core/ws.js";
import type { ClientMessage } from "../../core/types.js";
import { CATEGORIES } from "./registry.js";
import type {
  CategoryCount,
  DataProvider,
  ModuleRows,
  ModuleStat,
  Row,
  SessionTracePayload,
  SurveyPayload,
} from "./types.js";

/** How long one request may stay unanswered before the page shows its
 *  failure state. Generous: the survey walks the whole data root. */
const REQUEST_TIMEOUT_MS = 30_000;

/**
 * Send one client message and await its reply signal.
 *
 * The renderer's unified transport is fire-and-forget: the reply comes back
 * as a `stream.ts`-dispatched DOM signal. This bridge adds the correlation
 * the transport deliberately omits — *matches* decides which signal frame
 * resolves the caller — and a timeout so a dead socket degrades to the same
 * "core unreachable" path as a failed fetch did.
 *
 * @param msg The client message to send.
 * @param signal The DOM event name the reply is dispatched under.
 * @param matches Predicate selecting the reply for this caller.
 * @returns The reply event, or `null` on timeout.
 */
function requestFrame<T>(
  msg: ClientMessage,
  signal: string,
  matches: (detail: unknown) => boolean,
): Promise<T | null> {
  return new Promise<T | null>((resolve) => {
    let settled = false;
    const finish = (value: T | null): void => {
      if (settled) return;
      settled = true;
      window.removeEventListener(signal, onSignal as EventListener);
      clearTimeout(timer);
      resolve(value);
    };
    const onSignal = (ev: Event): void => {
      const detail = (ev as CustomEvent).detail;
      if (matches(detail)) finish(detail as T);
    };
    const timer = setTimeout(() => finish(null), REQUEST_TIMEOUT_MS);
    window.addEventListener(signal, onSignal as EventListener);
    void send(msg);
  });
}

export class CoreProvider implements DataProvider {
  private filesByCategory = new Map<string, number>();
  private bytesByCategory = new Map<string, number>();
  private filesByModule = new Map<string, number>();
  private bytesByModule = new Map<string, number>();
  /** Root reported by core; empty until the first successful survey. */
  root = "";

  async load(): Promise<boolean> {
    const reply = await requestFrame<{ survey: SurveyPayload | null; error: string }>(
      { type: "datacenter_survey" } as ClientMessage,
      "encre-datacenter-survey",
      () => true,
    );
    if (!reply || !reply.survey) return false;
    this.apply(reply.survey);
    return true;
  }

  private apply(data: SurveyPayload): void {
    this.root = data.root || "";
    this.filesByCategory.clear();
    this.bytesByCategory.clear();
    this.filesByModule.clear();
    this.bytesByModule.clear();
    for (const cat of data.categories || []) {
      this.filesByCategory.set(cat.id, cat.files);
      this.bytesByCategory.set(cat.id, cat.bytes);
      for (const m of cat.modules || []) {
        this.filesByModule.set(m.id, m.files);
        this.bytesByModule.set(m.id, m.bytes);
      }
    }
  }

  countsByCategory(): CategoryCount[] {
    return CATEGORIES.map((c) => ({
      id: c.id,
      nameKey: c.nameKey,
      color: c.color,
      n: this.filesByCategory.get(c.id) ?? 0,
      bytes: this.bytesByCategory.get(c.id) ?? 0,
    }));
  }

  countOf(moduleId: string): number {
    return this.filesByModule.get(moduleId) ?? 0;
  }

  statOf(moduleId: string): ModuleStat {
    return {
      files: this.filesByModule.get(moduleId) ?? 0,
      bytes: this.bytesByModule.get(moduleId) ?? 0,
    };
  }

  /**
   * Module records, fetched live. Everything on disk comes from core; the one
   * store the Electron main process owns outright -- site permissions, which
   * are session state in memory and never written to the data root -- is read
   * from there instead, so the page does not have to know which source a
   * module came from.
   */
  async fetchRows(moduleId: string): Promise<ModuleRows> {
    if (moduleId === "perms") {
      try {
        const grants = await window.electronAPI?.listPermissionGrants?.() ?? [];
        const rows: Row[] = grants.map((g) => ({ id: `${g.origin}|${g.permission}`, ...g }));
        return { rows, total: rows.length, truncated: false };
      } catch {
        return { rows: [], total: 0, truncated: false };
      }
    }
    const reply = await requestFrame<{
      module_id: string;
      data: (ModuleRows & { id: string }) | null;
      error: string;
    }>(
      { type: "datacenter_module", module_id: moduleId } as ClientMessage,
      "encre-datacenter-rows",
      (detail) => (detail as { module_id?: string })?.module_id === moduleId,
    );
    if (!reply || !reply.data) return { rows: [], total: 0, truncated: false };
    return {
      rows: Array.isArray(reply.data.rows) ? reply.data.rows : [],
      total: reply.data.total ?? 0,
      truncated: !!reply.data.truncated,
    };
  }

  /**
   * One session's conversation trace, fetched live. No `turn` asks core for
   * the overview (name + flat event stream); a turn index asks for that
   * turn's full messages. Null when core is unreachable or the session has
   * no directory -- the trace page shows its failure state rather than a
   * fabricated timeline.
   */
  async fetchSessionTrace(sid: string, turn?: number): Promise<SessionTracePayload | null> {
    const reply = await requestFrame<{
      session_id: string;
      data: SessionTracePayload | null;
      error: string;
    }>(
      (turn === undefined
        ? { type: "datacenter_session", session_id: sid }
        : { type: "datacenter_session", session_id: sid, turn }) as ClientMessage,
      "encre-datacenter-trace",
      (detail) => {
        const d = detail as { session_id?: string; data?: SessionTracePayload | null };
        if (d?.session_id !== sid) return false;
        // An overview request only accepts overview payloads (no `turn`
        // field) -- a concurrent detail reply must not resolve it. Error
        // frames (no data) resolve any waiter so it cannot hang past the
        // timeout.
        if (turn === undefined) return !d.data || d.data.turn === undefined;
        return !d.data || d.data.turn === turn;
      },
    );
    if (!reply || !reply.data) return null;
    return reply.data;
  }

  total(): number {
    let sum = 0;
    for (const v of this.filesByCategory.values()) sum += v;
    return sum;
  }
}
