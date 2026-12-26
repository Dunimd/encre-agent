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


from typing import Any
from encre.utils.types import BatchListResponse, BatchObject, BatchRequest, FineTuneEvent, FineTuneHyperparameters, FineTuneJob, FineTuneJobList, ProviderFileContent, RealtimeSession, RealtimeSessionConfig, ResponseObject


class _BaseBackend_Part2:
    async def download_file(self, _file_id: str) -> ProviderFileContent:
        """Download the raw content of an uploaded file.

        Args:
            file_id: Provider-assigned file id.

        Returns:
            A :class:`ProviderFileContent` with the file bytes base64-encoded.
        """
        if not self.supports_files():
            raise NotImplementedError(
                f"{type(self).__name__} does not support file download"
            )
        raise NotImplementedError

    async def create_batch(
        self,
        _requests: list[BatchRequest],
        _endpoint: str = "/v1/chat/completions",
        _completion_window: str = "24h",
        _metadata: dict[str, Any] | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> BatchObject:
        """Create a batch of API requests for asynchronous processing.

        Args:
            requests: The list of requests to execute.  Providers that
                require an input file (OpenAI) will stage the requests to
                an internal file and submit it transparently.
            endpoint: Provider endpoint that the batch should target
                (``/v1/chat/completions``, ``/v1/embeddings``,
                ``/v1/messages``).
            completion_window: Completion deadline window (``"24h"``).
            metadata: Optional provider-side metadata.
            extra_params: Additional provider-specific parameters.

        Returns:
            The newly-created :class:`BatchObject`.
        """
        if not self.supports_batch():
            raise NotImplementedError(
                f"{type(self).__name__} does not support batch processing"
            )
        raise NotImplementedError

    async def retrieve_batch(
        self,
        _batch_id: str,
    ) -> BatchObject:
        """Fetch the current state of a batch.

        Args:
            batch_id: Provider-assigned batch id.

        Returns:
            The current :class:`BatchObject`.
        """
        if not self.supports_batch():
            raise NotImplementedError(
                f"{type(self).__name__} does not support batch processing"
            )
        raise NotImplementedError

    async def list_batches(
        self,
        _limit: int = 20,
        _after: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> BatchListResponse:
        """List the most recent batches.

        Args:
            limit: Maximum number of batches to return.
            after: Cursor for pagination.
            extra_params: Additional provider-specific parameters.

        Returns:
            A :class:`BatchListResponse`.
        """
        if not self.supports_batch():
            raise NotImplementedError(
                f"{type(self).__name__} does not support batch processing"
            )
        raise NotImplementedError

    async def cancel_batch(self, _batch_id: str) -> BatchObject:
        """Cancel an in-flight batch.

        Args:
            batch_id: Provider-assigned batch id.

        Returns:
            The updated :class:`BatchObject` (typically with
            ``status="cancelling"`` or ``"cancelled"``).
        """
        if not self.supports_batch():
            raise NotImplementedError(
                f"{type(self).__name__} does not support batch processing"
            )
        raise NotImplementedError

    async def create_fine_tuning_job(
        self,
        _training_file: str,
        _model: str,
        _hyperparameters: FineTuneHyperparameters | None = None,
        _validation_file: str | None = None,
        _suffix: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> FineTuneJob:
        """Create a supervised fine-tuning job.

        Args:
            training_file: Provider file id of the JSONL training dataset.
            model: Base model to fine-tune (e.g. ``"gpt-4.1-mini-2026-04-01"``).
            hyperparameters: Optional training hyperparameters.
            validation_file: Optional provider file id of the JSONL
                validation dataset.
            suffix: Optional suffix appended to the resulting model name.
            extra_params: Additional provider-specific parameters.

        Returns:
            The newly-created :class:`FineTuneJob`.
        """
        if not self.supports_fine_tuning():
            raise NotImplementedError(
                f"{type(self).__name__} does not support fine-tuning"
            )
        raise NotImplementedError

    async def retrieve_fine_tuning_job(self, _job_id: str) -> FineTuneJob:
        """Fetch a fine-tuning job by id."""
        if not self.supports_fine_tuning():
            raise NotImplementedError(
                f"{type(self).__name__} does not support fine-tuning"
            )
        raise NotImplementedError

    async def list_fine_tuning_jobs(
        self,
        _limit: int = 20,
        _after: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> FineTuneJobList:
        """List the most recent fine-tuning jobs."""
        if not self.supports_fine_tuning():
            raise NotImplementedError(
                f"{type(self).__name__} does not support fine-tuning"
            )
        raise NotImplementedError

    async def list_fine_tuning_events(
        self,
        _job_id: str,
        _limit: int = 20,
        _after: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> list[FineTuneEvent]:
        """List the event log of a fine-tuning job."""
        if not self.supports_fine_tuning():
            raise NotImplementedError(
                f"{type(self).__name__} does not support fine-tuning"
            )
        raise NotImplementedError

    async def cancel_fine_tuning_job(self, _job_id: str) -> FineTuneJob:
        """Cancel an in-flight fine-tuning job."""
        if not self.supports_fine_tuning():
            raise NotImplementedError(
                f"{type(self).__name__} does not support fine-tuning"
            )
        raise NotImplementedError

    async def create_realtime_session(
        self,
        _config: RealtimeSessionConfig | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> RealtimeSession:
        """Open a Realtime (WebSocket) session with the provider.

        Args:
            config: Session configuration (model, voice, modalities, tools).
            extra_params: Additional provider-specific parameters.

        Returns:
            A :class:`RealtimeSession` holding the live ``transport``.
        """
        if not self.supports_realtime():
            raise NotImplementedError(
                f"{type(self).__name__} does not support realtime sessions"
            )
        raise NotImplementedError

    async def close_realtime_session(self, _session: RealtimeSession) -> None:
        """Close a previously-opened Realtime session."""
        if not self.supports_realtime():
            raise NotImplementedError(
                f"{type(self).__name__} does not support realtime sessions"
            )
        raise NotImplementedError

    async def create_response(
        self,
        _input: str | list[dict[str, Any]],
        _model: str | None = None,
        _instructions: str | None = None,
        _tools: list[dict[str, Any]] | None = None,
        _tool_choice: str = "auto",
        _temperature: float = 0.0,
        _max_output_tokens: int | None = None,
        _stream: bool = False,
        _background: bool = False,
        _previous_response_id: str | None = None,
        _extra_params: dict[str, Any] | None = None,
    ) -> ResponseObject:
        """Call the OpenAI Responses API (unified chat + tools endpoint).

        Args:
            input: Either a single user message string or a list of input
                items in Responses API format.
            model: Optional model override.
            instructions: Optional system instructions.
            tools: Optional tool definitions.
            tool_choice: Tool selection strategy.
            temperature: Sampling temperature.
            max_output_tokens: Optional cap on generated tokens.
            stream: Whether to stream incremental events.
            background: Whether to run the request in the background.
            previous_response_id: Optional id of the prior response in the
                same logical conversation.
            extra_params: Additional provider-specific parameters.

        Returns:
            A :class:`ResponseObject` representing the response.
        """
        if not self.supports_responses_api():
            raise NotImplementedError(
                f"{type(self).__name__} does not implement the Responses API"
            )
        raise NotImplementedError

    async def retrieve_response(self, _response_id: str) -> ResponseObject:
        """Fetch a previously-created response by id."""
        if not self.supports_responses_api():
            raise NotImplementedError(
                f"{type(self).__name__} does not implement the Responses API"
            )
        raise NotImplementedError

    async def delete_response(self, _response_id: str) -> bool:
        """Delete a previously-created response by id."""
        if not self.supports_responses_api():
            raise NotImplementedError(
                f"{type(self).__name__} does not implement the Responses API"
            )
        raise NotImplementedError
