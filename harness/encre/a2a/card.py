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

__doc__ = """A2A ``AgentCard`` model and builder."""


from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .models import A2A_PROTOCOL_VERSION, AgentCapabilities, AgentSkill


@dataclass
class AgentCard:
    """Standard A2A Agent Card served at ``/.well-known/agent-card.json``."""

    name: str
    description: str = ""
    url: str = ""
    version: str = "1.0.0"
    capabilities: AgentCapabilities | dict[str, Any] = field(
        default_factory=AgentCapabilities
    )
    skills: list[AgentSkill | dict[str, Any]] = field(default_factory=list)
    defaultInputModes: list[str] = field(default_factory=lambda: ["text/plain"])
    defaultOutputModes: list[str] = field(default_factory=lambda: ["text/plain"])
    protocolVersion: str = A2A_PROTOCOL_VERSION
    preferredTransport: str = "JSONRPC"
    provider: dict[str, Any] | None = None
    documentationUrl: str | None = None
    iconUrl: str | None = None
    securitySchemes: dict[str, Any] | None = None
    security: list[dict[str, list[str]]] | None = None
    supportsAuthenticatedExtendedCard: bool = False
    additionalInterfaces: list[dict[str, Any]] | None = None

    def __post_init__(self) -> None:
        if isinstance(self.capabilities, dict):
            self.capabilities = AgentCapabilities.from_dict(self.capabilities)
        self.skills = [
            AgentSkill.from_dict(s) if isinstance(s, dict) else s for s in self.skills
        ]

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "url": self.url,
            "version": self.version,
            "capabilities": (
                self.capabilities.to_dict()
                if isinstance(self.capabilities, AgentCapabilities)
                else dict(self.capabilities)
            ),
            "skills": [
                s.to_dict() if isinstance(s, AgentSkill) else dict(s) for s in self.skills
            ],
            "defaultInputModes": list(self.defaultInputModes),
            "defaultOutputModes": list(self.defaultOutputModes),
            "protocolVersion": self.protocolVersion,
            "preferredTransport": self.preferredTransport,
        }
        if self.provider is not None:
            out["provider"] = self.provider
        if self.documentationUrl is not None:
            out["documentationUrl"] = self.documentationUrl
        if self.iconUrl is not None:
            out["iconUrl"] = self.iconUrl
        if self.securitySchemes:
            out["securitySchemes"] = dict(self.securitySchemes)
        if self.security:
            out["security"] = list(self.security)
        if self.supportsAuthenticatedExtendedCard:
            out["supportsAuthenticatedExtendedCard"] = True
        if self.additionalInterfaces:
            out["additionalInterfaces"] = list(self.additionalInterfaces)
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentCard:
        skills = data.get("skills") or []
        return cls(
            name=str(data.get("name", "")),
            description=str(data.get("description", "") or ""),
            url=str(data.get("url", "") or ""),
            version=str(data.get("version", "1.0.0") or "1.0.0"),
            capabilities=data.get("capabilities") or AgentCapabilities(),
            skills=list(skills),
            defaultInputModes=list(data.get("defaultInputModes") or ["text/plain"]),
            defaultOutputModes=list(data.get("defaultOutputModes") or ["text/plain"]),
            protocolVersion=str(
                data.get("protocolVersion") or A2A_PROTOCOL_VERSION
            ),
            preferredTransport=str(data.get("preferredTransport", "JSONRPC") or "JSONRPC"),
            provider=data.get("provider"),
            documentationUrl=data.get("documentationUrl"),
            iconUrl=data.get("iconUrl"),
            securitySchemes=data.get("securitySchemes"),
            security=data.get("security"),
            supportsAuthenticatedExtendedCard=bool(data.get("supportsAuthenticatedExtendedCard", False)),
            additionalInterfaces=data.get("additionalInterfaces"),
        )


def create_agent_card(
    name: str,
    description: str = "",
    url: str = "",
    *,
    version: str = "1.0.0",
    skills: Iterable[AgentSkill | dict[str, Any]] | None = None,
    capabilities: AgentCapabilities | dict[str, Any] | None = None,
    default_input_modes: Iterable[str] | None = None,
    default_output_modes: Iterable[str] | None = None,
    protocol_version: str = A2A_PROTOCOL_VERSION,
    preferred_transport: str = "JSONRPC",
    icon_url: str | None = None,
    security_schemes: dict[str, Any] | None = None,
    security: list[dict[str, list[str]]] | None = None,
    supports_authenticated_extended_card: bool = False,
    additional_interfaces: list[dict[str, Any]] | None = None,
) -> AgentCard:
    """Build an :class:`AgentCard` with sensible A2A defaults."""
    resolved_skills: list[AgentSkill | dict[str, Any]]
    if skills is None:
        resolved_skills = [
            AgentSkill(
                id="chat",
                name=name,
                description=description or f"{name} assistant",
                tags=["general"],
            )
        ]
    else:
        resolved_skills = list(skills)
    return AgentCard(
        name=name,
        description=description,
        url=url,
        version=version,
        capabilities=(
            capabilities
            if capabilities is not None
            else AgentCapabilities(streaming=True, pushNotifications=True, stateTransitionHistory=True)
        ),
        skills=resolved_skills,
        defaultInputModes=list(default_input_modes or ["text/plain"]),
        defaultOutputModes=list(default_output_modes or ["text/plain"]),
        protocolVersion=protocol_version,
        preferredTransport=preferred_transport,
        iconUrl=icon_url,
        securitySchemes=security_schemes,
        security=security,
        supportsAuthenticatedExtendedCard=supports_authenticated_extended_card,
        additionalInterfaces=additional_interfaces,
    )


__all__ = ["AgentCard", "create_agent_card"]
