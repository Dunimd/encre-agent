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

"""Product-layer provider catalog.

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
    "PROFILES",
    "PROVIDERS",
    "catalog_payload",
    "get_label",
    "install_providers",
    "known_provider_labels",
    "provider_label",
]


# UI provider directory. Each ``id`` is the ``backend_type`` accepted by
# ``create_backend``; ``base_url`` is the vendor's documented endpoint used
# for pre-filling the provider form.
PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "anthropic",
        "label": "Anthropic",
        "base_url": "https://api.anthropic.com",
        "docs": "https://docs.anthropic.com/en/docs/about-claude/models",
        "auth": "api_key",
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "docs": "https://platform.openai.com/docs/models",
        "auth": "api_key",
    },
    {
        "id": "deepseek",
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "docs": "https://api-docs.deepseek.com/quick_start/pricing",
        "auth": "api_key",
    },
    {
        "id": "google",
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com",
        "docs": "https://ai.google.dev/gemini-api/docs/models",
        "auth": "api_key",
    },
    {
        "id": "groq",
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "docs": "https://console.groq.com/docs/models",
        "auth": "api_key",
    },
    {
        "id": "ollama",
        "label": "Ollama (local)",
        "base_url": "http://localhost:11434",
        "docs": "https://ollama.com/library",
        "auth": "none",
    },
    {
        "id": "lmstudio",
        "label": "LM Studio (local)",
        "base_url": "http://localhost:1234/v1",
        "docs": "https://lmstudio.ai/docs/api",
        "auth": "none",
    },
    {
        "id": "local",
        "label": "Local (Transformers)",
        "base_url": "",
        "docs": "https://huggingface.co/docs/transformers",
        "auth": "none",
    },
    {
        "id": "bedrock",
        "label": "Amazon Bedrock",
        "base_url": "",
        "docs": "https://docs.aws.amazon.com/bedrock/latest/userguide/models-supported.html",
        "auth": "aws_iam",
    },
    {
        "id": "openai_compatible",
        "label": "OpenAI-Compatible (custom)",
        "base_url": "",
        "docs": "",
        "auth": "api_key",
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "docs": "https://openrouter.ai/models",
        "auth": "api_key",
    },
    {
        "id": "novita",
        "label": "Novita AI",
        "base_url": "https://api.novita.ai/openai/v1",
        "docs": "https://novita.ai/docs/api-reference/llms-llm-api",
        "auth": "api_key",
    },
    {
        "id": "aigateway",
        "label": "Cloudflare AI Gateway",
        "base_url": "https://gateway.ai.cloudflare.com/v1",
        "docs": "https://developers.cloudflare.com/ai-gateway/",
        "auth": "api_key",
    },
    {
        "id": "huggingface",
        "label": "Hugging Face Inference Providers",
        "base_url": "https://router.huggingface.co/v1",
        "docs": "https://huggingface.co/docs/inference-providers",
        "auth": "api_key",
    },
    {
        "id": "github-copilot",
        "label": "GitHub Copilot",
        "base_url": "https://api.githubcopilot.com",
        "docs": "https://docs.github.com/en/copilot",
        "auth": "github_oauth",
    },
    {
        "id": "glm",
        "label": "BigModel (GLM)",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "docs": "https://docs.bigmodel.cn/cn/guide/models/text",
        "auth": "api_key",
    },
    {
        "id": "kimi",
        "label": "Moonshot AI (Kimi)",
        "base_url": "https://api.moonshot.cn/v1",
        "docs": "https://platform.moonshot.cn/docs/models",
        "auth": "api_key",
    },
    {
        "id": "minimax",
        "label": "MiniMax",
        "base_url": "https://api.minimax.io/v1",
        "docs": "https://platform.minimax.io/docs/llms.txt",
        "auth": "api_key",
    },
    {
        "id": "alibaba",
        "label": "Alibaba Cloud Model Studio (Qwen)",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "docs": "https://help.aliyun.com/zh/model-studio/text-generation-model/",
        "auth": "api_key",
    },
    {
        "id": "tencent",
        "label": "Tencent Hunyuan",
        "base_url": "https://tokenhub.tencentmaas.com/v1",
        "docs": "https://cloud.tencent.com/document/product/1823/132252",
        "auth": "api_key",
    },
    {
        "id": "xiaomi",
        "label": "Xiaomi MiMo",
        "base_url": "https://api.xiaomimimo.com/v1",
        "docs": "https://huggingface.co/XiaomiMiMo",
        "auth": "api_key",
    },
    {
        "id": "volcengine-ark",
        "label": "Volcengine Ark",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "docs": "https://www.volcengine.com/docs/82379/1330310",
        "auth": "api_key",
    },
    {
        "id": "arcee",
        "label": "Arcee AI",
        "base_url": "https://api.arcee.ai/v2",
        "docs": "https://docs.arcee.ai/",
        "auth": "api_key",
    },
    {
        "id": "gmi",
        "label": "GMI Cloud",
        "base_url": "https://api.gmi-serving.com/v1",
        "docs": "https://docs.gmicloud.ai/model-quickstarts/text/overview.md",
        "auth": "api_key",
    },
    {
        "id": "kilocode",
        "label": "Kilo Code",
        "base_url": "https://api.kilo.ai/api/gateway",
        "docs": "https://kilocode.ai/docs/",
        "auth": "api_key",
    },
    {
        "id": "opencode-zen",
        "label": "OpenCode Zen",
        "base_url": "https://opencode.ai/zen/v1",
        "docs": "https://opencode.ai/docs/zen/",
        "auth": "api_key",
    },
    {
        "id": "opencode-go",
        "label": "OpenCode Go",
        "base_url": "https://opencode.ai/zen/go/v1",
        "docs": "https://opencode.ai/docs/go/",
        "auth": "api_key",
    },
    {
        "id": "failover",
        "label": "Failover (composite)",
        "base_url": "",
        "docs": "",
        "auth": "none",
    },
    {
        "id": "router",
        "label": "Router (composite)",
        "base_url": "",
        "docs": "",
        "auth": "none",
    },
    {
        "id": "302ai",
        "label": "302.AI",
        "base_url": "https://api.302.ai/v1",
        "docs": "https://doc.302.ai/",
        "auth": "api_key",
    },
    {
        "id": "azure-openai",
        "label": "Azure OpenAI",
        "base_url": "",
        "docs": "https://learn.microsoft.com/azure/foundry/openai/",
        "auth": "api_key",
    },
    {
        "id": "azure-cognitive",
        "label": "Azure Cognitive Services",
        "base_url": "",
        "docs": "https://learn.microsoft.com/azure/ai-services/openai/",
        "auth": "api_key",
    },
    {
        "id": "baseten",
        "label": "Baseten",
        "base_url": "https://inference.baseten.co/v1",
        "docs": "https://docs.baseten.co/quickstart",
        "auth": "api_key",
    },
    {
        "id": "cerebras",
        "label": "Cerebras",
        "base_url": "https://api.cerebras.ai/v1",
        "docs": "https://inference-docs.cerebras.ai/",
        "auth": "api_key",
    },
    {
        "id": "cortecs",
        "label": "Cortecs",
        "base_url": "https://api.cortecs.ai/v1",
        "docs": "https://docs.cortecs.ai/",
        "auth": "api_key",
    },
    {
        "id": "deep-infra",
        "label": "Deep Infra",
        "base_url": "https://api.deepinfra.com/v1/openai",
        "docs": "https://docs.deepinfra.com/",
        "auth": "api_key",
    },
    {
        "id": "fireworks",
        "label": "Fireworks AI",
        "base_url": "https://api.fireworks.ai/inference/v1",
        "docs": "https://fireworks.ai/docs/tools-sdks/openai-compatibility",
        "auth": "api_key",
    },
    {
        "id": "helicone",
        "label": "Helicone AI Gateway",
        "base_url": "https://ai-gateway.helicone.ai",
        "docs": "https://docs.helicone.ai/getting-started/quick-start",
        "auth": "api_key",
    },
    {
        "id": "ionet",
        "label": "IO Intelligence (io.net)",
        "base_url": "https://api.intelligence.io.solutions/api/v1",
        "docs": "https://io.net/docs/reference/ai-models/get-started-with-io-intelligence-api",
        "auth": "api_key",
    },
    {
        "id": "nebius",
        "label": "Nebius Token Factory",
        "base_url": "https://api.tokenfactory.nebius.com/v1",
        "docs": "https://docs.tokenfactory.nebius.com/quickstart",
        "auth": "api_key",
    },
    {
        "id": "ollama-cloud",
        "label": "Ollama Cloud",
        "base_url": "https://ollama.com/v1",
        "docs": "https://docs.ollama.com/api/openai-compatibility",
        "auth": "api_key",
    },
    {
        "id": "ovhcloud",
        "label": "OVHcloud AI Endpoints",
        "base_url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        "docs": "https://docs.ovhcloud.com/",
        "auth": "api_key",
    },
    {
        "id": "scaleway",
        "label": "Scaleway Generative APIs",
        "base_url": "https://api.scaleway.ai/v1",
        "docs": "https://www.scaleway.com/en/docs/generative-apis/",
        "auth": "api_key",
    },
    {
        "id": "stackit",
        "label": "STACKIT AI Model Serving",
        "base_url": "https://api.openai-compat.model-serving.eu01.onstackit.cloud/v1",
        "docs": "https://docs.stackit.cloud/",
        "auth": "api_key",
    },
    {
        "id": "together",
        "label": "Together AI",
        "base_url": "https://api.together.ai/v1",
        "docs": "https://docs.together.ai/docs/inference/openai-compatibility",
        "auth": "api_key",
    },
    {
        "id": "venice",
        "label": "Venice AI",
        "base_url": "https://api.venice.ai/api/v1",
        "docs": "https://docs.venice.ai/api-reference/endpoint/chat/completions",
        "auth": "api_key",
    },
    {
        "id": "vercel",
        "label": "Vercel AI Gateway",
        "base_url": "https://ai-gateway.vercel.sh/v1",
        "docs": "https://vercel.com/docs/ai-gateway/openai-compat",
        "auth": "api_key",
    },
    {
        "id": "xai",
        "label": "xAI (Grok)",
        "base_url": "https://api.x.ai/v1",
        "docs": "https://docs.x.ai/docs/api-reference",
        "auth": "api_key",
    },
    {
        "id": "zai",
        "label": "Z.AI",
        "base_url": "https://api.z.ai/api/paas/v4",
        "docs": "https://docs.z.ai/",
        "auth": "api_key",
    },
    {
        "id": "zenmux",
        "label": "ZenMux",
        "base_url": "https://zenmux.ai/api/v1",
        "docs": "https://zenmux.ai/docs/zh/guide/quickstart.html",
        "auth": "api_key",
    },
    {
        "id": "atomic-chat",
        "label": "Atomic Chat (local)",
        "base_url": "http://127.0.0.1:1337/v1",
        "docs": "",
        "auth": "none",
    },
    {
        "id": "llamacpp",
        "label": "llama.cpp (local)",
        "base_url": "http://127.0.0.1:8080/v1",
        "docs": "https://github.com/ggml-org/llama.cpp",
        "auth": "none",
    },
    {
        "id": "frogbot",
        "label": "FrogBot Gateway (self-hosted)",
        "base_url": "http://localhost:3939/v1",
        "docs": "https://docs.frogbot.ai/",
        "auth": "api_key",
    },
]


# ===========================================================================
# Declarative wire-protocol profiles
# ===========================================================================
# ``thinking_mode`` applies only when the caller supplies an explicit
# ThinkingConfig; without it the provider-native thinking parameter is
# omitted. ``context_window`` remains 0 on purpose: the window is a model
# property and must come from user configuration or the user registry.

_DEEPSEEK_DISABLED_EXTENSIONS: tuple[tuple[str, bool], ...] = (
    ("supports_image_generation", False),
    ("supports_image_edit", False),
    ("supports_image_variation", False),
    ("supports_embeddings", False),
    ("supports_moderation", False),
    ("supports_files", False),
    ("supports_batch", False),
    ("supports_fine_tuning", False),
    ("supports_responses_api", False),
    ("supports_realtime", False),
)


PROFILES: tuple[ProviderProfile, ...] = (
    ProviderProfile(
        name="groq",
        protocol="openai-chat",
        base_url="https://api.groq.com/openai/v1",
        docs="https://console.groq.com/docs/models",
        include_stream_usage=True,
    ),
    ProviderProfile(
        name="deepseek",
        protocol="openai-chat",
        base_url="https://api.deepseek.com",
        docs="https://api-docs.deepseek.com/guides/thinking_mode",
        thinking_mode="envelope_effort",
        strict_tool_schema=True,
        keep_tool_reasoning=True,
        supports_prompt_caching=True,
        capabilities=_DEEPSEEK_DISABLED_EXTENSIONS,
    ),
    # ── 2026-12-06 official-docs audit (per provider, WebFetch verified) ──
    # glm: docs.bigmodel.cn — thinking.type only accepts "enabled" (forced
    #   thinking); "disabled" fails the request -> envelope_force_on.
    # zai: docs.z.ai thinking-mode — Preserved Thinking requires the complete
    #   unmodified reasoning_content back -> keep_tool_reasoning.
    # deepseek: api-docs.deepseek.com/guides/thinking_mode — envelope_effort +
    #   keep_tool_reasoning + auto context caching verified as-is.
    # alibaba: enable_thinking + thinking_budget verified as-is.
    # tencent / volcengine-ark / kimi / scaleway / cortecs / 302ai / aigateway /
    #   gmi / kilocode: pages confirmed reachable but no endpoint/param deltas
    #   documented -> profiles unchanged.
    # xiaomi: thinking envelope + preserve reasoning_content documented.
    # minimax: dedicated Prompt Caching page documented.
    # arcee: official quickstart base_url is /api/v1 (was /v2).
    # opencode-zen/go: /zen/* retired; /inference[/go]/openai/v1 per
    #   docs/console/harnesses base-URL table.
    # fireworks: usage returned in the final streaming chunk.
    # openrouter / lmstudio / novita / azure-*: docs URLs 404 or moved ->
    #   docs pointers updated where the new page is verified, else noted.
    # together / baseten / deep-infra / ollama-cloud / nebius / ionet:
    #   base_urls verified byte-for-byte against official pages.
    # cerebras / xai / huggingface / zenmux / novita / azure-* / ovhcloud /
    #   stackit / frogbot / llamacpp / gmi / kilocode / 302ai / aigateway /
    #   cortecs / scaleway / atomic-chat: fetch failures, 404-migrated docs,
    #   or landing pages without endpoints -> profiles unchanged pending a
    #   reachable official page (2026-12-06; do not guess fields).
    # helicone / vercel: base_urls verified byte-for-byte (2026-12-06).

    ProviderProfile(
        name="glm",
        protocol="openai-chat",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        docs="https://docs.bigmodel.cn/cn/guide/models/text",
        include_stream_usage=True,
        thinking_mode="envelope_force_on",
    ),
    ProviderProfile(
        name="zai",
        protocol="openai-chat",
        base_url="https://api.z.ai/api/paas/v4",
        docs="https://docs.z.ai/guides/capabilities/thinking-mode",
        include_stream_usage=True,
        thinking_mode="envelope_effort",
        keep_tool_reasoning=True,
    ),
    ProviderProfile(
        name="kimi",
        protocol="openai-chat",
        base_url="https://api.moonshot.cn/v1",
        docs="https://platform.moonshot.cn/docs/models",
        include_stream_usage=True,
    ),
    ProviderProfile(
        name="alibaba",
        protocol="openai-chat",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        docs="https://help.aliyun.com/zh/model-studio/text-generation-model/",
        include_stream_usage=True,
        multimodal_kinds=("image", "audio", "video"),
        thinking_mode="enable",
        thinking_budget_key="thinking_budget",
    ),
    ProviderProfile(
        name="tencent",
        protocol="openai-chat",
        base_url="https://tokenhub.tencentmaas.com/v1",
        docs="https://cloud.tencent.com/document/product/1823/132252",
    ),
    ProviderProfile(
        name="volcengine-ark",
        protocol="openai-chat",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        docs="https://www.volcengine.com/docs/82379/1330310",
        multimodal_kinds=("image", "video"),
    ),
    ProviderProfile(
        name="xiaomi",
        protocol="openai-chat",
        base_url="https://api.xiaomimimo.com/v1",
        docs="https://mimo.mi.com/docs/zh-CN/api/chat/openai-api",
        # 2026-12-06 audit: thinking envelope (enabled/disabled) documented;
        # tool turns should preserve historical reasoning_content.
        thinking_mode="envelope",
        keep_tool_reasoning=True,
    ),
    ProviderProfile(
        name="minimax",
        protocol="openai-chat",
        base_url="https://api.minimax.io/v1",
        docs="https://platform.minimax.io/docs/llms.txt",
        # 2026-12-06 audit: dedicated Prompt Caching page documented.
        supports_prompt_caching=True,
    ),
    ProviderProfile(
        name="arcee",
        protocol="openai-chat",
        # 2026-12-06 audit: official quickstart uses /api/v1 (was /v2).
        base_url="https://api.arcee.ai/api/v1",
        docs="https://docs.arcee.ai/",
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
    ),
    ProviderProfile(
        name="opencode-zen",
        protocol="openai-chat",
        # 2026-12-06 audit (opencode.ai/docs/console/harnesses): /zen/v1
        # retired; pay-as-you-go serves /inference/openai/v1.
        base_url="https://opencode.ai/inference/openai/v1",
        docs="https://opencode.ai/docs/console/harnesses",
    ),
    ProviderProfile(
        name="opencode-go",
        protocol="openai-chat",
        # 2026-12-06 audit (same page): Go serves /inference/go/openai/v1.
        base_url="https://opencode.ai/inference/go/openai/v1",
        docs="https://opencode.ai/docs/go/",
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
        # 2026-12-06 audit: docs root moved to /docs/developer.
        docs="https://lmstudio.ai/docs/developer",
    ),
    ProviderProfile(
        name="novita",
        protocol="openai-chat",
        base_url="https://api.novita.ai/openai/v1",
        docs="https://novita.ai/docs/api-reference/llms-llm-api",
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
        # 2026-12-06 audit: /docs/features/reasoning is 404; base_url verified
        # against /docs/quickstart (OpenAI SDK example).
        docs="https://openrouter.ai/docs/quickstart",
        include_stream_usage=True,
        thinking_mode="reasoning",
    ),
    ProviderProfile(
        name="302ai",
        protocol="openai-chat",
        base_url="https://api.302.ai/v1",
        docs="https://doc.302.ai/",
    ),
    ProviderProfile(
        name="azure-openai",
        protocol="openai-chat",
        base_url="",
        docs="https://learn.microsoft.com/azure/foundry/openai/",
    ),
    ProviderProfile(
        name="azure-cognitive",
        protocol="openai-chat",
        base_url="",
        docs="https://learn.microsoft.com/azure/ai-services/openai/",
    ),
    ProviderProfile(
        name="baseten",
        protocol="openai-chat",
        base_url="https://inference.baseten.co/v1",
        docs="https://docs.baseten.co/quickstart",
    ),
    ProviderProfile(
        name="cerebras",
        protocol="openai-chat",
        base_url="https://api.cerebras.ai/v1",
        docs="https://inference-docs.cerebras.ai/",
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
    ),
    ProviderProfile(
        name="fireworks",
        protocol="openai-chat",
        base_url="https://api.fireworks.ai/inference/v1",
        docs="https://fireworks.ai/docs/tools-sdks/openai-compatibility",
        # 2026-12-06 audit: streaming usage arrives in the final chunk.
        include_stream_usage=True,
    ),
    ProviderProfile(
        name="frogbot",
        protocol="openai-chat",
        base_url="http://localhost:3939/v1",
        docs="https://docs.frogbot.ai/",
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
    ),
    ProviderProfile(
        name="nebius",
        protocol="openai-chat",
        base_url="https://api.tokenfactory.nebius.com/v1",
        docs="https://docs.tokenfactory.nebius.com/quickstart",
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
    ),
    ProviderProfile(
        name="venice",
        protocol="openai-chat",
        base_url="https://api.venice.ai/api/v1",
        docs="https://docs.venice.ai/api-reference/endpoint/chat/completions",
    ),
    ProviderProfile(
        name="vercel",
        protocol="openai-chat",
        base_url="https://ai-gateway.vercel.sh/v1",
        docs="https://vercel.com/docs/ai-gateway/openai-compat",
    ),
    ProviderProfile(
        name="xai",
        protocol="openai-chat",
        base_url="https://api.x.ai/v1",
        docs="https://docs.x.ai/docs/api-reference",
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
    ),
)


def catalog_payload() -> dict[str, Any]:
    """Build the serializable provider snapshot for the frontend form.

    Returns:
        A dict with a ``providers`` key holding :data:`PROVIDERS`.
    """
    return {"providers": PROVIDERS}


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

_LABELS: dict[str, str] = {
    str(entry.get("id") or "").strip().lower(): str(entry.get("label") or "").strip()
    for entry in PROVIDERS
    if isinstance(entry, dict) and entry.get("id") and entry.get("label")
}


def known_provider_labels() -> dict[str, str]:
    """Return a copy of the catalog-backed ``id -> label`` mapping."""
    return dict(_LABELS)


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
