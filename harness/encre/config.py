# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Central configuration model for Encre.

Defines the dataclasses that describe an Encre session -- the top-level
:class:`EncreConfig`, per-model :class:`ModelConfig`, sub-agent and
agent configs, and the serialisation helpers that read/write the encrypted
configuration under the data directory. Also provides the ``ThinkingConfig``
union (de)serialisation shared with other modules.

Persistence is delegated to :mod:`encre.config_store`, which splits the
configuration across one file per responsibility (models / agents /
adapters / mcp / ui / runtime) instead of dumping the whole blob into what
used to be called the "model config file".  The public API here --
:meth:`EncreConfig.from_file` and :meth:`EncreConfig.save` -- is unchanged.
"""




import os


import weakref


import random as random


import time as time


from dataclasses import dataclass, field, replace


from pathlib import Path


from typing import Any  # noqa: F401


from encre import config_store


from encre.kernel.services import unprotect_secret
from encre.kernel.services import protect_secret  # noqa: F401


from encre.storage.io import key_exists, read_text as read_stored_text
from encre.storage.io import write_text as write_stored_text  # noqa: F401
from encre.storage.keys import storage_key


from encre.utils.types import AdaptiveThinking  # noqa: F401
from encre.utils.types import DisabledThinking  # noqa: F401
from encre.utils.types import EnabledThinking  # noqa: F401
from encre.utils.types import PermissionMode  # noqa: F401
from encre.utils.types import ThinkingConfig  # noqa: F401


from ._config_models_part import AgentConfig as AgentConfig, ModelConfig as ModelConfig, ProviderConfig as ProviderConfig, provider_pool_key as provider_pool_key, _group_models_into_providers as _group_models_into_providers, SubAgentConfig as SubAgentConfig, PermissionsConfig as PermissionsConfig
from ._config_models_part import cfg_get as cfg_get  # noqa: F401
from ._config_models_part import _thinking_config_to_dict as _thinking_config_to_dict  # noqa: F401
from ._config_models_part import _thinking_config_from_dict as _thinking_config_from_dict  # noqa: F401
from ._config_models_part import _optional_float as _optional_float  # noqa: F401
from ._config_models_part import _optional_int as _optional_int  # noqa: F401
from ._config_models_part import model_pool_key as model_pool_key  # noqa: F401
from ._config_models_part import PermissionRule as PermissionRule  # noqa: F401
from ._config_models_part import NetworkPolicyConfig as NetworkPolicyConfig  # noqa: F401

from ._config_encre_part import _EncreConfigMethodsMixin as _EncreConfigMethodsMixin


__all__ = [
    "AgentConfig",
    "EncreConfig",
    "ModelConfig",
    "ProviderConfig",
    "SubAgentConfig",
    "cfg_get",
    "get_env_value",
    "load_env_store",
    "model_pool_key",
    "provider_pool_key",
    "save_env_value",
]


def _get_config_path() -> str:
    """Return the logical key of the legacy monolithic config file.

    The canonical configuration now lives in :mod:`encre.config_store`
    (``config/*.json`` logical namespace); this shim remains for the few
    callers that still reference the old location.
    """
    return config_store.legacy_config_path()


def _find_config_file(explicit_path: str | None = None) -> str | None:
    if explicit_path:
        candidate = str(explicit_path)
        if Path(candidate).is_absolute():
            p = Path(candidate).expanduser().resolve()
            return str(p) if p.exists() else None
        return candidate if key_exists(candidate) else None
    p = _get_config_path()
    if key_exists(p):
        return p
    return None


_ENV_STORE_NAME = "env_store.json"


_env_store_loaded = False


def _env_store_path() -> str:
    """Return the logical key of the encrypted env-value store."""
    return storage_key("config", _ENV_STORE_NAME)


def _read_env_store() -> dict[str, str]:
    """Read and decrypt the env-value store; ``{}`` when absent/unusable."""
    try:
        data = config_store._read_encrypted_json(_env_store_path())
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        k: v for k, v in data.items()
        if isinstance(k, str) and isinstance(v, str)
    }


def load_env_store() -> None:
    """Decrypt-load persisted env values into ``os.environ`` (idempotent).

    Called from :meth:`EncreConfig.from_file` so credentials saved by the
    platform setup wizards (:func:`save_env_value`) are visible to adapters
    that read ``os.environ`` at runtime.  Already-exported environment
    entries win, so an explicit variable always takes precedence over the
    persisted store.
    """
    global _env_store_loaded
    if _env_store_loaded:
        return
    _env_store_loaded = True
    for name, value in _read_env_store().items():
        os.environ.setdefault(name, value)


def get_env_value(name: str, default: str | None = None) -> str | None:
    """Return *name* from ``os.environ``, loading the env store first."""
    load_env_store()
    return os.environ.get(name, default)


def save_env_value(name: str, value: str) -> None:
    """Persist *name* = *value* (encrypted) and expose it in ``os.environ``.

    The value lands in ``<data_dir>/config/env_store.json`` using the same
    encrypted atomic-write pattern as the other config group files, so
    plaintext credentials never touch the disk.  Raises on write failure
    (fail-closed) -- the caller can surface the error instead of silently
    losing a credential.
    """
    load_env_store()
    value = str(value)
    os.environ[name] = value
    store = _read_env_store()
    store[name] = value
    config_store._write_encrypted_json(_env_store_path(), store)


@dataclass
class EncreConfig(_EncreConfigMethodsMixin):
    model: str = ""

    host: str = "localhost"

    port: int = 8000

    api_key: str = ""

    base_url: str = ""

    max_tokens: int = 4096

    max_turns: int = 0

    tool_result_max_chars: int = 80000

    permission_mode: PermissionMode = "auto"

    tool_timeout_seconds: float = 300.0

    trust_project_hooks: bool = False

    # Initial seed for RunMode; once bound to a ModeManager, ``slash_command_mode``
    # is a read-only derived view of ``ModeManager.run_mode`` (writes raise).
    slash_command_mode: str = ""

    active_command: dict[str, Any] | None = None

    sandbox_enabled: bool = True

    #: Declared confinement level for confined child processes:
    #: ``read-only`` / ``workspace-write`` / ``danger-full-access``.  Resolved
    #: by :func:`encre.capabilities.process.sandbox.resolve_sandbox_posture`.
    sandbox_posture: str = "workspace-write"

    fetch_domain_policy: dict[str, str] = field(default_factory=dict)

    fetch_domain_default: str = "allow"

    workspace: str = ""

    session_max_age_hours: float = 24.0

    thinking_config: ThinkingConfig | None = None

    backend_type: str = ""

    backend_kwargs: dict[str, Any] = field(default_factory=dict)

    enable_prompt_caching: bool = True

    enable_streaming_tool_execution: bool = True

    enable_multi_stage_compact: bool = True

    enable_unified_recovery: bool = True

    enable_project_rules: bool = True

    enable_file_watcher: bool = False

    fallback_model: str = ""

    fallback_base_url: str = ""

    fallback_api_key: str = ""

    fallback_backend_type: str = ""

    classifier_model: str = ""

    default_slot_tokens: int = 0

    thinking_prefill_enabled: bool = False

    token_budget: int = 0

    enable_global_rules: bool = True

    checkpoint_max_count: int = 10

    telemetry_enabled: bool = True

    log_level: str = "INFO"

    active_model_index: int = 0

    providers: list[ProviderConfig] = field(default_factory=list)

    target_model_ids: list[str] = field(default_factory=list)

    workspace_pool_state: str = "off"

    mcp_servers: list[dict[str, Any]] = field(default_factory=list)

    enabled_skills: list[str] = field(default_factory=list)

    tool_pin: list[str] = field(default_factory=list)

    system_prompt: str = ""

    default_specialty: str = "general"

    language: str = "en"

    language_preference: str = "auto"

    sub_agent_language_preference: str = "auto"

    timezone: str = "system"

    date_format: str = "YYYY-MM-DD"

    time_format: str = "24h"

    default_link_behavior: str = "ask"

    auto_expand: bool = True

    tool_timeline_mode: str = "standard"

    sub_agent_auto_open_view: bool = True

    automation_auto_open_view: bool = False

    assist_tiles: str = ""

    goal_mode_max_turns: int = -1

    spec_mode_max_turns: int = -1

    task_complete_notify: bool = True

    prevent_sleep: bool = False

    branch_prefix: str = "ea/"

    force_push: bool = False

    commit_message_instruction: str = ""

    worktree_isolation: bool = False

    shortcut_send_mode: str = "enter"

    default_search_engine: str = "bing"

    default_search_engine_url: str = "https://www.bing.com/search?q={query}"

    startup_session_mode: str = "normal"

    startup_session_behavior: str = "new"

    terminal_font_size: int = 13

    terminal_cursor_blink: bool = True

    terminal_scrollback: int = 10000

    terminal_font_family: str = "default"

    terminal_line_height: float = 1.3

    terminal_cursor_style: str = "bar"

    terminal_cursor_inactive: str = "outline"

    terminal_bold_bright: bool = True

    terminal_bell: str = "visual"

    terminal_copy_on_select: bool = False

    terminal_right_click: str = "menu"

    terminal_cols_mode: str = "auto"

    terminal_shell: str = "auto"

    terminal_start_dir: str = "home"

    terminal_cursor_width: int = 1

    terminal_font_weight: str = "normal"

    terminal_letter_spacing: int = 0

    terminal_min_contrast: int = 1

    terminal_convert_eol: bool = False

    terminal_word_separator: str = "  ()[]{}\",'`"

    editor_font_size: int = 13

    editor_word_wrap: bool = False

    editor_minimap: bool = False

    editor_line_numbers: bool = True

    editor_tab_size: int = 4

    editor_detect_indentation: bool = True

    editor_render_whitespace: str = "selection"

    editor_cursor_blink: bool = True

    editor_font_ligatures: bool = False

    editor_sticky_scroll: bool = True

    editor_auto_save: bool = False

    editor_tab_indent: str = "indent"

    editor_use_spaces: bool = True

    editor_word_wrap_column: int = 80

    editor_folding: bool = True

    editor_glyph_margin: bool = False

    editor_format_on_paste: bool = False

    editor_rulers: bool = True

    editor_cursor_style: str = "line"

    editor_cursor_blinking: str = "smooth"

    review_split_view: bool = False

    review_collapse_unified: bool = False

    review_wrap: bool = False

    review_word_diff: bool = False

    review_hide_whitespace: bool = False

    review_full_file: bool = True

    review_default_filter: str = "all"

    review_max_lines: int = 4000

    browser_homepage: str = "search"

    browser_record_history: bool = True

    browser_do_not_track: bool = False

    browser_deny_site_permissions: bool = False

    browser_block_popups: bool = False

    browser_zoom_percent: int = 75

    browser_ask_before_download: bool = True

    browser_download_dir: str = "default"

    browser_block_third_party_cookies: bool = False

    browser_fresh_session: bool = False

    browser_force_light_page: bool = True

    browser_identity: str = "desktop"

    browser_history_limit: int = 5000

    compact_mode: str = "auto"

    theme: str = "system"

    theme_skin: str = "ink"

    account_display_name: str = ""

    esd_sidebar_launcher: bool = True

    browser_autosave_credentials: bool = True

    model_pool_fallback_enabled: bool = True

    model_pool_enabled: bool = True

    model_pool_cycle_order: list[str] = field(default_factory=list)

    model_pool_cooldown_ms: int = -1

    model_pool_recycle_wait_ms: int = -1

    model_pool_max_fallbacks: int = -1

    agents: list[AgentConfig] = field(default_factory=list)

    active_agent_index: int = -1

    sub_agents: list[SubAgentConfig] = field(default_factory=list)

    current_tool_policy: str = "all"

    dangerous_command_patterns: list[str] = field(default_factory=list)

    adapter_configs: dict[str, dict[str, Any]] = field(default_factory=dict)

    tracing_enabled: bool = False

    tracing_endpoint: str = ""

    tracing_service_name: str = "encre"

    telemetry_otlp_enabled: bool = False

    telemetry_otlp_endpoint: str = ""

    telemetry_otlp_service_name: str = "encre-harness"

    telemetry_otlp_export_interval_seconds: int = 30

    permission_settings: dict[str, str] = field(default_factory=dict)

    permissions: PermissionsConfig = field(default_factory=PermissionsConfig)

    device_context_enabled: bool = True

    device_context_cache_ttl: int = 86400

    device_permissions: dict[str, bool] = field(default_factory=dict)

    network_proxy_mode: str = "system"

    network_proxy_scheme: str = "http"

    network_proxy_host: str = ""

    network_proxy_port: int = 0

    network_proxy_username: str = ""

    network_proxy_password: str = ""

    network_proxy_bypass: str = ""

    ssh_default_user: str = config_store.SSH_SETTING_DEFAULTS["ssh_default_user"]

    ssh_default_port: int = config_store.SSH_SETTING_DEFAULTS["ssh_default_port"]

    ssh_connect_timeout: int = config_store.SSH_SETTING_DEFAULTS["ssh_connect_timeout"]

    ssh_command_timeout: int = config_store.SSH_SETTING_DEFAULTS["ssh_command_timeout"]

    ssh_transfer_timeout: int = config_store.SSH_SETTING_DEFAULTS["ssh_transfer_timeout"]

    ssh_host_key_policy: str = config_store.SSH_SETTING_DEFAULTS["ssh_host_key_policy"]

    ssh_known_hosts_path: str = config_store.SSH_SETTING_DEFAULTS["ssh_known_hosts_path"]

    ssh_default_key_path: str = config_store.SSH_SETTING_DEFAULTS["ssh_default_key_path"]

    ssh_hosts: dict[str, dict[str, Any]] = field(
        default_factory=lambda: dict(config_store.SSH_SETTING_DEFAULTS["ssh_hosts"])
    )

    def __getattribute__(self, name: str) -> Any:
        if name == "slash_command_mode":
            d = object.__getattribute__(self, "__dict__")
            ref = d.get("_run_mode_ref")
            if ref is not None:
                src = ref()
                if src is not None:
                    return src.slash_command_mode
        return object.__getattribute__(self, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "slash_command_mode":
            ref = object.__getattribute__(self, "__dict__").get("_run_mode_ref")
            if ref is not None and ref() is not None:
                raise AttributeError(
                    "config.slash_command_mode is a read-only projection of run_mode; "
                    "use set_run_mode() / set_mode() to change modes"
                )
        object.__setattr__(self, name, value)

    def _bind_run_mode_source(self, source: Any) -> None:
        """Bind the owning ModeManager so ``slash_command_mode`` derives from it."""
        ref = self.__dict__.get("_run_mode_ref")
        existing = ref() if ref is not None else None
        if existing is None or existing is source:
            object.__setattr__(self, "_run_mode_ref", weakref.ref(source))

    @property
    def models(self) -> list[ModelConfig]:
        """Flattened runtime view over :attr:`providers`.

        Returns every provider's models in declaration order with the
        provider credentials and headers stamped onto each entry, so
        consumers (backends, failover, gateway) keep seeing complete
        :class:`ModelConfig` objects.  The provider list is the single
        source of truth; assigning a flat list to this property re-groups
        it into providers by ``(backend_type, api_key, base_url, headers)``.
        """
        out: list[ModelConfig] = []
        for provider in self.providers:
            provider_on = bool(getattr(provider, "enabled", True))
            pkey = provider_pool_key(provider)
            for mc in provider.models:
                # A provider that is switched off reports every one of its
                # models as disabled, but the canonical per-model flags are
                # left untouched -- switching the provider back on restores
                # exactly the selection the user had before.
                target = replace(mc, enabled=False) if not provider_on else mc
                target.backend_type = provider.backend_type
                target.api_key = provider.api_key
                target.base_url = provider.base_url
                target.headers = dict(provider.headers or {})
                target.protocol = provider.protocol
                target.capabilities = dict(mc.capabilities or {})
                target.provider_key = pkey
                out.append(target)
        return out

    @models.setter
    def models(self, value: list[ModelConfig] | None) -> None:
        raw = value or []
        self.providers = _group_models_into_providers([
            mc if isinstance(mc, ModelConfig) else ModelConfig.from_dict(mc)
            for mc in raw
        ])

    _SAMPLING_KEYS = ("temperature", "top_p", "top_k")

    @classmethod
    def from_file(cls, path: str | None = None) -> EncreConfig:
        """Load an :class:`EncreConfig`.

        With no *path* the split layout under ``<data_dir>/config/`` is read
        (splitting the legacy ``model/config.toml`` on first run); an explicit
        *path* is still read as a single self-contained encrypted file, which
        keeps the ``--config`` CLI flag working for one-off runs.

        Every recognised key is mapped onto the dataclass fields.  Adapter
        configs stored as flat ``adapter_<id>_<key>`` keys are reassembled
        into ``self.adapter_configs``; similarly ``backend_kwargs.<key>``
        keys are collected under ``self.backend_kwargs``.
        """
        config_dict: dict[str, Any] = {}

        # Restore persisted platform credentials into os.environ before any
        # consumer reads the environment (see load_env_store / get_env_value).
        load_env_store()

        if path is None:
            config_dict = config_store.load_config()
        else:
            found = _find_config_file(path)
            if found is not None:
                raw_text = read_stored_text(str(found), default="").strip()
                if raw_text:
                    try:
                        import json as _json
                        config_dict = _json.loads(raw_text)
                    except Exception:
                        # Corrupted config (e.g. key rotation) - start fresh
                        # instead of crashing the whole service.
                        config_dict = {}

        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        kwargs: dict[str, Any] = {}
        adapter_cfgs: dict[str, dict[str, Any]] = {}
        # Legacy layouts persist a flat ModelConfig list under "models";
        # the provider list is canonical now.  Prefer "providers" when both
        # are present and group the flat list otherwise.
        raw_models = config_dict.pop("models", None)
        for key, value in config_dict.items():
            if key in valid_keys:
                kwargs[key] = value
            elif key.startswith("adapter_"):
                parts = key.split("_", 2)
                if len(parts) >= 3:
                    adapter_id = parts[1]
                    field_key = parts[2]
                    adapter_cfgs.setdefault(adapter_id, {})[field_key] = value
            elif key.startswith("backend_kwargs."):
                bk_key = key.split(".", 1)[1]
                kwargs.setdefault("backend_kwargs", {})[bk_key] = value
        if adapter_cfgs:
            kwargs["adapter_configs"] = adapter_cfgs

        if kwargs.get("api_key"):
            kwargs["api_key"] = unprotect_secret(str(kwargs["api_key"]))

        if "providers" in kwargs and isinstance(kwargs["providers"], list):
            kwargs["providers"] = [
                ProviderConfig.from_dict(p) if isinstance(p, dict) else p
                for p in kwargs["providers"]
            ]
        elif isinstance(raw_models, list) and raw_models:
            kwargs["providers"] = _group_models_into_providers([
                ModelConfig.from_dict(m) if isinstance(m, dict) else m
                for m in raw_models
            ])

        if "agents" in kwargs and isinstance(kwargs["agents"], list):
            kwargs["agents"] = [
                AgentConfig.from_dict(a) if isinstance(a, dict) else a
                for a in kwargs["agents"]
            ]

        if "agents" in kwargs and isinstance(kwargs["agents"], list):
            kwargs["agents"] = [
                AgentConfig.from_dict(a) if isinstance(a, dict) else a
                for a in kwargs["agents"]
            ]

        if "sub_agents" in kwargs and isinstance(kwargs["sub_agents"], list):
            converted_sub_agents: list[Any] = []
            for sa in kwargs["sub_agents"]:
                if isinstance(sa, dict):
                    try:
                        converted_sub_agents.append(SubAgentConfig.from_dict(sa))
                    except Exception:
                        continue
                elif sa is not None:
                    converted_sub_agents.append(sa)
            kwargs["sub_agents"] = converted_sub_agents

        if "permissions" in kwargs and isinstance(kwargs["permissions"], dict):
            kwargs["permissions"] = PermissionsConfig.from_dict(kwargs["permissions"])

        cfg = cls(**kwargs)
        if cfg.models:
            cfg.apply_active_model()
        return cfg

    @classmethod
    def from_env(cls) -> EncreConfig:
        return cls.from_file(path=None)

    _MODEL_FLAT_FIELDS = frozenset({"model", "api_key", "base_url", "max_tokens", "backend_type"})

    _SKIP_TO_DICT = frozenset({"adapter_configs", "providers", "agents", "sub_agents", "workspace_pool_state"})
