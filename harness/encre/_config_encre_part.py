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
import random
import time
from pathlib import Path
from typing import Any
from encre import config_store
from encre.kernel.services import protect_secret
from encre.storage.io import write_text as write_stored_text
from ._config_models_part import (
    AgentConfig,
    ModelConfig,
    NetworkPolicyConfig,
    PermissionRule,
    PermissionsConfig,
    ProviderConfig,
    model_pool_key,
)

class _EncreConfigMethodsMixin:
    def get_enabled_models(self) -> list[ModelConfig]:
        """Return all enabled models ordered by priority (indicator first).

        The active (indicator) model at ``active_model_index`` is always
        returned first, followed by the remaining enabled models in their
        declared order.  Disabled models are skipped entirely.
        """
        """All enabled models in priority order (indicator first)."""
        if not self.models:
            return []
        ordered = []
        if 0 <= self.active_model_index < len(self.models):
            ordered.append(self.models[self.active_model_index])
        for i, m in enumerate(self.models):
            if i != self.active_model_index:
                ordered.append(m)
        return [m for m in ordered if getattr(m, "enabled", True)]

    def get_model_by_id(self, model_id: str) -> ModelConfig | None:
        for m in self.models:
            if m.model_id == model_id:
                return m
        return None

    def resolve_model_candidates(
        self,
        tried: set[str] | None = None,
        cooldowns: dict[str, float] | None = None,
    ) -> list[ModelConfig]:
        """Return an ordered list of candidate models for a new API call.

        Ordering: with a custom cycle order (``model_pool_cycle_order``,
        drag-configured in the pool settings) the pool members follow that
        order exactly — members missing from it are appended in pool-list
        order, and a scoped pool (target_model_ids) filters it down to its
        own members.  Without one: target-model IDs first (pinned by
        adapter/automation), then the indicator model, then the rest
        shuffled so repeated failures do not deterministically loop over
        the same model.  Models whose IDs appear in *tried* are filtered
        out, as are models whose cooldown (``model_id -> cooldown-end
        timestamp``) has not expired.
        """
        tried = tried or set()
        order = [str(x) for x in (getattr(self, "model_pool_cycle_order", None) or []) if str(x)]

        def _was_tried(mc: ModelConfig) -> bool:
            # Qualified keys are what the loop records at runtime.  Bare ids
            # are also accepted so callers persisted by older versions (and
            # integrations passing plain model ids) keep working.
            return model_pool_key(mc) in tried or str(mc.model_id) in tried

        def _cooling(mc: ModelConfig, now: float) -> bool:
            if not cooldowns:
                return False
            qkey = model_pool_key(mc)
            mid = str(mc.model_id)
            return (
                cooldowns.get(qkey, 0) > now
                or cooldowns.get(mid, 0) > now
            )

        if order:
            # Custom (drag-configured) cycle order wins.  Entries are
            # provider-qualified ("provider<US>model_id") so the SAME model_id
            # declared under different providers cycles as SEPARATE pool
            # members; legacy bare-id entries (written before qualification)
            # match the first provider that declares them.  DISABLED ones
            # keep their slot (they are filtered out below, so re-enabling
            # restores the exact position), and any configured member missing
            # from the list is appended in pool-list order.  A scoped pool
            # (target_model_ids) simply filters this down to its own members
            # -- the strategy is one global policy inherited by every scope.
            avail: dict[str, ModelConfig] = {}
            first_key_by_model_id: dict[str, str] = {}
            # Use the flattened view so every candidate carries its OWNING
            # provider's credentials/base_url/headers.  Reading
            # ``provider.models`` directly leaves those empty, and the
            # fallback backend would silently reuse the previous provider's
            # endpoint for a same-id model on another provider.
            for mc in self.models:
                pkey = str(getattr(mc, "provider_key", "") or "")
                av_key = f"{pkey}\u001f{mc.model_id}" if pkey else mc.model_id
                avail.setdefault(av_key, mc)
                first_key_by_model_id.setdefault(mc.model_id, av_key)
            ordered = []
            seen = set()
            for key in order:
                # Qualified entries resolve directly; anything else is
                # treated as a legacy bare model_id.
                av_key = key if key in avail else first_key_by_model_id.get(key)
                if av_key is None or av_key in seen:
                    continue
                ordered.append(avail[av_key])
                seen.add(av_key)
            for av_key, m in avail.items():
                if av_key not in seen:
                    ordered.append(m)
                    seen.add(av_key)
        else:
            enabled = self.get_enabled_models()
            if not enabled:
                return []
            ordered = []
            seen = set()

            # 1. Explicit target models (per-adapter / per-job restriction) —
            #    pool membership, so they keep priority.
            for tid in getattr(self, "target_model_ids", None) or []:
                m = self.get_model_by_id(tid)
                if m and getattr(m, "enabled", True) and m.model_id not in seen:
                    ordered.append(m)
                    seen.add(m.model_id)

            # 2. The indicator (active) model -- get_enabled_models() returns
            #    it first.
            if enabled and enabled[0].model_id not in seen:
                ordered.append(enabled[0])
                seen.add(enabled[0].model_id)

            # 3. Remaining enabled models, shuffled so repeats are
            #    unpredictable.
            rest = [m for m in enabled if m.model_id not in seen]
            random.shuffle(rest)
            ordered.extend(rest)

        remaining = [m for m in ordered if not _was_tried(m)]
        # A scoped pool (adapter / automation pin) is a hard membership
        # filter: candidates never leave the pinned set, custom order or not.
        _targets = getattr(self, "target_model_ids", None) or []
        if _targets:
            _tset = {str(t) for t in _targets}
            remaining = [m for m in remaining if m.model_id in _tset]
        # The cycle never lands on a disabled model (they only reserve their
        # slot in the custom order).
        remaining = [m for m in remaining if getattr(m, "enabled", True)]
        if cooldowns:
            # Rate-limited models stay out of the pool until their cooldown
            # expires (timestamp in the future => still cooling).
            now = time.time()
            remaining = [m for m in remaining if not _cooling(m, now)]
        return remaining

    def get_active_model(self) -> ModelConfig:
        """Return the currently-active (indicator) model, or a minimal fallback.

        Prefers ``self.models[self.active_model_index]`` when the index
        is valid and the model is enabled; otherwise falls back to the
        first enabled model.  When no models exist a synthetic minimal
        :class:`ModelConfig` is returned from the top-level flat fields.
        """
        if self.models:
            # Prefer the currently selected index if it is enabled; otherwise fall
            # back to the first enabled model in the list. Disabled models are
            # ignored by agent runs and gateway adapters.
            candidates = []
            if 0 <= self.active_model_index < len(self.models):
                candidates.append(self.models[self.active_model_index])
            for i, m in enumerate(self.models):
                if i != self.active_model_index:
                    candidates.append(m)
            for m in candidates:
                if getattr(m, "enabled", True):
                    return m
        return ModelConfig(
            name=self.model,
            model_id=self.model,
            backend_type=self.backend_type,
            api_key=self.api_key,
            base_url=self.base_url,
            max_tokens=self.max_tokens,
        )

    def apply_active_model(self) -> None:
        """Pull the active model's fields into the flat config properties.

        After this call ``self.model``, ``self.backend_type``,
        ``self.api_key``, ``self.base_url`` and ``self.max_tokens`` all
        reflect the indicator model instead of any stale top-level value.
        The model's ``context_window`` is passed through
        ``backend_kwargs`` when non-zero so the backend honours it.
        """
        active = self.get_active_model()
        # Gate on model_id, not on the display name: a provider may declare a
        # model without a name, and gating on ``name`` left the flat fields
        # pointing at the previous model after a pool-switch.
        if active.model_id:
            self.model = active.model_id
            self.backend_type = active.backend_type
            self.api_key = active.api_key
            self.base_url = active.base_url
            self.max_tokens = active.max_tokens
            # Pass context_window through backend_kwargs so the backend
            # can honour it when computing context_window_size().
            if active.context_window > 0:
                self.backend_kwargs["context_window"] = active.context_window
            else:
                self.backend_kwargs.pop("context_window", None)

    def active_model_sampling_overrides(self) -> dict[str, float | int]:
        """Return the active model's configured sampling parameters.

        Every ``create_backend`` call site must spread this so the user's
        temperature / top_p / top_k reach ``backend.sampling_overrides``
        and the outgoing request body -- relay servers that force-require
        these fields reject the loop's bare defaults.  Unset values are
        omitted, leaving the backend's internal defaults in charge.
        """
        active = self.get_active_model()
        out: dict[str, float | int] = {}
        if getattr(active, "temperature", None) is not None:
            out["temperature"] = float(active.temperature)
        if getattr(active, "top_p", None) is not None:
            out["top_p"] = float(active.top_p)
        if getattr(active, "top_k", None) is not None:
            out["top_k"] = int(active.top_k)
        return out

    def get_active_agent(self) -> AgentConfig | None:
        """Return the currently-active agent, or ``None`` when unset."""
        if self.agents and 0 <= self.active_agent_index < len(self.agents):
            return self.agents[self.active_agent_index]
        return None

    def get_permission_rules(self) -> tuple[list[PermissionRule], str]:
        """Return the permission rules and default effect (cached).

        The compiled snapshot is cached on the instance and invalidated by
        the identity of the :attr:`permissions` object: replacing the object
        (config reload / settings update) refreshes the cache, while the
        common per-tool-call path skips re-normalising the rule list.

        Returns:
            ``(rules, default_effect)`` where *rules* contains only
            :class:`PermissionRule` entries in configuration order and
            *default_effect* is one of ``allow`` / ``ask`` / ``deny``.
        """
        cached = getattr(self, "_permission_rules_cache", None)
        if cached is not None and cached[0] is self.permissions:
            return cached[1]
        perms = self.permissions
        if not isinstance(perms, PermissionsConfig):
            perms = PermissionsConfig()
        effect = perms.default_effect
        if effect not in ("allow", "ask", "deny"):
            effect = "ask"
        rules = [r for r in perms.rules if isinstance(r, PermissionRule)]
        snapshot = (rules, effect)
        self._permission_rules_cache = (perms, snapshot)
        return snapshot

    def get_network_policy(self) -> tuple[str, list[str]]:
        """Return the shell network policy as ``(mode, allowlist)`` (cached).

        Cached like :meth:`get_permission_rules`: the snapshot is keyed on
        the identity of the :attr:`permissions` object, so replacing the
        object (config reload / settings update) refreshes the cache.
        *mode* is one of ``allow`` / ``deny`` / ``allowlist`` (invalid
        values fall back to ``allow``); *allowlist* entries are trimmed,
        lowercased domain patterns.
        """
        cached = getattr(self, "_network_policy_cache", None)
        if cached is not None and cached[0] is self.permissions:
            return cached[1]
        perms = self.permissions
        if not isinstance(perms, PermissionsConfig):
            perms = PermissionsConfig()
        net = (
            perms.network
            if isinstance(perms.network, NetworkPolicyConfig)
            else NetworkPolicyConfig()
        )
        mode = net.mode if net.mode in ("allow", "deny", "allowlist") else "allow"
        allowlist = [str(d).strip().lower() for d in net.allowlist if str(d).strip()]
        snapshot = (mode, allowlist)
        self._network_policy_cache = (perms, snapshot)
        return snapshot

    def to_dict(self, encrypt_api_keys: bool = True) -> dict[str, Any]:
        result: dict[str, Any] = {}
        has_models = bool(self.models)
        for field_info in self.__dataclass_fields__.values():
            if field_info.name in self._SKIP_TO_DICT or (has_models and field_info.name in self._MODEL_FLAT_FIELDS):
                continue
            elif field_info.name == "api_key":
                raw = self.api_key
                if raw and encrypt_api_keys:
                    result["api_key"] = protect_secret(raw)
                else:
                    result["api_key"] = raw or ""
            elif field_info.name == "permissions":
                result["permissions"] = (
                    self.permissions.to_dict()
                    if isinstance(self.permissions, PermissionsConfig)
                    else self.permissions
                )
            else:
                result[field_info.name] = getattr(self, field_info.name)

        # Providers (canonical) + flattened models (derived view for
        # frontend snapshots and single-file exports).
        if self.providers:
            result["providers"] = [
                p.to_dict(encrypt_api_keys=encrypt_api_keys) if isinstance(p, ProviderConfig) else p
                for p in self.providers
            ]
        flat_models = self.models
        if flat_models:
            result["models"] = [m.to_dict(encrypt_api_keys=encrypt_api_keys) if isinstance(m, ModelConfig) else m for m in flat_models]
        if self.agents:
            result["agents"] = [a.to_dict() if isinstance(a, AgentConfig) else a for a in self.agents]
        # ``sub_agents`` is runtime state (hidden built-in role templates plus
        # agents contributed by activated plugins).  Legacy hand-written
        # sub-agents are no longer read from or written to config files.

        # Flatten adapter_configs -> flat adapter_* keys for frontend compatibility
        for adapter_id, fields in self.adapter_configs.items():
            for field_key, field_value in fields.items():
                result[f"adapter_{adapter_id}_{field_key}"] = field_value

        return result

    def save(self, path: str | None = None) -> None:
        """Persist *self* to disk.

        With no *path* (or when *path* is the legacy ``model/config.toml``,
        which is what the ``configure`` handler passes) the configuration is
        split by responsibility across ``<data_dir>/config/*.json`` and each
        file is encrypted and replaced atomically -- so "the model config
        file" no longer receives agents, adapters and UI preferences.

        An explicit *path* that is **not** the legacy path keeps the old
        single-file behaviour, so ``save(custom_path)`` still produces one
        self-contained encrypted config (used by tests and tooling).
        """
        data = {k: v for k, v in self.to_dict().items() if v is not None}
        if path is None or config_store.is_legacy_config_path(path):
            # "models" is the flattened provider view -- derived at read
            # time, never persisted (the provider list is canonical).
            data.pop("models", None)
            config_store.save_config(data)
            return
        import json
        raw = json.dumps(data, ensure_ascii=False, indent=2)
        p = Path(path)
        # The store encrypts the whole file and replaces it atomically.
        write_stored_text(p, raw)
