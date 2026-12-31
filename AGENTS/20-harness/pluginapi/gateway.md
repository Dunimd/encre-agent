# `harness/encre/pluginapi/gateway.py`

**Purpose** — Gateway SDK facade (explicit export map).

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 206 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 125 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [gateway.py](../../../harness/encre/pluginapi/gateway.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name either directly to a harness module `encre.*`, to the `@registered` `gateway`
source group, or to a facade-local helper. The product layer registers its backing modules
via `register_host_sources("gateway", (...))` on the base contract
(`encre.contracts.host_extensions`); the harness facade contains no product module paths.

## Exports

| Name | Defined in |
|---|---|
| `AgentConfig` | `encre.config` |
| `BasePlatformAdapter` | `@registered` group `gateway` |
| `ChannelDirectory` | `@registered` group `gateway` |
| `DEFAULT_STREAMING_BUFFER_THRESHOLD` | `@registered` group `gateway` |
| `DEFAULT_STREAMING_CURSOR` | `@registered` group `gateway` |
| `DEFAULT_STREAMING_EDIT_INTERVAL` | `@registered` group `gateway` |
| `EncreConfig` | `encre.config` |
| `GatewayConfig` | `@registered` group `gateway` |
| `HomeChannel` | `@registered` group `gateway` |
| `MEDIA_EXTENSIONLESS_TAG_RE` | `@registered` group `gateway` |
| `MEDIA_TAG_CLEANUP_RE` | `@registered` group `gateway` |
| `MessageDeduplicator` | `@registered` group `gateway` |
| `MessageEvent` | `@registered` group `gateway` |
| `MessageHandler` | `@registered` group `gateway` |
| `MessageType` | `@registered` group `gateway` |
| `ModelConfig` | `encre.config` |
| `PAIRING_CODE_LEN` | `@registered` group `gateway` |
| `PAIRING_CODE_TTL` | `@registered` group `gateway` |
| `PairedUser` | `@registered` group `gateway` |
| `PairingCode` | `@registered` group `gateway` |
| `PairingStore` | `@registered` group `gateway` |
| `Platform` | `@registered` group `gateway` |
| `PlatformConfig` | `@registered` group `gateway` |
| `PlatformEntry` | `@registered` group `gateway` |
| `PlatformRegistry` | `@registered` group `gateway` |
| `ProcessingOutcome` | `@registered` group `gateway` |
| `ProviderConfig` | `encre.config` |
| `SEND_ERROR_KINDS` | `@registered` group `gateway` |
| `STICKER_VISION_PROMPT` | `@registered` group `gateway` |
| `SUPPORTED_DOCUMENT_TYPES` | `@registered` group `gateway` |
| `SUPPORTED_IMAGE_DOCUMENT_TYPES` | `@registered` group `gateway` |
| `SUPPORTED_VIDEO_TYPES` | `@registered` group `gateway` |
| `SendResult` | `@registered` group `gateway` |
| `SessionSource` | `@registered` group `gateway` |
| `SessionStore` | `@registered` group `gateway` |
| `SubAgentConfig` | `encre.config` |
| `TABLE_SEPARATOR_RE` | `@registered` group `gateway` |
| `ThreadParticipationTracker` | `@registered` group `gateway` |
| `acquire_scoped_lock` | `@registered` group `gateway` |
| `asdict` | `@registered` group `gateway` |
| `build_animated_sticker_injection` | `@registered` group `gateway` |
| `build_session_key` | `@registered` group `gateway` |
| `build_sticker_injection` | `@registered` group `gateway` |
| `cache_audio_from_bytes` | `@registered` group `gateway` |
| `cache_audio_from_url` | `@registered` group `gateway` |
| `cache_document_from_bytes` | `@registered` group `gateway` |
| `cache_image_from_bytes` | `@registered` group `gateway` |
| `cache_image_from_url` | `@registered` group `gateway` |
| `cache_media_bytes` | `@registered` group `gateway` |
| `cache_media_from_bytes` | `@registered` group `gateway` |
| `cache_media_from_url` | `@registered` group `gateway` |
| `cache_sticker_description` | `@registered` group `gateway` |
| `cache_video_from_bytes` | `@registered` group `gateway` |
| `canonical_whatsapp_identifier` | `@registered` group `gateway` |
| `cfg_get` | `encre.config` |
| `classify_send_error` | `@registered` group `gateway` |
| `clear_sticker_cache` | `@registered` group `gateway` |
| `coerce_id_list` | `@registered` group `gateway` |
| `convert_table_to_bullets` | `@registered` group `gateway` |
| `datetime` | `@registered` group `gateway` |
| `deliver_to_connectors` | `@registered` group `gateway` |
| `derive_gateway_busy` | `@registered` group `gateway` |
| `derive_gateway_drainable` | `@registered` group `gateway` |
| `env_bool` | `@registered` group `gateway` |
| `env_float` | `@registered` group `gateway` |
| `env_int` | `@registered` group `gateway` |
| `expand_whatsapp_aliases` | `@registered` group `gateway` |
| `fetch_bytes_sync` | `@registered` group `gateway` |
| `get_audio_cache_dir` | `@registered` group `gateway` |
| `get_cached_description` | `@registered` group `gateway` |
| `get_channel_directory` | `@registered` group `gateway` |
| `get_data_dir` | `@registered` group `system` |
| `get_document_cache_dir` | `@registered` group `gateway` |
| `get_encre_dir` | `@registered` group `gateway` |
| `get_env_value` | `encre.config` |
| `get_image_cache_dir` | `@registered` group `gateway` |
| `get_process_start_time` | `encre.pluginapi.gateway (defined here)` |
| `get_video_cache_dir` | `@registered` group `gateway` |
| `is_host_excluded_by_no_proxy` | `@registered` group `gateway` |
| `is_id_allowed` | `@registered` group `gateway` |
| `is_network_accessible` | `@registered` group `gateway` |
| `list_connectors` | `@registered` group `gateway` |
| `load_env_store` | `encre.config` |
| `load_gateway_config` | `@registered` group `gateway` |
| `lookup_channel_type` | `@registered` group `gateway` |
| `media_cache_dir` | `@registered` group `gateway` |
| `merge_pending_message_event` | `@registered` group `gateway` |
| `model_pool_key` | `encre.config` |
| `normalize_whatsapp_identifier` | `@registered` group `gateway` |
| `parse_active_agents` | `@registered` group `gateway` |
| `platform_httpx_limits` | `@registered` group `gateway` |
| `platform_registry` | `@registered` group `gateway` |
| `provider_pool_key` | `encre.config` |
| `proxy_kwargs_for_aiohttp` | `@registered` group `gateway` |
| `proxy_kwargs_for_bot` | `@registered` group `gateway` |
| `read_json` | `@registered` group `gateway` |
| `read_runtime_status` | `@registered` group `gateway` |
| `redact_phone` | `@registered` group `gateway` |
| `register_plugin_adapter` | `@registered` group `gateway` |
| `release_scoped_lock` | `@registered` group `gateway` |
| `replace` | `@registered` group `gateway` |
| `resolve_channel_prompt` | `@registered` group `gateway` |
| `resolve_channel_skills` | `@registered` group `gateway` |
| `resolve_proxy_url` | `@registered` group `gateway` |
| `safe_url_for_log` | `@registered` group `gateway` |
| `save_env_value` | `encre.config` |
| `strip_markdown` | `@registered` group `gateway` |
| `temp_file` | `@registered` group `gateway` |
| `to_whatsapp_jid` | `@registered` group `gateway` |
| `truncate_text` | `@registered` group `gateway` |
| `utf16_len` | `@registered` group `gateway` |
| `validate_inbound_media_size` | `@registered` group `gateway` |
| `validate_media_delivery_path` | `@registered` group `gateway` |
| `write_json` | `@registered` group `gateway` |
| `TEXT_INJECT_EXTENSIONS` | `encre.pluginapi.gateway (defined here)` |
| `prefix_within_utf16_limit` | `encre.pluginapi.gateway (defined here)` |
| `ssrf_redirect_guard` | `encre.pluginapi.gateway (defined here)` |
| `pid_exists` | `encre.pluginapi.gateway (defined here)` |
| `read_process_cmdline` | `encre.pluginapi.gateway (defined here)` |
| `resolve_slash_confirm` | `encre.pluginapi.gateway (defined here)` |
| `resolve_gateway_approval` | `encre.pluginapi.gateway (defined here)` |
| `has_blocking_approval` | `encre.pluginapi.gateway (defined here)` |
| `MicrosoftGraphTokenProvider` | `encre.pluginapi.gateway (defined here)` |
| `MicrosoftGraphClient` | `encre.pluginapi.gateway (defined here)` |

## Notes

`encre.config` is one of the delegated sources, so connectors resolve `cfg_get`
through this facade instead of importing the config module directly.

## Module-level functions

| Function | Signature | Purpose |
|---|---|---|
| `prefix_within_utf16_limit` | `def prefix_within_utf16_limit(text: str, limit: int) -> str` | Clip *text* to a UTF-16 code-unit budget (canonical helper in `encre.utils.text`). |
| `ssrf_redirect_guard` | `def ssrf_redirect_guard(url: str) -> str` | Validate a redirect target against SSRF rules (canonical helper in `encre.ssrf`). |
| `get_process_start_time` | `def get_process_start_time(pid: int) -> float \| None` | Return *pid*'s epoch start time, or None (capability seam). |
| `pid_exists` | `def pid_exists(pid: int) -> bool` | Return whether a live process with *pid* exists (capability seam). |
| `read_process_cmdline` | `def read_process_cmdline(pid: int) -> str \| None` | Return the joined command line of *pid*, or None (capability seam). |

## Core hardening (2026-12-27)

- Local canonical helpers: `TEXT_INJECT_EXTENSIONS` stays facade-local; `utf16_len`, `prefix_within_utf16_limit` delegate to `encre.utils.text`, `ssrf_redirect_guard` delegates to `encre.ssrf`, and `get_process_start_time`, `pid_exists`, `read_process_cmdline` resolve through `encre.capabilities.process`. Product gateway code uses the base helpers directly and carries no duplicate wrapper or `encre.pluginapi` import.
- `gateway.py` now has zero `encre_agent.*` imports and no `importlib` dynamic product imports: host names are registered through the base contract (`encre.contracts.host_extensions.register_host_sources("gateway", (...))`) and mapped as `("@registered", "gateway")`. `encre_agent.gateway` registers its modules (including `host_tools.slash_confirm`, `host_tools.approval`, `microsoft_graph_auth`, `microsoft_graph_client`) at import; harness-only runs keep those optional exports unresolved.

## Unified connector push facade (2026-12-27)

- `deliver_to_connectors(content, targets=None, *, origin=None)` forwards to the product `DeliveryRouter`, so plugins such as `ea-tool-notify` can push through every connected IM connector (QQ, Telegram, WeChat, Slack, Discord, etc.). A bare target such as `qqbot` resolves its home channel or most recent authorized inbound chat; `qqbot:<chat_id>` is explicit. Omitted/empty targets deliver to all connected connectors.
- `list_connectors()` returns connected connector descriptors (`name`, `label`, `connected`, `default_target`) from the active gateway runner.
- Both resolve from `encre_agent.gateway.delivery`, registered through the base-host extension contract (`register_host_sources("gateway", (...))`); no direct `encre_agent` imports are needed by plugins.
