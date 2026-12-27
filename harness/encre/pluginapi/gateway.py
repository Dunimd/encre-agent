"""Gateway SDK facade (explicit export map).

Every product backing symbol resolves through the ``gateway`` source registry
that :mod:`encre_agent.gateway` populates via ``register_sources("gateway", ...)``
when the product gateway package loads.  The harness module therefore carries
**no** product imports or product module names -- in a harness-only install
those symbols raise ``AttributeError``/``ImportError`` instead of reaching into
``encre_agent``.  Pure harness helpers (UTF-16 budgeting, redirect SSRF guard,
process liveness/cmdline, text-inject extensions) live here as the single
implementation and are delegated to by the product gateway helpers.
"""

from encre.pluginapi._resolver import install_facade

_CONFIG_EXPORTS: tuple[str, ...] = ('AgentConfig',
 'EncreConfig',
 'ModelConfig',
 'ProviderConfig',
 'SubAgentConfig',
 'cfg_get',
 'get_data_dir',
 'get_env_value',
 'load_env_store',
 'model_pool_key',
 'provider_pool_key',
 'save_env_value')
_REGISTERED_EXPORTS: tuple[str, ...] = (
    'BasePlatformAdapter',
    'ChannelDirectory',
    'DEFAULT_STREAMING_BUFFER_THRESHOLD',
    'DEFAULT_STREAMING_CURSOR',
    'DEFAULT_STREAMING_EDIT_INTERVAL',
    'DIRECTORY_PATH',
    'GatewayConfig',
    'HomeChannel',
    'MEDIA_EXTENSIONLESS_TAG_RE',
    'MEDIA_TAG_CLEANUP_RE',
    'MessageDeduplicator',
    'MessageEvent',
    'MessageHandler',
    'MessageType',
    'MicrosoftGraphClient',
    'MicrosoftGraphTokenProvider',
    'PAIRING_CODE_LEN',
    'PAIRING_CODE_TTL',
    'PairedUser',
    'PairingCode',
    'PairingStore',
    'Platform',
    'PlatformConfig',
    'PlatformEntry',
    'PlatformRegistry',
    'ProcessingOutcome',
    'SEND_ERROR_KINDS',
    'STICKER_VISION_PROMPT',
    'SUPPORTED_DOCUMENT_TYPES',
    'SUPPORTED_IMAGE_DOCUMENT_TYPES',
    'SUPPORTED_VIDEO_TYPES',
    'SendResult',
    'SessionSource',
    'SessionStore',
    'TABLE_SEPARATOR_RE',
    'ThreadParticipationTracker',
    'acquire_scoped_lock',
    'asdict',
    'build_animated_sticker_injection',
    'build_session_key',
    'build_sticker_injection',
    'cache_audio_from_bytes',
    'cache_audio_from_url',
    'cache_document_from_bytes',
    'cache_image_from_bytes',
    'cache_image_from_url',
    'cache_media_bytes',
    'cache_media_from_bytes',
    'cache_media_from_url',
    'cache_sticker_description',
    'cache_video_from_bytes',
    'canonical_whatsapp_identifier',
    'classify_send_error',
    'clear_sticker_cache',
    'coerce_id_list',
    'convert_table_to_bullets',
    'datetime',
    'deliver_to_connectors',
    'derive_gateway_busy',
    'derive_gateway_drainable',
    'env_bool',
    'env_float',
    'env_int',
    'expand_whatsapp_aliases',
    'fetch_bytes_sync',
    'get_audio_cache_dir',
    'get_cached_description',
    'get_channel_directory',
    'get_document_cache_dir',
    'get_encre_dir',
    'get_image_cache_dir',
    'get_process_start_time',
    'get_video_cache_dir',
    'has_blocking_approval',
    'is_host_excluded_by_no_proxy',
    'is_id_allowed',
    'is_network_accessible',
    'list_connectors',
    'load_gateway_config',
    'lookup_channel_type',
    'media_cache_dir',
    'merge_pending_message_event',
    'normalize_whatsapp_identifier',
    'parse_active_agents',
    'platform_httpx_limits',
    'platform_registry',
    'proxy_kwargs_for_aiohttp',
    'proxy_kwargs_for_bot',
    'read_json',
    'read_runtime_status',
    'redact_phone',
    'register_plugin_adapter',
    'release_scoped_lock',
    'replace',
    'resolve_channel_prompt',
    'resolve_channel_skills',
    'resolve_gateway_approval',
    'resolve_proxy_url',
    'resolve_slash_confirm',
    'safe_url_for_log',
    'strip_markdown',
    'temp_file',
    'to_whatsapp_jid',
    'truncate_text',
    'validate_inbound_media_size',
    'validate_media_delivery_path',
    'write_json',
)
_LOCAL_EXPORTS: tuple[str, ...] = (
    'TEXT_INJECT_EXTENSIONS',
    'pid_exists',
    'prefix_within_utf16_limit',
    'read_process_cmdline',
    'ssrf_redirect_guard',
    'utf16_len',
)

_EXPORTS: dict[str, object] = {
    **{name: "encre.config" for name in _CONFIG_EXPORTS},
    **{name: ("@registered", "gateway") for name in _REGISTERED_EXPORTS},
    **{name: ("encre.pluginapi.gateway", name) for name in _LOCAL_EXPORTS},
    # Product alias: `host_tools.slash_confirm` exports the resolver as `resolve`.
    "resolve_slash_confirm": ("@registered", "gateway", "resolve"),
}
__all__ = sorted(_EXPORTS)

TEXT_INJECT_EXTENSIONS: tuple[str, ...] = (
    ".txt", ".md", ".rst", ".json", ".xml", ".yaml", ".yml", ".csv",
    ".log", ".py", ".js", ".ts", ".html", ".css", ".sh", ".bat",
    ".ini", ".cfg", ".conf", ".toml",
)


def utf16_len(text: str) -> int:
    """Count UTF-16 code units (vendor message-length unit)."""
    return len(text.encode("utf-16-le")) // 2


def prefix_within_utf16_limit(text: str, limit: int) -> str:
    """Return the longest prefix of *text* within *limit* UTF-16 code units."""
    if limit <= 0:
        return ""
    encoded = text.encode("utf-16-le")
    if len(encoded) // 2 <= limit:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(text[:mid].encode("utf-16-le")) // 2 <= limit:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo]


def ssrf_redirect_guard(url: str) -> str:
    """Return *url* when it passes SSRF validation, else ``""``."""
    from encre import EncreSSRFGuard

    return url if EncreSSRFGuard().validate_url(url) else ""


def pid_exists(pid: int) -> bool:
    """Return whether a live process with *pid* exists (capability seam)."""
    from encre.capabilities.process import pid_exists as _pid_exists

    return _pid_exists(pid)


def read_process_cmdline(pid: int) -> str | None:
    """Return the joined command line of *pid*, or ``None`` (capability seam)."""
    from encre.capabilities.process import read_process_cmdline as _read_cmdline

    return _read_cmdline(pid)


install_facade(globals(), _EXPORTS, __all__)
