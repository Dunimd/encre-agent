"""Gateway SDK facade (explicit export map)."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'AgentConfig': 'encre.config',
    'BasePlatformAdapter': 'encre_agent.gateway.platforms.base',
    'ChannelDirectory': 'encre_agent.gateway.channel_directory',
    'DEFAULT_STREAMING_BUFFER_THRESHOLD': 'encre_agent.gateway.config',
    'DEFAULT_STREAMING_CURSOR': 'encre_agent.gateway.config',
    'DEFAULT_STREAMING_EDIT_INTERVAL': 'encre_agent.gateway.config',
    'DIRECTORY_PATH': 'encre_agent.gateway.channel_directory',
    'EncreConfig': 'encre.config',
    'GatewayConfig': 'encre_agent.gateway.config',
    'HomeChannel': 'encre_agent.gateway.config',
    'MEDIA_EXTENSIONLESS_TAG_RE': 'encre_agent.gateway.platforms.base',
    'MEDIA_TAG_CLEANUP_RE': 'encre_agent.gateway.platforms.base',
    'MessageDeduplicator': 'encre_agent.gateway.platforms.helpers',
    'MessageEvent': 'encre_agent.gateway.platforms.base',
    'MessageHandler': 'encre_agent.gateway.platforms.base',
    'MessageType': 'encre_agent.gateway.platforms.base',
    'ModelConfig': 'encre.config',
    'PAIRING_CODE_LEN': 'encre_agent.gateway.pairing',
    'PAIRING_CODE_TTL': 'encre_agent.gateway.pairing',
    'PairedUser': 'encre_agent.gateway.pairing',
    'PairingCode': 'encre_agent.gateway.pairing',
    'PairingStore': 'encre_agent.gateway.pairing',
    'Platform': 'encre_agent.gateway.config',
    'PlatformConfig': 'encre_agent.gateway.config',
    'PlatformEntry': 'encre_agent.gateway.platform_registry',
    'PlatformRegistry': 'encre_agent.gateway.platform_registry',
    'ProcessingOutcome': 'encre_agent.gateway.platforms.base',
    'ProviderConfig': 'encre.config',
    'SEND_ERROR_KINDS': 'encre_agent.gateway.platforms.base',
    'STICKER_VISION_PROMPT': 'encre_agent.gateway.sticker_cache',
    'SUPPORTED_DOCUMENT_TYPES': 'encre_agent.gateway.platforms.base',
    'SUPPORTED_IMAGE_DOCUMENT_TYPES': 'encre_agent.gateway.platforms.base',
    'SUPPORTED_VIDEO_TYPES': 'encre_agent.gateway.platforms.base',
    'SendResult': 'encre_agent.gateway.platforms.base',
    'SessionSource': 'encre_agent.gateway.platforms.base',
    'SessionStore': 'encre_agent.gateway.session',
    'SubAgentConfig': 'encre.config',
    'TABLE_SEPARATOR_RE': 'encre_agent.gateway.platforms.helpers',
    'ThreadParticipationTracker': 'encre_agent.gateway.platforms.helpers',
    'acquire_scoped_lock': 'encre_agent.gateway.status',
    'asdict': 'encre_agent.gateway.pairing',
    'build_animated_sticker_injection': 'encre_agent.gateway.sticker_cache',
    'build_session_key': 'encre_agent.gateway.session',
    'build_sticker_injection': 'encre_agent.gateway.sticker_cache',
    'cache_audio_from_bytes': 'encre_agent.gateway.platforms.base',
    'cache_audio_from_url': 'encre_agent.gateway.platforms.base',
    'cache_document_from_bytes': 'encre_agent.gateway.platforms.base',
    'cache_image_from_bytes': 'encre_agent.gateway.platforms.base',
    'cache_image_from_url': 'encre_agent.gateway.platforms.base',
    'cache_media_bytes': 'encre_agent.gateway.platforms.base',
    'cache_media_from_bytes': 'encre_agent.gateway.platforms.helpers',
    'cache_media_from_url': 'encre_agent.gateway.platforms.helpers',
    'cache_sticker_description': 'encre_agent.gateway.sticker_cache',
    'cache_video_from_bytes': 'encre_agent.gateway.platforms.base',
    'canonical_whatsapp_identifier': 'encre_agent.gateway.whatsapp_identity',
    'cfg_get': 'encre.config',
    'classify_send_error': 'encre_agent.gateway.platforms.base',
    'clear_sticker_cache': 'encre_agent.gateway.sticker_cache',
    'coerce_id_list': 'encre_agent.gateway.slash_access',
    'convert_table_to_bullets': 'encre_agent.gateway.platforms.helpers',
    'datetime': 'encre_agent.gateway.platforms.base',
    'derive_gateway_busy': 'encre_agent.gateway.status',
    'derive_gateway_drainable': 'encre_agent.gateway.status',
    'env_bool': 'encre_agent.gateway.platforms.base',
    'env_float': 'encre_agent.gateway.platforms.base',
    'env_int': 'encre_agent.gateway.platforms.base',
    'expand_whatsapp_aliases': 'encre_agent.gateway.whatsapp_identity',
    'fetch_bytes_sync': 'encre_agent.gateway.platforms.helpers',
    'get_audio_cache_dir': 'encre_agent.gateway.platforms.base',
    'get_cached_description': 'encre_agent.gateway.sticker_cache',
    'get_channel_directory': 'encre_agent.gateway.channel_directory',
    'get_data_dir': 'encre.config',
    'get_document_cache_dir': 'encre_agent.gateway.platforms.base',
    'get_encre_dir': 'encre_agent.gateway.whatsapp_identity',
    'get_env_value': 'encre.config',
    'get_image_cache_dir': 'encre_agent.gateway.platforms.base',
    'get_process_start_time': 'encre_agent.gateway.status',
    'get_video_cache_dir': 'encre_agent.gateway.platforms.base',
    'is_host_excluded_by_no_proxy': 'encre_agent.gateway.platforms.base',
    'is_id_allowed': 'encre_agent.gateway.slash_access',
    'is_network_accessible': 'encre_agent.gateway.platforms.base',
    'load_env_store': 'encre.config',
    'load_gateway_config': 'encre_agent.gateway.config',
    'lookup_channel_type': 'encre_agent.gateway.channel_directory',
    'media_cache_dir': 'encre_agent.gateway.platforms.helpers',
    'merge_pending_message_event': 'encre_agent.gateway.platforms.base',
    'model_pool_key': 'encre.config',
    'normalize_whatsapp_identifier': 'encre_agent.gateway.whatsapp_identity',
    'parse_active_agents': 'encre_agent.gateway.status',
    'platform_httpx_limits': 'encre_agent.gateway.platforms._http_client_limits',
    'platform_registry': 'encre_agent.gateway.platform_registry',
    'provider_pool_key': 'encre.config',
    'proxy_kwargs_for_aiohttp': 'encre_agent.gateway.platforms.base',
    'proxy_kwargs_for_bot': 'encre_agent.gateway.platforms.base',
    'read_json': 'encre_agent.gateway.pairing',
    'read_runtime_status': 'encre_agent.gateway.status',
    'redact_phone': 'encre_agent.gateway.platforms.helpers',
    'register_plugin_adapter': 'encre_agent.gateway.platform_registry',
    'release_scoped_lock': 'encre_agent.gateway.status',
    'replace': 'encre_agent.gateway.platform_registry',
    'resolve_channel_prompt': 'encre_agent.gateway.platforms.base',
    'resolve_channel_skills': 'encre_agent.gateway.platforms.base',
    'resolve_proxy_url': 'encre_agent.gateway.platforms.base',
    'safe_url_for_log': 'encre_agent.gateway.platforms.base',
    'save_env_value': 'encre.config',
    'strip_markdown': 'encre_agent.gateway.platforms.helpers',
    'temp_file': 'encre_agent.gateway.platforms.helpers',
    'to_whatsapp_jid': 'encre_agent.gateway.whatsapp_identity',
    'truncate_text': 'encre_agent.gateway.platforms.helpers',
    'utf16_len': 'encre_agent.gateway.platforms.base',
    'validate_inbound_media_size': 'encre_agent.gateway.platforms.base',
    'validate_media_delivery_path': 'encre_agent.gateway.platforms.base',
    'write_json': 'encre_agent.gateway.pairing',
    'TEXT_INJECT_EXTENSIONS': ('encre.pluginapi.gateway', 'TEXT_INJECT_EXTENSIONS'),
    'prefix_within_utf16_limit': ('encre.pluginapi.gateway', 'prefix_within_utf16_limit'),
    'ssrf_redirect_guard': ('encre.pluginapi.gateway', 'ssrf_redirect_guard'),
    'pid_exists': ('encre.pluginapi.gateway', 'pid_exists'),
    'read_process_cmdline': ('encre.pluginapi.gateway', 'read_process_cmdline'),
    'resolve_slash_confirm': ('encre_agent.host_tools.slash_confirm', 'resolve'),
    'resolve_gateway_approval': ('encre_agent.host_tools.approval', 'resolve_gateway_approval'),
    'has_blocking_approval': ('encre_agent.host_tools.approval', 'has_blocking_approval'),
    'MicrosoftGraphTokenProvider': ('encre_agent.host_tools.microsoft_graph_auth', 'MicrosoftGraphTokenProvider'),
    'MicrosoftGraphClient': ('encre_agent.host_tools.microsoft_graph_client', 'MicrosoftGraphClient'),
}
__all__ = sorted(_EXPORTS)

# Mirrors ``encre_agent.gateway.platforms.base._TEXT_INJECT_EXTENSIONS`` so the
# public tuple can be resolved from this facade namespace without exposing the
# private attribute mapping in ``_EXPORTS``.
TEXT_INJECT_EXTENSIONS: tuple[str, ...] = (
    ".txt", ".md", ".rst", ".json", ".xml", ".yaml", ".yml", ".csv",
    ".log", ".py", ".js", ".ts", ".html", ".css", ".sh", ".bat",
    ".ini", ".cfg", ".conf", ".toml",
)


def prefix_within_utf16_limit(text: str, limit: int) -> str:
    """Clip *text* to a UTF-16 code-unit budget (product gateway bridge)."""
    import importlib

    return importlib.import_module("encre_agent.gateway.platforms.base")._prefix_within_utf16_limit(text, limit)


def ssrf_redirect_guard(url: str) -> str:
    """Validate a redirect target against SSRF rules (product gateway bridge)."""
    import importlib

    return importlib.import_module("encre_agent.gateway.platforms.base")._ssrf_redirect_guard(url)


def pid_exists(pid: int) -> bool:
    """Return whether a process with *pid* is alive (product gateway bridge)."""
    import importlib

    return importlib.import_module("encre_agent.gateway.status")._pid_exists(pid)


def read_process_cmdline(pid: int) -> str | None:
    """Return the command line of *pid*, or None (product gateway bridge)."""
    import importlib

    return importlib.import_module("encre_agent.gateway.status")._read_process_cmdline(pid)


install_facade(globals(), _EXPORTS, __all__)
