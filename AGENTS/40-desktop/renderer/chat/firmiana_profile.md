# `desktop/renderer/src/chat/firmiana_profile.ts`

**Purpose** — The Firmiana session identity and its messenger presentation profile.

| Field | Value |
|---|---|
| Package | `desktop/renderer/src/chat` |
| Exports | 7 (`FIRMIANA_SESSION_ID`, `FIRMIANA_DISPLAY_NAME`, `isFirmianaSession`, `setFirmianaMode`, `isFirmianaMode`, `formatFirmianaTime`, `needsTimeSeparator`) |
| Source | [firmiana_profile.ts](../../../../desktop/renderer/src/chat/firmiana_profile.ts) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `FIRMIANA_SESSION_ID` | constant | `"firmiana-main"` | The persistent Firmiana conversation's session id. It is never listed as task history. |
| `FIRMIANA_DISPLAY_NAME` | constant | `"Firmiana"` | The label `updateSessionBarName` fixes the session bar to while Firmiana is open. |
| `isFirmianaSession` | function | `(sessionId: string \| null \| undefined) => boolean` | True when the given session id is the Firmiana conversation. |
| `setFirmianaMode` | function | `(on: boolean) => void` | Toggle the `firmiana-mode` body class — the one switch behind the messenger look. |
| `isFirmianaMode` | function | `() => boolean` | True while the messenger look is active. |
| `formatFirmianaTime` | function | `(timestamp: number) => string` | WeChat-style label: clock time today, "yesterday + time", weekday + time within a week, full date beyond. Uses `Intl`, so no extra translation keys. |
| `needsTimeSeparator` | function | `(timestamp: number, previousTimestamp: number) => boolean` | True when a 5-minute-or-longer silence precedes the message. |
| `formatFirmianaTimeFull` | function | `(timestamp: number) => string` | Expanded divider form: year/month/day + weekday + clock time, ordered by the active locale through `Intl`. |

## Presentation profile

Firmiana keeps the ordinary renderer, the ordinary message pipeline and the
ordinary session (`firmiana-main`) — `firmiana-mode` only changes what is painted:

- both sides get bubbles: the assistant text reuses the `.user-bubble` style
  (one shared CSS rule) and only the alignment differs. Firmiana also zeroes the
  ordinary assistant wrapper padding (`.chat-view .assistant-text` had
  `4px 0 12px`) and the last markdown block's bottom margin, because
  `.chat-view .msg-text p` otherwise leaves a 6px gap inside the bubble;
  `.turn` and `.user-item` get the same 10px bottom spacing;
- the agent header, thinking strips, tool cards and every action row are
  removed by `buildTimeline`;
- the input model selector, the context ring and the summary panel are hidden
  (the session-sidebar toggle stays), and the placeholder switches to
  `input.firmianaPlaceholder`;
- the run machinery stays out of the thread: the shimmering status line
  (`#chat-status-bar`, the "brain cells…" quotes), the right-edge scroll
  rail (`#chat-scroll-indicator`) and the send↔stop state button
  (`#btn-stop`) are never painted — the composer always shows the plain send
  button, the way a messenger does;
- nothing can interrupt or take back what was said: `cancel()` returns early
  under `isFirmianaMode()` (no stop button, no Escape cancel) and the submit
  queue dock (`.dock-row` / `.dock-panel`: edit, steer, send-now, delete) is
  hidden, so a sent message is delivered and simply waits its turn behind the
  reply in progress;
- answers arrive whole: `text_delta` frames are buffered in
  `core/stream.ts` (`_flushFirmianaPendingText`) and committed through
  `state.appendFirmianaTextBlock()` when the segment ends — the next thinking
  delta, the next tool call, `finish`, an error, or the next turn's
  `run_started`. Nothing streams token by token in this conversation;
- a sent message is painted immediately even when the reply in progress has
  to finish first: `submit()` adds the bubble with `pendingEcho`, the reply
  keeps landing in its own bubble above it, and `queued_run_started` adopts
  the bubble through `state.beginQueuedTurn()` instead of adding a duplicate;
- quoting travels as a markdown blockquote (`> author：text`), so the
  composer preview, the sent bubble and a replayed history all render the
  same card;
- every answer block keeps its own bubble: `buildTimeline` folds adjacent
  text segments together only outside Firmiana (that fold hides the seam a
  filtered tool would leave), so a turn with text → tool → text shows two
  separate replies;
- long silences get a centered WeChat-style time divider; its `data-short` /
  `data-full` pair lets a click toggle between the clock and the full
  date + weekday form (both rendered by `Intl` in the active locale);
- every bubble carries one hover-only action, **reply**, which opens the
  shared composer quote preview (`quoteMessage`); text selection there offers
  copy only.

The class is set in `openFirmianaOverlay` / `closeFirmianaOverlay` and re-derived from
the active session id on every `session_ready`, so it can never stay stuck on
after the user opens an ordinary conversation.
