# `core/encre_agent/gateway/platforms/base.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.platforms` |
| Size | 3115 lines |
| Tag | — |
| `__all__` | — |
| Source | [base.py](../../../../core/encre_agent/gateway/platforms/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MessageType` | class | `class MessageType` | Content kind carried by a :class:`MessageEvent`. | PUBLIC |
| `MessageEvent` | class | `class MessageEvent` | Normalized inbound message, shared by every platform adapter. | PUBLIC |
| `SendResult` | class | `class SendResult` | Outcome of a single outbound message delivery. | PUBLIC |
| `classify_send_error` | function | `def classify_send_error(exc: BaseException \| None=None, error_text: str='') -> str` | Map a vendor failure to one of :data:`SEND_ERROR_KINDS`. | PUBLIC |
| `ProcessingOutcome` | class | `class ProcessingOutcome` | Terminal state of a single inbound message turn. | PUBLIC |
| `merge_pending_message_event` | function | `def merge_pending_message_event(existing: 'MessageEvent \| None', new_event: 'MessageEvent') -> 'MessageEvent'` | Append a second event to an event already in flight. | PUBLIC |
| `is_network_accessible` | function | `def is_network_accessible(host: str) -> bool` | Report whether binding to *host* exposes the server beyond loopback. | PUBLIC |
| `validate_media_delivery_path` | function | `def validate_media_delivery_path(path: str) -> str \| None` | Validate and return a safe absolute file path, or None. | PUBLIC |
| `resolve_proxy_url` | function | `def resolve_proxy_url(platform_env_var: str='', *, target_hosts: list[str] \| None=None) -> str \| None` | Resolve a proxy URL from the process environment. | PUBLIC |
| `cache_image_from_bytes` | function | `def cache_image_from_bytes(data: bytes, ext: str='.png') -> str` | Cache image bytes to a temp file and return the path. | PUBLIC |
| `cache_audio_from_bytes` | function | `def cache_audio_from_bytes(data: bytes, ext: str='.ogg') -> str` | Cache audio bytes to a temp file and return the path. | PUBLIC |
| `cache_video_from_bytes` | function | `def cache_video_from_bytes(data: bytes, ext: str='.mp4') -> str` | Cache video bytes to a temp file and return the path. | PUBLIC |
| `cache_document_from_bytes` | function | `def cache_document_from_bytes(data: bytes, filename: str='document.bin') -> str` | Cache document bytes to a temp file and return the path. | PUBLIC |
| `cache_media_bytes` | function | `def cache_media_bytes(data: bytes, *, filename: str='', mime_type: str='', default_kind: str='media') -> str` | Cache media bytes and return the path (generic dispatcher). | PUBLIC |
| `resolve_channel_prompt` | function | `def resolve_channel_prompt(config: Any, platform: str, chat_id: str) -> str` | Resolve the per-channel ephemeral prompt for a given chat. | PUBLIC |
| `resolve_channel_skills` | function | `def resolve_channel_skills(config: Any, chat_id: str, parent_id: str \| None=None) -> list[str] \| None` | Resolve the auto-skill bindings configured for a chat (exact chat wins over its parent; `None` means "not configured"). | PUBLIC |
| `get_image_cache_dir` | function | `def get_image_cache_dir() -> str` | Return the image cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `get_audio_cache_dir` | function | `def get_audio_cache_dir() -> str` | Return the audio cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `get_video_cache_dir` | function | `def get_video_cache_dir() -> str` | Return the video cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `get_document_cache_dir` | function | `def get_document_cache_dir() -> str` | Return the document cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `cache_image_from_url` | function | `def cache_image_from_url(url: str, ext: str='.png') -> str \| None` | Download image from URL and cache to a temp file. | PUBLIC |
| `cache_audio_from_url` | function | `def cache_audio_from_url(url: str, ext: str='.ogg') -> str \| None` | Download audio from URL and cache to a temp file. | PUBLIC |
| `utf16_len` | function | `def utf16_len(text: str) -> int` | Count UTF-16 code units (Telegram's length unit). | PUBLIC |
| `validate_inbound_media_size` | function | `def validate_inbound_media_size(size_bytes: int, max_bytes: int=128 * 1024 * 1024) -> bool` | Gate an inbound attachment by declared size before downloading it. | PUBLIC |
| `env_int` | function | `def env_int(name: str, default: int) -> int` | Read an integer from the environment, falling back to a default. | PUBLIC |
| `env_float` | function | `def env_float(name: str, default: float) -> float` | Read a float from the environment, falling back to a default. | PUBLIC |
| `env_bool` | function | `def env_bool(name: str, default: bool) -> bool` | Read a boolean from the environment, falling back to a default. | PUBLIC |
| `BasePlatformAdapter` | class | `class BasePlatformAdapter` | Base class for every platform adapter. | PUBLIC |
| `is_host_excluded_by_no_proxy` | function | `def is_host_excluded_by_no_proxy(host: str) -> bool` | Report whether *host* should bypass the proxy per ``NO_PROXY``. | PUBLIC |
| `proxy_kwargs_for_aiohttp` | function | `def proxy_kwargs_for_aiohttp(proxy_url: str \| None=None) -> dict` | Build aiohttp-compatible proxy keyword arguments. | PUBLIC |
| `proxy_kwargs_for_bot` | function | `def proxy_kwargs_for_bot(proxy_url: str \| None=None) -> dict` | Build bot-client-compatible proxy keyword arguments (`{"proxy": url}` or `{}`). | PUBLIC |
| `safe_url_for_log` | function | `def safe_url_for_log(url: str) -> str` | Redact credentials from a URL before it is logged. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_word_split`, `_MEDIA_EXT_ALTERNATION`, `_LOG_UNSAFE_CHARS`, `_normalize_media_tag_path`, `_path_lacks_deliverable_extension`, `_log_safe_path`, `_mask_protected_spans`, `_mask_json_string_media`, `_prefix_within_utf16_limit`, `_event_to_payload`, `_event_from_payload`, `_ssrf_redirect_guard`

## Module constants

| Name | Value |
|---|---|
| `SEND_ERROR_KINDS` | `frozenset({'too_long', 'bad_format', 'forbidden', 'not_found', 'rate_limited', 'transient', 'unknown'})` |
| `_MEDIA_EXT_ALTERNATION` | `'\|'.join(sorted((e.lstrip('.') for e in _MEDIA_DELIVERY_EXTS), key=len, reverse=True))` |
| `MEDIA_TAG_CLEANUP_RE` | `_re.compile('[`"\']?MEDIA:\\s*(?P<path>`[^`\\n]+`\|"[^"\\n]+"\|\'[^\'\\n]+\'\|(?:~/\|/\|[A-Za-z]:[/\\\\])\\S+(?:[^\\S\\n…` |
| `MEDIA_EXTENSIONLESS_TAG_RE` | `_re.compile('[`"\']?MEDIA:\\s*(?P<path>`[^`\\n]+`\|"[^"\\n]+"\|\'[^\'\\n]+\'\|(?:~/\|/\|[A-Za-z]:[/\\\\])[^\\s\\n`"\']+)…` \|
| `_LOG_UNSAFE_CHARS` | `_re.compile('[\\x00-\\x1f\\x7f\\x85\\u2028\\u2029]')` |

## Classes

### `MessageType` (enum.Enum)

Visibility: **PUBLIC** · Content kind carried by a :class:`MessageEvent`.

### `MessageEvent`

Visibility: **PUBLIC** · Normalized inbound message, shared by every platform adapter.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `` |
| `message_type` | `MessageType` | `MessageType.TEXT` |
| `source` | `SessionSource \| None` | `None` |
| `raw_message` | `Any` | `None` |
| `message_id` | `Optional[str]` | `None` |
| `platform_update_id` | `Optional[int]` | `None` |
| `media_urls` | `List[str]` | `field(default_factory=list)` |
| `media_types` | `List[str]` | `field(default_factory=list)` |
| `reply_to_message_id` | `Optional[str]` | `None` |
| `reply_to_text` | `Optional[str]` | `None` |
| `reply_to_author_id` | `Optional[str]` | `None` |
| `reply_to_author_name` | `Optional[str]` | `None` |
| `reply_to_is_own_message` | `bool` | `False` |
| `auto_skill` | `Optional[str \| list[str]]` | `None` |
| `channel_prompt` | `Optional[str]` | `None` |
| `channel_context` | `Optional[str]` | `None` |
| `timestamp` | `Optional[datetime]` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_command` | `def is_command() -> bool` | Report whether the body starts with a slash command token. | PUBLIC |
| `get_command` | `def get_command() -> str \| None` | Extract the canonical command name. | PUBLIC |
| `get_command_args` | `def get_command_args() -> str` | Extract the argument string following the command token. | PUBLIC |

### `SendResult`

Visibility: **PUBLIC** · Outcome of a single outbound message delivery.

| Field | Type | Default |
|---|---|---|
| `success` | `bool` | `` |
| `message_id` | `Optional[str]` | `None` |
| `error` | `Optional[str]` | `None` |
| `retryable` | `bool` | `False` |
| `retry_after` | `Optional[float]` | `None` |
| `error_kind` | `Optional[str]` | `None` |
| `raw` | `Any` | `None` |

### `ProcessingOutcome` (enum.Enum)

Visibility: **PUBLIC** · Terminal state of a single inbound message turn.

### `BasePlatformAdapter` (ABC)

Visibility: **PUBLIC** · Base class for every platform adapter.

| Field | Type | Default |
|---|---|---|
| `supports_code_blocks` | `bool` | `False` |
| `supports_async_delivery` | `bool` | `True` |
| `splits_long_messages` | `bool` | `False` |
| `max_message_length` | `int` | `0` |
| `typed_command_prefix` | `str` | `'/'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: PlatformConfig \| None=None, platform: Platform \| None=None) -> None` | Initialize adapter state without touching the network. | PUBLIC |
| `name` | `@property def name() -> str` | Canonical platform name used for routing and logging. | PUBLIC |
| `running` | `@property def running() -> bool` | Whether the adapter considers itself connected and processing. | PUBLIC |
| `default_push_chat_id` | `@property def default_push_chat_id() -> str \| None` | Most recent authorized inbound chat id for bare-target pushes (updated by `handle_message` after authorization succeeds). | PUBLIC |
| `has_fatal_error` | `@property def has_fatal_error() -> bool` | Whether an unrecoverable error is currently recorded. | PUBLIC |
| `authorization_is_upstream` | `@property def authorization_is_upstream() -> bool` | Whether authorization is enforced outside this adapter. | PUBLIC |
| `fatal_error_retryable` | `@property def fatal_error_retryable() -> bool` | Whether reconnection after the recorded fatal error is worth it. | PUBLIC |
| `truncate_message` | `@staticmethod def truncate_message(content: str, max_length: int) -> list[str]` | Split *content* into chunks each within *max_length* characters. | PUBLIC |
| `extract_media` | `@staticmethod def extract_media(content: str) -> Tuple[List[Tuple[str, bool]], str]` | Extract MEDIA: tags and voice directives, then strip them. | PUBLIC |
| `filter_media_delivery_paths` | `@staticmethod def filter_media_delivery_paths(media_files) -> List[Tuple[str, bool]]` | Drop unsafe paths from an extracted media list. | PUBLIC |
| `filter_local_delivery_paths` | `@staticmethod def filter_local_delivery_paths(file_paths) -> List[str]` | Drop unsafe bare local paths and canonicalize the rest. | PUBLIC |
| `extract_images` | `@staticmethod def extract_images(content: str) -> Tuple[List[Tuple[str, str]], str]` | Extract image references from markdown and HTML. | PUBLIC |
| `extract_local_files` | `@staticmethod def extract_local_files(content: str) -> Tuple[List[str], str]` | Detect bare local file paths for native delivery. | PUBLIC |
| `connect` | `@abstractmethod async def connect(*, is_reconnect: bool=False) -> bool` | Connect to the platform and start receiving messages. | PUBLIC |
| `disconnect` | `@abstractmethod async def disconnect() -> None` | Disconnect from the platform and clean up resources. | PUBLIC |
| `send` | `@abstractmethod async def send(chat_id: str, content: str, reply_to: Optional[str]=None, metadata: Optional[Dict[str, Any]]=None) -> SendResult` | Send a message to the specified chat. | PUBLIC |
| `get_chat_info` | `async def get_chat_info(chat_id: str) -> Dict[str, Any]` | Get information about a chat or channel. | PUBLIC |
| `send_typing` | `async def send_typing(chat_id: str) -> None` | Send a typing indicator. | PUBLIC |
| `send_image` | `async def send_image(chat_id: str, image_url: str, caption: str='') -> SendResult` | Send an image. | PUBLIC |
| `send_document` | `async def send_document(chat_id: str, file_path: str, caption: str='') -> SendResult` | Send a file or document. | PUBLIC |
| `send_voice` | `async def send_voice(chat_id: str, file_path: str) -> SendResult` | Send a voice message. | PUBLIC |
| `supports_message_editing_for` | `def supports_message_editing_for(chat_id: str) -> bool` | Whether outbound streaming edits are supported for this chat (default follows `SUPPORTS_MESSAGE_EDITING`). | PUBLIC |
| `send_stream_start` | `async def send_stream_start(chat_id: str, content: str, reply_to: Optional[str]=None, metadata: Optional[dict[str, Any]]=None) -> SendResult` | Send the first frame of a streaming reply; adapters with native streaming override it. | PUBLIC |
| `edit_message` | `async def edit_message(chat_id: str, message_id: str, content: str, *, finalize: bool=False) -> SendResult` | Edit an existing message; `finalize=True` closes a native stream. | PUBLIC |
| `set_message_handler` | `def set_message_handler(handler: MessageHandler) -> None` | Register the callback that receives incoming :class:`MessageEvent` objects. | PUBLIC |
| `set_fatal_error_handler` | `def set_fatal_error_handler(handler: Callable[['BasePlatformAdapter'], Awaitable[None] \| None]) -> None` | Register the callback invoked when a fatal error occurs. | PUBLIC |
| `set_session_store` | `def set_session_store(store: Any) -> None` | Set the session store for this adapter. | PUBLIC |
| `set_authz` | `def set_authz(checker: Any) -> None` | Set the authorization checker for this adapter. | PUBLIC |
| `set_pairing` | `def set_pairing(store: Any) -> None` | Set the pairing store backing the ``/pair`` command. | PUBLIC |
| `handle_message` | `async def handle_message(event: MessageEvent) -> None` | Dispatch an incoming message to the registered handler. | PUBLIC |
| `_process_turn` | `async def _process_turn(session_key: str \| None, event: MessageEvent) -> None` | Run one agent turn for *event*, then drain the session's queue. | INTERNAL |
| `_persist_pending_row` | `def _persist_pending_row(session_key: str, event: MessageEvent) -> None` | Write one queued event to the durable pending queue (best effort). | INTERNAL |
| `_pop_pending_rows` | `def _pop_pending_rows(session_key: str) -> None` | Delete the durable copies of queued events now taken for processing. | INTERNAL |
| `replay_pending` | `async def replay_pending() -> None` | Re-run messages that were still queued when the process ended. | PUBLIC |
| `build_source` | `def build_source(chat_id: str, user_id: str \| None=None, user_name: str \| None=None, chat_type: str='dm', chat_name: str \| None=None, thread_id: str \| None=None, scope_id: str \| None=None, user_id_alt: str \| None=None, is_bot: bool=False, **kwargs) -> SessionSource` | Construct a :class:`encre_agent.gateway.session.SessionSource` for this adapter. | PUBLIC |
| `_mark_connected` | `def _mark_connected() -> None` | Mark the adapter as connected and clear any prior fatal error. | INTERNAL |
| `_mark_disconnected` | `def _mark_disconnected() -> None` | Mark the adapter as disconnected. | INTERNAL |
| `_set_fatal_error` | `def _set_fatal_error(code: str, message: str, *, retryable: bool=True) -> None` | Record an unrecoverable error and stop the adapter. | INTERNAL |
| `_notify_fatal_error` | `async def _notify_fatal_error() -> None` | Invoke the registered fatal error handler, if any. | INTERNAL |
| `interrupt_session` | `def interrupt_session(session_key: str) -> bool` | Signal an active session to stop processing. | PUBLIC |
| `_register_active_session` | `def _register_active_session(session_key: str) -> asyncio.Event` | Register an active processing session for interrupt support. | INTERNAL |
| `_unregister_active_session` | `def _unregister_active_session(session_key: str) -> None` | Unregister a completed processing session. | INTERNAL |
| `_spawn_task` | `def _spawn_task(coro, *, name: str \| None=None) -> asyncio.Task` | Spawn a background task tracked by this adapter. | INTERNAL |
| `_cancel_background_tasks` | `async def _cancel_background_tasks() -> None` | Cancel every task the adapter owns. | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `classify_send_error` | `def classify_send_error(exc: BaseException \| None=None, error_text: str='') -> str` | Map a vendor failure to one of :data:`SEND_ERROR_KINDS`. | PUBLIC |
| `merge_pending_message_event` | `def merge_pending_message_event(existing: 'MessageEvent \| None', new_event: 'MessageEvent') -> 'MessageEvent'` | Append a second event to an event already in flight. | PUBLIC |
| `is_network_accessible` | `def is_network_accessible(host: str) -> bool` | Report whether binding to *host* exposes the server beyond loopback. | PUBLIC |
| `validate_media_delivery_path` | `def validate_media_delivery_path(path: str) -> str \| None` | Validate and return a safe absolute file path, or None. | PUBLIC |
| `resolve_proxy_url` | `def resolve_proxy_url(platform_env_var: str='', *, target_hosts: list[str] \| None=None) -> str \| None` | Resolve a proxy URL from the process environment. | PUBLIC |
| `cache_image_from_bytes` | `def cache_image_from_bytes(data: bytes, ext: str='.png') -> str` | Cache image bytes to a temp file and return the path. | PUBLIC |
| `cache_audio_from_bytes` | `def cache_audio_from_bytes(data: bytes, ext: str='.ogg') -> str` | Cache audio bytes to a temp file and return the path. | PUBLIC |
| `cache_video_from_bytes` | `def cache_video_from_bytes(data: bytes, ext: str='.mp4') -> str` | Cache video bytes to a temp file and return the path. | PUBLIC |
| `cache_document_from_bytes` | `def cache_document_from_bytes(data: bytes, filename: str='document.bin') -> str` | Cache document bytes to a temp file and return the path. | PUBLIC |
| `cache_media_bytes` | `def cache_media_bytes(data: bytes, *, filename: str='', mime_type: str='', default_kind: str='media') -> str` | Cache media bytes and return the path (generic dispatcher). | PUBLIC |
| `resolve_channel_prompt` | `def resolve_channel_prompt(config: Any, platform: str, chat_id: str) -> str` | Resolve the per-channel ephemeral prompt for a given chat. | PUBLIC |
| `resolve_channel_skills` | `def resolve_channel_skills(config: Any, chat_id: str, parent_id: str \| None=None) -> list[str] \| None` | Resolve the auto-skill bindings configured for a chat (exact chat wins over its parent; `None` means "not configured"). | PUBLIC |
| `get_image_cache_dir` | `def get_image_cache_dir() -> str` | Return the image cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `get_audio_cache_dir` | `def get_audio_cache_dir() -> str` | Return the audio cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `get_video_cache_dir` | `def get_video_cache_dir() -> str` | Return the video cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `get_document_cache_dir` | `def get_document_cache_dir() -> str` | Return the document cache directory shared with the byte/URL cache helpers. | PUBLIC |
| `cache_image_from_url` | `def cache_image_from_url(url: str, ext: str='.png') -> str \| None` | Download image from URL and cache to a temp file. | PUBLIC |
| `cache_audio_from_url` | `def cache_audio_from_url(url: str, ext: str='.ogg') -> str \| None` | Download audio from URL and cache to a temp file. | PUBLIC |
| `utf16_len` | `def utf16_len(text: str) -> int` | Count UTF-16 code units (Telegram's length unit). | PUBLIC |
| `validate_inbound_media_size` | `def validate_inbound_media_size(size_bytes: int, max_bytes: int=128 * 1024 * 1024) -> bool` | Gate an inbound attachment by declared size before downloading it. | PUBLIC |
| `env_int` | `def env_int(name: str, default: int) -> int` | Read an integer from the environment, falling back to a default. | PUBLIC |
| `env_float` | `def env_float(name: str, default: float) -> float` | Read a float from the environment, falling back to a default. | PUBLIC |
| `env_bool` | `def env_bool(name: str, default: bool) -> bool` | Read a boolean from the environment, falling back to a default. | PUBLIC |
| `is_host_excluded_by_no_proxy` | `def is_host_excluded_by_no_proxy(host: str) -> bool` | Report whether *host* should bypass the proxy per ``NO_PROXY``. | PUBLIC |
| `proxy_kwargs_for_aiohttp` | `def proxy_kwargs_for_aiohttp(proxy_url: str \| None=None) -> dict` | Build aiohttp-compatible proxy keyword arguments. | PUBLIC |
| `proxy_kwargs_for_bot` | `def proxy_kwargs_for_bot(proxy_url: str \| None=None) -> dict` | Build bot-client-compatible proxy keyword arguments (`{"proxy": url}` or `{}`). | PUBLIC |
| `safe_url_for_log` | `def safe_url_for_log(url: str) -> str` | Redact credentials from a URL before it is logged. | PUBLIC |

## Flagship hardening (2026-12-27)

- UTF-16 prefix/len helpers, `TEXT_INJECT_EXTENSIONS`, and `_ssrf_redirect_guard` delegate to the canonical `encre.pluginapi.gateway` / `encre.capabilities.process` implementations instead of duplicating local copies.
