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

"""Tests for the canonical logging pipeline and protocol error/notification frames."""

import json
import logging
import re

import pytest

from encre.logging_config import (
    canonical_logger_name,
    get_logger,
    log_context,
    setup_logging,
)


@pytest.fixture(autouse=True)
def _reset_logging(tmp_path):
    setup_logging(level="DEBUG", console=False, log_file=str(tmp_path / "encre.log"))
    yield
    setup_logging(level="INFO", console=False)


def _read_log(tmp_path) -> str:
    return (tmp_path / "encre.log").read_text(encoding="utf-8")


class TestCanonicalLogging:
    def test_canonical_logger_name(self):
        assert canonical_logger_name("") == "encre"
        assert canonical_logger_name("encre.tools") == "encre.tools"
        assert canonical_logger_name("encre_agent.server") == "encre_agent.server"
        assert canonical_logger_name("third_party.foo") == "third_party.foo"
        assert canonical_logger_name("ea_connector_x.adapter") == "encre.plugin.ea_connector_x.adapter"

    def test_text_record_has_canonical_fields(self, tmp_path):
        logger = get_logger("encre_agent.test")
        logger.info("session completed", session_id="abc123", duration_ms=842)
        line = _read_log(tmp_path).strip().splitlines()[-1]
        assert re.match(
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2} \| INFO     \| encre_agent\.test \| test_logging_config\.py:\d+ \| session completed \| ",
            line,
        ), line
        assert "session_id=abc123" in line
        assert "duration_ms=842" in line

    def test_log_context_adds_structured_fields(self, tmp_path):
        logger = get_logger("encre_agent.ctx")
        with log_context(session_id="s1", request_id="r1"):
            logger.warning("operation failed: %s", "boom")
        line = _read_log(tmp_path).strip().splitlines()[-1]
        assert "WARNING" in line
        assert "encre_agent.ctx" in line
        assert "operation failed: boom" in line
        assert "session_id=s1" in line
        assert "request_id=r1" in line

    def test_stdlib_logging_is_intercepted(self, tmp_path):
        logging.getLogger("encre_agent.legacy").info("stdlib message")
        logging.getLogger("third_party.demo").warning("third party message")
        content = _read_log(tmp_path)
        assert "encre_agent.legacy" in content
        assert "stdlib message" in content
        assert "third_party.demo" in content
        assert "third party message" in content

    def test_json_format(self, tmp_path):
        setup_logging(
            level="DEBUG",
            json_format=True,
            console=False,
            log_file=str(tmp_path / "encre.log"),
        )
        get_logger("encre_agent.json").info("json line", request_id="r9")
        payload = json.loads(_read_log(tmp_path).strip().splitlines()[-1])
        assert payload["level"] == "INFO"
        assert payload["logger"] == "encre_agent.json"
        assert payload["message"] == "json line"
        assert payload["extra"] == {"request_id": "r9"}
        assert payload["ts"].endswith(("Z", "+00:00")) or re.search(r"[+-]\d{2}:\d{2}$", payload["ts"])


class TestProtocolFrames:
    def test_error_frame_defaults_to_request_scope(self):
        from encre_agent.server import protocol

        frame = json.loads(protocol.serialize_server_message("error", message="x", code="bad"))
        assert frame["scope"] == "request"

    def test_encode_error_and_notification_payloads(self, monkeypatch):
        from encre_agent.server import protocol

        captured = []
        monkeypatch.setattr(
            protocol,
            "encode_server_message",
            lambda msg_type, **kwargs: captured.append((msg_type, kwargs)) or "ok",
        )
        protocol.encode_error(
            "Internal error (request_id=abc)",
            "handler_error",
            scope="internal",
            request_id="abc",
            session_id="s1",
            operation="run",
        )
        protocol.encode_notification(
            level="warning",
            title="Job done",
            message="Task finished",
            source="automation",
            session_id="s1",
        )
        protocol.encode_notification(level="bogus", title="t", message="m", source="s")

        assert captured[0][0] == "error"
        assert captured[0][1]["scope"] == "internal"
        assert captured[0][1]["request_id"] == "abc"
        assert captured[0][1]["operation"] == "run"

        assert captured[1][0] == "notification"
        assert captured[1][1]["level"] == "warning"
        assert captured[1][1]["title"] == "Job done"
        assert captured[1][1]["source"] == "automation"

        assert captured[2][1]["level"] == "info"
