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
 * Global application state store.
 *
 * A tiny reactive singleton holding the entire renderer-side `AppState`
 * (connection, active session, messages, tool calls, plans, telemetry,
 * notifications, settings, …). Components read via `getState()` and subscribe
 * for re-render via `subscribe()`; state is mutated only through the exported
 * `set*`/`add*`/`update*` helpers, which mirror changes into per-session
 * snapshots and notify listeners on a microtask.
 */

import { AppState, createEmptyState, createEmptySessionSnapshot, Message, ToolCallState, TelemetryData, UsageStatsData, TokenUsage, TurnTokenUsage, PlanItem, NotificationItem, AttachmentMeta, TimelineSegment, BranchMeta, SessionSnapshot, SearchFilter, defaultSearchFilter, SessionState, QueuedPrompt } from "./types.js";
import { t } from "../features/i18n.js";
import { isDemoMode, demoTaskName, demoWorkspaceName } from "../features/demo_mode.js";
import { findSlashCommand, commandChipLabel } from "../ui/slash-commands.js";
import { findSessionMode, modeChipLabel } from "../ui/session-modes.js";
import { wireChipClose, removeChipWithSeparator, buildChip, insertChip, MODE_CHIP_SELECTOR, resourceChipSelectorForCommand } from "../ui/chip.js";
import { buildTraySessionData, dedupeSessions } from "../chat/session-projection.js";
import { reportUiFault } from "./ui_boundary.js";
import {
  evictScope,
  setSurfaceSession,
  swapSession as swapSurfaceSession,
} from "./scope.js";
import { parseJson, parseJsonArray, tryParseJson } from "./json.js";
import { markDataArrived } from "./data-load.js";
import { stripToolResultEnvelopes } from "./tool_result_display.js";

type Key = keyof AppState;
type Listener = (changed: ReadonlySet<Key>) => void;
type KeyList = "*" | ReadonlyArray<Key>;

interface Subscription {
  fn: Listener;
  keys: Set<Key> | null;
}

function loadSearchFilter(): SearchFilter {
  try {
    const raw = localStorage.getItem("encre-search-filter");
    if (raw) {
      const parsed = parseJson<Partial<SearchFilter>>(raw, {});
      return { ...defaultSearchFilter(), ...parsed };
    }
  } catch {
    /* ignore corrupt value */
  }
  return defaultSearchFilter();
}

let state = createEmptyState();
state.searchFilter = loadSearchFilter();
const listeners = new Set<Subscription>();
let _lastTraySig = "";
let pendingRollbackEdit: { sid: string; serverId?: string; userIdx: number; content: string; at: number } | null = null;

/** Pending rollback edits are only meaningful for the operation that started
 *  them. Beyond this age the confirming event has not arrived, so applying
 *  the marker would cut whichever user message merely happens to sit at the
 *  remembered ordinal (typically the user's own re-sent message). */
const ROLLBACK_EDIT_TTL_MS = 30_000;

/** Sessions/turns already warned about for a collapsed duplicate user turn.
 *  ``loadSessionMessages`` re-runs on every open/resume, so the warning must
 *  be throttled per dropped turn instead of re-toasting each restore. */
const _duplicateTurnWarned = new Set<string>();

function getSessionKey(sessionId?: string): string {
  return sessionId ?? state.sessionId ?? "";
}

function getOrCreateSessionSnapshot(sessionId?: string): SessionSnapshot {
  const key = getSessionKey(sessionId);
  if (!state.sessionStore[key]) {
    state.sessionStore[key] = createEmptySessionSnapshot();
  }
  return state.sessionStore[key];
}

function getSessionSnapshot(sessionId?: string): SessionSnapshot {
  return state.sessionStore[getSessionKey(sessionId)] ?? createEmptySessionSnapshot();
}

/** Whether a session already has a live transcript snapshot in memory.
 *
 * Cached sessions can paint immediately when switched back to: the snapshot
 * is kept up to date by stream events and `setSessionId` swaps it in before
 * the backend resume reply lands. Only sessions with actual messages count,
 * so a freshly created/resumed session still shows the whole-content loader.
 */
export function hasCachedSessionMessages(sessionId?: string): boolean {
  const snap = state.sessionStore[sessionId || state.sessionId || ""];
  return !!snap && snap.messages.length > 0;
}

function syncActiveSessionState(): void {
  const snapshot = getSessionSnapshot(state.sessionId);
  state.messages = snapshot.messages;
  state.tokenUsage = snapshot.tokenUsage;
  state.telemetry = snapshot.telemetry;
  state.planItems = snapshot.planItems;
  state.goalModeActive = snapshot.goalModeActive;
  state.artifacts = snapshot.artifacts;
  state.references = snapshot.references;
state.compactEvents = snapshot.compactEvents;
  state.compactStartingEvents = snapshot.compactStartingEvents || [];
  state.retryNotice = snapshot.retryNotice ?? null;
  state.systemMessages = snapshot.systemMessages || [];
  state.branches = snapshot.branches;
  state.activeBranchId = snapshot.activeBranchId;
  state.running = snapshot.running;
  state.agentState = snapshot.agentState ?? null;
  state.reviewCard = snapshot.reviewCard;
  // The spec card reads `state.spec` from the timeline; mirroring only
  // reviewCard would leave a stale spec floating over the new conversation.
  state.spec = snapshot.spec;
  state.contextTokens = snapshot.contextTokens ?? state.contextTokens;
  state.contextWindow = snapshot.contextWindow || state.contextWindow;
  // Same-session refreshes (rollback/edit/branch_switched) must not blank the
  // gauge while the follow-up context_usage frame is in flight: keep the
  // live breakdown when the snapshot has none. Cross-session switches reset
  // the live fields in setSessionId first, so the old session cannot leak.
  state.contextUsageBreakdown = snapshot.contextUsageBreakdown
    ?? (getSessionKey() === state.sessionId ? state.contextUsageBreakdown : null);
  state.promptCacheReport = snapshot.promptCacheReport ?? null;
}

function syncSessionState(sessionId?: string): void {
  if (getSessionKey(sessionId) === getSessionKey(state.sessionId)) {
    syncActiveSessionState();
  }
}

/** Returns the current (read-only) application state. */
export function getState(): Readonly<AppState> {
  return state;
}

/** Subscribes a listener to state changes; returns an unsubscribe function.
 *  When `keys` is omitted or `"*"`, the listener fires on every change.
 *  When `keys` is an array of top-level AppState fields, the listener fires
 *  only when at least one of those fields was mutated. */
export function subscribe(fn: Listener, keys?: KeyList): () => void {
  const sub: Subscription = { fn, keys: !keys || keys === "*" ? null : new Set(keys) };
  listeners.add(sub);
  return () => listeners.delete(sub);
}

let _emitPending = false;
const _pendingChanged: Set<Key> = new Set();
let _allChanged = false;

function _scheduleFlush(): void {
  _emitPending = true;
  queueMicrotask(() => {
    _emitPending = false;
    const all = _allChanged;
    _allChanged = false;
    const snapshot = new Set(_pendingChanged);
    _pendingChanged.clear();
    if (!all && snapshot.size === 0) return;
    const started = performance.now();
    for (const sub of listeners) {
      if (all || sub.keys === null) {
        try { sub.fn(snapshot); } catch (e) { reportUiFault("subscriber", "state", e); }
      } else {
        let hit = false;
        for (const k of sub.keys) {
          if (snapshot.has(k)) { hit = true; break; }
        }
        if (hit) {
          try { sub.fn(snapshot); } catch (e) { reportUiFault("subscriber", "state", e); }
        }
      }
    }
    // Attribution for boot/plane long tasks: which state keys woke which
    // subscribers for how long. Synchronous subscriber work is the one part
    // of the pipeline the render scheduler cannot split.
    const elapsed = performance.now() - started;
    if (elapsed >= 30) {
      console.warn(
        `[perf] state flush ${Math.round(elapsed)}ms keys=${all ? "*" : Array.from(snapshot).join(",")}`,
      );
    }
  });
}

let _batchDepth = 0;
/** Monotonic count of state mutations (incremented by every `emit`). The
 *  chat render caches its built timeline/key against this stamp. */
let _mutationRev = 0;
export function getMutationRev(): number {
  return _mutationRev;
}
let _batchChanged: Set<Key> | null = null;

/** Batches multiple state mutations so subscribers fire exactly once at the
 *  end instead of once per `update()` call. Must wrap synchronous mutation
 *  sequences — any `await` inside defers the flush. */
export function batch<T>(fn: () => T): T {
  _batchDepth++;
  try {
    return fn();
  } finally {
    _batchDepth--;
    if (_batchDepth === 0 && _batchChanged && _batchChanged.size > 0) {
      const changed = _batchChanged;
      _batchChanged = null;
      for (const k of changed) _pendingChanged.add(k);
      if (!_emitPending) _scheduleFlush();
    }
  }
}

function emit(...changedKeys: Key[]): void {
  // Monotonic mutation stamp: EVERY state mutation funnels through here, so
  // this counter is a cheap "did the transcript data change since the last
  // paint" check. renderImpl uses it to skip the full buildTimeline +
  // buildRenderKey pass when a render was scheduled by a NON-message event
  // (config_data, sessions_list, telemetry, ...) — on long sessions that
  // rebuild was the single largest per-tick cost of streaming.
  _mutationRev++;
  if (_batchDepth > 0) {
    if (!_batchChanged) _batchChanged = new Set();
    if (changedKeys.length === 0) _allChanged = true;
    else for (const k of changedKeys) _batchChanged.add(k);
    return;
  }
  if (changedKeys.length === 0) {
    _allChanged = true;
  } else {
    for (const k of changedKeys) _pendingChanged.add(k);
  }
  if (!_emitPending) _scheduleFlush();
}

/**
 * Wakes every subscriber without mutating state.
 *
 * Data-arrival events whose empty snapshot is deduplicated by a setter (the
 * session list keeps a signature and skips identical empty lists) still need
 * the UI to re-render so loading states can turn into real empty states.
 */
export function notifyStateRefresh(): void {
  emit();
}

function update(partial: Partial<AppState>): void {
  state = { ...state, ...partial };
  const keys = Object.keys(partial) as Key[];
  if (keys.includes("allSessions") || keys.includes("workspaces") || keys.includes("sessionsList")) {
    publishTraySessions();
  }
  emit(...keys);
}

/** Sets the WebSocket connected flag. */
export function setConnected(v: boolean): void {
  update({ connected: v });
}

/** True while the backend still owes session `sid` an answer — a floating
 *  surface of that session may only be resurrected while it is live. */
function isSessionLive(sid: string): boolean {
  const snapshot = state.sessionStore[sid];
  if (!snapshot) return false;
  return snapshot.running || snapshot.sessionState === "awaiting_approval";
}

/** Switches the active session id, resetting scoped fields and syncing its snapshot. */
export function setSessionId(id: string): void {
  if (id !== state.sessionId) {
    const oldSid = state.sessionId;
    setSurfaceSession(id);
    // Hand the floating surfaces over: the outgoing conversation's own popups
    // and confirmations close, and anything the backend is still waiting on is
    // shelved — it returns only while that session is still live. Global
    // surfaces are left exactly where they are.
    swapSurfaceSession(oldSid, id, isSessionLive);
  }
  const switching = id !== state.sessionId;
  state.sessionId = id;
  getOrCreateSessionSnapshot(id);
  setSurfaceSession(id);
  if (switching) {
    // Reset session-scoped global fields so the sidebar canvas does not
    // display stale data from a previously active session. The fields are
    // repopulated by the next context_usage events. Same-session refreshes
    // (branch_switched / rollback) keep the live gauge until the fresh
    // context_usage frame arrives.
    state.contextTokens = 0;
    state.contextWindow = 0;
    state.contextUsageBreakdown = null;
    state.promptCacheReport = null;
  }
  // Show the model this conversation used last time while the resume reply
  // is in flight. The backend remains authoritative — `session_ready` lands
  // moments later and overwrites this — but without the local restore the
  // picker briefly shows the PREVIOUS conversation's model.
  const cachedModel = getSessionSnapshot(id).activeModelIndex;
  if (typeof cachedModel === "number") state.activeModelIndex = cachedModel;
  syncActiveSessionState();
  // Per-session model isolation is backend-driven: the `session_ready` reply
  // carries the target session's own `active_model_index`, and stream.ts
  // applies it via setActiveModelIndex(). `modelIndexSessionId` still points
  // at the outgoing session until that reply lands, which keeps the
  // selector's auto-fallback from pushing a guessed model into the session
  // that is being opened.
  emit();
}

/**
 * Binds the active, still-unbound new-chat slot to the backend session id the
 * first run resolved to. The optimistic user bubble / streaming assistant were
 * written into the empty `""` snapshot before the server assigned an id; they
 * move with the binding so the live turn keeps painting instead of being
 * rejected as background traffic. No-op once a session id is bound.
 */
export function adoptSessionId(id: string): void {
  if (!id || state.sessionId === id) return;
  if (state.sessionId !== "") {
    setSessionId(id);
    return;
  }
  const pending = state.sessionStore[""];
  const target = getOrCreateSessionSnapshot(id);
  if (pending) {
    if (target.messages.length === 0 && pending.messages.length > 0) {
      target.messages = pending.messages;
      target.running = pending.running;
      target.sessionState = pending.sessionState;
    }
    state.sessionStore[""] = createEmptySessionSnapshot();
  }
  setSessionId(id);
}

/** Applies the backend-authoritative active model for the CURRENT session and
 *  pins it into that session's snapshot.  Called from stream.ts when a
 *  `session_ready` frame arrives — the backend is the single source of truth
 *  for which model a conversation runs on. */
export function setActiveModelIndex(idx: number): void {
  if (idx !== state.activeModelIndex || state.modelIndexSessionId !== state.sessionId) {
    update({ activeModelIndex: idx, modelIndexSessionId: state.sessionId });
  }
  recordSessionModel(idx);
}

/** Marks the current model index as belonging to *sessionId*.
 *
 *  Called whenever a backend frame settles the active model (`session_ready`,
 *  `models_updated`, a config snapshot).  A frame for another session is
 *  ignored: only the conversation being viewed may unlock the picker's
 *  auto-fallback. */
export function markModelIndexSynced(sessionId?: string): void {
  const sid = sessionId || state.sessionId;
  if (!sid || sid !== state.sessionId) return;
  if (state.modelIndexSessionId !== sid) {
    update({ modelIndexSessionId: sid });
  }
}

/** Records which model the CURRENT session uses.  Called wherever the global
 *  active model settles (backend `models_updated` / `config_patch` apply), so
 *  the snapshot always mirrors what this conversation actually ran on —
 *  regardless of whether the change came from the picker, a settings edit or
 *  an auto-fallback. */
export function recordSessionModel(idx: number): void {
  const snapshot = getOrCreateSessionSnapshot(state.sessionId);
  snapshot.activeModelIndex = idx;
}

/**
 * Real user turns only. Compaction records have their own ``notice`` role,
 * so they can never be mistaken for user input by ordinal consumers such as
 * rollback, delete, retry, truncation or per-turn storage keys.
 */
export function realUserMessages(messages: readonly Message[]): Message[] {
  return messages.filter(
    m => m.role === "user" && !(m as unknown as { is_synthetic?: boolean }).is_synthetic,
  );
}

/** Appends a message to the (active) session snapshot. */
export function addMessage(msg: Message, sessionId = state.sessionId): void {
  // Defense-in-depth: refuse to write into a different session's snapshot
  // than the one currently active.
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return;
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  // Duplicate guard for optimistic user turns: rollback / delete
  // reconciliation or double event delivery can append the same user
  // message twice -- identical text, adjacent in the timeline, regardless
  // of whether the previous copy already carries a server id. Legitimate
  // repeated sends are separated by an assistant turn.
  if (msg.role === "user" && !msg.serverId) {
    const prev = snapshot.messages[snapshot.messages.length - 1];
    if (prev && prev.role === "user" && prev.content === msg.content) {
      return;
    }
  }
  snapshot.messages.push(msg);
  syncSessionState(sessionId);
  emit();
}

function extractMessageText(content: string | Array<{ type: string; text: string }>): string {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content
      .filter((b: any) => b.type === "text")
      .map((b: any) => b.text)
      .join("");
  }
  return "";
}

/** A renderer tool-call id may differ from the backend protocol id after resume. */
export function toolCallMatchesId(tc: ToolCallState, id: string | undefined): boolean {
  return !!id && (tc.id === id || tc.backendId === id);
}

type ParallelTaskGroup = {
  index: number;
  divider: Message;
  messages: Message[];
};

function splitParallelTaskGroups(messages: Message[]): ParallelTaskGroup[] {
  const groups = new Map<number, ParallelTaskGroup>();
  let fallbackIndex = 0;
  let current: ParallelTaskGroup | null = null;

  for (const message of messages) {
    if (message.mode === "task_divider") {
      const index = Number.isInteger(message.taskIndex) ? message.taskIndex! : fallbackIndex;
      fallbackIndex = Math.max(fallbackIndex, index + 1);
      current = { index, divider: message, messages: [] };
      // A resumed stream can replay a divider. The newest divider has the
      // current task status/name, so it deliberately replaces earlier metadata.
      groups.set(index, current);
    } else if (current) {
      current.messages.push(message);
    }
  }

  return [...groups.values()].sort((a, b) => a.index - b.index);
}

/**
 * Merges partial concurrent sub-agent snapshots without letting one task erase
 * its siblings. Non-parallel calls keep the normal replace-on-update behavior.
 */
export function mergeSubAgentMessages(existing: Message[] | undefined, incoming: Message[]): Message[] {
  if (!existing || existing.length === 0) return incoming;

  const existingHasDividers = existing.some((message) => message.mode === "task_divider");
  const incomingHasDividers = incoming.some((message) => message.mode === "task_divider");
  if (!existingHasDividers && !incomingHasDividers) return incoming;
  if (!incomingHasDividers) return existing;
  if (!existingHasDividers) return incoming;

  const merged = new Map<number, ParallelTaskGroup>();
  for (const group of splitParallelTaskGroups(existing)) {
    merged.set(group.index, group);
  }
  for (const group of splitParallelTaskGroups(incoming)) {
    const previous = merged.get(group.index);
    // Some reconnect/progress packets contain just a refreshed divider. Keep
    // already-rendered transcript data until this task sends a real snapshot.
    merged.set(group.index, {
      ...group,
      messages: group.messages.length > 0 || !previous ? group.messages : previous.messages,
    });
  }

  return [...merged.values()]
    .sort((a, b) => a.index - b.index)
    .flatMap((group) => [group.divider, ...group.messages]);
}

function restoreToolCalls(rawToolCalls: any[] | undefined): ToolCallState[] {
  const restoredToolCalls: ToolCallState[] = [];
  if (!rawToolCalls || !Array.isArray(rawToolCalls)) return restoredToolCalls;

  for (const tc of rawToolCalls) {
    const func = tc.function || {};
    const params: Record<string, unknown> = parseJson<Record<string, unknown>>(
      func.arguments || "{}",
      { arguments: func.arguments },
    );
    // Prefer the synthetic client-facing id (``_client_id``) so that
    // streaming tool_result events delivered via client_id can be
    // correlated with the right tc.  The backend persists both the
    // protocol-mandated ``id`` (the real backend id used by the LLM)
    // and ``_client_id`` (the synthetic id used for renderer events).
    // They may differ when the backend id is something like
    // ``toolu_xxx``; matching on ``_client_id`` makes the renderer's
    // streaming update path work after a session restore.
    const clientId = tc._client_id;
    restoredToolCalls.push({
      id: clientId || tc.id || crypto.randomUUID(),
      backendId: tc.id && tc.id !== clientId ? tc.id : undefined,
      name: func.name || "unknown",
      params,
      result: undefined,
      isError: false,
      status: "done",
    });
  }
  return restoredToolCalls;
}

/**
 * Whether a restored tool result is a failure.
 *
 * The backend persists the authoritative flag (`is_error`), so it wins; the
 * text heuristics only cover sessions whose records lack that flag.  The
 * prefix list must also cover the recovery engine's terminal markers
 * (`[Exhausted]`, `[Aborted]`, ...), otherwise a plugin fault silently loses
 * its card the moment the session is reloaded.
 */
function restoredToolError(raw: { is_error?: unknown }, text: string): boolean {
  if (typeof raw.is_error === "boolean") return raw.is_error;
  return /^\s*(error|blocked|permission denied|tool execution|\[exhausted\]|\[aborted\]|\[error)/i.test(text || "");
}

function indexToolCalls(toolCallsById: Map<string, ToolCallState>, toolCalls: ToolCallState[]): void {
  for (const toolCall of toolCalls) {
    toolCallsById.set(toolCall.id, toolCall);
    if (toolCall.backendId) toolCallsById.set(toolCall.backendId, toolCall);
  }
}

/** Warn once per unique orphaned tool result id -- a list reload re-runs
 *  restore for every message, so a damaged (historically truncated) session
 *  would otherwise spam the console with the same warning dozens of times. */
const orphanedToolResultWarned = new Set<string>();

function findRestoredToolCall(
  raw: { tool_call_id?: string; _client_id?: string },
  toolCallsById: Map<string, ToolCallState>,
  fallbackAssistant?: Message,
): ToolCallState | undefined {
  const clientId = raw._client_id;
  const toolCallId = raw.tool_call_id;
  const target = (clientId ? toolCallsById.get(clientId) : undefined)
    || (toolCallId ? toolCallsById.get(toolCallId) : undefined);

  if (target) return target;

  // Fall back to position-based pairing when IDs don't match
  // (e.g. stale or mismatched backend ids after compaction).
  const fallback = fallbackAssistant?.toolCalls[fallbackAssistant.toolCalls.length - 1];
  if (fallback) return fallback;

  const warnKey = clientId || toolCallId || "";
  if (warnKey && !orphanedToolResultWarned.has(warnKey)) {
    orphanedToolResultWarned.add(warnKey);
    console.warn("[state] Unable to restore tool result (orphaned -- its assistant tool_call is not in this list)", {
      clientId,
      toolCallId,
    });
  }

  return undefined;
}

/** Rebuilds a backend ``compact_notice`` wire entry as an inline notice record. */
function restoredCompactNotice(raw: any): Message {
  return {
    id: raw.id ? `m:${raw.id}` : crypto.randomUUID(),
    role: "notice",
    content: "",
    isStreaming: false,
    toolCalls: [],
    segments: [],
    timestamp: raw.created_at || Date.now(),
    mode: "compact",
    serverId: raw.id,
    anchorId: String(raw.anchor_id || ""),
    anchorMessageId: String(raw.anchor_message_id || ""),
    anchorSegmentIndex: typeof raw.anchor_segment_index === "number" ? raw.anchor_segment_index : -1,
    compactStats: {
      oldTokens: Number(raw.old_tokens) || 0,
      newTokens: Number(raw.new_tokens) || 0,
      oldCount: Number(raw.old_count) || 0,
      newCount: Number(raw.new_count) || 0,
    },
  };
}

/** Reconciles a raw message list into `Message` objects (used on resume). */
export function restoreMessages(rawMessages: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string; segments?: Array<{kind: string; text?: string; tool_id?: string}>; created_at?: number; mode?: string }>): Message[] {
  const messages: Message[] = [];
  const toolCallsById = new Map<string, ToolCallState>();
  let latestAssistantWithToolCalls: Message | undefined;
  for (const raw of rawMessages || []) {
    if (raw.role === "system") continue;
    // Backend-injected retry nudges (empty response, anti-stub,
    // anti-deliberation, grace, ...) arrive as role "user" with
    // is_synthetic=true.  They are loop plumbing, not user input --
    // never render them as chat bubbles.
    if (raw.role === "user" && (raw as any).is_synthetic) continue;
    if (raw.role === "compact_notice") {
      // Backend compaction record: an inline notice inside the owning turn,
      // never a user bubble or a turn boundary.
      messages.push(restoredCompactNotice(raw));
      continue;
    }
    if (raw.role === "tool") {
      const target = findRestoredToolCall(raw as any, toolCallsById, latestAssistantWithToolCalls);
      if (target) {
        const toolText = stripToolResultEnvelopes(extractMessageText(raw.content));
        target.result = toolText;
        if ((raw as any).id) target.resultMessageId = String((raw as any).id);
        target.isError = restoredToolError(raw as any, toolText);
        if (target.isError && !target.errorAt) target.errorAt = raw.created_at || Date.now();
        target.status = "done";
        const subAgentMessages = (raw as any).sub_agent_messages;
        if (Array.isArray(subAgentMessages)) {
          target.subAgentMessages = restoreMessages(subAgentMessages);
        }
      }
      continue;
    }
    const toolCalls = restoreToolCalls(raw.tool_calls);
    const rawSegments = raw.segments;
    const segments: TimelineSegment[] = rawSegments?.length
      ? rawSegments.reduce<TimelineSegment[]>((acc, s) => {
          const next = s.kind === "thinking"
            ? { kind: "thinking" as const, text: s.text ?? "" }
            : s.kind === "tool"
              ? {
                  kind: "tool" as const,
                  toolId: toolCalls.find((toolCall) => toolCallMatchesId(toolCall, s.tool_id))?.id || s.tool_id || "",
                }
              : { kind: "text" as const, text: s.text ?? "" };
          const prev = acc[acc.length - 1];
          if (prev?.kind === "thinking" && next.kind === "thinking") {
            prev.text = (prev.text || "") + (next.text || "");
          } else if (prev?.kind === "text" && next.kind === "text") {
            prev.text = (prev.text || "") + (next.text || "");
          } else {
            acc.push(next);
          }
          return acc;
        }, [])
      : [
          ...((raw.reasoning_content ? [{ kind: "thinking" as const, text: raw.reasoning_content }] : [])),
          ...((extractMessageText(raw.content).trim() ? [{ kind: "text" as const, text: extractMessageText(raw.content) }] : [])),
          ...toolCalls.map((tc) => ({ kind: "tool" as const, toolId: tc.id })),
        ];
    const message: Message = {
      // Deterministic id from the server message id (same rule as
      // loadSessionMessages): sub-agent transcripts are re-restored on every
      // progress tick, and a churning random id would change every timeline
      // key -- forcing a full innerHTML rebuild of the WHOLE transcript
      // ~12x/second and resetting expand/collapse state each time.
      id: (raw as any).id ? `m:${(raw as any).id}` : crypto.randomUUID(),
      role: raw.role === "assistant" ? "assistant" : "user",
      content: extractMessageText(raw.content),
      isStreaming: false,
      toolCalls,
      segments,
      timestamp: raw.created_at || Date.now(),
      thinking: raw.reasoning_content,
      mode: raw.mode,
      taskIndex: (raw as any).task_index,
      taskName: (raw as any).task_name,
      taskStatus: (raw as any).task_status,
      serverId: (raw as any).id,
      errorMessage: (raw as any).errorMessage,
      errorCode: (raw as any).errorCode,
      interruptedReason: (raw as any).interruptedReason,
      turnStatusText: (raw as any).turnStatusText,
      cancelledText: (raw as any).cancelledText,
      hasError: !!(raw as any).hasError,
      errorCategory: (raw as any).errorCategory,
    };
    messages.push(message);
    if (message.role === "assistant" && toolCalls.length > 0) {
      indexToolCalls(toolCallsById, toolCalls);
      latestAssistantWithToolCalls = message;
    }
  }
  if (rawMessages && rawMessages.length > 0) { console.log("[restoreMessages] input=" + rawMessages.length + " output=" + messages.length + " roles=" + JSON.stringify(messages.map(m => m.role))); }
  return messages;
}

/** Loads a session's raw messages into the active session snapshot. */
/**
 * True when `raw` (a server snapshot) ends on the same backend message this
 * client already holds locally.
 *
 * A snapshot that matches the live tail carries nothing new for THIS client:
 * the server view may have folded earlier rounds away through context
 * compaction, so swapping it in deletes rounds the user already watched
 * ("the later messages disappeared").  Every whole-transcript replace goes
 * through this guard, so no resync path can shrink a live transcript.
 */
export function snapshotMatchesLiveTail(
  raw: ReadonlyArray<unknown>,
  sessionId = state.sessionId,
): boolean {
  if (!raw || raw.length === 0) return false;
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return false;
  const local = getOrCreateSessionSnapshot(sessionId).messages;
  if (!local.length) return false;
  const lastLocal = local[local.length - 1];
  const inId = ((raw[raw.length - 1] as { id?: string } | undefined)?.id) || "";
  const localId = lastLocal.serverId || lastLocal.id || "";
  return !!inId && !!localId && inId === localId;
}

export function loadSessionMessages(
  rawMessages: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string }>,
  sessionId = state.sessionId,
  opts?: { userIndexOffset?: number; silent?: boolean },
): void {
  // A snapshot that describes the tail we already have is a no-op for the
  // transcript.  Callers that only need the summary planes keep doing their
  // own setPlanItems/artifacts/references below this call site.
  if (opts?.userIndexOffset === undefined && snapshotMatchesLiveTail(rawMessages, sessionId)) {
    return;
  }
  // Tail-first open: the tail chunk resumes the absolute user-message
  // ordinal where the (incoming) pre-tail backfill pages leave off, so
  // per-user-message storage keys (fr:<sid>:<idx>) keep full-list numbering.
  const userIndexOffset = opts?.userIndexOffset ?? 0;
  const messages: Message[] = [];
  const toolCallsById = new Map<string, ToolCallState>();
  const seenUserServerIds = new Set<string>();
  let latestAssistantWithToolCalls: Message | undefined;
  let totalInput = 0;
  let totalOutput = 0;

  for (const raw of rawMessages) {
    if (raw.role === "system") continue;

    // Backend-injected loop plumbing (context updates, retry nudges,
    // grace prompts) arrives as role "user" with is_synthetic=true --
    // never render it as a chat bubble.  Mirrors restoreMessages().
    if (raw.role === "user" && (raw as any).is_synthetic) continue;

    if (raw.role === "compact_notice") {
      // Backend compaction record: an inline notice inside the owning turn,
      // never a user bubble or a turn boundary.
      messages.push(restoredCompactNotice(raw));
      continue;
    }

    if (raw.role === "tool") {
      const target = findRestoredToolCall(raw as any, toolCallsById, latestAssistantWithToolCalls);
      if (target) {
        const toolText = stripToolResultEnvelopes(extractMessageText(raw.content));
        target.result = toolText;
        if ((raw as any).id) target.resultMessageId = String((raw as any).id);
        target.isError = restoredToolError(raw as any, toolText);
        if (target.isError && !target.errorAt) target.errorAt = (raw as any).created_at || Date.now();
        target.status = "done";
        const subAgentMessages = (raw as any).sub_agent_messages;
        if (Array.isArray(subAgentMessages)) {
          target.subAgentMessages = restoreMessages(subAgentMessages);
        }
        target.subAgentSessionId = (raw as any).sub_agent_session_id;
      }
      continue;
    }

    const content = extractMessageText(raw.content);
    // Only a user message that consists ENTIRELY of a composer control
    // wrapper (`<terminal>…</terminal>`, `<mode>…</mode>`, a bare attachment
    // placeholder) is rendered by dedicated chips and needs its raw marker
    // text hidden.  Assistant replies (or ordinary user text) mentioning
    // these strings in prose/code must NEVER be wiped: that produced the
    // "turn message is incomplete" missing-content bug.
    const trimmedContent = content.trim();
    const isStandaloneControl =
      raw.role === "user" && (
        /^<terminal>[\s\S]*<\/terminal>$/.test(trimmedContent) ||
        /^<mode>[\s\S]*<\/mode>$/.test(trimmedContent) ||
        /^<attach\b[^>]*\/>$/.test(trimmedContent)
      );
    const cleanContent = isStandaloneControl ? "" : content;
    const usage = (raw as any).usage || (raw as any).token_usage;
    const tu = usage ? {
      input_tokens: usage.input_tokens ?? 0,
      output_tokens: usage.output_tokens ?? 0,
      total_tokens: usage.total_tokens ?? 0,
      cache_hit_rate: cacheHitRateFromUsage(usage),
    } : undefined;
    if (tu) {
      totalInput += tu.input_tokens;
      totalOutput += tu.output_tokens;
    }

    const toolCalls = restoreToolCalls(raw.tool_calls);
    // Use server-provided segments if available (preserves original streaming order),
    // otherwise reconstruct as thinking → text → tools.
    const rawSegments = (raw as any).segments as Array<{kind: string; text?: string; tool_id?: string}> | undefined;
    let segments: TimelineSegment[];
    if (rawSegments && rawSegments.length > 0) {
      segments = rawSegments.map(s => {
        if (s.kind === "thinking") return { kind: "thinking" as const, text: s.text ?? "" };
        if (s.kind === "text") return { kind: "text" as const, text: s.text ?? "" };
        if (s.kind === "tool") {
          const tc = toolCalls.find(t => toolCallMatchesId(t, s.tool_id));
          return { kind: "tool" as const, toolId: tc?.id || s.tool_id || "" };
        }
        return { kind: "text" as const, text: "" };
      });
    } else {
      segments = [];
      const thinkingText = (raw as any).reasoning_content as string | undefined;
      if (thinkingText) segments.push({ kind: "thinking", text: thinkingText });
      if (cleanContent) segments.push({ kind: "text", text: cleanContent });
      for (const tc of toolCalls) {
        segments.push({ kind: "tool", toolId: tc.id });
      }
    }

    const msgMode = (raw as any).mode;
    let rawFileRefs = (raw as any).fileRefs as { name: string; size: number; icon: string; path?: string; mime_type?: string }[] | undefined;
    if (!rawFileRefs) {
      const atts = (raw as any).attachments as any[] | undefined;
      if (atts) {
        rawFileRefs = atts.map(a => ({ name: a.name, size: a.size, icon: "paperclip", path: a.path, mime_type: a.mime_type }));
      }
    }
    if (!rawFileRefs) {
      const sid = sessionId;
      // Compaction notices have their own role and never consume a real
      // user ordinal, so the per-user-message storage index stays aligned
      // with the backend's own user-message count.
      const idx = userIndexOffset
        + messages.filter(m => m.role === "user").length;
      try {
        const stored = localStorage.getItem(`fr:${sid}:${idx}`);
        if (stored) rawFileRefs = parseJson<typeof rawFileRefs>(stored, rawFileRefs);
      } catch {}
    }

    const message: Message = {
      // Derive a DETERMINISTIC id from the server message id so that
      // repeated restores of the same logical message (e.g. the automation
      // detail re-restores on every live update) keep a stable timeline id.
      // A churning random id would reset the user's expand/collapse state on
      // every re-render. Only fall back to a random id for transient,
      // not-yet-persisted messages (which are force-expanded while running).
      id: (raw as any).id ? `m:${(raw as any).id}` : crypto.randomUUID(),
      role: raw.role === "assistant" ? "assistant" : "user",
      content: cleanContent,
      isStreaming: !!(raw as any).is_live_stream,
      toolCalls,
      segments,
      timestamp: (raw as any).created_at || Date.now(),
      thinking: (raw as any).reasoning_content,
      tokenUsage: tu,
      serverId: (raw as any).id,
      mode: msgMode,
      userTurn: typeof (raw as any).user_turn === "number" ? (raw as any).user_turn : undefined,
      taskIndex: (raw as any).task_index,
      taskName: (raw as any).task_name,
      taskStatus: (raw as any).task_status,
      fileRefs: rawFileRefs,
      errorMessage: (raw as any).errorMessage,
      errorCode: (raw as any).errorCode,
      interruptedReason: (raw as any).interruptedReason,
      turnStatusText: (raw as any).turnStatusText,
      cancelledText: (raw as any).cancelledText,
      hasError: !!(raw as any).hasError,
      errorCategory: (raw as any).errorCategory,
    };
    // Duplicate guard: reconciliation after rollback / delete can deliver
    // the same user turn twice -- with an identical server id, as adjacent
    // uncommitted copies, or as the resurrected pre-rollback message next
    // to its re-sent replacement (adjacent, identical text, different ids).
    // Collapse ALL adjacent identical user turns to the last one. Legitimate
    // repeated sends are separated by an assistant turn and are unaffected.
    if (message.role === "user") {
      const dupById = !!message.serverId && seenUserServerIds.has(message.serverId);
      const prev = messages[messages.length - 1];
      const dupAdjacent = !!prev && prev.role === "user"
        && prev.content === message.content;
      if (dupById || dupAdjacent) {
        console.warn("[loadSessionMessages] collapsed duplicate user turn", {
          droppedId: message.serverId || message.id,
          keptId: prev?.serverId || prev?.id,
          content: message.content.slice(0, 60),
        });
        // A dropped duplicate normally means the backend never actually
        // removed the rolled-back turn -- the pre-rollback message came back
        // next to its replacement. Silent de-duplication would make a failed
        // rollback look like a success, so surface it. Throttled per dropped
        // turn: this path also runs on plain reloads.
        const dupKey = `${getSessionKey(sessionId)}|${message.serverId || message.id}`;
        if (!_duplicateTurnWarned.has(dupKey)) {
          _duplicateTurnWarned.add(dupKey);
          if (_duplicateTurnWarned.size > 256) _duplicateTurnWarned.clear();
          // User decision (2026-11-29): do NOT surface this as a toast — a
          // popped notice mid-load was also what dragged the fresh render to
          // the bottom late, which read as "it only pins when the toast
          // fires". The console.warn above keeps the diagnostic trail.
        }
        continue;
      }
      if (message.serverId) seenUserServerIds.add(message.serverId);
    }
    messages.push(message);
    if (message.role === "assistant" && toolCalls.length > 0) {
      indexToolCalls(toolCallsById, toolCalls);
      latestAssistantWithToolCalls = message;
    }
  }
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  
  // Preserve previously-streamed sub-agent messages from the old snapshot.
  // When the backend serialises a running session the tool messages may not
  // carry ``sub_agent_messages`` (they are only persisted on ``tool_result``
  // delivery), so a fresh ``loadSessionMessages`` would otherwise lose every
  // sub-agent message already delivered through ``tool_progress``.
  const oldSubAgentData = new Map<string, { messages?: Message[]; sessionId?: string }>();
  for (const msg of snapshot.messages) {
    for (const tc of msg.toolCalls) {
      if (tc.subAgentMessages && tc.subAgentMessages.length > 0) {
        const old = {
          messages: tc.subAgentMessages,
          sessionId: tc.subAgentSessionId,
        };
        oldSubAgentData.set(tc.id, old);
        if (tc.backendId) oldSubAgentData.set(tc.backendId, old);
        console.log("[loadSessionMessages] Saved old subAgentMessages for tc.id:", tc.id, "backendId:", tc.backendId, "count:", tc.subAgentMessages.length);
      }
    }
  }
  console.log("[loadSessionMessages] Total old subAgentData saved:", oldSubAgentData.size);

  const hadTokenUsage = snapshot.tokenUsage;

  // A running session can occasionally return a partial assistant snapshot
  // while sibling agent calls are still executing. Keep those live cards in
  // the matching assistant message until the backend sends their result.
  if (snapshot.running) {
    const incomingToolCallIds = new Set<string>();
    for (const message of messages) {
      for (const toolCall of message.toolCalls) {
        incomingToolCallIds.add(toolCall.id);
        if (toolCall.backendId) incomingToolCallIds.add(toolCall.backendId);
      }
    }

    for (const oldMessage of snapshot.messages) {
      if (oldMessage.role !== "assistant" || !oldMessage.serverId) continue;
      const restoredMessage = messages.find(
        (message) => message.role === "assistant" && message.serverId === oldMessage.serverId,
      );
      if (!restoredMessage) continue;

      for (const oldToolCall of oldMessage.toolCalls) {
        const isMissing = !incomingToolCallIds.has(oldToolCall.id)
          && (!oldToolCall.backendId || !incomingToolCallIds.has(oldToolCall.backendId));
        if (oldToolCall.name !== "agent" || oldToolCall.result !== undefined || !isMissing) continue;

        restoredMessage.toolCalls.push({ ...oldToolCall });
        restoredMessage.segments.push({ kind: "tool", toolId: oldToolCall.id });
        incomingToolCallIds.add(oldToolCall.id);
        if (oldToolCall.backendId) incomingToolCallIds.add(oldToolCall.backendId);
        console.warn("[loadSessionMessages] Restored missing live agent tool call", {
          id: oldToolCall.id,
          backendId: oldToolCall.backendId,
          assistantId: oldMessage.serverId,
        });
      }
    }
  }

  // Preserve the in-progress streaming assistant turn across a resume/reload of
  // a *running* session. The backend only serialises *committed* messages: the
  // currently-streaming assistant (partial text/thinking and any tool calls that
  // have not completed yet) is absent from ``rawMessages``, so a wholesale
  // replacement would wipe everything the user saw before switching sessions or
  // reconnecting. Re-attach that message to its turn — or fold the still-pending
  // parts into the last committed assistant — so the resuming stream continues
  // to render into it and the "Encre Agent" header / partial content survives.
  const oldStreamingAssistants = snapshot.messages.filter(m => m.role === "assistant" && m.isStreaming);
  if (oldStreamingAssistants.length > 0) {
    const foldStreamingInto = (committed: Message, old: Message) => {
      // The turn's text block was committed server-side. Fold in only what
      // has not been persisted yet: uncommitted thinking, an uncommitted text
      // tail, and any tool call that is still running.
      if (old.thinking && !committed.thinking) {
        committed.thinking = old.thinking;
        committed.segments.unshift({ kind: "thinking", text: old.thinking });
      }
      if (old.content
        && old.content !== committed.content
        && old.content.length > committed.content.length
        && old.content.startsWith(committed.content)) {
        const delta = old.content.slice(committed.content.length);
        committed.content = old.content;
        const lastTextSeg = [...committed.segments].reverse().find(s => s.kind === "text");
        if (lastTextSeg) lastTextSeg.text = (lastTextSeg.text ?? "") + delta;
        else committed.segments.push({ kind: "text", text: delta });
      }
      for (const oldTc of old.toolCalls) {
        const exists = committed.toolCalls.some(t =>
          toolCallMatchesId(t, oldTc.id)
          || (oldTc.backendId ? t.id === oldTc.backendId : false)
          || t.id === oldTc.id,
        );
        if (!exists && oldTc.result === undefined) {
          committed.toolCalls.push({ ...oldTc });
          committed.segments.push({ kind: "tool", toolId: oldTc.id });
        }
      }
      // A committed assistant whose turn already carries a compaction notice
      // owns the pre-compact segment only. Post-compact deltas open a fresh
      // local bubble after the notice, so keep the restored block static.
      const hasCompactionAfter = messages.some(m =>
        m.role === "notice"
        && (m.anchorMessageId === committed.serverId || m.anchorId === committed.serverId),
      );
      if (snapshot.running && !hasCompactionAfter) committed.isStreaming = true;
    };
    for (const old of oldStreamingAssistants) {
      const oldIdx = snapshot.messages.indexOf(old);
      // Nearest structural record before the old streaming bubble. A notice
      // means the bubble was already streamed AFTER compaction; a user message
      // means it is the turn's main assistant block. Backend compaction merges
      // post-compact continuation into the SAME assistant message, so a notice
      // between the committed assistant and the live bubble does NOT mean the
      // bubble belongs to a separate segment.
      let boundary: Message | undefined;
      for (let i = oldIdx - 1; i >= 0; i--) {
        const prev = snapshot.messages[i];
        if (prev.role === "user" || prev.role === "notice") { boundary = prev; break; }
      }
      const anchorId = boundary ? (boundary.serverId ? `m:${boundary.serverId}` : boundary.id) : undefined;
      const anchorIdx = anchorId
        ? messages.findIndex(m => (m.role === "user" || m.role === "notice") && m.id === anchorId)
        : -1;
      let committed: Message | undefined;
      if (old.serverId) {
        committed = messages.find(m => m.role === "assistant" && m.serverId === old.serverId);
      }
      if (!committed && anchorIdx >= 0) {
        // The streaming bubble always belongs to the assistant block AFTER
        // its boundary record; for a user boundary scan through notices so a
        // merged post-compact assistant is still found, but for a notice
        // boundary only look after that notice.
        const candidates = messages.slice(anchorIdx + 1).filter(m => m.role === "assistant");
        committed = candidates[candidates.length - 1];
      }
      if (committed) {
        foldStreamingInto(committed, old);
      } else if (snapshot.running && anchorIdx >= 0) {
        // Segment still uncommitted server-side: keep the live bubble right
        // after its boundary (user bubble, or the compaction notice for the
        // post-compact streaming segment).
        messages.splice(anchorIdx + 1, 0, old);
      } else if (snapshot.running && !boundary) {
        messages.push(old);
      }
    }
  }

  snapshot.messages = messages;

  // Re-apply sub-agent messages from the old snapshot to the new tool calls.
  // A running session can return a partial parallel snapshot (for example,
  // only the task that most recently emitted progress), so merge by task
  // index instead of replacing a complete in-memory snapshot.
  for (const msg of snapshot.messages) {
    for (const tc of msg.toolCalls) {
      const old = oldSubAgentData.get(tc.id) || (tc.backendId ? oldSubAgentData.get(tc.backendId) : undefined);
      if (old) {
        tc.subAgentMessages = mergeSubAgentMessages(old.messages, tc.subAgentMessages ?? []);
        tc.subAgentSessionId = tc.subAgentSessionId || old.sessionId;
        console.log("[loadSessionMessages] Merged subAgentMessages for tc.id:", tc.id, "count:", tc.subAgentMessages?.length ?? 0);
      }
      // Tool calls have no explicit in-progress record in persisted history.
      // A running session plus no tool result means this call is still active.
      if (snapshot.running && tc.result === undefined) tc.status = "running";
    }
  }
  snapshot.artifacts = [];
  snapshot.compactEvents = [];
  // Keep live compactStartingEvents across history reload: switching back to
  // a session whose backend compaction is still running must keep showing
  // "compressing"; completion/failure events clear the line.
  snapshot.retryNotice = null;
  if (totalInput > 0 || totalOutput > 0) {
    snapshot.tokenUsage = { input_tokens: totalInput, output_tokens: totalOutput, total_tokens: totalInput + totalOutput };
    if (!state.contextUsageBreakdown) state.contextTokens = totalInput + totalOutput;
  } else if (hadTokenUsage) {
    // preserve existing token usage if messages don't carry per-message data
    if (!state.contextUsageBreakdown) state.contextTokens = hadTokenUsage.total_tokens;
  } else if (messages.length > 0) {
    // fallback: estimate token count from content length
    const estimated = Math.round(messages.reduce((sum, m) => sum + (m.content?.length || 0), 0) / 4);
    snapshot.tokenUsage = { input_tokens: estimated, output_tokens: 0, total_tokens: estimated };
    if (!state.contextUsageBreakdown) state.contextTokens = estimated;
  } else {
    snapshot.tokenUsage = null;
  }
  if (!opts?.silent) {
    syncSessionState(sessionId);
    emit();
  }
}

/**
 * Prepends one older-history page onto an already-opened session.
 *
 * Tail-first opens render the most recent turns immediately; this lands each
 * older page in front of them as it arrives. The page is transformed by the
 * same loader (its tool calls/results are self-contained — the backend never
 * cuts between a call and its result) and spliced in front of the live tail,
 * keeping every streaming/sub-agent/artifact state the tail already restored.
 */
export function prependSessionMessages(
  rawMessages: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string }>,
  sessionId = state.sessionId,
  opts?: { userIndexOffset?: number },
): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  // Belt & braces: drop anything the tail already delivered so a duplicated
  // backfill page can never render twice.
  const existingIds = new Set<string>();
  for (const m of snapshot.messages) if (m.serverId) existingIds.add(m.serverId);
  const fresh = rawMessages.filter(r => {
    const id = (r as any).id;
    return !id || !existingIds.has(String(id));
  });
  if (fresh.length === 0) return;

  // Transform the page in isolation. Stashing the live state keeps the
  // loader's running-session merge paths (sub-agent restore, streaming
  // re-attach, token usage overwrite) away from the live tail — the page is
  // pure history. `userIndexOffset` preserves the page's absolute user
  // ordinal for per-user storage keys.
  const savedMessages = snapshot.messages;
  const savedRunning = snapshot.running;
  const savedUsage = snapshot.tokenUsage;
  const savedArtifacts = snapshot.artifacts;
  const savedCompactEvents = snapshot.compactEvents;
  const savedRetryNotice = snapshot.retryNotice;
  snapshot.messages = [];
  snapshot.running = false;
  try {
    loadSessionMessages(fresh, sessionId, {
      userIndexOffset: opts?.userIndexOffset ?? 0,
      silent: true,
    });
  } finally {
    const backfill = snapshot.messages;
    const backfillUsage = snapshot.tokenUsage;
    snapshot.messages = [...backfill, ...savedMessages];
    snapshot.running = savedRunning;
    snapshot.artifacts = savedArtifacts;
    snapshot.compactEvents = savedCompactEvents;
    snapshot.retryNotice = savedRetryNotice;
    // Combine token totals: the loader reported the chunk alone.
    if (savedUsage && backfillUsage) {
      const input = savedUsage.input_tokens + backfillUsage.input_tokens;
      const output = savedUsage.output_tokens + backfillUsage.output_tokens;
      snapshot.tokenUsage = { input_tokens: input, output_tokens: output, total_tokens: input + output };
      state.contextTokens = input + output;
    } else if (savedUsage) {
      snapshot.tokenUsage = savedUsage;
      state.contextTokens = savedUsage.total_tokens;
    } else if (backfillUsage) {
      snapshot.tokenUsage = backfillUsage;
    }
  }

  syncSessionState(sessionId);
  emit();
}

/** Remembers which user message should receive a pending rollback edit. */
export function rememberRollbackEditTarget(message: Message, userIdx: number): void {
  pendingRollbackEdit = {
    sid: state.sessionId,
    serverId: message.serverId,
    userIdx,
    content: message.content,
    // The marker is only valid for the rollback the user just started. The
    // re-sent message lands at the SAME ordinal with the SAME text, so a
    // marker that outlives its operation cuts the user's own new message.
    at: Date.now(),
  };
}

/** Drops any pending rollback edit. Call it from paths that invalidate it:
 *  a refused request, a fresh session, or a branch switch that is not the
 *  rollback's own reply. */
export function clearPendingRollbackEdit(): void {
  pendingRollbackEdit = null;
}

/** True while a rollback edit awaits server confirmation. Belongs to the
 *  conversation it was started in, so a snapshot for any other session is
 *  never treated as the confirming one. */
export function hasPendingRollbackEdit(sessionId?: string): boolean {
  if (!pendingRollbackEdit) return false;
  const target = sessionId || state.sessionId;
  return pendingRollbackEdit.sid === target;
}

/** Applies the pending rollback edit onto a raw message list, if any. */
export function applyPendingRollbackEdit<T extends { role?: string; content?: string | Array<{ type: string; text: string }>; id?: string }>(rawMessages: T[], sessionId?: string): T[] {
  if (!pendingRollbackEdit) return rawMessages;
  // The edit belongs to the conversation it was started in. Loading another
  // session's list must not consume it — cutting by ordinal/content alone
  // would truncate the wrong session's messages.
  const targetSid = sessionId || state.sessionId;
  if (!pendingRollbackEdit.sid || pendingRollbackEdit.sid !== targetSid) return rawMessages;
  // A marker whose operation has not been confirmed within the TTL is stale:
  // applying it would cut whichever message merely sits at the remembered
  // ordinal -- normally the user's own re-sent copy of the same text.
  if (Date.now() - pendingRollbackEdit.at > ROLLBACK_EDIT_TTL_MS) {
    pendingRollbackEdit = null;
    return rawMessages;
  }

  let userOrdinal = -1;
  let cutIdx = -1;
  for (let i = 0; i < rawMessages.length; i++) {
    const raw = rawMessages[i];
    // Align with buildTimeline's data-user-idx counting: only real user
    // turns consume an ordinal. Compaction records use their own ``notice``
    // role (or a compact_notice raw role on the wire) and are skipped;
    // synthetic loop plumbing is skipped here too.
    const isSynthetic = raw.role === "user" && (raw as any).is_synthetic;
    if (raw.role !== "user" || isSynthetic) continue;
    userOrdinal++;

    const rawId = raw.id || "";
    const idMatches = pendingRollbackEdit.serverId
      ? rawId === pendingRollbackEdit.serverId || rawId.endsWith(`:M:${pendingRollbackEdit.serverId}`)
      : false;
    // Content matching is a fallback for targets without a server id only.
    // A re-sent rollback edit lands at the SAME ordinal with the SAME text,
    // so a content match would cut the NEW message out of the list. Guard it
    // with the marker timestamp: a message created after the rollback click
    // is the re-send, not the target.
    const contentMatches = !pendingRollbackEdit.serverId
      && userOrdinal === pendingRollbackEdit.userIdx
      && Number((raw as any).created_at || 0) <= pendingRollbackEdit.at
      && extractMessageText(raw.content || "") === pendingRollbackEdit.content;

    if (idMatches || contentMatches) {
      cutIdx = i;
      break;
    }
  }

  // Resolve the pending edit on the first list arrival after the rollback
  // operation: either the target is still present (git checkout path -- cut
  // it) or the server already removed it (branch path -- nothing to cut).
  // Letting it linger would content-match the re-sent message later.
  pendingRollbackEdit = null;
  if (cutIdx < 0) return rawMessages;
  return rawMessages.slice(0, cutIdx);
}

/** Clears all messages for the (active) session. */
export function clearMessages(sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.messages = [];
  snapshot.tokenUsage = null;
  snapshot.telemetry = null;
  snapshot.planItems = [];
  snapshot.artifacts = [];
  snapshot.references = [];
  snapshot.compactEvents = [];
  snapshot.compactStartingEvents = [];
  snapshot.retryNotice = null;
  snapshot.promptCacheReport = null;
  snapshot.branches = [];
  snapshot.activeBranchId = "";
  snapshot.running = false;
  snapshot.sessionState = "idle";
  if (getSessionKey(sessionId) === getSessionKey(state.sessionId)) {
    state.activeToolId = null;
    state.telemetry = null;
    state.subAgentView = null;
    state.subAgentBreadcrumb = [];
  }
  syncSessionState(sessionId);
  emit();
}

// ── Thinking duration tracking ──────────────────────────────────────

let _thinkingStartTime: number | null = null;

/** Marks the assistant as starting a "thinking" (reasoning) phase. */
export function beginThinking(): void {
  if (_thinkingStartTime === null) {
    _thinkingStartTime = Date.now();
  }
}

/** Marks the assistant "thinking" phase as finished. */
export function finishThinking(): void {
  if (_thinkingStartTime !== null) {
    const msg = getLastAssistantMessage();
    if (msg) {
      msg.thinkingElapsed = Math.round((Date.now() - _thinkingStartTime) / 1000);
    }
    _thinkingStartTime = null;
  }
}

/** Max per-session file-ref cache entries kept in localStorage. */
const FR_CACHE_MAX = 200;

/** Adds a user message (optionally with file references) and returns it. */
export function addUserMessage(content: string, mode?: string, fileRefs?: { name: string; size: number; icon: string; path?: string; mime_type?: string }[]): Message {
  const msg: Message = {
    id: crypto.randomUUID(),
    role: "user",
    content,
    isStreaming: false,
    toolCalls: [],
    segments: [],
    timestamp: Date.now(),
    mode,
    fileRefs,
  };
  const sid = state.sessionId;
  addMessage(msg, sid);
  if (sid && fileRefs && fileRefs.length > 0) {
    const snapshot = getOrCreateSessionSnapshot(sid);
    // Same base as buildTimeline's data-user-idx, which is also what
    // loadSessionMessages uses to read these keys back: the notice records
    // consume no ordinal, so counting them misaligned the fr:<sid>:<idx>
    // storage slot with the restored one.
    const idx = realUserMessages(snapshot.messages).length - 1;
    try {
      localStorage.setItem(`fr:${sid}:${idx}`, JSON.stringify(fileRefs));
      // localStorage has a hard quota; keep a per-session index list so the
      // oldest entries are evicted instead of accumulating for life.
      const listKey = `fr-idx:${sid}`;
      const rawList = localStorage.getItem(listKey);
      const list: number[] = parseJsonArray<number>(rawList);
      list.push(idx);
      while (list.length > FR_CACHE_MAX) {
        const drop = list.shift();
        if (drop !== undefined) localStorage.removeItem(`fr:${sid}:${drop}`);
      }
      localStorage.setItem(listKey, JSON.stringify(list));
    } catch {}
  }
  return msg;
}

/** Starts a new (empty) assistant message and returns it. */
export function startAssistantMessage(sessionId = state.sessionId): Message {
  const msg: Message = {
    id: crypto.randomUUID(),
    role: "assistant",
    content: "",
    isStreaming: true,
    toolCalls: [],
    segments: [],
    timestamp: Date.now(),
    // Continuation of the last real user turn: an auto-driven round (goal/
    // spec state machine) is the same round pushed further, not new input.
    userTurn: lastRealUserTurn(sessionId),
  };
  addMessage(msg, sessionId);
  return msg;
}

/**
 * Record a segment in the current assistant message's timeline, preserving the
 * order of thinking / text / tool call events as they arrive from the server.
 * Skips duplicate consecutive segments of the same kind.
 */
/** Records a timeline segment (text/thinking/tool) for the active message. */
export function recordSegment(kind: TimelineSegment["kind"], toolId?: string, sessionId = state.sessionId): void {
  const msg = getLastAssistantMessage(sessionId);
  if (!msg) return;
  // Check entire segment list for existing tool segment with same toolId.
  // This prevents duplicates when tool_call_delta arrives before tool_call_start
  // and a text/thinking delta interleaves between the two recordSegment calls.
  if (kind === "tool" && toolId) {
    if (msg.segments.some(s => s.kind === "tool" && s.toolId === toolId)) return;
  }
  // Skip duplicate continuous deltas of same kind for non-tool segments.
  const last = msg.segments[msg.segments.length - 1];
  if (last && last.kind === kind && kind !== "tool") return;
  msg.segments.push({ kind, toolId });
  syncSessionState(sessionId);
  emit();
}

/**
 * Returns the assistant message of the CURRENT turn (the one after the last
 * user message), if any.
 *
 * The scan stops at the last user message: tool-call / text-delta events must
 * never attach to an assistant message from a PREVIOUS turn. Scanning back
 * past the last user message would let a stale streaming assistant (e.g. one
 * left open by a suspended question tool or a missed finish event) swallow
 * the next turn's tool calls, which renders new question cards up inside the
 * previous turn instead of at the bottom.
 */
export function getLastAssistantMessage(sessionId = state.sessionId): Message | undefined {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  const last = snapshot.messages[snapshot.messages.length - 1];
  return last && last.role === "assistant" ? last : undefined;
}

/** 1-based index of the last REAL user message in the session, or undefined. */
function lastRealUserTurn(sessionId = state.sessionId): number | undefined {
  const msgs = getOrCreateSessionSnapshot(sessionId).messages;
  let n = 0;
  let last: number | undefined;
  for (const m of msgs) {
    if (m.role !== "user") continue;
    n += 1;
    last = n;
  }
  return last;
}

/** Appends raw content to the last assistant message. */
export function appendContent(content: string): void {
  if (!content) return;
  finishThinking();
  const msg = getLastAssistantMessage();
  if (msg) {
    msg.content += content;
    syncSessionState();
    // Only the transcript changed: key the notification so sidebar/settings/
    // market subscribers are not woken for every token.
    emit("messages");
  }
}

/**
 * Atomic append of a text delta — records the "text" segment and appends
 * content in a single emit(). Use this from stream.ts for text_delta events.
 */
/** Appends a text delta to the last assistant message. */
export function appendTextDelta(text: string, sessionId = state.sessionId): void {
  if (!text) return;
  // Defense-in-depth: never write a token to a different session's snapshot
  // than the one the event claims to belong to.  Prevents cross-session
  // contamination if the outer stream filter is bypassed.
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return;
  finishThinking();
  const msg = getLastAssistantMessage(sessionId);
  if (!msg) return;
  const last = msg.segments[msg.segments.length - 1];
  if (!last || last.kind !== "text") {
    msg.segments.push({ kind: "text", text: text });
  } else {
    last.text = (last.text || "") + text;
  }
  msg.content += text;
  syncSessionState(sessionId);
  // Streaming hot path: key the notification so only transcript subscribers
  // run, instead of every state subscriber in the renderer.
  emit("messages");
}

/**
 * Commits one complete Firmiana answer block.
 *
 * Firmiana never streams: a block is written once, when it is finished.  The user
 * may already have sent the next message (it queues behind this reply), so the
 * block must keep landing in the running reply's bubble instead of opening a
 * new one below the queued message.  When the turn has no bubble yet, one is
 * created just above the queued bubble to preserve chronological order.
 */
export function appendFirmianaTextBlock(text: string, sessionId = state.sessionId): void {
  if (!text) return;
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return;
  finishThinking();
  const msgs = getOrCreateSessionSnapshot(sessionId).messages;
  let msg: Message | undefined;
  for (let i = msgs.length - 1; i >= 0; i--) {
    // A compaction notice closes the pre-compact assistant segment; text
    // arriving after it must start a fresh block below the strip instead of
    // being appended above the notice in the earlier bubble.
    if (msgs[i].role === "notice") break;
    if (msgs[i].role === "assistant") { msg = msgs[i]; break; }
  }
  if (!msg) {
    msg = startAssistantMessage(sessionId);
    const list = getOrCreateSessionSnapshot(sessionId).messages;
    const at = list.indexOf(msg);
    const echoIdx = list.findIndex(m => m.role === "user" && m.pendingEcho);
    if (at >= 0 && echoIdx >= 0 && echoIdx < at) {
      list.splice(at, 1);
      list.splice(echoIdx, 0, msg);
    }
  }
  const last = msg.segments[msg.segments.length - 1];
  if (!last || last.kind !== "text") {
    msg.segments.push({ kind: "text", text });
  } else {
    last.text = (last.text || "") + text;
  }
  msg.content += text;
  syncSessionState(sessionId);
  emit("messages");
}

/**
 * Starts a queued turn in place.
 *
 * Firmiana paints a prompt's bubble the moment it is sent, so a queued prompt
 * already has its bubble in the transcript: this adopts that bubble and starts
 * the reply directly under it.  Anything else (every non-Firmiana session, or a
 * prompt sent while the renderer was not showing it) falls back to the plain
 * "add user bubble, then reply" pair.
 */
export function beginQueuedTurn(prompt: string, mode?: string): void {
  const snapshot = getOrCreateSessionSnapshot(state.sessionId);
  const echoIdx = snapshot.messages.findIndex(
    m => m.role === "user" && m.pendingEcho && (m.content || "").trim() === (prompt || "").trim(),
  );
  const asst = startAssistantMessage();
  const list = getOrCreateSessionSnapshot(state.sessionId).messages;
  if (echoIdx >= 0) {
    list[echoIdx].pendingEcho = false;
    const at = list.indexOf(asst);
    if (at >= 0 && echoIdx + 1 < at) {
      list.splice(at, 1);
      list.splice(echoIdx + 1, 0, asst);
    }
  } else {
    addUserMessage(prompt, mode);
    const fresh = getOrCreateSessionSnapshot(state.sessionId).messages;
    const at = fresh.indexOf(asst);
    const userIdx = fresh.length - 1;
    if (at >= 0 && at < userIdx) {
      fresh.splice(at, 1);
      fresh.splice(userIdx, 0, asst);
    }
  }
  syncSessionState(state.sessionId);
  emit();
}

/**
 * Atomic append of a thinking delta — records the "thinking" segment and
 * appends content in a single emit(). Use this from stream.ts for thinking_delta events.
 */
/** Appends a reasoning/thinking delta to the last assistant message. */
export function appendThinkingDelta(text: string, sessionId = state.sessionId): void {
  if (!text) return;
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return;
  const msg = getLastAssistantMessage(sessionId);
  if (!msg) return;
  if (!msg.thinking) {
    beginThinking();
  }
  const last = msg.segments[msg.segments.length - 1];
  if (!last || last.kind !== "thinking") {
    msg.segments.push({ kind: "thinking", text: text });
  } else {
    last.text = (last.text || "") + text;
  }
  msg.thinking = (msg.thinking ?? "") + text;
  syncSessionState(sessionId);
  emit("messages");
}

/** Appends a complete reasoning/thinking block to the last assistant message. */
export function appendThinking(text: string): void {
  if (!text) return;
  const msg = getLastAssistantMessage();
  if (msg) {
    if (!msg.thinking) {
      beginThinking();
    }
    msg.thinking = (msg.thinking ?? "") + text;
    syncSessionState();
    emit();
  }
}

/** Compute the prompt-cache hit rate (0..1) for one turn's usage payload.
 *
 * ``input_tokens_total`` (written by the backend's ``normalize_usage``) is
 * the canonical full prompt token count: uncached input + cache read +
 * cache write.  Legacy payloads lack it:
 * - Anthropic-style payloads report uncached ``input_tokens`` only, so the
 *   prompt total is rebuilt when cache creation exists or cache reads exceed
 *   ``input_tokens``.
 * - DeepSeek-style payloads keep ``total_tokens === input + output`` with
 *   ``input_tokens`` already the full prompt, and old normalization summed
 *   alias fields for the same cache count (``prompt_cache_hit_tokens`` +
 *   ``prompt_tokens_details.cached_tokens``).  A cache read above
 *   ``input_tokens`` that still satisfies the OpenAI total-token identity is
 *   therefore a double count: the true hit count is half of it.
 * Returns ``undefined`` when the payload carries no token figures at all.
 */
export function cacheHitRateFromUsage(u: Record<string, unknown> | null | undefined): number | undefined {
  if (!u || typeof u !== "object") return undefined;
  const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) && v > 0 ? v : 0);
  const input = num(u.input_tokens ?? u.prompt_tokens);
  const output = num(u.output_tokens ?? u.completion_tokens);
  let hit = num(u.cache_read_input_tokens);
  const creation = num(u.cache_creation_input_tokens);
  const rawTotal = num(u.input_tokens_total);
  const reportedTotal = num(u.total_tokens);
  if (!input && !hit && !creation && !rawTotal) return undefined;
  let total: number;
  if (rawTotal > 0) {
    total = rawTotal;
  } else {
    const openaiTotalIdentity =
      creation === 0 &&
      hit > input &&
      hit <= input * 2 + 64 &&
      reportedTotal > 0 &&
      Math.abs(reportedTotal - (input + output)) <= Math.max(2, input * 0.01);
    if (openaiTotalIdentity) {
      hit = Math.min(input, Math.floor(hit / 2));
      total = input;
    } else {
      total = creation > 0 || hit > input ? input + hit + creation : input;
    }
  }
  total = Math.max(total, hit);
  if (total <= 0) return 0;
  return Math.max(0, Math.min(1, Math.min(hit, total) / total));
}

/** Finalizes the assistant message, recording token usage if provided. */
export function finishAssistantMessage(tokenUsage?: TurnTokenUsage, sessionId = state.sessionId): void {
  const msg = getLastAssistantMessage(sessionId);
  if (msg) {
    msg.isStreaming = false;
    if (tokenUsage) {
      msg.tokenUsage = tokenUsage;
    }
    // Sweep any tool calls that never received a tool_result (crashed/cancelled)
    // so the UI doesn't sit in "waiting" forever.
    for (const tc of msg.toolCalls) {
      if (tc.status !== "done") {
        tc.status = "done";
        if (tc.result === undefined) {
          tc.result = t("general.noResult");
          tc.isError = true;
        }
      }
    }
    syncSessionState(sessionId);
    emit();
  }
}

/** Adds a tool-call record to the (active) session. */
export function addToolCall(tc: ToolCallState, sessionId = state.sessionId): void {
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return;
  const msg = getLastAssistantMessage(sessionId);
  if (msg) {
    msg.toolCalls.push(tc);
    syncSessionState(sessionId);
    emit();
  }
}

/** Resolves one tool call by id, preferring an exact renderer-id match over a
 *  backend-protocol-id match.  Several backends mint request-local protocol ids
 *  ("call_0", "call_1", "call_2") that repeat on every request, so a restored
 *  card's ``backendId`` can equal a later event's id; the exact pass keeps live
 *  events on their own card instead of rewriting the earliest match. */
function resolveToolCall(id: string, sessionId: string): ToolCallState | null {
  if (!id) return null;
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  for (const msg of snapshot.messages) {
    for (const tc of msg.toolCalls) if (tc.id === id) return tc;
  }
  for (const msg of snapshot.messages) {
    for (const tc of msg.toolCalls) if (tc.backendId === id) return tc;
  }
  return null;
}

/** Updates an existing tool call by id (status/result/params). */
export function updateToolCall(
  id: string,
  patch: Partial<ToolCallState>,
  sessionId = state.sessionId
): void {
  if (sessionId && state.sessionId && sessionId !== state.sessionId) return;
  const tc = resolveToolCall(id, sessionId);
  if (tc) {
    Object.assign(tc, patch);
    syncSessionState(sessionId);
    emit();
  }
}

/** Sets the session state ("idle" | "running" | "awaiting_approval" |
 *  "permission" | "done") for the (active) session, keeping the derived
 *  running flag in sync. */
export function setSessionState(state_val: string, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  // Only live states count as running; "done" is a finished (blue) indicator
  // that must not resurrect the running flag.
  snapshot.running = state_val === "running" || state_val === "awaiting_approval" || state_val === "permission";
  snapshot.sessionState = state_val as SessionState;
  syncSessionState(sessionId);
  const sid = sessionId;
  if (sid) {
    const nextList = state.sessionsList.map(e =>
      e.session_id === sid ? { ...e, state: state_val as SessionState } : e
    );
    const nextAll = (state.allSessions || []).map(e =>
      e.session_id === sid ? { ...e, state: state_val as SessionState } : e
    );
    _sessionsListSig = _sessionsSignature(nextList);
    _allSessionsSig = _sessionsSignature(nextAll);
    update({ sessionsList: nextList, allSessions: nextAll });
  }
  emit();
}

/** Sets the currently active (expanded) tool-call id for the detail panel. */
export function setActiveToolId(id: string | null): void {
  update({ activeToolId: id });
}

/** Sets the sub-agent view tool call (currently opened sub-agent panel). */
export function setSubAgentView(tc: import("./types.js").ToolCallState | null): void {
  update({ subAgentView: tc });
}

type SubAgentBreadcrumbEntry = {
  sessionId: string;
  name: string;
  toolCallId: string;
  parentToolCallId: string | null;
  /** Selected task within a multi-task agent run. */
  taskIndex?: number;
};

/** Returns the current sub-agent breadcrumb trail. */
export function getSubAgentBreadcrumb(): SubAgentBreadcrumbEntry[] {
  return state.subAgentBreadcrumb;
}

/** Pushes a sub-agent breadcrumb entry. */
export function pushSubAgentBreadcrumb(entry: SubAgentBreadcrumbEntry): void {
  const MAX_DEPTH = 4;
  // Dedupe: if a crumb with the same toolCallId already exists, replace it
  // rather than appending. This prevents the breadcrumb from accumulating
  // duplicate entries when the user re-opens the same sub-agent.
  const existing_idx = state.subAgentBreadcrumb.findIndex(
    (c) => c.toolCallId === entry.toolCallId
  );
  if (existing_idx >= 0) {
    const next = state.subAgentBreadcrumb.slice();
    next[existing_idx] = entry;
    update({ subAgentBreadcrumb: next });
    return;
  }
  const crumb = [...state.subAgentBreadcrumb, entry].slice(-MAX_DEPTH);
  update({ subAgentBreadcrumb: crumb });
}

/** Pops the top sub-agent breadcrumb entry, or `null` if empty. */
export function popSubAgentBreadcrumb(): SubAgentBreadcrumbEntry | null {
  if (state.subAgentBreadcrumb.length === 0) return null;
  const popped = state.subAgentBreadcrumb[state.subAgentBreadcrumb.length - 1];
  update({ subAgentBreadcrumb: state.subAgentBreadcrumb.slice(0, -1) });
  return popped;
}

/** Clears the entire sub-agent breadcrumb trail. */
/** Stable keys for per-view scroll memory (root session vs. sub-agent view). */
export function rootScrollKey(sid: string): string {
  return `root:${sid}`;
}

export function subScrollKey(sid: string, toolCallId: string): string {
  return `sub:${sid}:${toolCallId}`;
}

export function viewScrollKey(st: any): string {
  if (st.subAgentView) return subScrollKey(st.sessionId, st.subAgentView.id);
  return rootScrollKey(st.sessionId);
}

/** Clears the entire sub-agent breadcrumb trail. */
export function clearSubAgentBreadcrumb(): void {
  update({ subAgentBreadcrumb: [] });
}

/** Replaces the whole sub-agent breadcrumb trail. */

/** Resets to a specific breadcrumb index, returning the popped entry. */
export function resetToSubAgentBreadcrumbIndex(index: number): SubAgentBreadcrumbEntry | null {
  if (index < 0 || index >= state.subAgentBreadcrumb.length) return null;
  const target = state.subAgentBreadcrumb[index];
  // Truncate to [0..index] -- the user is now "at" stack[index], so the
  // stack above it is discarded. This matches the on-screen order: clicking
  // the N-th crumb should not leave crumbs N+1..end visible.
  update({ subAgentBreadcrumb: state.subAgentBreadcrumb.slice(0, index + 1) });
  return target;
}

/** Replaces the user settings object. */
export function setSettings(settings: Record<string, unknown>): void {
  update({ settings });
}

const SEARCH_FILTER_KEY = "encre-search-filter";
/** Persists the search-filter toggle set and notifies subscribers. */
export function setSearchFilter(f: SearchFilter): void {
  try {
    localStorage.setItem(SEARCH_FILTER_KEY, JSON.stringify(f));
  } catch {
    /* storage may be unavailable; in-memory value still updates */
  }
  update({ searchFilter: f });
}

/**
 * Normalizes a persisted on/off setting to a boolean.
 *
 * Settings are persisted as the strings `"true"`/`"false"` (sent by the
 * settings panel toggles) but may also arrive as real booleans from the
 * backend `config_data` payload.  This helper treats both `"true"` and
 * `true` as enabled so callers don't have to special-case the type.
 */
export function isEnabled(value: unknown): boolean {
  return value === true || value === "true";
}

/** Replaces the tool-permission policies. */
export function setPermissionPolicies(policies: import("./types.js").PermissionPolicies): void {
  update({ permissionPolicies: policies });
}

/**
 * Single funnel for opening any URL from the renderer UI.
 *
 * Every non-`file:` URL must go through here so the user's
 * `default_link_behavior` setting (Encre Agent Desktop Subwindow / ESD sub-app vs. system browser) is always
 * honored — regardless of which panel or view the link lives in. `file:` URLs
 * are deliberately ignored: they belong to dedicated internal flows (info
 * pages, markdown previews) and must never be re-routed. Non-web schemes
 * (e.g. `mailto:`) can only be handled by the OS, so they always go to the
 * system handler.
 */
export async function openRoutedLink(rawUrl: string, label?: string): Promise<boolean> {
  if (!rawUrl) return false;
  let url = rawUrl.trim();
  if (!url || /^file:/i.test(url)) return false;
  if (/^www\./i.test(url)) url = "https://" + url;
  let protocol = "";
  try {
    protocol = new URL(url).protocol;
  } catch {
    return false; // Not a parseable URL — nothing sensible to open.
  }
  const api = (window as any).electronAPI;
  const openInBrowser = async (): Promise<boolean> => {
    if (!api) {
      try {
        return !!window.open(url, "_blank");
      } catch {
        return false;
      }
    }
    if (api.openExternal) {
      try {
        if (await api.openExternal(url)) return true;
      } catch {
        // fall through to window.open below
      }
    }
    try {
      return !!window.open(url, "_blank");
    } catch {
      return false;
    }
  };
  const reportFailure = (): false => {
    showToast(t("common.openLinkFailed", { url }), "", "error");
    return false;
  };
  if (!api) return (await openInBrowser()) || reportFailure();
  if (protocol !== "http:" && protocol !== "https:") {
    return (await openInBrowser()) || reportFailure();
  }
  const behavior = (state.settings.default_link_behavior as string) || "system";
  if (behavior === "in_app" && api.openChildWindow) {
    try {
      await api.openChildWindow(url, label || url);
      return true;
    } catch {
      // ESD failed to open — fall back to the system browser instead of
      // leaving the user with a dead link.
    }
  }
  return (await openInBrowser()) || reportFailure();
}

/** Sets the concrete resolved theme (`dark`/`light`). */
export function setTheme(theme: "dark" | "light"): void {
  update({ theme });
  document.documentElement.setAttribute("data-theme", theme);
}

/** Sets the user's theme preference (`system`/`dark`/`light`). */
export function setThemePreference(pref: "system" | "dark" | "light"): void {
  update({ themePreference: pref });
}

/** Colour skins shipped with the app — the keys of themes/<skin>.css. */
export const THEME_SKINS = [
  "ink", "song", "zhu", "indigo",
] as const;

/** Skin ids removed in the V6 palette convergence, mapped to their closest
 *  replacement. Applied wherever a persisted skin id is read so an old
 *  profile keeps a valid skin instead of falling back to ink. */
export const LEGACY_SKIN_MAP: Record<string, string> = {
  spring: "zhu", autumn: "zhu", sunset: "zhu", honey: "zhu",
  winter: "indigo", grass: "song",
};

/**
 * Sets the active colour skin and mirrors it onto `<html data-skin>`.
 * The palettes themselves live in themes/<skin>.css; the light/dark mode
 * keeps riding on [data-theme], so every existing mode-level override
 * keeps working unchanged.
 */
export function setThemeSkin(skin: string): void {
  update({ themeSkin: skin });
  document.documentElement.setAttribute("data-skin", skin);
}

/** Generates a random unique id. */
export function generateId(): string {
  return crypto.randomUUID();
}

/** Finds a tool call by id in the (active) session. */
export function findToolCall(id: string, sessionId = state.sessionId): ToolCallState | null {
  return resolveToolCall(id, sessionId);
}

/** Sets the telemetry summary data for the (active) session. */
export function setTelemetry(data: TelemetryData, sessionId = state.sessionId): void {
  if (!sessionId) return;
  // Persist to per-session snapshot so the canvas panel survives
  // session switches and refreshes.
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.telemetry = data;
  if (sessionId === state.sessionId) {
    state.telemetry = data;
    emit();
  }
}

/** Sets the usage-stats data (or `null` to clear). */
export function setUsageStats(data: UsageStatsData | null): void {
  update({ usageStats: data });
}

/** Sets the token usage for the (active) session. */
export function setTokenUsage(data: TokenUsage, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  const prev = snapshot.tokenUsage ?? { input_tokens: 0, output_tokens: 0, total_tokens: 0 };
  snapshot.tokenUsage = {
    input_tokens: prev.input_tokens + data.input_tokens,
    output_tokens: prev.output_tokens + data.output_tokens,
    total_tokens: prev.total_tokens + data.total_tokens,
  };
  syncSessionState(sessionId);
  emit();
}

// ── Attachments ──────────────────────────────────────────────────────────

/** Adds attachment records to the composer state.
 *
 *  Duplicate paths are skipped: the rollback paths can fire twice for the
 *  same message (local edit restore + the async ``rollback_checkout``
 *  broadcast), and blindly pushing would stack identical chips and make
 *  the next send carry the attachment more than once. */
/** Canonical identity for an attachment: the concrete file location, never
 *  the display name.  Two different files both called `1.txt` stay distinct. */
export function attachmentPathKey(path: string): string {
  return (path || "").replace(/\\/g, "/").replace(/\/+/g, "/").replace(/\/+$/, "").toLowerCase();
}

export function addAttachments(items: AttachmentMeta[]): AttachmentMeta[] {
  const added: AttachmentMeta[] = [];
  const seen = new Set(state.attachments.map((a) => attachmentPathKey(a.path || "")));
  for (const item of items) {
    const key = item.path ? attachmentPathKey(item.path) : "";
    if (key && seen.has(key)) continue;
    if (key) seen.add(key);
    state.attachments.push(item);
    added.push(item);
  }
  if (added.length > 0) emit();
  return added;
}

/** Clears all attachments. */
export function clearAttachments(): void {
  state.attachments = [];
  emit();
}

/** Removes a single attachment by path. */
export function removeAttachment(path: string): void {
  state.attachments = state.attachments.filter((a) => a.path !== path);
  emit();
}

// ── Plan ──────────────────────────────────────────────────────────────────

/** Sets the plan items for the (active) session. */
export function setPlanItems(items: PlanItem[], sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.planItems = items;
  syncSessionState(sessionId);
  emit();
}

/** Mirrors the backend-confirmed goal mode for the (active) session. */
export function setGoalModeActive(active: boolean, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.goalModeActive = active;
  syncSessionState(sessionId);
  emit();
}

/** Patches a single plan item by id. */
export function updatePlanItem(id: string, patch: Partial<PlanItem>): void {
  const updated = state.planItems.map((item) =>
    item.id === id ? { ...item, ...patch } : item
  );
  setPlanItems(updated);
}

/** Replaces the artifacts list for the (active) session. */
export function setArtifacts(artifacts: import("./types.js").ArtifactItem[], sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.artifacts = artifacts;
  syncSessionState(sessionId);
  emit();
}

/** Append new artifacts, deduplicating by path. Used for streaming artifacts_update events. */
/** Appends artifacts to the (active) session's list. */
export function appendArtifacts(newArtifacts: import("./types.js").ArtifactItem[], sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  const existing = new Set(snapshot.artifacts.map(a => a.path));
  const toAdd = newArtifacts.filter(a => !existing.has(a.path));
  if (toAdd.length > 0) {
    snapshot.artifacts = [...snapshot.artifacts, ...toAdd];
    syncSessionState(sessionId);
    emit();
  }
}

/** Replaces the references list for the (active) session. */
export function setReferences(references: import("./types.js").ReferenceItem[], sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.references = references;
  syncSessionState(sessionId);
  emit();
}

/** Appends references to the (active) session's list. */
export function appendReferences(newRefs: import("./types.js").ReferenceItem[], sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.references = [...(snapshot.references || []), ...newRefs];
  syncSessionState(sessionId);
  emit();
}

/** Records a context-compaction-starting event for the (active) session. */
export function addCompactStartingEvent(
  noticeId: string,
  anchorId: string,
  sessionId = state.sessionId,
  anchorMessageId = "",
  anchorSegmentIndex = -1,
): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  // Only one compaction can be active per session.  Replacing instead of
  // appending lets an optimistic local "compressing" line adopt the
  // backend's notice id/anchor when the real compact_starting arrives.
  snapshot.compactStartingEvents = [
    { timestamp: Date.now(), noticeId, anchorId, anchorMessageId, anchorSegmentIndex },
  ];
  syncSessionState(sessionId);
  emit();
}

/** Clears compact-starting events.
 *
 *  With a *noticeId* only that one indicator is dismissed (the compaction
 *  it describes finished or failed); without one every indicator goes --
 *  the session was reset or the turn ended.  Ids the session never saw are
 *  a no-op, so a late ``compact_failed`` cannot wipe a live indicator. */
export function clearCompactStartingEvents(noticeId = "", sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  if (!noticeId) {
    if (snapshot.compactStartingEvents.length === 0) return;
    snapshot.compactStartingEvents = [];
  } else {
    const before = snapshot.compactStartingEvents.length;
    snapshot.compactStartingEvents = snapshot.compactStartingEvents.filter(
      (e) => e.noticeId !== noticeId,
    );
    if (snapshot.compactStartingEvents.length === before) return;
  }
  syncSessionState(sessionId);
  emit();
}

/** Appends a live compaction notice inside the owning conversation round.
 *
 *  The record uses the dedicated ``notice`` role (never ``user``), so every
 *  user-turn ordinal, rollback target and assistant-continuation check ignores
 *  it automatically. Its persisted backend twin arrives as the same
 *  ``compact_notice`` record on reload, and the shared server id dedupes the
 *  live and restored copies. */
export function appendCompactNotice(
  payload: Record<string, unknown>,
  sessionId = state.sessionId,
): string {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  const id = String(payload.id || `compact-${Date.now()}`);
  const ts = Number(payload.timestamp) || Date.now();
  // Dedupe: a reload that already carries the notice must not stack a
  // second copy on top of the live one.
  if (snapshot.messages.some((m) => m.serverId === id)) return id;
  const msg: import("./types.js").Message = {
    id: `m:${id}`,
    role: "notice",
    content: "",
    isStreaming: false,
    toolCalls: [],
    segments: [],
    timestamp: ts,
    mode: "compact",
    serverId: id,
    anchorId: String(payload.anchor_id || ""),
    anchorMessageId: String(payload.anchor_message_id || ""),
    anchorSegmentIndex: typeof payload.anchor_segment_index === "number" ? payload.anchor_segment_index : -1,
    compactStats: {
      oldTokens: Number(payload.old_tokens) || 0,
      newTokens: Number(payload.new_tokens) || 0,
      oldCount: Number(payload.old_count) || 0,
      newCount: Number(payload.new_count) || 0,
    },
  };
  // Anchor resolution: right after the backend's anchor message when present.
  // A trailing empty assistant placeholder still belongs before the notice
  // (its header leads the round; the post-compact response renders below the
  // strip). When the anchor is not a client message (e.g. a tool-result wire
  // entry folded into its assistant message), the notice belongs at the live
  // edge -- the compaction just consumed everything shown so far.
  const anchorId = String(payload.anchor_id || "");
  let insertAfter = anchorId
    ? snapshot.messages.findIndex((m) => m.serverId === anchorId)
    : -1;
  if (insertAfter < 0) {
    insertAfter = snapshot.messages.length - 1;
  } else {
    while (insertAfter + 1 < snapshot.messages.length) {
      const next = snapshot.messages[insertAfter + 1];
      const emptyStreaming = next.role === "assistant"
        && next.isStreaming
        && !next.content.trim()
        && next.segments.length === 0
        && next.toolCalls.length === 0;
      if (!emptyStreaming) break;
      insertAfter++;
    }
  }
  snapshot.messages = [
    ...snapshot.messages.slice(0, insertAfter + 1),
    msg,
    ...snapshot.messages.slice(insertAfter + 1),
  ];
  syncSessionState(sessionId);
  emit();
  return id;
}

/** Records the in-flight retry notice for the (active) session. */
export function setRetryNotice(info: import("./types.js").RetryNoticeInfo, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.retryNotice = info;
  syncSessionState(sessionId);
  emit();
}

/** Drops the in-flight retry notice once the retried attempt produces output
 *  (or the turn ends).  No-op when there is nothing to clear, so the
 *  per-token clear calls in the streaming handlers stay cheap. */
export function clearRetryNotice(sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  if (!snapshot.retryNotice) return;
  snapshot.retryNotice = null;
  syncSessionState(sessionId);
  emit();
}

/** Records a context-compaction event for the (active) session. */
export function addCompactEvent(evt: import("./types.js").CompactInfo, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.compactEvents = [...snapshot.compactEvents, evt];
  syncSessionState(sessionId);
  emit();
}

/** Sets the agent-state snapshot for the (active) session. */
export function setAgentState(agentState: import("./types.js").AgentStateSnapshot, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.agentState = agentState;
  syncSessionState(sessionId);
  emit();
}

/** Clears all context-compaction events. */
export function clearCompactEvents(): void {
  const snapshot = getOrCreateSessionSnapshot();
  snapshot.compactEvents = [];
  syncSessionState();
  emit();
}

export function addSystemMessage(info: { content: string; kind: string; sessionId: string }): void {
  const sessionId = info.sessionId || state.sessionId;
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.systemMessages = [...(snapshot.systemMessages || []), {
    content: info.content,
    kind: info.kind,
    timestamp: Date.now(),
  }];
  syncSessionState(sessionId);
  emit();
}

// ── Spec / Spec Update ──────────────────────────────────────────────────────

export function updateSpec(spec: any, sessionId?: string): void {
  const sid = sessionId || state.sessionId;
  const snapshot = getOrCreateSessionSnapshot(sid);
  snapshot.spec = spec;
  syncSessionState(sid);
  emit();
}

export function updateReview(data: import("./types.js").ReviewData | null, sessionId?: string): void {
  const sid = sessionId || state.sessionId;
  const snapshot = getOrCreateSessionSnapshot(sid);
  snapshot.reviewCard = data;
  syncSessionState(sid);
  emit();
}

// ── Notifications ─────────────────────────────────────────────────────────

/** Resets per-session chat fields (messages, plans, telemetry, …) for the active session. */
export function resetChat(): void {
  state.sessionId = "";
  state.sessionStore[""] = createEmptySessionSnapshot();
  syncActiveSessionState();
  state.activeToolId = null;
  state.telemetry = null;
  state.inputMode = "";
  state.pendingQueueCount = 0;
  state.queuedPrompts = [];
  state.subAgentView = null;
  state.subAgentBreadcrumb = [];
  // Clear automation sub-agent flags so the session bar label resets
  (window as any).__isAutomationView = false;
  emit();
}

/** Adds a notification to the store. */
export function addNotification(item: NotificationItem): void {
  state.notifications.push(item);
  emit();
  scheduleNotificationSave();
}

/** Shows a transient toast for a notification (delegates to the controller). */
export function showToast(
  title: string,
  message: string,
  type: NotificationItem["type"] = "info",
  source?: string,
  media?: NotificationItem["media"]
): void {
  const displayMessage = message ? `${title}: ${message}` : title;
  addNotification({
    id: crypto.randomUUID(),
    type,
    title: displayMessage,
    message,
    source: source || t("general.sourceEncre"),
    timestamp: Date.now(),
    read: false,
    media,
  });
}

/** Marks all notifications as read. */
export function markNotificationsRead(): void {
  const updated = state.notifications.map((n) => ({ ...n, read: true }));
  update({ notifications: updated });
  scheduleNotificationSave();
}

/**
 * Marks a single notification (by id) as read.
 * No-op when the id is unknown or the item is already read, so callers can
 * invoke it unconditionally (e.g. on open) without emitting/persisting churn.
 */
export function markOneNotificationRead(id: string): void {
  const target = state.notifications.find((n) => n.id === id);
  if (!target || target.read) return;
  const updated = state.notifications.map((n) =>
    n.id === id ? { ...n, read: true } : n
  );
  update({ notifications: updated });
  scheduleNotificationSave();
}

/** Dismisses (removes) a notification by id. */
export function dismissNotification(id: string): void {
  update({ notifications: state.notifications.filter((n) => n.id !== id) });
  scheduleNotificationSave();
}

/** Clears all notifications. */
export function clearAllNotifications(): void {
  update({ notifications: [] });
  scheduleNotificationSave();
}

/** Returns the number of unread notifications. */
export function getUnreadCount(): number {
  return state.notifications.filter((n) => !n.read).length;
}

// ── Notification Persistence ───────────────────────────────────────────────

let _notificationsFilePath: string | null = null;
let _persistReady = false;
let _persistDirty = false;

function scheduleNotificationSave(): void {
  _persistDirty = true;
  if (!_persistReady) return;
  debouncePersist();
}

let _saveTimer: ReturnType<typeof setTimeout> | null = null;
function debouncePersist(): void {
  if (_saveTimer) clearTimeout(_saveTimer);
  _saveTimer = setTimeout(() => persistNotifications(), 500);
}

async function persistNotifications(): Promise<void> {
  if (!_persistDirty || !_notificationsFilePath) return;
  _persistDirty = false;
  try {
    const { encrypt, isReady } = await import("./crypto.js");
    if (!isReady()) return; // crypto not ready — keep dirty flag to retry later
    const json = JSON.stringify(state.notifications);
    const data = await encrypt(json);
    await window.electronAPI?.writeFile(_notificationsFilePath, data);
  } catch {
    _persistDirty = true; // retry next time
  }
}

/** Loads persisted notifications from storage and seeds the store. */
export async function initNotificationPersistence(onLoaded?: () => void): Promise<void> {
  try {
    const appPath = await window.electronAPI?.getAppPath();
    if (appPath) {
      _notificationsFilePath = appPath + "/config/notifications.enc";
      const raw = await window.electronAPI?.readFile(_notificationsFilePath);
      if (raw) {
        const { decrypt } = await import("./crypto.js");
        const json = await decrypt(raw.content);
        const items = tryParseJson<unknown>(json);
        if (Array.isArray(items)) {
          state.notifications = items;
          emit();
          onLoaded?.();
        }
      }
    }
  } catch {
    // Corrupted file or first run — start fresh
  } finally {
    if (markDataArrived("notifications")) emit();
    _persistReady = true;
    if (_persistDirty && _notificationsFilePath) debouncePersist();
  }
}

// ── Models ──────────────────────────────────────────────────────────────────

/** Sets the list of available model ids. */
export function setAvailableModels(models: string[]): void {
  update({ availableModels: models });
}

/** Sets the current composer input mode. */
export function setInputMode(mode: string): void {
  update({ inputMode: mode });
}

/** Restore a mode chip into the prompt input and sync state. */
/** Restores the input-mode chip UI for a given mode. */
export function restoreInputModeChip(mode: string): void {
  setInputMode(mode);
  const input = document.getElementById("prompt-input") as HTMLElement | null;
  if (!input) return;

  const modeDef = findSessionMode(mode);
  const label = modeDef ? modeDef.title || modeChipLabel(mode) : modeChipLabel(mode);
  const icon = modeDef ? (modeDef.icon || "") : "list-checks";

  // Session-mode selection is still a slash command chip; data-session-mode
  // only tells submit to send the mode payload and goal/spec mutual exclusion.
  const chip = buildChip({
    className: "command-chip",
    attrs: { "data-command": modeDef?.id || mode, "data-session-mode": mode },
    icon,
    label,
  });
  // Draft-level close (removeInlineModeCommand) — the restored chip is an
  // editable draft; ending the persistent mode globally is the toolbar ×.
  wireChipClose(chip, () => (window as any).__app?.removeInlineModeCommand?.());
  insertChip(input, chip, { placement: "mode", replaceSelector: MODE_CHIP_SELECTOR });

  if ((window as any).lucide) {
    (window as any).lucide.createIcons({ root: chip });
  }

  // Sync input area styling (the persistent MODE display lives in the
  // pending dock's mode bar now — no toolbar chip to mirror into).
  const area = document.getElementById("input-area");
  if (area) area.setAttribute("data-input-mode", mode);
}

/** Restore a sticky command chip into the prompt input after a rollback.
 *
 *  Mirrors the inline chip produced by the App's insertCommandChip path so a
 *  rolled-back ``<command>name</command>`` message re-appears as a rendered
 *  chip (not raw text).  Also mirrors the App's ``_activeCommand`` slot so
 *  the toolbar command chip and input-area styling stay in sync — the same
 *  path the ``command_changed`` event uses. */
export function restoreInputCommandChip(name: string): void {
  const input = document.getElementById("prompt-input") as HTMLElement | null;
  if (!input) return;

  const isResource = /^(skill|subagent|rule|connector|doc):/.test(name);
  if (!isResource) {
    const old = input.querySelector(".command-chip[data-command]");
    if (old) removeChipWithSeparator(old);
  }

  const app0 = (window as any).__app;
  const cmd = findSlashCommand(name) || app0?.resolveCommandChipMeta?.(name);
  const label = cmd ? commandChipLabel(cmd) : name;
  const icon = cmd ? (cmd.icon || "") : "wand-2";

  const chip = buildChip({ className: "command-chip", attrs: { "data-command": name }, icon, label });
  // Shared delegation — see ui/chip.ts for why the icon element cannot carry
  // the listener (lucide swaps it for an <svg>).
  wireChipClose(chip, () => (window as any).__app?.deactivateCommandChip?.());
  if (isResource) {
    insertChip(input, chip, { placement: "caret", replaceSelector: resourceChipSelectorForCommand(name) });
  } else {
    input.insertBefore(chip, input.firstChild);
  }

  if ((window as any).lucide) {
    (window as any).lucide.createIcons({ root: chip });
  }

  // Mirror into the App instance (same shape as command_changed handling).
  const app = (window as any).__app;
  if (app) {
    app._activeCommand = { name, icon: cmd?.icon, title: cmd?.title };
    app._currentModeCommand = name;
    app.updateChipState?.();
  }
}

/** Global session cache for search. Unlike `sessionsList` it is never cleared
 *  on mode switches, so session search stays global across all modes.
 *  `mode` "merge" (default) unions with the existing cache (mode-scoped
 *  updates must not drop sessions from other modes); "replace" overwrites
 *  with an authoritative full listing (e.g. the tray `sessions_all` event). */
/** 32-bit FNV-1a over one string (no intermediate list allocation). */
function _hash32(text: string, seed: number): number {
  let h = seed >>> 0;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

/**
 * Stable identity of a session list for change detection.
 *
 * Two independent 32-bit hashes (64 bits total) give a compact signature
 * that is cheap to rebuild and compare on every sessions push (boot,
 * streaming, tray sync). Collision odds are negligible.
 */
function _sessionsSignature(list: import("./types.js").SessionEntryData[]): string {
  let h1 = 2166136261;
  let h2 = 0x811c9dc5 ^ 0x9e3779b9;
  for (const s of list) {
    const md = (s.metadata || {}) as Record<string, unknown>;
    const line = `${s.session_id}|${s.name || ""}|${(s.preview || "").slice(0, 80)}|${s.state || ""}|${s.last_active || 0}|${s.message_count || 0}|${s.channel || ""}|${s.source?.platform || ""}|${md.workspace_path || md.workspace || ""}`;
    h1 = _hash32(line, h1);
    h2 = _hash32(line, h2);
  }
  return `${list.length}:${h1}:${h2}`;
}

let _sessionsListSig = "";
let _allSessionsSig = "";

/**
 * Session ids optimistically deleted by this renderer.  A sessions_list /
 * sessions_all / tray snapshot built before the server processed the delete
 * can arrive after the optimistic row removal; without a tombstone it would
 * re-insert the row for a frame (or longer) and make deletion look delayed.
 * UUID session ids are never reused, so the tombstone is kept for a bounded
 * window and filtered from every list entry point.
 */
const _deletedSessionIds = new Map<string, number>();
const DELETED_SESSION_TOMBSTONE_MS = 30 * 60 * 1000;

function pruneDeletedSessionIds(now = Date.now()): void {
  for (const [sid, ts] of _deletedSessionIds) {
    if (now - ts > DELETED_SESSION_TOMBSTONE_MS) _deletedSessionIds.delete(sid);
  }
}

export function isSessionDeleted(sessionId: string): boolean {
  if (!sessionId) return false;
  pruneDeletedSessionIds();
  return _deletedSessionIds.has(sessionId);
}

/** Record a deletion and remove the session from every local list at once. */
export function markSessionDeleted(sessionId: string): void {
  if (!sessionId) return;
  _deletedSessionIds.set(sessionId, Date.now());
  removeSessionById(sessionId);
}

export function setAllSessions(
  sessions: import("./types.js").SessionEntryData[],
  mode: "merge" | "replace" = "merge",
): void {
  // This is the ONE full dual-channel store; sidebar, search and tray all read it.
  const filtered = sessions.filter(
    (s) =>
      // Autonomy self-run sessions are not conversations: keep them out of
      // the global search cache too (their entry point is the graph).
      (s.metadata as Record<string, unknown>)?.origin !== "autonomy" &&
      !String((s.metadata as Record<string, unknown>)?.origin_run || "") &&
      !String(s.session_id || "").startsWith("autonomy-") &&
      // Optimistically deleted rows are gone for good, even if a snapshot
      // built before the delete request arrives afterwards.
      !isSessionDeleted(s.session_id) &&
      // Empty shells are not searchable history either.
      (s.message_count || 0) > 0,
  );
  const normalized = preserveDoneStates(filtered, state.allSessions || []);
  if (mode === "replace") {
    const sig = _sessionsSignature(normalized);
    if (sig === _allSessionsSig) return;
    _allSessionsSig = sig;
    update({ allSessions: normalized });
    return;
  }
  const existing = state.allSessions || [];
  const seen = new Set<string>();
  const merged = [...normalized, ...existing].filter((s) => {
    if (!s || !s.session_id || seen.has(s.session_id)) return false;
    seen.add(s.session_id);
    return true;
  });
  const sig = _sessionsSignature(merged);
  if (sig === _allSessionsSig) return;
  _allSessionsSig = sig;
  update({ allSessions: merged });
}

/** Preserves locally finished ("done") indicators when a backend listing
 *  still reports the session as idle. Live states always replace them. */
function preserveDoneStates(
  sessions: import("./types.js").SessionEntryData[],
  previous: readonly import("./types.js").SessionEntryData[],
): import("./types.js").SessionEntryData[] {
  const prevStates = new Map(previous.map((s) => [s.session_id, s.state]));
  return sessions.map((s) =>
    s.state === "idle" && prevStates.get(s.session_id) === "done"
      ? { ...s, state: "done" as SessionState }
      : s,
  );
}

/** Visibility contract shared by the sidebar, search pool and tray. */
function _filterVisibleSessions(
  sessions: readonly import("./types.js").SessionEntryData[],
  channel?: string,
): import("./types.js").SessionEntryData[] {
  return dedupeSessions(sessions).filter((session) => {
    const ch = (session as { channel?: string }).channel || "normal";
    if (channel && ch !== channel) return false;
    // External-channel sessions (telegram, ...) never belong in the
    // normal/workspace sidebar lists.
    if (isExternalChannelSession(session.session_id)) return false;
    // Machine-initiated (autonomy) self-run sessions never belong to the
    // conversation surface: their only entry point is the work log.
    const meta = (session.metadata as Record<string, unknown> | undefined) || {};
    if (meta.origin === "autonomy" || String(meta.origin_run || "").length > 0) return false;
    if (String(session.session_id || "").startsWith("autonomy-")) return false;
    if (isSessionDeleted(session.session_id)) return false;
    if (ch !== "normal" && ch !== "workspace") return false;
    // A session only becomes "history" once it has at least one message:
    // brand-new empty sessions must not appear in "All tasks".
    return (session.message_count || 0) > 0;
  });
}

/** Returns the canonical entries for one channel (used by sidebar seeds and
 *  every surface that needs the full dual-channel session set). */
export function getChannelSessions(channel: "normal" | "workspace"): import("./types.js").SessionEntryData[] {
  return _filterVisibleSessions(state.allSessions || [], channel);
}

/** Replaces the sidebar session list for one channel and syncs that channel's
 *  slice of the canonical dual-channel session store in the same pass.
 *  Passing the channel explicitly matters during workspace transitions, where
 *  the view is seeded before ``workspaceMode`` flips. */
export function setSessionsList(
  sessions: import("./types.js").SessionEntryData[],
  channel?: "normal" | "workspace",
): void {
  const ch = channel || (state.workspaceMode === "workspace" ? "workspace" : "normal");
  const visible = _filterVisibleSessions(sessions, ch);
  // Preserve locally-finished ("done", blue) state across backend list
  // refreshes: the server only knows idle/running/awaiting, so an idle push
  // right after a run finished would otherwise wipe the blue dot. A new run
  // (running/awaiting) overwrites it naturally.
  const previousChannel = (state.allSessions || []).filter((s) => ((s.channel as string) || "normal") === ch);
  const kept = preserveDoneStates(visible, previousChannel.length ? previousChannel : state.sessionsList);
  // Rebuild the canonical dual-channel store in place: replace existing rows
  // of this channel in their original slots (dropping rows no longer in the
  // authoritative list), keep the other channel untouched, then append new
  // rows. This preserves the canonical order and avoids a second identical
  // publish after sessions_all.
  const previousAll = state.allSessions || [];
  const keptById = new Map(kept.map((s) => [s.session_id, s]));
  const mergedAll: import("./types.js").SessionEntryData[] = [];
  const seen = new Set<string>();
  for (const row of previousAll) {
    if (((row.channel as string) || "normal") === ch) {
      const updated = keptById.get(row.session_id);
      if (updated && !seen.has(updated.session_id)) {
        mergedAll.push(updated);
        seen.add(updated.session_id);
      }
    } else if (!seen.has(row.session_id)) {
      mergedAll.push(row);
      seen.add(row.session_id);
    }
  }
  for (const row of kept) {
    if (!seen.has(row.session_id)) {
      mergedAll.push(row);
      seen.add(row.session_id);
    }
  }
  const listSig = _sessionsSignature(kept);
  const allSig = _sessionsSignature(mergedAll);
  let changed = false;
  if (listSig !== _sessionsListSig) {
    _sessionsListSig = listSig;
    changed = true;
  }
  if (allSig !== _allSessionsSig) {
    _allSessionsSig = allSig;
    changed = true;
  }
  if (changed) update({ sessionsList: kept, allSessions: mergedAll });
}

/** Replaces the archived session list (workspace manager archive view). */
export function setArchivedSessions(sessions: import("./types.js").SessionEntryData[]): void {
  update({ archivedSessions: sessions || [] });
}

/** Optimistically remove an archived session from the archive view (e.g. on
 *  delete or after the backend confirms an unarchive). */
export function removeArchivedSessionById(sessionId: string): void {
  const sessions = state.archivedSessions.filter((s) => s.session_id !== sessionId);
  update({ archivedSessions: sessions });
}

/** Derives the tray popup payload from the canonical dual-channel session
 *  store (`allSessions` + `workspaces`).  Every mutation path publishes through
 *  the single `update()` hook — there is no parallel tray-side cache. */
function publishTraySessions(): void {
  const all = state.allSessions || [];
  const byRecency = (a: import("./types.js").SessionEntryData, b: import("./types.js").SessionEntryData) =>
    (b.last_active || 0) - (a.last_active || 0);
  const normal = all.filter((s) => ((s.channel as string) || "normal") === "normal").slice().sort(byRecency);
  const workspace = all.filter((s) => (s.channel as string) === "workspace").slice().sort(byRecency);
  let projected = buildTraySessionData(
    normal,
    workspace,
    state.workspaces,
  );
  // Demo mode: mask the name surface before it leaves the renderer (the tray
  // popup is a separate window fed over IPC). Switching uses session_id, so
  // masked names keep quick-switch fully functional.
  if (isDemoMode()) {
    const maskList = (list: typeof projected.normal) =>
      list.map((s) => ({ ...s, name: demoTaskName(s.session_id || s.name || "") }));
    projected = {
      normal: maskList(projected.normal),
      workspace: maskList(projected.workspace),
      workspaces: projected.workspaces.map((w) => ({ ...w, name: demoWorkspaceName(w.path || w.name) })),
    };
  }
  const sig =
    projected.normal.map((s) => `${s.session_id}:${s.state}:${s.name}:${s.last_active}`).join("|") +
    "#" +
    projected.workspace.map((s) => `${s.session_id}:${s.state}:${s.name}:${s.last_active}`).join("|") +
    "#" +
    projected.workspaces.map((w) => `${w.path}:${w.icon_data || ""}`).join("|");
  if (sig === _lastTraySig) return;
  _lastTraySig = sig;
  window.electronAPI?.traySessionsPublish?.(projected as any);
}

/** Removes a session from every sidebar/search/tray cache by id. */
export function removeSessionById(sessionId: string): void {
  const sessions = state.sessionsList.filter((s) => s.session_id !== sessionId);
  const allSessions = (state.allSessions || []).filter((s) => s.session_id !== sessionId);
  const history = state.automationHistory.filter((h: any) => h.session_id !== sessionId);
  // Keep the change-detection signatures in step with the optimistic removal,
  // otherwise a later identical backend push would be skipped and the row
  // would linger until some unrelated field changed.
  _sessionsListSig = _sessionsSignature(sessions);
  _allSessionsSig = _sessionsSignature(allSessions);
  // A deleted conversation takes its floating surfaces with it: an unanswered
  // shelved prompt must never resurface, nor may a rollback intent cut a list
  // for an id that no longer exists.
  evictScope("session", sessionId);
  if (pendingRollbackEdit && pendingRollbackEdit.sid === sessionId) pendingRollbackEdit = null;
  update({ sessionsList: sessions, allSessions, automationHistory: history });
}

export function setAutomationHistory(history: any[]): void {
  update({ automationHistory: history });
}

/** Replaces the configured automation jobs list (unified push). */
export function setAutomationJobs(jobs: any[]): void {
  update({ automationJobs: jobs || [] });
}

/** Monotonic sequence guard for backend search responses (see applySearchResults). */
let _searchResultsSeq = -1;

/** Sequence of the newest backend search results applied to state. */
export function getAppliedSearchSeq(): number {
  return _searchResultsSeq;
}

/** Clear backend search results (also resets the staleness guard). */
export function setSearchResults(results: import("./types.js").SearchResultEntry[]): void {
  _searchResultsSeq = -1;
  update({ searchResults: results });
}

/**
 * Apply backend search results, dropping stale (out-of-order) responses:
 * the client increments `ClientSearch.seq` on every keystroke and the server
 * echoes it back; only the newest sequence is applied.
 */
export function applySearchResults(seq: number, results: import("./types.js").SearchResultEntry[]): void {
  if (seq < _searchResultsSeq) return;
  _searchResultsSeq = seq;
  update({ searchResults: results });
}

export function setModelConfigs(models: import("./types.js").ModelConfigMeta[], activeIndex: number): void {
  update({ modelConfigs: models, activeModelIndex: activeIndex });
}

export function setProviders(providers: import("./types.js").ProviderConfigMeta[]): void {
  update({ providers });
}

/**
 * Maps a flat `modelConfigs` index onto its owning provider.
 *
 * The backend flattens providers in declaration order, so the flat list
 * indexes models provider-by-provider.  Returns null when the index is
 * out of range or the provider snapshot is out of sync.
 */
export function locateModelInProviders(flatIdx: number): { providerIdx: number; modelIdx: number } | null {
  const providers = (getState() as any).providers as import("./types.js").ProviderConfigMeta[] | undefined;
  if (!providers) return null;
  let n = 0;
  for (let p = 0; p < providers.length; p++) {
    const count = providers[p]?.models?.length || 0;
    if (flatIdx < n + count) return { providerIdx: p, modelIdx: flatIdx - n };
    n += count;
  }
  return null;
}

export function setSkillsList(skills: import("./types.js").SkillInfo[]): void {
  update({ skillsList: skills });
}

export function setEnabledSkills(skills: string[]): void {
  update({ enabledSkills: skills });
}

export function setMcpServers(servers: import("./types.js").MCPServerConfig[]): void {
  update({ mcpServers: servers });
}

export function setCustomCommands(commands: import("./types.js").CustomCommand[]): void {
  update({ customCommands: commands });
}

/** Replaces the local queue mirror with the backend's authoritative snapshot.
 *
 * The submit queue lives server-side (persisted across restarts), so the
 * renderer never mutates it locally: panel edits go out as ``queue_move`` /
 * ``queue_remove`` / ``queue_pop`` messages and the refreshed snapshot
 * arrives back as a ``queued_submits`` broadcast, which lands here.
 */
export function setQueuedPrompts(items: QueuedPrompt[]): void {
  update({ queuedPrompts: items, pendingQueueCount: items.length });
}

/** Clears the local queue mirror (session switch; the backend re-syncs). */
export function clearQueuedPrompts(): void {
  update({ queuedPrompts: [], pendingQueueCount: 0 });
}

/** Replaces the running background-shell snapshot reported by the backend. */
export function setBackgroundShells(
  shells: import("./types.js").BackgroundShellInfo[],
): void {
  update({ backgroundShells: shells });
}

/** Removes the last (assistant) message from the (active) session. */
export function removeLastMessage(): void {
  const snapshot = getOrCreateSessionSnapshot();
  if (snapshot.messages.length > 0) {
    snapshot.messages.pop();
    syncSessionState();
    emit();
  }
}

/** Truncates the conversation back to a given user message; returns success. */
export function truncateToUserMessage(userIdx: number): boolean {
  const snapshot = getOrCreateSessionSnapshot();
  let ui = 0;
  let cutIdx = -1;
  for (let i = 0; i < snapshot.messages.length; i++) {
    const msg = snapshot.messages[i];
    // Count exactly like buildTimeline assigns data-user-idx: only real
    // user messages consume an ordinal; compaction notices use the notice
    // role, so they are never mistaken for user turns here.
    if (msg.role !== "user") continue;
    if (ui === userIdx) {
      cutIdx = i;
      break;
    }
    ui++;
  }
  if (cutIdx >= 0) {
    snapshot.messages = snapshot.messages.slice(0, cutIdx);
    syncSessionState();
    emit();
    return true;
  }
  return false;
}

/** Sets the configured sub-agents list. */
export function setSubAgents(agents: import("./types.js").SubAgentConfig[]): void {
  update({ subAgents: agents });
}

/** Sets the agent configuration object. */
export function setAgentConfig(config: {
  system_prompt: string;
  specialty: string;
  permission_mode: string;
  max_turns: number;
  sandbox_posture: string;
}): void {
  update({ agentConfig: config });
}

// ── Workspace ───────────────────────────────────────────────────────────────

/** Replaces the workspace list. */
export function setWorkspaces(workspaces: import("./types.js").WorkspaceEntry[]): void {
  // Filter out invalid entries
  const valid = workspaces.filter((w) => w.path && w.name);
  // Sort alphabetically (A→Z) so every list in the UI stays in a stable,
  // predictable order regardless of the backend's arrival order.
  valid.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true }));
  // Clear orphaned activeWorkspace if no longer in list
  if (state.activeWorkspace && !valid.some((w) => w.path === state.activeWorkspace)) {
    setActiveWorkspace("");
  }
  update({ workspaces: valid });
}

/** Sets the active workspace path. */
export function setActiveWorkspace(path: string): void {
  update({ activeWorkspace: path });
}

/** Records a session's backend-resolved files directory, keyed by session id
 *  so each session's editor tree root stays isolated from the others. */
export function setSessionFilesDir(sessionId: string, dir: string): void {
  if (!sessionId) return;
  update({ sessionFilesDirs: { ...state.sessionFilesDirs, [sessionId]: dir } });
}

/** Sets the cached config for a workspace (keyed by its path). */
export function setWorkspaceConfig(path: string, config: import("./types.js").WorkspaceConfig): void {
  update({ workspaceConfigs: { ...state.workspaceConfigs, [path]: config } });
}

/** Sets the workspace mode (`workspace`/`normal`). */
export function setWorkspaceMode(mode: "workspace" | "normal"): void {
  update({ workspaceMode: mode });
}

/** Updates context-token usage for the (active) session. */
export function updateContextUsage(
  tokens: number,
  window: number,
  sessionId = state.sessionId,
  breakdown?: import("./types.js").ContextUsageBreakdown | null,
): void {
  if (!sessionId) return;
  // Store per-session so a background compaction's context_usage (arriving
  // while another session is on screen) is not dropped; it is restored when
  // switching back.  Only emit when this session is the active one.
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  const knownBreakdown = snapshot.contextUsageBreakdown ?? state.contextUsageBreakdown;
  const incomingTotal = Number(tokens);
  if (!(Number.isFinite(incomingTotal) && incomingTotal > 0)
      && (breakdown === undefined || breakdown === null)
      && (knownBreakdown?.total_tokens ?? 0) > 0) {
    return;
  }
  snapshot.contextTokens = tokens;
  snapshot.contextWindow = window;
  if (breakdown !== undefined) snapshot.contextUsageBreakdown = breakdown ?? null;
  if (sessionId === state.sessionId) {
    state.contextTokens = tokens;
    state.contextWindow = window;
    if (breakdown !== undefined) state.contextUsageBreakdown = breakdown ?? null;
    emit();
  }
}

/** Store the latest per-session prompt-cache diagnostic report. */
export function updatePromptCacheReport(
  report: import("./types.js").PromptCacheReportEvent | null,
  sessionId = state.sessionId,
): void {
  if (!sessionId) return;
  const normalized: import("./types.js").PromptCacheReportEvent | null = report
    ? {
        type: "prompt_cache",
        session_id: String(report.session_id || sessionId),
        turn: Number(report.turn) || 0,
        model: String(report.model || ""),
        prompt_tokens_total: Number(report.prompt_tokens_total) || 0,
        cache_read_tokens: Number(report.cache_read_tokens) || 0,
        cache_creation_tokens: Number(report.cache_creation_tokens) || 0,
        hit_rate: Number(report.hit_rate) || 0,
        prefix_hash: String(report.prefix_hash || ""),
        first_changed_index: Number(report.first_changed_index) || 0,
        first_changed_label: String(report.first_changed_label || ""),
        first_changed_section: String(report.first_changed_section || ""),
        first_changed_block_index: Number(report.first_changed_block_index ?? -1),
        changed_kind: String(report.changed_kind || ""),
        tools_changed: Boolean(report.tools_changed),
        cache_invalidated: Boolean(report.cache_invalidated),
        cache_boundary_breached: Boolean(report.cache_boundary_breached),
        stable_segments: Number(report.stable_segments) || 0,
        segment_count: Number(report.segment_count) || 0,
        total_bytes: Number(report.total_bytes) || 0,
        cache_read_source: String(report.cache_read_source || ""),
        cache_write_source: String(report.cache_write_source || ""),
        cumulative_hit_rate: Number(report.cumulative_hit_rate) || 0,
        cumulative_requests: Number(report.cumulative_requests) || 0,
        cumulative_prompt_tokens_total: Number(report.cumulative_prompt_tokens_total) || 0,
        cumulative_cache_read_tokens: Number(report.cumulative_cache_read_tokens) || 0,
        cumulative_cache_creation_tokens: Number(report.cumulative_cache_creation_tokens) || 0,
        source_fields: Array.isArray(report.source_fields) ? report.source_fields.map(String) : [],
      }
    : null;
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.promptCacheReport = normalized;
  if (sessionId === state.sessionId) {
    state.promptCacheReport = normalized;
    emit();
  }
}

/** Sets the .gitignore content being viewed. */
export function setGitignoreContent(content: string): void {
  update({ gitignoreContent: content });
}

/** Sets the knowledge-library tree (all nodes, flat). */
export function setLibraryTree(nodes: import("./types.js").LibraryNode[]): void {
  update({ libraryTree: nodes });
}

/** Sets the last library content read (or clears it with null). */
export function setLibraryContent(content: { id: string; content: string } | null): void {
  update({ libraryContent: content });
}

/** Sets the gateway (MCP gateway) status. */
export function setGatewayStatus(status: import("./types.js").GatewayStatusData | null): void {
  update({ gatewayStatus: status });
}

/** Sets the tools info (available tool metadata). */
export function setToolsInfo(info: import("./types.js").ToolsInfo): void {
  update({ toolsInfo: info });
}

/** Sets the model catalog. */
export function setModelCatalog(catalog: import("./types.js").ModelCatalog): void {
  update({ modelCatalog: catalog });
}

/** Sets the MCP server catalog. */
export function setMcpCatalog(catalog: import("./types.js").McpCatalog): void {
  update({ mcpCatalog: catalog });
}

/** Sets the memory entries list. */
export function setMemoryList(entries: import("./types.js").MemoryEntry[]): void {
  update({ memoryList: entries });
}

/** Sets the memory detail being viewed. */
export function setMemoryDetail(detail: { path: string; content: string; error?: string } | null): void {
  update({ memoryDetail: detail });
}

/** Sets the memory relationship graph (nodes + typed edges). */
export function setMemoryGraph(graph: { nodes: import("./types.js").MemoryGraphNode[]; edges: import("./types.js").MemoryGraphEdge[] } | null): void {
  update({ memoryGraph: graph });
}

/** Appends one mirrored live evolution event to the bounded log
 *  (newest first, capped at 50). */
export function pushEvolutionEvent(evt: import("./types.js").EvolutionEventRecord): void {
  const next = [evt, ...(state.evolutionEvents || [])].slice(0, 50);
  update({ evolutionEvents: next });
}

/** Sets the plugin-contributed rules list. */
export function setGlobalRulesList(rules: import("./types.js").GlobalRuleEntry[]): void {
  update({ globalRules: rules });
}

/** Merges a ``mode_hooks_list`` frame into the mode-scoped hook store. */
export function setModeHooksList(
  hooks: Record<string, import("./types.js").ModeHookEntry[]>,
): void {
  const current = state.modeHooks || {};
  const next: Record<string, import("./types.js").ModeHookEntry[]> = { ...current };
  for (const [scope, list] of Object.entries(hooks || {})) {
    next[scope] = Array.isArray(list) ? list : [];
  }
  update({ modeHooks: next });
}

/** Replaces the work-mode workspace rows from a ``mode_hooks_list`` frame. */
export function setModeHooksWorkspaces(
  workspaces: import("./types.js").ModeHookWorkspace[] | undefined,
): void {
  update({ modeHooksWorkspaces: Array.isArray(workspaces) ? workspaces : [] });
}

/** Sets the user/profile data. */
export function setProfile(profile: import("./types.js").ProfileData | null): void {
  update({ profile });
}

/** Records the pending permission request awaiting user decision. */
export function setPendingPermission(
  toolName: string | null | { tool: string; reason: string },
): void {
  if (toolName == null) {
    update({ pendingPermission: null });
    return;
  }
  if (typeof toolName === "string") {
    update({ pendingPermission: toolName });
    return;
  }
  // Object form -- { tool, reason }.  The shared state only stores the
  // tool name; the dialog keeps the reason next to its own state.
  update({ pendingPermission: toolName.tool });
}

/**
 * Sessions owned by an external channel (telegram, qq, ...).
 * They are searchable and can be opened read-only from global search,
 * but must never appear in the normal/workspace sidebar lists.
 */
const _externalChannelSessionIds = new Set<string>();

/** Record a session id as belonging to an external channel. */
export function markExternalChannelSession(sessionId: string): void {
  if (!sessionId) return;
  _externalChannelSessionIds.add(sessionId);
  // Drop it from the sidebar lists immediately (it may have leaked in
  // via a broadcast that arrived before the channel was flagged).
  removeSessionById(sessionId);
}

/** True when the session belongs to an external channel (telegram, ...). */
export function isExternalChannelSession(sessionId: string): boolean {
  return _externalChannelSessionIds.has(sessionId);
}

/** Switches the active branch for the (active) session. */
export function switchBranch(branchId: string, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.activeBranchId = branchId;
  syncSessionState(sessionId);
  emit();
}

/** Updates a branch's metadata/state. */
export function setBranchState(
  activeBranchId: string,
  branches: BranchMeta[],
  messages?: Message[],
  sessionId = state.sessionId
): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.activeBranchId = activeBranchId;
  snapshot.branches = branches;
  if (messages !== undefined) {
    snapshot.messages = messages;
  }
  syncSessionState(sessionId);
  emit();
}

/** Replaces the branch list and active branch id. */
export function setBranches(branches: BranchMeta[], activeBranchId: string, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.branches = branches;
  snapshot.activeBranchId = activeBranchId;
  syncSessionState(sessionId);
  emit();
}

/** Removes the given message ids from a branch.
 *
 *  Ids arrive in two forms: renderer ids are `m:<backend id>` (assigned in
 *  loadSessionMessages) while `branch_rolled_back` reports raw backend ids.
 *  Match both, otherwise a raw-id removal compares against `m:`-prefixed
 *  ids and silently removes nothing. */
export function removeBranchMessages(removedIds: Set<string>, sessionId = state.sessionId): void {
  const snapshot = getOrCreateSessionSnapshot(sessionId);
  snapshot.messages = snapshot.messages.filter(
    m => !removedIds.has(m.id) && !removedIds.has(m.id.replace(/^m:/, ""))
  );
  syncSessionState(sessionId);
  emit();
}

// ── Workflow state ──────────────────────────────────────────────────────

/** Merges a partial workflow-state update. */
export function setWorkflowState(partial: {
  workflowId: string;
  goal: string;
  totalTasks: number;
  taskIds: string[];
  active: boolean;
  completedCount: number;
  failedCount: number;
  skippedCount: number;
  success?: boolean;
  totalDuration?: number;
}): void {
  const existing = state.workflowState;
  if (!existing || existing.workflowId !== partial.workflowId) {
    // New workflow: create fresh task list
    state.workflowState = {
      workflowId: partial.workflowId,
      goal: partial.goal,
      totalTasks: partial.totalTasks,
      taskIds: partial.taskIds,
      active: partial.active,
      tasks: partial.taskIds.map(id => ({ taskId: id, taskName: "", status: "pending" })),
      completedCount: partial.completedCount,
      failedCount: partial.failedCount,
      skippedCount: partial.skippedCount,
      success: partial.success,
      totalDuration: partial.totalDuration,
    };
  } else {
    // Update existing workflow
    existing.active = partial.active;
    existing.completedCount = partial.completedCount;
    existing.failedCount = partial.failedCount;
    existing.skippedCount = partial.skippedCount;
    if (partial.success !== undefined) existing.success = partial.success;
    if (partial.totalDuration !== undefined) existing.totalDuration = partial.totalDuration;
  }
  emit();
}

/** Updates a single workflow task's info. */
export function updateWorkflowTask(info: {
  workflowId: string;
  taskId: string;
  taskName: string;
  status: string;
}): void {
  const wf = state.workflowState;
  if (!wf || wf.workflowId !== info.workflowId) return;
  const task = wf.tasks.find(t => t.taskId === info.taskId);
  if (task) {
    task.taskName = info.taskName;
    task.status = info.status;
  } else {
    wf.tasks.push({
      taskId: info.taskId,
      taskName: info.taskName,
      status: info.status,
    });
  }
  if (info.status === "completed") wf.completedCount = wf.tasks.filter(t => t.status === "completed").length;
  if (info.status === "failed") wf.failedCount = wf.tasks.filter(t => t.status === "failed").length;
  if (info.status === "skipped") wf.skippedCount = wf.tasks.filter(t => t.status === "skipped").length;
  emit();
}
