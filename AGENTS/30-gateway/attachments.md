# `core/encre_agent/attachments.py`

**Purpose** — Canonical attachment pipeline shared by every user input surface: desktop composer attachments, IM platform media and backlogged submits.

| Field | Value |
|---|---|
| Package | `encre_agent` |
| Tag | PRODUCT ATTACHMENT PIPELINE |
| `__all__` | `TurnInputPlan`, `acompose_turn_input`, `compose_turn_input`, `ext_to_lang`, `fmt_size`, `format_attachments`, `history_attachment_records`, `render_attachment_context`, `stage_inbound_media` |
| Source | [attachments.py](../../../core/encre_agent/attachments.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TurnInputPlan` | class | `@dataclass(slots=True) class TurnInputPlan` | Prepared input for one agent turn. | PUBLIC |
| `fmt_size` | function | `def fmt_size(size: int) -> str` | Format a byte count as a compact human-readable string. | PUBLIC |
| `ext_to_lang` | function | `def ext_to_lang(ext: str) -> str` | Look up the fenced-code language tag for a lowercased extension. | PUBLIC |
| `format_attachments` | function | `def format_attachments(attachments: list[dict[str, Any]]) -> str` | Render attachment dicts as a fenced markdown preamble. | PUBLIC |
| `render_attachment_context` | function | `def render_attachment_context(notes: list[str]) -> str` | Wrap attachment-derived notes as machine context for the current turn. | PUBLIC |
| `history_attachment_records` | function | `def history_attachment_records(attachments: list[dict[str, Any]] \| None) -> list[dict[str, Any]]` | Build lightweight metadata for attachment file cards in history. | PUBLIC |
| `compose_turn_input` | function | `def compose_turn_input(agent: Any, prompt: str, attachments: list[dict[str, Any]] \| None) -> TurnInputPlan` | Project a prompt plus attachments for one agent turn. | PUBLIC |
| `acompose_turn_input` | function | `async def acompose_turn_input(agent: Any, prompt: str, attachments: list[dict[str, Any]] \| None) -> TurnInputPlan` | Async wrapper running `compose_turn_input` off the event loop. | PUBLIC |
| `stage_inbound_media` | function | `def stage_inbound_media(session_id: str, media_urls: list[str] \| None, media_types: list[str] \| None=None) -> list[dict[str, Any]]` | Stage inbound IM media into `<session files dir>/tmp`. | PUBLIC |

## Turn projection flow

1. Callers either already staged files (desktop: `attachments:stage` IPC into
   `<session files>/tmp`) or call `stage_inbound_media` with
   `MessageEvent.media_urls` / `media_types` (IM gateway). Staging accepts data
   URLs, local adapter-cache paths, `file://` URIs and HTTP(S) URLs, sanitizes
   names, deduplicates collisions and reuses paths already under the session
   files directory.
2. `compose_turn_input` resolves the active model's per-model capability map
   (`multimodal_input`, `multimodal_input_pdf`, `multimodal_input_audio`,
   `multimodal_input_video`) against the backend's declared protocol kinds.
   Legacy rows without a capability map fall back to the legacy vision flags.
3. Multimodal turns call `build_user_content_blocks` with `allowed_media`,
   store the content array as the user message and return `run_prompt=""`
   (caller-staged signal for `prompt_build`). Text-only turns call
   `build_text_attachments`, keep the original prompt and wrap notes in a
   synthetic `[ATTACHMENT CONTEXT]` message.
4. `history_attachments` stores only lightweight name/path/size/mime metadata
   on the user message; base64 bodies never enter session history.
