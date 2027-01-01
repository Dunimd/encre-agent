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

from __future__ import annotations

from types import SimpleNamespace

import pytest

from encre.config import EncreConfig
from encre.contracts.delegation import (
    DelegationKind,
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.delegation import delegate
from encre.sdk import EncreSDK
from encre.session import EncreSession


@pytest.mark.asyncio
async def test_sdk_submit_delegation_reaches_provider_seam() -> None:
    sdk = EncreSDK(EncreSession(EncreConfig()), register_builtins=False)
    seen: list[DelegationRequest] = []

    class _Provider:
        async def run(self, request: DelegationRequest) -> DelegationResult:
            seen.append(request)
            return DelegationResult(
                status=DelegationStatus.COMPLETED,
                content=f"provider:{request.prompt}",
            )

    sdk.loop.delegation.register_provider("embed", _Provider())
    result = await sdk.submit_delegation(
        DelegationRequest(
            prompt="hello",
            kind=DelegationKind.PROVIDER,
            provider="embed",
            provider_options={"k": "v"},
        )
    )
    assert result.status is DelegationStatus.COMPLETED
    assert result.content == "provider:hello"
    assert len(seen) == 1
    assert seen[0].provider_options == {"k": "v"}
    with pytest.raises(TypeError):
        await sdk.submit_delegation("not-a-request")  # type: ignore[arg-type]
    await sdk.aclose()


@pytest.mark.asyncio
async def test_module_delegate_builds_request_for_submit_delegation() -> None:
    sdk = EncreSDK(EncreSession(EncreConfig()), register_builtins=False)
    seen: list[DelegationRequest] = []

    class _Provider:
        async def run(self, request: DelegationRequest) -> DelegationResult:
            seen.append(request)
            return DelegationResult(
                status=DelegationStatus.COMPLETED,
                content=f"mapped:{request.prompt}",
            )

    sdk.loop.delegation.register_provider("embed", _Provider())
    agent = SimpleNamespace(loop=sdk.loop)
    result = await delegate(
        agent,
        "hello",
        kind=DelegationKind.PROVIDER,
        provider="embed",
        provider_options={"k": "v"},
    )
    assert result["content"] == "mapped:hello"
    assert len(seen) == 1
    assert seen[0].provider_options == {"k": "v"}
    assert not hasattr(sdk.loop, "delegate")
    await sdk.aclose()
