# `core/encre_agent/protocol/handlers/run.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 1841 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [run.py](../../../../core/encre_agent/protocol/handlers/run.py) |

## Firmiana session tagging

`_h_run` and `_h_resume` stamp `firmiana-main` with `origin="firmiana"` and
`channel="firmiana"` before ordinary channel tagging. Firmiana runs skip sidebar indexing
and auto-naming; outbound run frames are suppressed by `HandlerBase._send`.

## Run ownership

`_h_run` and `_h_resume` decide run ownership solely from the durable execution
record (`SessionManager.is_execution_live`); the local asyncio task is never a
fallback authority. A live lease or live owner process — including one in
another gateway — means the prompt is queued and a `busy` error is returned,
and `_h_resume` reconciles the advisory state hint only from that durable
projection. `_run_agent`
snapshots `SessionManager.get_execution_run_id` before dispatching the first
event and compares it at teardown, so a superseded run does not release the run
slot or publish mode state for the newer generation. `SessionInfo.agent_task`
is the local transport handle; durable ownership lives in the execution record.

## Attachment handling

`_h_run` resolves every attachment through
`encre.backends.multimodal.build_user_content_blocks`: inline base64, data URLs
and on-disk paths all work, images are validated/downscaled/re-encoded, and the
per-message image budget is enforced. It passes
`declared_multimodal_kinds(backend)` as `allowed_media`, so PDF/audio/video are
only inlined for providers that document them; the rest become a text note with
a file-tool hint instead of a wasted large payload. A `notes` sink collects every
attachment-derived text block (unreadable/omitted/unsupported notes and the
rendered non-image attachment body) so it never merges into the user's message
content. The multimodal branch is
taken when the active model declares `multimodal`, its per-model
`capabilities["multimodal_input"]` verdict is `"supported"`, the probe reports
`"supported"`, or a known vision
model (`registry.resolve_model_info().supports_images`) sits behind a
vision-capable backend; a per-model `"multimodal_input": "unsupported"` (or a
probe `"unsupported"`) forces the text-only preamble. Lightweight attachment
metadata (name/path/size/mime) is stored on the user message so reopened
sessions can rebuild file cards.

When the model has no vision, the same attachments go through
`build_text_attachments`: image format/dimensions/size/path plus local OCR text
replace the bare path list, so a text-only model still receives readable
content. That block is never prepended to the prompt: `_h_run` stores the user
message with only the user's own words and injects the collected notes right
after it as a synthetic (`is_synthetic=True`) machine-context message wrapped by
`_render_attachment_context`. The renderer drops synthetic messages, so
attachment notes (e.g. `[Attached image: ... (could not be read)]`) are model
context and never appear as user input or leak into future bubbles.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RunHandlers` | class | `class RunHandlers` | Streaming execution mixin: ``run`` / ``retry`` / ``resume`` over the durable execution record. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_STREAM_DELTA_WINDOW`, `_STREAM_DELTA_MAX_CHARS`, `_coalesce_stream_deltas`, `_HISTORY_TAIL_SIZE`, `_HISTORY_BACKFILL_PAGE_SIZE`, `_sync_model_from_fallback`, `_render_attachment_context`, `_format_attachments`, `_fmt_size`, `_LANG_MAP`, `_ext_to_lang`

## Stream delta coalescing context

`_coalesce_stream_deltas` drives the source async iterator in one persistent
pump task feeding a bounded queue. Earlier it called `iterator.__anext__()`
in a fresh task per event, which executed each generator step in a copied
context: ContextVars set inside `EncreLoop.run` (active loop, bash workspace,
progress emitter) were lost after the first yielded event, and token resets
failed with "created in a different Context". The persistent task keeps those
bindings intact for the whole run, including cancellation cleanup.

## Module constants

| Name | Value |
|---|---|
| `_STREAM_DELTA_WINDOW` | `0.05` |
| `_STREAM_DELTA_MAX_CHARS` | `2048` |
| `_HISTORY_TAIL_SIZE` | `60` |
| `_HISTORY_BACKFILL_PAGE_SIZE` | `24` |
| `_LANG_MAP` | `{'.py': 'python', '.js': 'javascript', '.ts': 'typescript', '.tsx': 'tsx', '.jsx': 'jsx', '.html': 'html', '.css': 'css'…` |

## Classes

### `RunHandlers`

Visibility: **PUBLIC** · Streaming execution mixin: ``run`` / ``retry`` / ``resume`` over the durable execution record.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_run` | `async def _h_run(ws: Any, msg: ClientRun) -> None` | Execute one prompt turn against the resolved session. | INTERNAL |
| `_install_background_wake` | `def _install_background_wake(session: Any) -> None` | Bind the session loop's background completion wake to this handler. | INTERNAL |
| `_schedule_background_wake` | `def _schedule_background_wake(session: Any, notice: str) -> None` | Schedule one idle wake turn on the handler's tracked task set. | INTERNAL |
| `_wake_background_session` | `async def _wake_background_session(session: Any, notice: str) -> None` | Wake an idle session for a background sub-agent completion, or re-queue the notice if a turn is active. | INTERNAL |
| `_h_queue_list` | `async def _h_queue_list(ws: Any, msg: ClientQueueList) -> None` | Return one conversation's queued prompts to the requesting socket. | INTERNAL |
| `_h_queue_pop` | `async def _h_queue_pop(ws: Any, msg: ClientQueuePop) -> None` | Take the head of one conversation's queue and run it immediately. | INTERNAL |
| `_h_queue_remove` | `async def _h_queue_remove(ws: Any, msg: ClientQueueRemove) -> None` | Delete one queued prompt by index and rebroadcast the queue. | INTERNAL |
| `_h_queue_move` | `async def _h_queue_move(ws: Any, msg: ClientQueueMove) -> None` | Reorder one queued prompt (drag-and-drop) and rebroadcast. | INTERNAL |
| `_h_queue_steer` | `async def _h_queue_steer(ws: Any, msg: ClientQueueSteer) -> None` | Pop one queued prompt and inject it as a mid-run steer. | INTERNAL |
| `_h_resume` | `async def _h_resume(ws: Any, msg: ClientResume) -> None` | Replay a session's transcript back to the client on reconnect and push its queue snapshot (`queued_submits`). A sub-agent session id resolves to its `sub_agents/<sid>/` transcript (channel `sub_agent`, state `idle`), or an empty `running` view while the live background run has not persisted yet; it never creates a blank main conversation. Tail-first: `session_ready` carries the recent tail, then older history is pushed in newest-page-first chunks (`_HISTORY_BACKFILL_PAGE_SIZE`, split at user-turn boundaries) over the sharded `session:<sid>:history-backfill` topic with each page's `page`/`pages`/`user_index_offset` meta so the renderer can prepend pages incrementally. Resuming a RUNNING/AWAITING_APPROVAL session captures the loop's pending stream text/thinking on the event loop and layers it via `apply_live_stream_overlay`, so the partial last assistant bubble arrives complete. | INTERNAL |
| `_h_retry` | `async def _h_retry(ws: Any, msg: ClientRetry) -> None` | Branch at a previous user message and re-run from there. | INTERNAL |
| `_load_sub_agent_view` | `def _load_sub_agent_view(session_id: str) -> tuple[list[dict[str, Any]], str] \| None` | Project a persisted sub-agent transcript for the breadcrumb viewer (via the shared `HandlerBase._load_sub_agent_transcript` reader), or return `([], "running")` for a live background run; `None` delegates normal conversation ids to `SessionManager`. | INTERNAL |

