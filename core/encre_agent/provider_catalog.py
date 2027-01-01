#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

__doc__ = """Product-layer provider catalog.

Declares every concrete vendor that Encre Agent can talk to, in two forms:

- ``PROVIDERS``: the UI-facing directory (id, label, base_url, docs, auth)
  used to prefill the provider form and drive ``create_backend``.
- ``PROFILES``: declarative :class:`~encre.backends.provider_profile.ProviderProfile`
  values that carry the wire-protocol behaviour for each vendor, installed
  into the adapter registry through :func:`install_providers`.

Design rules:

* No built-in models. Profiles carry no default model, model aliases,
  preset model lists, or model-name heuristics. The model always comes
  from user configuration.
* Verify vendor facts against official documentation. A field that cannot
  be verified stays at its empty default instead of being guessed; the
  ``docs`` URL is recorded so the value can be re-checked.
* The schema is broad. Vendors only declare what they actually document.
"""

import re
from typing import Any

from encre import ProfileAdapter, ProviderProfile

__all__ = [
    "CUSTOM_PROVIDER_IDS",
    "PROFILES",
    "PROVIDERS",
    "catalog_payload",
    "get_label",
    "install_providers",
    "is_custom_provider",
    "known_provider_labels",
    "provider_label",
]


# Canonical English display names keyed by provider id.  Every entry is the
# official English brand/service name (no localized mixes, no descriptive
# parentheticals); unknown ids fall back through ``_pretty_slug``.
_PROVIDER_LABELS: dict[str, str] = {
    "anthropic": "Anthropic",
    "openai": "OpenAI",
    "deepseek": "DeepSeek",
    "google": "Google Gemini",
    "groq": "Groq",
    "ollama": "Ollama",
    "lmstudio": "LM Studio",
    "local": "Hugging Face Transformers",
    "bedrock": "Amazon Bedrock",
    "openai_compatible": "OpenAI-Compatible",
    "anthropic_compatible": "Anthropic-Compatible",
    "google_compatible": "Gemini-Compatible",
    "openrouter": "OpenRouter",
    "novita": "Novita AI",
    "aigateway": "Cloudflare AI Gateway",
    "huggingface": "Hugging Face",
    "github-copilot": "GitHub Copilot",
    "glm": "Zhipu AI",
    "kimi": "Moonshot AI",
    "minimax": "MiniMax",
    "alibaba": "Alibaba Cloud",
    "tencent": "Tencent Cloud",
    "xiaomi": "Xiaomi",
    "volcengine-ark": "Volcengine",
    "arcee": "Arcee AI",
    "gmi": "GMI Cloud",
    "kilocode": "Kilo Code",
    "opencode-zen": "OpenCode Zen",
    "opencode-go": "OpenCode Go",
    "failover": "Failover",
    "router": "Router",
    "302ai": "302.AI",
    "azure-openai": "Azure OpenAI",
    "azure-cognitive": "Azure Cognitive Services",
    "baseten": "Baseten",
    "cerebras": "Cerebras",
    "cortecs": "Cortecs",
    "deep-infra": "DeepInfra",
    "fireworks": "Fireworks AI",
    "helicone": "Helicone AI Gateway",
    "ionet": "IO Intelligence",
    "nebius": "Nebius Token Factory",
    "ollama-cloud": "Ollama Cloud",
    "ovhcloud": "OVHcloud AI Endpoints",
    "scaleway": "Scaleway Generative APIs",
    "stackit": "STACKIT AI Model Serving",
    "together": "Together AI",
    "venice": "Venice AI",
    "vercel": "Vercel AI Gateway",
    "xai": "xAI",
    "zai": "Z.AI",
    "zenmux": "ZenMux",
    "atomic-chat": "Atomic Chat",
    "llamacpp": "llama.cpp",
    "frogbot": "FrogBot",
}

# Providers without a declarative ``ProviderProfile`` (native protocol
# backends, local-runner adapters, custom compatible protocols and composite
# routers).  Profile-backed providers derive base_url/docs/auth from PROFILES
# below, so the UI always shows the endpoint the backend actually uses.
_SPECIAL_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "docs": "https://docs.anthropic.com/en/docs/about-claude/models",
        "auth": "api_key",
    },
    {
        "id": "openai",
        "base_url": "https://api.openai.com/v1",
        "docs": "https://platform.openai.com/docs/models",
        "auth": "api_key",
    },
    {
        "id": "google",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "docs": "https://ai.google.dev/gemini-api/docs/models",
        "auth": "api_key",
    },
    {
        "id": "ollama",
        "base_url": "http://localhost:11434/v1",
        "docs": "https://ollama.com/library",
        "auth": "none",
    },
    {
        "id": "local",
        "base_url": "",
        "docs": "https://huggingface.co/docs/transformers",
        "auth": "none",
    },
    {
        "id": "bedrock",
        "base_url": "",
        "docs": "https://docs.aws.amazon.com/bedrock/latest/userguide/models-supported.html",
        "auth": "aws_iam",
    },
    {
        "id": "openai_compatible",
        "base_url": "",
        "docs": "",
        "auth": "api_key",
    },
    {
        "id": "anthropic_compatible",
        "base_url": "",
        "docs": "",
        "auth": "api_key",
    },
    {
        "id": "google_compatible",
        "base_url": "",
        "docs": "",
        "auth": "api_key",
    },
    {
        "id": "github-copilot",
        "base_url": "https://api.githubcopilot.com",
        "docs": "https://docs.github.com/en/copilot",
        "auth": "github_oauth",
    },
    {
        "id": "failover",
        "base_url": "",
        "docs": "",
        "auth": "none",
    },
    {
        "id": "router",
        "base_url": "",
        "docs": "",
        "auth": "none",
    },
]


# Tokens that should stay uppercase rather than title-cased.
_ACRONYMS = {
    "ai",
    "api",
    "gpt",
    "glm",
    "llm",
    "mcp",
    "oss",
    "ui",
    "url",
}

# A token that is numeric or a version-shaped blob (``4``, ``4o``, ``3.5``,
# ``v1``) is preserved verbatim rather than title-cased.
_VERSION_RE = re.compile(r"^v?\d[\d.]*[a-z]{0,3}$")

def _pretty_slug(slug: str) -> str:
    """Title-case an unknown provider/model slug so it renders nicely."""
    tokens = re.split(r"[-_/]+", slug.strip())
    rendered: list[str] = []
    for token in tokens:
        if not token:
            continue
        lower = token.lower()
        if lower in _ACRONYMS:
            rendered.append(token.upper())
        elif _VERSION_RE.match(token):
            rendered.append(token)
        else:
            rendered.append(token[:1].upper() + token[1:])
    return " ".join(rendered) or slug.strip()


def _build_provider_directory() -> list[dict[str, Any]]:
    """Build the UI provider directory from the real backend declarations.

    Profile-backed providers read ``base_url`` / ``docs`` / ``auth`` from
    :data:`PROFILES`; only special adapters use ``_SPECIAL_PROVIDERS``.
    """
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for special in _SPECIAL_PROVIDERS:
        pid = str(special["id"])
        if pid in seen:
            continue
        seen.add(pid)
        entries.append({
            "id": pid,
            "label": _PROVIDER_LABELS.get(pid, _pretty_slug(pid)),
            "base_url": special.get("base_url", ""),
            "docs": special.get("docs", ""),
            "auth": special.get("auth", "api_key"),
        })
    for profile in PROFILES:
        pid = str(profile.name)
        if pid in seen:
            continue
        seen.add(pid)
        entries.append({
            "id": pid,
            "label": _PROVIDER_LABELS.get(pid, _pretty_slug(pid)),
            "base_url": profile.base_url,
            "docs": profile.docs,
            "auth": profile.auth,
        })
    return entries


# ===========================================================================
# Declarative wire-protocol profiles
# ===========================================================================
# ``thinking_mode`` applies only when the caller supplies an explicit
# ThinkingConfig; without it the provider-native thinking parameter is
# omitted. ``context_window`` remains 0 on purpose: the window is a model
# property and must come from user configuration or the user registry.
#
# OpenAI-chat streaming requests ask for stream_options.include_usage by
# default so every provider returns token/cache usage; ProfileBackend keeps
# include_stream_usage overridable for endpoints that reject the field (the
# chat path also retries once without it and latches the flag off).

def _caps(*names: str) -> tuple[tuple[str, bool], ...]:
    """Build the capability tuple for one profile from flag suffixes."""
    return tuple((f"supports_{name}", True) for name in names)


PROFILES: tuple[ProviderProfile, ...] = (
    # ── Chat / reasoning / multimodal profiles ──────────────────────────
    # Every capability below comes from the provider's current official API
    # docs (checked 2026-12-30).  Only endpoints whose wire format is handled
    # by ProfileBackend are declared; vendor-native media protocols that do
    # not match the OpenAI path/shape are intentionally not advertised here.
    # User-selected capabilities are still live-probed and gated at runtime
    # (see backend._apply_capability_overrides).
    ProviderProfile(
        name="groq",
        protocol="openai-chat",
        base_url="https://api.groq.com/openai/v1",
        docs="https://console.groq.com/docs",
        thinking_mode="effort",
        capabilities=_caps(
            "embeddings", "moderation", "audio_transcription",
            "audio_translation", "text_to_speech", "batch", "files",
        ),
    ),
    ProviderProfile(
        name="deepseek",
        protocol="openai-chat",
        base_url="https://api.deepseek.com",
        docs="https://api-docs.deepseek.com/zh-cn/",
        multimodal_kinds=("image",),
        thinking_mode="envelope_effort",
        strict_tool_schema=True,
        keep_tool_reasoning=True,
        supports_prompt_caching=True,
        capabilities=_caps("responses_api"),
    ),
    ProviderProfile(
        name="glm",
        protocol="openai-chat",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        docs="https://docs.bigmodel.cn/",
        multimodal_kinds=("image", "audio", "video", "pdf"),
        thinking_mode="envelope_effort",
        endpoint_paths=(
            ("video_generation", "/videos/generations"),
            ("video_retrieve", "/async-result/{id}"),
        ),
        video_transport="json",
        capabilities=_caps(
            "embeddings", "rerank", "image_generation", "video_generation",
            "text_to_speech",
        ),
    ),
    ProviderProfile(
        name="zai",
        protocol="openai-chat",
        base_url="https://api.z.ai/api/paas/v4",
        docs="https://docs.z.ai/api-reference/introduction",
        multimodal_kinds=("image", "audio", "video", "pdf"),
        thinking_mode="envelope_effort",
        keep_tool_reasoning=True,
        endpoint_paths=(
            ("video_generation", "/videos/generations"),
            ("video_retrieve", "/async-result/{id}"),
        ),
        video_transport="json",
        capabilities=_caps(
            "embeddings", "rerank", "image_generation", "video_generation",
            "text_to_speech",
        ),
    ),
    ProviderProfile(
        name="kimi",
        protocol="openai-chat",
        base_url="https://api.moonshot.cn/v1",
        docs="https://platform.kimi.com/docs/api/chat",
        multimodal_kinds=("image", "video"),
        thinking_mode="envelope_effort",
        capabilities=_caps("responses_api", "files"),
    ),
    ProviderProfile(
        name="alibaba",
        protocol="openai-chat",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        docs="https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions",
        multimodal_kinds=("image", "audio", "video"),
        thinking_mode="enable",
        thinking_budget_key="thinking_budget",
        decision_dialect="systemone",
        capabilities=_caps(
            "responses_api", "embeddings", "image_generation", "decisions",
        ),
    ),
    ProviderProfile(
        name="tencent",
        protocol="openai-chat",
        base_url="https://tokenhub.tencentmaas.com/v1",
        docs="https://cloud.tencent.com/document/product/1823/130078",
        multimodal_kinds=("image", "video", "pdf"),
        thinking_mode="envelope",
        capabilities=_caps("responses_api"),
    ),
    ProviderProfile(
        name="volcengine-ark",
        protocol="openai-chat",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        docs="https://ark.volcengine.com/region:cn-beijing/docs/chat-and-generation",
        multimodal_kinds=("image", "audio", "video", "pdf"),
        thinking_mode="envelope",
        capabilities=_caps(
            "responses_api", "embeddings", "image_generation",
        ),
    ),
    ProviderProfile(
        name="xiaomi",
        protocol="openai-chat",
        base_url="https://api.xiaomimimo.com/v1",
        docs="https://mimo.mi.com/docs/zh-CN/api/chat/openai-api",
        multimodal_kinds=("image", "audio", "video"),
        thinking_mode="envelope",
        keep_tool_reasoning=True,
        capabilities=_caps("responses_api"),
    ),
    ProviderProfile(
        name="minimax",
        protocol="openai-chat",
        base_url="https://api.minimax.io/v1",
        docs="https://platform.minimax.io/docs/api-reference/text-openai-api",
        multimodal_kinds=("image", "video"),
        thinking_mode="envelope_effort",
        supports_prompt_caching=True,
        capabilities=_caps("image_generation", "image_edit"),
    ),
    ProviderProfile(
        name="arcee",
        protocol="openai-chat",
        base_url="https://api.arcee.ai/api/v1",
        docs="https://docs.arcee.ai/",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="gmi",
        protocol="openai-chat",
        base_url="https://api.gmi-serving.com/v1",
        docs="https://docs.gmicloud.ai/model-quickstarts/text/overview.md",
    ),
    ProviderProfile(
        name="kilocode",
        protocol="openai-chat",
        base_url="https://api.kilo.ai/api/gateway",
        docs="https://kilocode.ai/docs/",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="opencode-zen",
        protocol="openai-chat",
        base_url="https://opencode.ai/inference/openai/v1",
        docs="https://opencode.ai/docs/console/harnesses",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="opencode-go",
        protocol="openai-chat",
        base_url="https://opencode.ai/inference/go/openai/v1",
        docs="https://opencode.ai/docs/go/",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="huggingface",
        protocol="openai-chat",
        base_url="https://router.huggingface.co/v1",
        docs="https://huggingface.co/docs/inference-providers",
    ),
    ProviderProfile(
        name="lmstudio",
        protocol="openai-chat",
        base_url="http://localhost:1234/v1",
        docs="https://lmstudio.ai/docs/developer",
        auth="none",
        capabilities=_caps("embeddings", "responses_api"),
    ),
    ProviderProfile(
        name="novita",
        protocol="openai-chat",
        base_url="https://api.novita.ai/openai/v1",
        docs="https://novita.ai/docs/api-reference/llms-llm-api",
        capabilities=_caps("embeddings", "rerank", "files", "batch"),
    ),
    ProviderProfile(
        name="aigateway",
        protocol="openai-chat",
        base_url="",
        docs="https://developers.cloudflare.com/ai-gateway/",
    ),
    ProviderProfile(
        name="openrouter",
        protocol="openai-chat",
        base_url="https://openrouter.ai/api/v1",
        docs="https://openrouter.ai/docs/quickstart",
        multimodal_kinds=("image", "audio", "video", "pdf"),
        thinking_mode="reasoning",
        decision_dialect="systemone",
        decision_path="/decisions",
        capabilities=_caps(
            "responses_api", "embeddings", "rerank", "image_generation",
            "video_generation", "audio_transcription", "text_to_speech",
            "batch", "decisions",
        ),
    ),
    ProviderProfile(
        name="302ai",
        protocol="openai-chat",
        base_url="https://api.302.ai/v1",
        docs="https://doc.302.ai/",
        capabilities=_caps(
            "responses_api", "embeddings", "rerank", "image_generation",
            "video_generation", "audio_transcription", "audio_translation",
            "text_to_speech", "files",
        ),
    ),
    ProviderProfile(
        name="azure-openai",
        protocol="openai-chat",
        base_url="",
        docs="https://learn.microsoft.com/azure/foundry/openai/",
        multimodal_kinds=("image", "pdf"),
        capabilities=_caps(
            "responses_api", "native_compaction", "embeddings",
            "image_generation", "image_edit", "image_variation",
            "audio_transcription", "audio_translation", "text_to_speech",
            "realtime", "files", "batch", "fine_tuning",
        ),
    ),
    ProviderProfile(
        name="azure-cognitive",
        protocol="openai-chat",
        base_url="",
        docs="https://learn.microsoft.com/azure/ai-services/",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="baseten",
        protocol="openai-chat",
        base_url="https://inference.baseten.co/v1",
        docs="https://docs.baseten.co/model-apis/overview",
        capabilities=_caps("responses_api"),
    ),
    ProviderProfile(
        name="cerebras",
        protocol="openai-chat",
        base_url="https://api.cerebras.ai/v1",
        docs="https://inference-docs.cerebras.ai/",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="cortecs",
        protocol="openai-chat",
        base_url="https://api.cortecs.ai/v1",
        docs="https://docs.cortecs.ai/",
    ),
    ProviderProfile(
        name="deep-infra",
        protocol="openai-chat",
        base_url="https://api.deepinfra.com/v1/openai",
        docs="https://docs.deepinfra.com/",
        capabilities=_caps(
            "responses_api", "embeddings", "audio_transcription",
            "audio_translation", "text_to_speech",
        ),
    ),
    ProviderProfile(
        name="fireworks",
        protocol="openai-chat",
        base_url="https://api.fireworks.ai/inference/v1",
        docs="https://fireworks.ai/docs/tools-sdks/openai-compatibility",
        capabilities=_caps(
            "responses_api", "embeddings", "rerank", "image_generation",
            "audio_transcription", "audio_translation", "text_to_speech",
        ),
    ),
    ProviderProfile(
        name="frogbot",
        protocol="openai-chat",
        base_url="http://localhost:3939/v1",
        docs="https://docs.frogbot.ai/",
        multimodal_kinds=(),
    ),
    ProviderProfile(
        name="helicone",
        protocol="openai-chat",
        base_url="https://ai-gateway.helicone.ai",
        docs="https://docs.helicone.ai/getting-started/quick-start",
    ),
    ProviderProfile(
        name="ionet",
        protocol="openai-chat",
        base_url="https://api.intelligence.io.solutions/api/v1",
        docs="https://io.net/docs/reference/ai-models/get-started-with-io-intelligence-api",
    ),
    ProviderProfile(
        name="llamacpp",
        protocol="openai-chat",
        base_url="http://127.0.0.1:8080/v1",
        docs="https://github.com/ggml-org/llama.cpp",
        auth="none",
        decision_dialect="systemone",
        capabilities=_caps("embeddings", "rerank", "decisions"),
    ),
    ProviderProfile(
        name="nebius",
        protocol="openai-chat",
        base_url="https://api.tokenfactory.nebius.com/v1",
        docs="https://docs.tokenfactory.nebius.com/quickstart",
        capabilities=_caps(
            "responses_api", "embeddings", "rerank", "image_generation",
            "files", "fine_tuning",
        ),
    ),
    ProviderProfile(
        name="ollama-cloud",
        protocol="openai-chat",
        base_url="https://ollama.com/v1",
        docs="https://docs.ollama.com/api/openai-compatibility",
    ),
    ProviderProfile(
        name="ovhcloud",
        protocol="openai-chat",
        base_url="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        docs="https://docs.ovhcloud.com/",
    ),
    ProviderProfile(
        name="scaleway",
        protocol="openai-chat",
        base_url="https://api.scaleway.ai/v1",
        docs="https://www.scaleway.com/en/docs/generative-apis/",
    ),
    ProviderProfile(
        name="stackit",
        protocol="openai-chat",
        base_url="https://api.openai-compat.model-serving.eu01.onstackit.cloud/v1",
        docs="https://docs.stackit.cloud/",
    ),
    ProviderProfile(
        name="together",
        protocol="openai-chat",
        base_url="https://api.together.ai/v1",
        docs="https://docs.together.ai/docs/inference/openai-compatibility",
        capabilities=_caps(
            "responses_api", "embeddings", "rerank", "image_generation",
            "audio_transcription", "audio_translation", "text_to_speech",
        ),
    ),
    ProviderProfile(
        name="venice",
        protocol="openai-chat",
        base_url="https://api.venice.ai/api/v1",
        docs="https://veniceai.mintlify.app/guides/getting-started/openai-migration",
        decision_dialect="systemone",
        decision_path="/decisions",
        capabilities=_caps(
            "responses_api", "embeddings", "image_generation",
            "audio_transcription", "text_to_speech", "decisions",
        ),
    ),
    ProviderProfile(
        name="vercel",
        protocol="openai-chat",
        base_url="https://ai-gateway.vercel.sh/v1",
        docs="https://vercel.com/docs/ai-gateway/openai-compat",
        capabilities=_caps(
            "responses_api", "embeddings", "rerank", "image_generation",
            "decisions",
        ),
    ),
    ProviderProfile(
        name="xai",
        protocol="openai-chat",
        base_url="https://api.grok.com/v1",
        docs="https://docs.grok.com/api-reference",
        thinking_mode="effort",
        endpoint_paths=(("video_generation", "/videos/generations"),),
        video_transport="json",
        capabilities=_caps(
            "responses_api", "native_compaction", "image_generation",
            "video_generation", "files",
        ),
    ),
    ProviderProfile(
        name="zenmux",
        protocol="openai-chat",
        base_url="https://zenmux.ai/api/v1",
        docs="https://zenmux.ai/docs/zh/guide/quickstart.html",
    ),
    ProviderProfile(
        name="atomic-chat",
        protocol="openai-chat",
        base_url="http://127.0.0.1:1337/v1",
        docs="",
        auth="none",
        multimodal_kinds=(),
    ),
)


# UI provider directory generated from the real backend declarations above.
# Do not hand-maintain a second table: profile endpoints and docs always win.
PROVIDERS: list[dict[str, Any]] = _build_provider_directory()


_NON_OPENAI_PROTOCOL_PROVIDERS = frozenset({
    "anthropic",
    "anthropic_compatible",
    "google",
    "google_compatible",
    "ollama",
    "local",
    "bedrock",
})

# Backends whose wire protocol is fixed by the chosen protocol family and
# whose provider identity is the user-defined name (multiple endpoints of the
# same family can coexist).  Keep this list in sync with the adapters in
# ``encre.backends.adapters.BUILTIN_ADAPTERS`` and the renderer's
# ``isCustomProviderBackend`` helper.
CUSTOM_PROVIDER_IDS = frozenset({
    "openai_compatible",
    "anthropic_compatible",
    "google_compatible",
})


def is_custom_provider(backend_type: Any) -> bool:
    """Return True when ``backend_type`` is a user-named compatible provider."""
    return str(backend_type or "") in CUSTOM_PROVIDER_IDS


def _provider_catalog_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Return one UI provider entry with its protocol-selector metadata."""
    provider_id = str(entry.get("id", ""))
    supports_protocols = provider_id not in _NON_OPENAI_PROTOCOL_PROVIDERS
    default_protocol = ""
    if supports_protocols:
        default_protocol = (
            "openai-responses"
            if provider_id in {"openai", "openai_compatible"}
            else "openai-chat"
        )
    return {
        **entry,
        "custom": is_custom_provider(provider_id),
        "supports_protocols": supports_protocols,
        "default_protocol": default_protocol,
    }


def catalog_payload() -> dict[str, Any]:
    """Build the serializable provider snapshot for the frontend form.

    Returns:
        A dict with a ``providers`` key holding the UI provider entries,
        enriched with protocol-selector metadata.
    """
    return {"providers": [_provider_catalog_entry(entry) for entry in PROVIDERS]}


_installed = False


def install_providers() -> None:
    """Register every product-layer provider adapter (idempotent).

    The protocol adapters are registered by the harness itself; this
    function adds the declarative profiles and the backends that need a
    real implementation (native Ollama API, GitHub Copilot auth, local
    Transformers inference, and the AWS Bedrock Converse API).

    A module-level flag ensures the registration runs only once; repeated
    calls return immediately.

    Returns:
        None.
    """
    global _installed
    if _installed:
        return
    from encre import register_backend_adapter
    from encre import SimpleBackendAdapter

    for profile in PROFILES:
        register_backend_adapter(ProfileAdapter(profile))

    from encre.backends.provider_bedrock import BedrockBackend
    from encre.backends.provider_copilot import GitHubCopilotBackend
    from encre.backends.provider_local import LocalBackend
    from encre.backends.provider_ollama import OllamaBackend

    register_backend_adapter(
        SimpleBackendAdapter("ollama", OllamaBackend, protocol="openai-chat")
    )
    register_backend_adapter(
        SimpleBackendAdapter(
            "github-copilot", GitHubCopilotBackend, protocol="openai-chat"
        )
    )
    register_backend_adapter(
        SimpleBackendAdapter("local", LocalBackend, protocol="")
    )
    register_backend_adapter(
        SimpleBackendAdapter("bedrock", BedrockBackend, protocol="anthropic")
    )
    _installed = True


# ---------------------------------------------------------------------------
# Human-readable provider labels

_LABELS: dict[str, str] = {
    str(entry.get("id") or "").strip().lower(): str(entry.get("label") or "").strip()
    for entry in PROVIDERS
    if isinstance(entry, dict) and entry.get("id") and entry.get("label")
}


def known_provider_labels() -> dict[str, str]:
    """Return a copy of the catalog-backed ``id -> label`` mapping."""
    return dict(_LABELS)


def get_label(provider: Any) -> str:
    """Resolve the display label for a provider slug.

    Args:
        provider: A provider id such as ``"deepseek"``.  ``None`` or an empty
            value yields ``""``.

    Returns:
        The catalog label when known, otherwise a Title-Cased fallback.
    """
    if provider is None:
        return ""
    key = str(provider).strip()
    if not key:
        return ""
    label = _LABELS.get(key.lower())
    if label:
        return label
    return _pretty_slug(key)


def provider_label(provider: Any) -> str:
    """Alias for :func:`get_label` for call sites that read better this way."""
    return get_label(provider)
