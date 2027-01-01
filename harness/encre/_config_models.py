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
from dataclasses import dataclass, field
from typing import Any
from encre.kernel.services import protect_secret, unprotect_secret
from encre.utils.types import AdaptiveThinking, DisabledThinking, EnabledThinking, PermissionMode, ThinkingConfig

def cfg_get(cfg: Any, *path: str, default: Any = None) -> Any:
    """Read a nested configuration value without raising on a missing key.

    Accepts mappings or attribute objects at every level, so callers can walk
    a raw TOML dictionary or a typed config object with the same helper.
    """
    node: Any = cfg
    for key in path:
        if isinstance(node, dict):
            if key not in node:
                return default
            node = node[key]
            continue
        marker = object()
        node = getattr(node, key, marker)
        if node is marker:
            return default
    return node


def _thinking_config_to_dict(config: ThinkingConfig | None) -> dict[str, Any] | None:
    """Serialize a ThinkingConfig union into a plain dictionary for TOML storage.

    Strips fields that hold their default values so the persisted config
    stays compact and deterministic across restarts.  The ``type`` field
    is always included to disambiguate the three union variants on read.

    Args:
        config: The :class:`ThinkingConfig` instance to serialize, or ``None``.

    Returns:
        A flat dictionary suitable for JSON/TOML serialisation, or ``None``
        when *config* is ``None``.
    """
    if config is None:
        return None
    if isinstance(config, AdaptiveThinking):
        return {
            "type": "adaptive",
            **{
                k: v
                for k, v in {
                    "enabled": config.enabled,
                    "min_tokens": config.min_tokens,
                    "max_tokens": config.max_tokens,
                    "budget_ratio": config.budget_ratio,
                    "level": config.level,
                }.items()
                if v or k == "enabled"
            },
        }
    if isinstance(config, EnabledThinking):
        return {
            "type": "enabled",
            **{
                k: v
                for k, v in {
                    "enabled": config.enabled,
                    "budget_tokens": config.budget_tokens,
                    "level": config.level,
                    "selectable": config.selectable,
                }.items()
                if v or k in ("enabled", "selectable")
            },
        }
    if isinstance(config, DisabledThinking):
        return {"type": "disabled", "enabled": config.enabled}
    return None


def _thinking_config_from_dict(d: Any) -> ThinkingConfig | None:
    """Deserialize a plain dictionary back into a ``ThinkingConfig`` union.

    Dispatches on the ``type`` key (``"adaptive"``, ``"enabled"``,
    ``"disabled"``) and falls back to sensible defaults for missing
    fields so old config files that predate newer variants continue to
    load without crashing.

    Args:
        d: A dictionary read from the encrypted config TOML, typically
            the value of the ``thinking_config`` key.

    Returns:
        The appropriate :class:`ThinkingConfig` subclass instance, or
        ``None`` when *d* is not a dictionary.
    """
    if not isinstance(d, dict):
        return None
    kind = str(d.get("type", "")).lower()
    if kind == "adaptive":
        return AdaptiveThinking(
            enabled=bool(d.get("enabled", True)),
            min_tokens=int(d.get("min_tokens", 1024)),
            max_tokens=int(d.get("max_tokens", 8192)),
            budget_ratio=float(d.get("budget_ratio", 0.5)),
            level=str(d.get("level", "")),
        )
    if kind == "enabled":
        return EnabledThinking(
            enabled=bool(d.get("enabled", True)),
            budget_tokens=int(d.get("budget_tokens", 4096)),
            level=str(d.get("level", "")),
            selectable=bool(d.get("selectable", True)),
        )
    if kind == "disabled":
        return DisabledThinking(enabled=bool(d.get("enabled", False)))
    return None


@dataclass
class AgentConfig:
    """Configuration for a single named agent within a session.

    Agents are multi-turn personas the user can switch between via the
    frontend dropdown.  Each agent has its own system prompt, model
    selection, and tool-permission mode.  The active agent is tracked by
    :attr:`EncreConfig.active_agent_index`.
    """
    name: str = ""
    description: str = ""
    system_prompt: str = ""
    model_index: int = 0
    permission_mode: PermissionMode = "bypass"
    max_turns: int = 0
    enabled_skills: list[str] = field(default_factory=list)
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize this agent config to a plain dictionary.

        Returns:
            A dict with every field set to its current value.
        """
        return {
            "name": self.name,
            "description": self.description,
            "system_prompt": self.system_prompt,
            "model_index": self.model_index,
            "permission_mode": self.permission_mode,
            "max_turns": self.max_turns,
            "enabled_skills": list(self.enabled_skills),
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> AgentConfig:
        """Deserialize an :class:`AgentConfig` from a plain dictionary.

        Args:
            d: Dict produced by :meth:`to_dict` (or a raw config file entry).

        Returns:
            A new :class:`AgentConfig` populated from *d*.
        """
        return cls(
            name=d.get("name", ""),
            description=d.get("description", ""),
            system_prompt=d.get("system_prompt", ""),
            model_index=d.get("model_index", 0),
            permission_mode=d.get("permission_mode", "bypass"),
            max_turns=d.get("max_turns", 0),
            enabled_skills=d.get("enabled_skills", []),
            enabled=d.get("enabled", True),
        )


def _optional_float(value: Any) -> float | None:
    """Parse an optional numeric field, returning ``None`` for unset/invalid.

    Empty strings (unset form inputs), ``None`` and non-finite values all
    map to ``None`` so a cleared input removes the override entirely.
    """
    if value is None or value == "":
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def _optional_int(value: Any) -> int | None:
    """Parse an optional integer field, returning ``None`` for unset/invalid."""
    f = _optional_float(value)
    return None if f is None else int(f)


@dataclass
class ModelConfig:
    """Configuration for a single AI model provider.

    Each entry represents one model endpoint that the user can select from
    the frontend dropdown or API.
    """
    name: str = ""
    model_id: str = ""
    backend_type: str = ""
    # Wire protocol override for OpenAI-family backends.  Empty selects the
    # backend's protocol default: ``openai-responses`` for OpenAI-family
    # endpoints (the canonical default -- a proxy that only implements Chat
    # Completions must set ``openai-chat`` explicitly).  Anthropic and Google
    # are single-protocol families and ignore this field.
    # There is no implicit fallback: an unsupported value is rejected instead
    # of silently switching protocols.
    protocol: str = ""
    api_key: str = ""
    base_url: str = ""
    max_tokens: int = 4096
    # context_window: max input tokens; 0 = auto-detect from model/backend,
    # >0 = explicit override that forces the backend to use this cap.
    context_window: int = 0
    enabled: bool = True
    multimodal: bool = False
    # Records whether the provider endpoint was probed as supporting
    # multimodal (image/audio/video) content: "supported", "unsupported"
    # or "unknown". "unknown" means the probe did not run or was
    # inconclusive (e.g. an unexpected API error).
    multimodal_support: str = "unknown"
    # Reasoning levels VERIFIED live against the endpoint during model
    # validation (e.g. ["low", "high", "max"]).  This is a probe result,
    # never a static claim -- providers change level support constantly,
    # so the list only contains levels the endpoint actually accepted.
    # Empty = no level accepted (thinking is on/off only or unsupported).
    reasoning_levels: list[str] = field(default_factory=list)
    # Custom HTTP headers stamped from the owning provider at flatten time
    # (runtime view only; the provider list is the persistence source).
    headers: dict[str, str] = field(default_factory=dict)
    # Provider-qualified pool identity stamped at flatten time (runtime view
    # only; never persisted). Two providers can expose the SAME model_id, so
    # the cycling state must distinguish them instead of treating them as
    # one member.
    provider_key: str = ""
    # Verified per-model capability map: canonical capability node -> verdict
    # ("supported" / "unsupported"). This is the model's own declaration used
    # to gate runtime endpoints (including multimodal input), because models
    # under the same provider can expose different capabilities. Missing /
    # empty means "not probed yet".
    capabilities: dict[str, str] = field(default_factory=dict)
    thinking_config: ThinkingConfig | None = None
    # User-configured sampling overrides (provider "advanced config").
    # ``None`` means "not set -- use the backend default".  Some relay
    # servers force-require these fields, so an explicit value must be
    # stamped into every request body when present.
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    # Validation stamp: the settings dialog records the identity of the exact
    # probe (credentials + endpoint + model id + toggles) that this model
    # passed.  A saved entry whose stamp matches on the next save is treated
    # as already validated -- only new or changed rows are re-probed, so
    # adding one model to a four-model provider no longer re-runs four probes.
    # Empty = never validated.
    validated_key: str = ""

    def to_dict(self, encrypt_api_keys: bool = True) -> dict[str, Any]:
        """Serialize this model config to a plain dictionary, optionally encrypting the API key.

        Args:
            encrypt_api_keys: When True (default), the ``api_key`` field is
                protected by the host secret codec before inclusion in the
                output (identity codec when no host is installed).
        """
        encrypted_key = ""
        if self.api_key and encrypt_api_keys:
            encrypted_key = protect_secret(self.api_key)
        else:
            encrypted_key = self.api_key
        result: dict[str, Any] = {
            "name": self.name,
            "model_id": self.model_id,
            "backend_type": self.backend_type,
            "protocol": self.protocol,
            "api_key": encrypted_key,
            "base_url": self.base_url,
            "max_tokens": self.max_tokens,
            "context_window": self.context_window,
            "enabled": self.enabled,
            "multimodal": self.multimodal,
            "multimodal_support": self.multimodal_support,
            "reasoning_levels": list(self.reasoning_levels or []),
            "headers": dict(self.headers or {}),
            "capabilities": dict(self.capabilities or {}),
        }
        tc = _thinking_config_to_dict(self.thinking_config)
        if tc is not None:
            result["thinking_config"] = tc
        if self.temperature is not None:
            result["temperature"] = float(self.temperature)
        if self.top_p is not None:
            result["top_p"] = float(self.top_p)
        if self.top_k is not None:
            result["top_k"] = int(self.top_k)
        if self.validated_key:
            result["validated_key"] = str(self.validated_key)
        return result

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ModelConfig:
        """Deserialize a :class:`ModelConfig` from a plain dictionary.

        Automatically decrypts the stored (possibly-encrypted) ``api_key``
        field.  If decryption fails the raw value is kept so the config
        remains loadable even after a key rotation.
        """
        raw_key = str(d.get("api_key", ""))
        decrypted_key = unprotect_secret(raw_key) if raw_key else raw_key
        return cls(
            name=str(d.get("name", "")),
            model_id=str(d.get("model_id", "")),
            backend_type=str(d.get("backend_type", "")),
            protocol=str(d.get("protocol", "") or ""),
            api_key=decrypted_key,
            base_url=str(d.get("base_url", "")),
            max_tokens=int(d.get("max_tokens", 4096)),
            context_window=int(d.get("context_window", 0)),
            enabled=bool(d.get("enabled", True)),
            multimodal=bool(d.get("multimodal", False)),
            multimodal_support=str(d.get("multimodal_support", "unknown")),
            reasoning_levels=[
                str(x) for x in (d.get("reasoning_levels") or [])
                if isinstance(x, str | int | float)
            ],
            headers={
                str(k): str(v) for k, v in (d.get("headers") or {}).items()
            } if isinstance(d.get("headers"), dict) else {},
            capabilities={str(k): str(v) for k, v in (d.get("capabilities") or {}).items()}
            if isinstance(d.get("capabilities"), dict) else {},
            thinking_config=_thinking_config_from_dict(d.get("thinking_config")),
            temperature=_optional_float(d.get("temperature")),
            top_p=_optional_float(d.get("top_p")),
            top_k=_optional_int(d.get("top_k")),
            validated_key=str(d.get("validated_key", "") or ""),
        )


@dataclass
class ProviderConfig:
    """Configuration for one AI service provider.

    A provider owns the connection credentials (``backend_type`` /
    ``api_key`` / ``base_url``) and the list of custom model endpoints
    defined under it.  The provider is the single source of truth for the
    credentials -- the per-model copies are stamped at flatten time by
    :attr:`EncreConfig.models` and never persisted separately.
    """
    backend_type: str = ""
    # User-defined display name for custom compatible providers (e.g.
    # openai_compatible, anthropic_compatible, google_compatible); built-in
    # providers leave it empty and are identified by backend_type.
    # Every provider name -- built-in label or custom name -- lives in a
    # single namespace, so duplicates are rejected at update time.
    name: str = ""
    api_key: str = ""
    base_url: str = ""
    # Provider-level OpenAI-family wire protocol: every model under this
    # provider uses the same protocol (stamped onto each runtime ModelConfig).
    protocol: str = ""
    # Provider-level capability summary: product capability nodes for which
    # at least one configured model (or the user's manual declaration) says
    # "supported".  Runtime gating reads each ModelConfig's own ``capabilities``;
    # this map drives the provider capability checklist in settings.
    capabilities: dict[str, str] | None = None
    # Custom HTTP headers applied to every request this provider sends
    # (OpenCode's ``options.headers`` equivalent).  User values override
    # the backend's defaults (Content-Type / Authorization) per-header.
    headers: dict[str, str] = field(default_factory=dict)
    # Provider-level sampling overrides (advanced config).  Applied to every
    # model under this provider at flatten time, mirroring ``headers``.
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    models: list[ModelConfig] = field(default_factory=list)
    # Master switch for the whole provider.  When False every model under it
    # is treated as unavailable (see :attr:`EncreConfig.models`), while the
    # per-model ``enabled`` flags stay untouched so switching the provider
    # back on restores exactly the previous per-model selection.
    enabled: bool = True

    def to_dict(self, encrypt_api_keys: bool = True) -> dict[str, Any]:
        """Serialize this provider, optionally encrypting the API key.

        Model entries are serialized WITHOUT credentials: the provider owns
        ``backend_type`` / ``api_key`` / ``base_url`` for all of its models.
        """
        encrypted_key = ""
        if self.api_key and encrypt_api_keys:
            encrypted_key = protect_secret(self.api_key)
        else:
            encrypted_key = self.api_key
        result: dict[str, Any] = {
            "backend_type": self.backend_type,
            # Custom-only display name; built-in providers keep it empty.
            "name": self.name,
            "api_key": encrypted_key,
            "base_url": self.base_url,
            "protocol": self.protocol,
            "headers": dict(self.headers or {}),
            # Provider master switch (green/white toggle in the model table).
            "enabled": bool(self.enabled),
            "models": [
                # Provider-owned connection values are stripped from the
                # per-model copy so headers / protocol are persisted once;
                # capabilities stay per model because models differ.
                {
                    k: v
                    for k, v in m.to_dict(encrypt_api_keys=False).items()
                    if k not in ("headers", "protocol")
                }
                if isinstance(m, ModelConfig) else m
                for m in self.models
            ],
        }
        if self.capabilities is not None:
            result["capabilities"] = dict(self.capabilities)
        # Sampling overrides are provider-owned too: strip the stamped copy
        # from each model and persist the values once at the provider level.
        if self.temperature is not None:
            result["temperature"] = float(self.temperature)
        if self.top_p is not None:
            result["top_p"] = float(self.top_p)
        if self.top_k is not None:
            result["top_k"] = int(self.top_k)
        return result

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ProviderConfig:
        """Deserialize a :class:`ProviderConfig`, decrypting the API key.

        Every model entry is stamped with the provider credentials so the
        runtime :attr:`EncreConfig.models` view is always complete.
        """
        raw_key = str(d.get("api_key", ""))
        decrypted_key = unprotect_secret(raw_key) if raw_key else raw_key
        raw_models = d.get("models") or []
        # Provider-owned protocol.  Legacy configs stored it on each model;
        # migrate from the first non-empty model value so the provider remains
        # the single source of truth after load. Capabilities are per model;
        # legacy flat configs seed the provider summary from their union.
        legacy_protocol = ""
        legacy_caps: dict[str, str] = {}
        for m in raw_models if isinstance(raw_models, list) else []:
            mraw = m if isinstance(m, dict) else (m.to_dict(encrypt_api_keys=False) if isinstance(m, ModelConfig) else {})
            if not legacy_protocol:
                legacy_protocol = str(mraw.get("protocol", "") or "")
            mcaps = mraw.get("capabilities")
            if isinstance(mcaps, dict):
                for k, v in mcaps.items():
                    key = str(k)
                    if key != "reasoning" and str(v) == "supported":
                        legacy_caps[key] = "supported"
        protocol = str(d.get("protocol", "") or "") or legacy_protocol
        if "capabilities" in d:
            raw_caps = d.get("capabilities")
            capabilities = (
                {str(k): str(v) for k, v in raw_caps.items() if str(v) == "supported"}
                if isinstance(raw_caps, dict) else {}
            )
        else:
            capabilities = legacy_caps if legacy_caps else None
        provider = cls(
            backend_type=str(d.get("backend_type", "")),
            name=str(d.get("name", "")),
            api_key=decrypted_key,
            base_url=str(d.get("base_url", "")),
            protocol=protocol,
            headers={
                str(k): str(v) for k, v in (d.get("headers") or {}).items()
            } if isinstance(d.get("headers"), dict) else {},
            capabilities=capabilities,
            temperature=_optional_float(d.get("temperature")),
            top_p=_optional_float(d.get("top_p")),
            top_k=_optional_int(d.get("top_k")),
            enabled=bool(d.get("enabled", True)),
        )
        if isinstance(raw_models, list):
            for m in raw_models:
                raw_m = m if isinstance(m, dict) else (
                    m.to_dict(encrypt_api_keys=False) if isinstance(m, ModelConfig) else {}
                )
                mc = m if isinstance(m, ModelConfig) else ModelConfig.from_dict(m)
                mc.backend_type = provider.backend_type
                mc.api_key = provider.api_key
                mc.base_url = provider.base_url
                mc.headers = dict(provider.headers or {})
                mc.protocol = provider.protocol
                # Per-model capabilities stay intact. Older configs persisted
                # only the provider aggregate (the per-model key was stripped);
                # those rows inherit the provider map once as a migration.
                raw_mcaps = raw_m.get("capabilities")
                if isinstance(raw_mcaps, dict):
                    mc.capabilities = {str(k): str(v) for k, v in raw_mcaps.items()}
                else:
                    mc.capabilities = (
                        dict(provider.capabilities or {})
                        if provider.capabilities is not None else {}
                    )
                    # Older configs dropped per-model capabilities but kept
                    # the legacy vision fields; carry that evidence into the
                    # per-model map so already-declared vision stays active.
                    if "multimodal_input" not in mc.capabilities:
                        if mc.multimodal_support == "supported" or (
                            mc.multimodal and mc.multimodal_support != "unsupported"
                        ):
                            mc.capabilities["multimodal_input"] = "supported"
                        elif mc.multimodal_support == "unsupported":
                            mc.capabilities["multimodal_input"] = "unsupported"
                # Sampling overrides are PER MODEL now: a model's own value
                # always wins; the legacy provider-level copy (old configs)
                # only fills in when the model has none.
                if mc.temperature is None:
                    mc.temperature = provider.temperature
                if mc.top_p is None:
                    mc.top_p = provider.top_p
                if mc.top_k is None:
                    mc.top_k = provider.top_k
                provider.models.append(mc)
            # A provider capability is valid when any configured model declares
            # it supported. Merge model evidence into explicit provider data
            # without erasing manual Save Only declarations.
            model_supported = {
                str(node): "supported"
                for mc in provider.models
                for node, verdict in (mc.capabilities or {}).items()
                if str(node) != "reasoning" and str(verdict) == "supported"
            }
            if provider.capabilities is not None or model_supported:
                provider.capabilities = {**(provider.capabilities or {}), **model_supported}
        return provider


def provider_pool_key(provider: ProviderConfig) -> str:
    """Return the stable provider half of a qualified pool member key.

    Custom compatible providers are distinguished by their user-defined
    display name because several of them share the same ``backend_type``;
    built-in providers have no name and use their backend id.  This matches
    the keys persisted by the desktop pool dialog
    (``"<provider>\\u001f<model_id>"``).
    """
    name = str(getattr(provider, "name", "") or "").strip()
    if name:
        return name
    return str(getattr(provider, "backend_type", "") or "")


def model_pool_key(model: ModelConfig) -> str:
    """Return the provider-qualified identity of a pool member.

    ``model_id`` alone is not unique: the same id can be served by several
    providers with different credentials/endpoints.  Cycling state (tried
    set, cooldown map) must use this qualified key so failing one endpoint
    neither excludes nor cools down its namesakes.  Models without a
    provider stamp fall back to the bare id (legacy callers/tests).
    """
    pkey = str(getattr(model, "provider_key", "") or "")
    mid = str(getattr(model, "model_id", "") or "")
    return f"{pkey}\u001f{mid}" if pkey and mid else mid


def _group_models_into_providers(models: list[ModelConfig]) -> list[ProviderConfig]:
    """Group a flat :class:`ModelConfig` list into providers.

    Legacy configurations (and legacy writers) store one flat list where
    every entry repeats its credentials.  Entries sharing the same
    ``(backend_type, api_key, base_url, headers)`` tuple belong to one
    provider.
    """
    providers: list[ProviderConfig] = []
    by_key: dict[tuple, ProviderConfig] = {}
    for mc in models:
        if not isinstance(mc, ModelConfig):
            continue
        # Sampling is per-model, so it is NOT part of the grouping key:
        # models under one provider may carry different overrides.
        key = (
            mc.backend_type,
            mc.api_key,
            mc.base_url,
            tuple(sorted((mc.headers or {}).items())),
        )
        provider = by_key.get(key)
        if provider is None:
            first_proto = str(getattr(mc, "protocol", "") or "")
            provider = ProviderConfig(
                backend_type=mc.backend_type,
                api_key=mc.api_key,
                base_url=mc.base_url,
                protocol=first_proto,
                capabilities=None,
                headers=dict(mc.headers or {}),
            )
            by_key[key] = provider
            providers.append(provider)
        provider.models.append(mc)
        # Legacy flat model lists carry capabilities per model; the provider
        # summary is the union of supported nodes across all of its models.
        supported = {
            str(node): "supported"
            for m in provider.models
            for node, verdict in (getattr(m, "capabilities", None) or {}).items()
            if str(node) != "reasoning" and str(verdict) == "supported"
        }
        provider.capabilities = supported if supported else provider.capabilities
    return providers


@dataclass
class SubAgentConfig:
    """Configuration for a named sub-agent that can be invoked by the main agent."""
    name: str = ""
    description: str = ""
    system_prompt: str = ""
    hidden: bool = False
    source: str = "user"
    # ``tool_policy`` constrains the tools a sub-agent may invoke.
    # ``"readonly"`` (read-only roles such as architect/reviewer/researcher): read-only tools only.
    # ``"no_writes"`` (read-only): no write-class tools, but can
    #    ask questions / run analysis.
    # ``"all"`` (General-purpose): default, full tool access.
    tool_policy: str = "all"
    # ``permission_mode`` is the approval mode applied to the spawned
    # sub-agent ("default" / "auto" / "bypass" / "custom").  An empty
    # value means "inherit the parent agent's mode" — the historical
    # behaviour before this field existed.
    permission_mode: str = ""
    # ``model_index`` pins the execution model to an entry of the parent's
    # provider registry.  ``None`` means "inherit the model the main agent
    # is currently running" (``active_model_index``), so built-in roles
    # follow the parent's model switches automatically.
    model_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "system_prompt": self.system_prompt,
            "hidden": self.hidden,
            "source": self.source,
            "tool_policy": self.tool_policy,
            "permission_mode": self.permission_mode,
            "model_index": self.model_index,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SubAgentConfig:
        raw_model_index = d.get("model_index")
        return cls(
            name=d.get("name", ""),
            description=d.get("description", ""),
            system_prompt=d.get("system_prompt", ""),
            hidden=d.get("hidden", False),
            source=d.get("source", "user"),
            tool_policy=d.get("tool_policy", "all"),
            permission_mode=str(d.get("permission_mode", "") or ""),
            model_index=int(raw_model_index) if isinstance(raw_model_index, (int, float)) else None,
        )


@dataclass
class PermissionRule:
    """A single structured permission rule.

    ``tool`` matches the tool name (exact, or fnmatch-style wildcard);
    ``pattern`` is matched with fnmatch semantics against the invocation
    text ``"<tool>(<primary_arg>)"`` (e.g. ``Bash(git *)`` matches a Bash
    call whose primary argument starts with ``"git "``); a pattern without
    parentheses additionally matches the primary argument alone.
    ``effect`` is one of ``allow`` / ``ask`` / ``deny``.
    """

    tool: str = "*"
    pattern: str = "*"
    effect: str = "ask"

    def to_dict(self) -> dict[str, Any]:
        """Serialize this rule to a plain dictionary."""
        return {"tool": self.tool, "pattern": self.pattern, "effect": self.effect}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PermissionRule:
        """Deserialize a :class:`PermissionRule` from a plain dictionary."""
        return cls(
            tool=str(d.get("tool", "*") or "*"),
            pattern=str(d.get("pattern", "*") or "*"),
            effect=str(d.get("effect", "ask") or "ask"),
        )


@dataclass
class NetworkPolicyConfig:
    """Outbound network policy for shell commands (``permissions.network``).

    ``mode`` controls how network-capable shell commands (curl, wget,
    ping, nc, language HTTP clients, ...) are treated before execution:

    * ``allow``      -- no restriction (default).
    * ``deny``       -- any network-touching command is refused.
    * ``allowlist``  -- only commands whose target domains match an entry
      in ``allowlist`` are permitted; entries are lowercase domain
      patterns (fnmatch wildcards such as ``*.example.com`` supported).
    """

    mode: str = "allow"
    allowlist: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this config to a plain dictionary."""
        return {"mode": self.mode, "allowlist": list(self.allowlist)}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> NetworkPolicyConfig:
        """Deserialize a :class:`NetworkPolicyConfig` from a plain dictionary."""
        raw = d.get("allowlist") or []
        return cls(
            mode=str(d.get("mode", "allow") or "allow"),
            allowlist=[str(x) for x in raw if isinstance(x, str | int)],
        )


@dataclass
class PermissionsConfig:
    """Structured tool permission rules (the ``permissions`` section).

    Rules are scanned in order with exact tool names and exact patterns
    taking priority over wildcards; the first matching rule decides.  Calls
    no rule matches fall back to ``default_effect``.  A missing section
    means ``default_effect="ask"`` with an empty rule list.
    """

    default_effect: str = "ask"
    rules: list[PermissionRule] = field(default_factory=list)
    # Explicit user-authorized paths outside the workspace roots.  The path
    # guard (encre.tools.path_guard) exempts exactly these trees -- and
    # nothing else -- from the workspace containment check.
    extra_paths: list[str] = field(default_factory=list)
    # Outbound network policy for shell commands (see NetworkPolicyConfig).
    network: NetworkPolicyConfig = field(default_factory=NetworkPolicyConfig)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this config to a plain dictionary."""
        return {
            "default_effect": self.default_effect,
            "rules": [
                r.to_dict() if isinstance(r, PermissionRule) else r
                for r in self.rules
            ],
            "extra_paths": list(self.extra_paths),
            "network": (
                self.network.to_dict()
                if isinstance(self.network, NetworkPolicyConfig)
                else self.network
            ),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PermissionsConfig:
        """Deserialize a :class:`PermissionsConfig` from a plain dictionary."""
        raw_rules = d.get("rules") or []
        rules = [
            PermissionRule.from_dict(r) if isinstance(r, dict) else r
            for r in raw_rules
            if isinstance(r, dict | PermissionRule)
        ]
        raw_extra = d.get("extra_paths") or []
        raw_network = d.get("network")
        return cls(
            default_effect=str(d.get("default_effect", "ask") or "ask"),
            rules=rules,
            extra_paths=[str(p) for p in raw_extra if isinstance(p, str)],
            network=(
                NetworkPolicyConfig.from_dict(raw_network)
                if isinstance(raw_network, dict)
                else NetworkPolicyConfig()
            ),
        )
