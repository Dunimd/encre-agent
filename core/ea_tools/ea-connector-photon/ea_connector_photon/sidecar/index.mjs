#!/usr/bin/env node

// Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
//
// This file is part of Encre Agent.
// The Encre Agent project belongs to the Dunimd Team.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// You may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.
//
// DISCLAIMER: Users must comply with applicable AI regulations.
// Non-compliance may result in service termination or legal liability.

// Photon Stable (1.0 / Spectrum) sidecar.
//
// The official Photon Stable runtime is the TypeScript `spectrum-ts` SDK: it
// holds the long-lived gRPC subscription to Spectrum Cloud for both inbound
// and outbound traffic (there is no public HTTP send endpoint). This process
// wraps the SDK behind a loopback-only HTTP API consumed by the Python
// adapter:
//
//   POST /healthz           liveness + upstream stream health
//   GET  /inbound           NDJSON stream of normalized inbound events
//   POST /send              send text (markdown or plain)
//   POST /send-attachment   send an attachment or voice note
//   POST /edit              rewrite a previously sent outbound message
//   POST /typing            typing indicator start/stop
//   POST /react             tapback a message
//   POST /unreact           retract our tapback
//   POST /shutdown          graceful shutdown
//
// Every endpoint requires the `X-Encre-Sidecar-Token` header. The upstream
// subscription is re-opened with exponential backoff whenever it drops, and
// resumable cursors (when `PHOTON_CURSOR_FILE` is set) let Spectrum replay
// events that arrived while the process was offline.

import http from "node:http";
import { timingSafeEqual } from "node:crypto";
import fs from "node:fs/promises";
import process from "node:process";

import {
  Spectrum,
  attachment,
  edit,
  fileCursorStore,
  markdown,
  reaction,
  reply,
  text,
  voice,
} from "spectrum-ts";
import { imessage } from "spectrum-ts/providers/imessage";

const BIND = process.env.PHOTON_SIDECAR_BIND || "127.0.0.1";
const PORT = Number.parseInt(process.env.PHOTON_SIDECAR_PORT || "8789", 10);
const TOKEN = process.env.PHOTON_SIDECAR_TOKEN || "";
const PROJECT_ID = process.env.PHOTON_PROJECT_ID || "";
const PROJECT_SECRET = process.env.PHOTON_PROJECT_SECRET || "";
const CURSOR_FILE = process.env.PHOTON_CURSOR_FILE || "";
const WATCH_STDIN = process.env.PHOTON_SIDECAR_WATCH_STDIN === "1";

const MAX_INLINE_ATTACHMENT_BYTES = 20 * 1024 * 1024;
const MAX_BACKLOG_EVENTS = 500;
const MAX_CACHED_ENTRIES = 1000;
const MAX_REQUEST_BODY_BYTES = 1024 * 1024;
const HEARTBEAT_INTERVAL_MS = 15000;
const DEDUP_WINDOW_MS = 48 * 3600 * 1000;
const DM_GUID_RE = /^any;-;(\+\d{6,})$/;
const PHONE_RE = /^\+\d{6,15}$/;

// Status-only content types that must never surface as an agent message.
const SKIPPED_CONTENT_TYPES = new Set([
  "typing",
  "edit",
  "unsend",
  "read",
  "streamText",
  "rename",
  "avatar",
  "addMember",
  "removeMember",
  "leaveSpace",
]);

if (!TOKEN) {
  console.error("[photon-sidecar] PHOTON_SIDECAR_TOKEN is required");
  process.exit(2);
}
if (!PROJECT_ID || !PROJECT_SECRET) {
  console.error("[photon-sidecar] PHOTON_PROJECT_ID and PHOTON_PROJECT_SECRET are required");
  process.exit(2);
}
if (!Number.isInteger(PORT) || PORT <= 0 || PORT > 65535) {
  console.error(`[photon-sidecar] invalid PHOTON_SIDECAR_PORT: ${process.env.PHOTON_SIDECAR_PORT}`);
  process.exit(2);
}

// ---------------------------------------------------------------------------
// Shared state
// ---------------------------------------------------------------------------

const streamHealth = {
  state: "starting",
  lastIssue: "",
  degradedSince: null,
  lastHeartbeatAt: 0,
  lastMessageAt: 0,
  reconnectAttempt: 0,
};

let spectrumApp = null;
let platform = null;
let server = null;
let shuttingDown = false;

const inboundClients = new Set();
const backlog = [];
const seenInboundIds = new Map();
const spacesById = new Map();
const spacesByPhone = new Map();
const inboundMessages = new Map();
const sentMessages = new Map();
const reactionHandles = new Map();

// ---------------------------------------------------------------------------
// Generic helpers
// ---------------------------------------------------------------------------

function log(level, message) {
  const line = `[photon-sidecar] ${message}`;
  if (level === "error") {
    console.error(line);
  } else {
    console.log(line);
  }
}

function errorMessage(err) {
  if (err && typeof err === "object" && "message" in err && err.message) {
    return String(err.message);
  }
  return String(err);
}

function sleep(ms) {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

function boundedSet(map, key, value, max) {
  if (!key) {
    return;
  }
  if (map.has(key)) {
    map.delete(key);
  }
  map.set(key, value);
  while (map.size > max) {
    const oldest = map.keys().next().value;
    map.delete(oldest);
  }
}

function isoTime(value) {
  if (value instanceof Date && !Number.isNaN(value.getTime())) {
    return value.toISOString();
  }
  if (value === null || value === undefined) {
    return null;
  }
  try {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
  } catch {
    return null;
  }
}

function chatKey(spaceId) {
  const value = typeof spaceId === "string" ? spaceId : "";
  const match = DM_GUID_RE.exec(value);
  return match ? match[1] : value;
}

function reactionKey(spaceId, messageId) {
  return `${chatKey(spaceId)}:${messageId}`;
}

function normalizeSpaceInfo(space) {
  const id = space && space.id !== undefined && space.id !== null ? String(space.id) : "";
  let type = space && (space.type === "dm" || space.type === "group") ? space.type : null;
  if (!type) {
    type = id.includes(";+;") ? "group" : "dm";
  }
  let phone = null;
  if (space && typeof space.phone === "string" && space.phone) {
    phone = space.phone;
  } else {
    const match = DM_GUID_RE.exec(id);
    if (match) {
      phone = match[1];
    }
  }
  return { id, type, phone };
}

function cacheSpace(space) {
  if (!space || typeof space !== "object") {
    return;
  }
  const info = normalizeSpaceInfo(space);
  if (info.id) {
    boundedSet(spacesById, info.id, space, MAX_CACHED_ENTRIES);
  }
  if (info.type === "dm") {
    const key = chatKey(info.id);
    if (key) {
      boundedSet(spacesByPhone, key, space, MAX_CACHED_ENTRIES);
    }
    if (info.phone && PHONE_RE.test(info.phone)) {
      boundedSet(spacesByPhone, info.phone, space, MAX_CACHED_ENTRIES);
    }
  }
}

function lookupCachedSpace(spaceId) {
  const value = typeof spaceId === "string" ? spaceId : "";
  return (
    spacesById.get(value) ||
    spacesByPhone.get(value) ||
    spacesByPhone.get(chatKey(value)) ||
    null
  );
}

function rememberSent(value) {
  const items = Array.isArray(value) ? value : [value];
  for (const item of items) {
    if (!item || typeof item !== "object" || !item.id) {
      continue;
    }
    boundedSet(sentMessages, String(item.id), item, MAX_CACHED_ENTRIES);
    cacheSpace(item.space);
  }
}

// ---------------------------------------------------------------------------
// Inbound normalization
// ---------------------------------------------------------------------------

function textOfMessage(message) {
  if (!message || typeof message !== "object") {
    return null;
  }
  const content = message.content;
  if (!content || typeof content !== "object") {
    return null;
  }
  if (content.type === "text" && typeof content.text === "string") {
    return content.text;
  }
  if (content.type === "markdown" && typeof content.markdown === "string") {
    return content.markdown;
  }
  if (content.type === "reply") {
    return textOfMessage({ content: content.content });
  }
  if (content.type === "effect") {
    return textOfMessage({ content: content.content });
  }
  return null;
}

function replyMetadata(target) {
  if (!target || typeof target !== "object" || !target.id) {
    return null;
  }
  return {
    messageId: String(target.id),
    text: textOfMessage(target),
    direction: target.direction || null,
    senderId: target.sender && target.sender.id ? String(target.sender.id) : null,
  };
}

async function serializeBinary(type, content) {
  const out = {
    type,
    id: content.id !== undefined && content.id !== null ? String(content.id) : null,
    name: typeof content.name === "string" && content.name ? content.name : null,
    mimeType: typeof content.mimeType === "string" ? content.mimeType : "",
    size: typeof content.size === "number" ? content.size : null,
  };
  if (type === "voice" && typeof content.duration === "number") {
    out.duration = content.duration;
  }
  if (out.size !== null && out.size > MAX_INLINE_ATTACHMENT_BYTES) {
    log("warn", `inbound ${type} ${out.name || out.id || "?"} exceeds inline cap (${out.size} bytes)`);
    return out;
  }
  if (typeof content.read !== "function") {
    return out;
  }
  try {
    const buffer = await content.read();
    if (buffer && buffer.length <= MAX_INLINE_ATTACHMENT_BYTES) {
      out.data = Buffer.from(buffer).toString("base64");
      out.encoding = "base64";
    } else if (buffer && buffer.length > MAX_INLINE_ATTACHMENT_BYTES) {
      log("warn", `inbound ${type} bytes exceed inline cap (${buffer.length} bytes)`);
    }
  } catch (err) {
    log("warn", `failed to read inbound ${type}: ${errorMessage(err)}`);
  }
  return out;
}

async function normalizeContent(content, depth = 0) {
  if (!content || typeof content !== "object" || depth > 3) {
    return { type: "unknown" };
  }
  const type = content.type;
  if (type === "text") {
    return { type: "text", text: typeof content.text === "string" ? content.text : "" };
  }
  if (type === "markdown") {
    return { type: "text", text: typeof content.markdown === "string" ? content.markdown : "" };
  }
  if (type === "attachment" || type === "voice") {
    return await serializeBinary(type, content);
  }
  if (type === "reaction") {
    const target = content.target && typeof content.target === "object" ? content.target : null;
    return {
      type: "reaction",
      emoji: typeof content.emoji === "string" ? content.emoji : "",
      targetMessageId: target && target.id ? String(target.id) : null,
      targetDirection: target ? target.direction || null : null,
      targetText: target ? textOfMessage(target) : null,
    };
  }
  if (type === "reply") {
    const inner = await normalizeContent(content.content, depth + 1);
    const replyTo = replyMetadata(content.target);
    return replyTo ? { ...inner, replyTo } : inner;
  }
  if (type === "effect") {
    return await normalizeContent(content.content, depth + 1);
  }
  if (type === "group") {
    const items = [];
    for (const item of content.items || []) {
      if (!item || typeof item !== "object") {
        continue;
      }
      const itemContent = await normalizeContent(item.content, depth + 1);
      if (!itemContent) {
        continue;
      }
      items.push({
        id: item.id !== undefined && item.id !== null ? String(item.id) : null,
        sender: { id: item.sender && item.sender.id ? String(item.sender.id) : null },
        content: itemContent,
      });
    }
    return { type: "group", items };
  }
  return { type: typeof type === "string" && type ? type : "unknown" };
}

async function buildInboundEvent(space, message) {
  const content = await normalizeContent(message.content, 0);
  if (!content) {
    return null;
  }
  const replyTo = content.replyTo || null;
  if (replyTo) {
    delete content.replyTo;
  }
  const spaceInfo = normalizeSpaceInfo(space || message.space);
  const senderId = message.sender && message.sender.id ? String(message.sender.id) : null;
  const event = {
    messageId: message.id !== undefined && message.id !== null ? String(message.id) : null,
    platform: typeof message.platform === "string" && message.platform ? message.platform : "imessage",
    space: spaceInfo,
    sender: { id: senderId },
    content,
    timestamp: isoTime(message.timestamp),
  };
  if (replyTo) {
    event.replyTo = replyTo;
  }
  return event;
}

function writeClientLine(res, line) {
  if (res.writableEnded || res.destroyed) {
    inboundClients.delete(res);
    return;
  }
  try {
    res.write(line);
  } catch (err) {
    log("warn", `failed to write inbound event to adapter: ${errorMessage(err)}`);
    inboundClients.delete(res);
    try {
      res.end();
    } catch {
      // Connection is already gone.
    }
  }
}

function publishEvent(event) {
  const line = `${JSON.stringify(event)}\n`;
  if (inboundClients.size === 0) {
    backlog.push(line);
    while (backlog.length > MAX_BACKLOG_EVENTS) {
      backlog.shift();
    }
    return;
  }
  for (const res of inboundClients) {
    writeClientLine(res, line);
  }
}

async function handleInbound(space, message) {
  try {
    if (!message || typeof message !== "object") {
      return;
    }
    // The SDK echoes our own sends with direction "outbound"; never feed those
    // back into the agent as user messages.
    if (message.direction === "outbound") {
      return;
    }
    const content = message.content;
    if (!content || typeof content !== "object") {
      return;
    }
    if (SKIPPED_CONTENT_TYPES.has(content.type)) {
      return;
    }
    const messageId = message.id !== undefined && message.id !== null ? String(message.id) : "";
    if (messageId) {
      const seenAt = seenInboundIds.get(messageId);
      if (seenAt !== undefined && Date.now() - seenAt < DEDUP_WINDOW_MS) {
        return;
      }
      boundedSet(seenInboundIds, messageId, Date.now(), 4000);
    }
    const resolvedSpace = space || message.space || null;
    cacheSpace(resolvedSpace);
    if (messageId) {
      boundedSet(inboundMessages, messageId, { message, space: resolvedSpace }, MAX_CACHED_ENTRIES);
    }
    const event = await buildInboundEvent(resolvedSpace, message);
    if (!event) {
      return;
    }
    streamHealth.lastMessageAt = Date.now();
    publishEvent(event);
  } catch (err) {
    log("error", `failed to normalize inbound message: ${errorMessage(err)}`);
  }
}

// ---------------------------------------------------------------------------
// Spectrum connection supervision
// ---------------------------------------------------------------------------

function streamSnapshot() {
  const degradedForMs =
    streamHealth.degradedSince === null ? null : Math.max(0, Date.now() - streamHealth.degradedSince);
  const ok = streamHealth.state === "connected" || streamHealth.state === "starting";
  return {
    ok,
    state: streamHealth.state,
    degradedForMs,
    lastIssue: streamHealth.lastIssue,
    lastHeartbeatAt: streamHealth.lastHeartbeatAt || null,
    lastMessageAt: streamHealth.lastMessageAt || null,
    reconnectAttempt: streamHealth.reconnectAttempt,
  };
}

async function createSpectrumApp() {
  const providerConfig = {
    onHeartbeat: () => {
      streamHealth.lastHeartbeatAt = Date.now();
    },
    onCursorGap: (gap) => {
      const stream = gap && gap.stream ? gap.stream : "messages";
      streamHealth.lastIssue = `resume cursor rejected for ${stream}; resuming live`;
      log("warn", streamHealth.lastIssue);
    },
  };
  if (CURSOR_FILE) {
    providerConfig.cursorStore = fileCursorStore(CURSOR_FILE);
  }
  return await Spectrum({
    projectId: PROJECT_ID,
    projectSecret: PROJECT_SECRET,
    providers: [imessage.config(providerConfig)],
    // Deliver group items individually so each one keeps its own id, sender,
    // and react/reply handle.
    options: { flattenGroups: true },
  });
}

async function disposeSpectrum() {
  const app = spectrumApp;
  spectrumApp = null;
  platform = null;
  if (!app) {
    return;
  }
  try {
    await app.stop();
  } catch (err) {
    log("warn", `failed to stop Spectrum client cleanly: ${errorMessage(err)}`);
  }
}

async function streamLoop() {
  let attempt = 0;
  while (!shuttingDown) {
    let streamError = null;
    try {
      const app = await createSpectrumApp();
      spectrumApp = app;
      platform = imessage(app);
      streamHealth.state = "connected";
      streamHealth.lastIssue = "";
      streamHealth.degradedSince = null;
      streamHealth.reconnectAttempt = 0;
      attempt = 0;
      log("info", "connected to Photon Spectrum");
      for await (const [space, message] of app.messages) {
        if (shuttingDown) {
          break;
        }
        await handleInbound(space, message);
      }
      if (!shuttingDown) {
        streamError = new Error("Spectrum message stream ended unexpectedly");
      }
    } catch (err) {
      streamError = err;
    } finally {
      await disposeSpectrum();
    }
    if (shuttingDown) {
      break;
    }
    const reason = errorMessage(streamError || new Error("unknown stream error"));
    attempt += 1;
    streamHealth.state = "reconnecting";
    streamHealth.lastIssue = reason;
    streamHealth.reconnectAttempt = attempt;
    if (streamHealth.degradedSince === null) {
      streamHealth.degradedSince = Date.now();
    }
    const delayMs = Math.min(30000, 1000 * 2 ** Math.min(attempt - 1, 5));
    log("warn", `stream error (${reason}); reconnecting in ${delayMs}ms`);
    await sleep(delayMs);
  }
}

// ---------------------------------------------------------------------------
// Outbound operations
// ---------------------------------------------------------------------------

function requireSpaceId(body) {
  const spaceId = typeof body.spaceId === "string" ? body.spaceId.trim() : "";
  if (!spaceId) {
    throw new Error("spaceId is required");
  }
  return spaceId;
}

function requireText(body) {
  if (typeof body.text !== "string") {
    throw new Error("text is required");
  }
  return body.text;
}

async function resolveSpace(spaceId) {
  const cached = lookupCachedSpace(spaceId);
  if (cached) {
    return cached;
  }
  if (!platform) {
    throw new Error("Photon stream is not connected yet");
  }
  let space;
  if (PHONE_RE.test(spaceId)) {
    const user = await platform.user(spaceId);
    space = await platform.space.create(user);
  } else {
    space = await platform.space.get(spaceId);
  }
  cacheSpace(space);
  return space;
}

async function resolveMessage(space, messageId) {
  const id = typeof messageId === "string" ? messageId.trim() : "";
  if (!id) {
    return null;
  }
  const cachedInbound = inboundMessages.get(id);
  if (cachedInbound && cachedInbound.message) {
    return cachedInbound.message;
  }
  const cachedSent = sentMessages.get(id);
  if (cachedSent) {
    return cachedSent;
  }
  if (!space || typeof space.getMessage !== "function") {
    return null;
  }
  try {
    const found = await space.getMessage(id);
    if (found) {
      boundedSet(inboundMessages, id, { message: found, space }, MAX_CACHED_ENTRIES);
      return found;
    }
  } catch (err) {
    log("warn", `getMessage(${id}) failed: ${errorMessage(err)}`);
  }
  return null;
}

async function handleSend(body) {
  const spaceId = requireSpaceId(body);
  const value = requireText(body);
  const space = await resolveSpace(spaceId);
  const content = body.format === "markdown" ? markdown(value) : text(value);
  const replyTo = typeof body.replyTo === "string" ? body.replyTo.trim() : "";
  let sent;
  if (replyTo) {
    const target = await resolveMessage(space, replyTo);
    if (target) {
      try {
        sent = await space.send(reply(content, target));
      } catch (err) {
        // Spectrum falls back to an unthreaded message when the conversation's
        // service does not support replies (for example SMS).
        log("warn", `reply to ${replyTo} failed (${errorMessage(err)}); sending unthreaded`);
        sent = undefined;
      }
    }
  }
  if (!sent) {
    const options = {};
    const clientMessageId =
      typeof body.clientMessageId === "string" ? body.clientMessageId.trim() : "";
    if (clientMessageId) {
      // Lets the adapter retry a timed-out send without delivering twice: the
      // iMessage provider deduplicates on clientMessageId.
      options.clientMessageId = clientMessageId;
    }
    sent = await space.send(content, options);
  }
  rememberSent(sent);
  const first = Array.isArray(sent) ? sent[0] : sent;
  return { ok: true, messageId: first && first.id ? String(first.id) : null };
}

async function handleSendAttachment(body) {
  const spaceId = requireSpaceId(body);
  const filePath = typeof body.path === "string" ? body.path.trim() : "";
  if (!filePath) {
    throw new Error("path is required");
  }
  const stat = await fs.stat(filePath);
  if (!stat.isFile()) {
    throw new Error(`not a file: ${filePath}`);
  }
  const options = {};
  if (typeof body.name === "string" && body.name.trim()) {
    options.name = body.name.trim();
  }
  if (typeof body.mimeType === "string" && body.mimeType.trim()) {
    options.mimeType = body.mimeType.trim();
  }
  const isVoice = body.kind === "voice";
  const media = isVoice ? voice(filePath, options) : attachment(filePath, options);
  const caption = typeof body.caption === "string" ? body.caption : "";
  const space = await resolveSpace(spaceId);
  const replyTo = typeof body.replyTo === "string" ? body.replyTo.trim() : "";
  let sent;
  let threaded = false;
  if (replyTo) {
    const target = await resolveMessage(space, replyTo);
    if (target) {
      try {
        sent = await space.send(reply(media, target));
        threaded = Boolean(sent);
      } catch (err) {
        log("warn", `reply to ${replyTo} failed (${errorMessage(err)}); sending unthreaded`);
        sent = undefined;
      }
    }
  }
  if (!sent) {
    // Multi-content sends deliver the caption in the same provider call.
    sent = caption ? await space.send(media, text(caption)) : await space.send(media);
  }
  rememberSent(sent);
  const first = Array.isArray(sent) ? sent[0] : sent;
  if (threaded && caption) {
    try {
      const captionSent = await space.send(text(caption));
      rememberSent(captionSent);
    } catch (err) {
      log("warn", `attachment caption failed: ${errorMessage(err)}`);
      return {
        ok: true,
        messageId: first && first.id ? String(first.id) : null,
        captionError: errorMessage(err),
      };
    }
  }
  return { ok: true, messageId: first && first.id ? String(first.id) : null };
}

async function handleEdit(body) {
  const spaceId = requireSpaceId(body);
  const messageId = typeof body.messageId === "string" ? body.messageId.trim() : "";
  if (!messageId) {
    throw new Error("messageId is required");
  }
  const value = requireText(body);
  const space = await resolveSpace(spaceId);
  const target = await resolveMessage(space, messageId);
  if (!target) {
    return { ok: false, error: `message ${messageId} not found` };
  }
  const content = body.format === "markdown" ? markdown(value) : text(value);
  await space.send(edit(content, target));
  return { ok: true, messageId };
}

async function handleTyping(body) {
  const spaceId = requireSpaceId(body);
  const space = await resolveSpace(spaceId);
  if (body.state === "stop") {
    await space.stopTyping();
  } else {
    await space.startTyping();
  }
  return { ok: true };
}

async function handleReact(body) {
  const spaceId = requireSpaceId(body);
  const messageId = typeof body.messageId === "string" ? body.messageId.trim() : "";
  if (!messageId) {
    throw new Error("messageId is required");
  }
  const emoji = typeof body.emoji === "string" ? body.emoji : "";
  if (!emoji) {
    throw new Error("emoji is required");
  }
  const space = await resolveSpace(spaceId);
  const target = await resolveMessage(space, messageId);
  if (!target) {
    return { ok: false, error: `message ${messageId} not found` };
  }
  const handle = await space.send(reaction(emoji, target));
  if (!handle) {
    // Platform skipped the reaction (no-op), which is still a success.
    return { ok: true, messageId: null };
  }
  rememberSent(handle);
  boundedSet(reactionHandles, reactionKey(spaceId, messageId), handle, MAX_CACHED_ENTRIES);
  return { ok: true, messageId: handle.id ? String(handle.id) : null };
}

async function handleUnreact(body) {
  const spaceId = requireSpaceId(body);
  const messageId = typeof body.messageId === "string" ? body.messageId.trim() : "";
  if (!messageId) {
    throw new Error("messageId is required");
  }
  const key = reactionKey(spaceId, messageId);
  const handle = reactionHandles.get(key);
  if (!handle) {
    return { ok: true, removed: false };
  }
  await handle.unsend();
  reactionHandles.delete(key);
  return { ok: true, removed: true };
}

// ---------------------------------------------------------------------------
// Loopback HTTP API
// ---------------------------------------------------------------------------

function tokenMatches(req) {
  const raw = req.headers["x-encre-sidecar-token"];
  const value = Array.isArray(raw) ? raw[0] : raw;
  if (typeof value !== "string") {
    return false;
  }
  const expected = Buffer.from(TOKEN, "utf8");
  const actual = Buffer.from(value, "utf8");
  if (expected.length !== actual.length) {
    return false;
  }
  return timingSafeEqual(expected, actual);
}

async function readJsonBody(req) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > MAX_REQUEST_BODY_BYTES) {
      throw new Error("request body too large");
    }
    chunks.push(chunk);
  }
  if (!chunks.length) {
    return {};
  }
  const raw = Buffer.concat(chunks).toString("utf8").trim();
  if (!raw) {
    return {};
  }
  const parsed = JSON.parse(raw);
  return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
}

function sendJson(res, status, payload) {
  if (res.writableEnded) {
    return;
  }
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(body),
  });
  res.end(body);
}

function openInboundStream(req, res) {
  res.writeHead(200, {
    "Content-Type": "application/x-ndjson",
    "Cache-Control": "no-cache",
    Connection: "keep-alive",
  });
  res.flushHeaders?.();
  inboundClients.add(res);
  while (backlog.length > 0) {
    writeClientLine(res, backlog.shift());
  }
  const heartbeat = setInterval(() => {
    if (res.writableEnded || res.destroyed) {
      return;
    }
    try {
      res.write("\n");
    } catch {
      // The close handler removes the client.
    }
  }, HEARTBEAT_INTERVAL_MS);
  const cleanup = () => {
    clearInterval(heartbeat);
    inboundClients.delete(res);
  };
  res.on("close", cleanup);
  res.on("error", cleanup);
}

async function routeRequest(req, res) {
  const url = new URL(req.url || "/", "http://127.0.0.1");
  if (!tokenMatches(req)) {
    sendJson(res, 401, { ok: false, error: "unauthorized" });
    return;
  }
  const pathname = url.pathname;
  if (pathname === "/healthz") {
    req.resume();
    sendJson(res, 200, { ok: true, stream: streamSnapshot() });
    return;
  }
  if (pathname === "/inbound") {
    if (req.method !== "GET") {
      sendJson(res, 405, { ok: false, error: "GET required" });
      return;
    }
    openInboundStream(req, res);
    return;
  }
  if (req.method !== "POST") {
    sendJson(res, 405, { ok: false, error: "POST required" });
    return;
  }
  if (pathname === "/shutdown") {
    sendJson(res, 200, { ok: true });
    setImmediate(() => {
      shutdown(0).catch(() => {
        process.exit(0);
      });
    });
    return;
  }
  let payload;
  try {
    const body = await readJsonBody(req);
    if (pathname === "/send") {
      payload = await handleSend(body);
    } else if (pathname === "/send-attachment") {
      payload = await handleSendAttachment(body);
    } else if (pathname === "/edit") {
      payload = await handleEdit(body);
    } else if (pathname === "/typing") {
      payload = await handleTyping(body);
    } else if (pathname === "/react") {
      payload = await handleReact(body);
    } else if (pathname === "/unreact") {
      payload = await handleUnreact(body);
    } else {
      sendJson(res, 404, { ok: false, error: `unknown endpoint ${pathname}` });
      return;
    }
  } catch (err) {
    payload = { ok: false, error: errorMessage(err) };
  }
  sendJson(res, 200, payload);
}

// ---------------------------------------------------------------------------
// Lifecycle
// ---------------------------------------------------------------------------

async function shutdown(code) {
  if (shuttingDown) {
    return;
  }
  shuttingDown = true;
  streamHealth.state = "stopped";
  for (const res of inboundClients) {
    try {
      res.end();
    } catch {
      // Client already closed.
    }
  }
  inboundClients.clear();
  await disposeSpectrum();
  if (server) {
    await new Promise((resolve) => {
      server.close(() => resolve());
      server.closeAllConnections?.();
    });
  }
  process.exit(code);
}

process.once("SIGINT", () => {
  shutdown(0).catch(() => {
    process.exit(0);
  });
});
process.once("SIGTERM", () => {
  shutdown(0).catch(() => {
    process.exit(0);
  });
});

if (WATCH_STDIN) {
  // The parent holds the stdin pipe open; EOF means the gateway died (even by
  // SIGKILL), so the sidecar exits instead of squatting the loopback port.
  process.stdin.resume();
  process.stdin.on("end", () => {
    log("info", "parent closed stdin; shutting down");
    shutdown(0).catch(() => {
      process.exit(0);
    });
  });
  process.stdin.on("close", () => {
    shutdown(0).catch(() => {
      process.exit(0);
    });
  });
  process.stdin.on("error", () => {
    shutdown(0).catch(() => {
      process.exit(0);
    });
  });
}

server = http.createServer((req, res) => {
  routeRequest(req, res).catch((err) => {
    log("error", `request failed: ${errorMessage(err)}`);
    sendJson(res, 500, { ok: false, error: errorMessage(err) });
  });
});

server.on("error", (err) => {
  log("error", `HTTP server error: ${errorMessage(err)}`);
  process.exit(1);
});

server.listen(PORT, BIND, () => {
  log("info", `listening on http://${BIND}:${PORT}`);
  streamLoop().catch((err) => {
    log("error", `stream supervisor crashed: ${errorMessage(err)}`);
    process.exit(1);
  });
});
