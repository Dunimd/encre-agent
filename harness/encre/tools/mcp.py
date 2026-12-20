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

"""MCP (Model Context Protocol) client implementation.

Implements the standard JSON-RPC 2.0 based MCP protocol with support for:
- Two transport modes: stdio (subprocess) and HTTP (streamable HTTP with SSE)
- Full MCP lifecycle: initialize -> initialized -> tools/list -> tools/call
- Tool schema discovery and caching
- MCP resources (resources/list, resources/read)
- MCP prompts (prompts/list, prompts/get)
- Proper JSON-RPC 2.0 error codes
"""


import logging
from typing import Any

from encre.tools._mcp_transport import (
    CLIENT_NAME,
    CLIENT_VERSION,
    HttpTransport,  # noqa: F401  (re-exported for mcp_manager)
    MCPError,
    MCPProtocolError,
    MCPTransport,
    MCPTransportError,  # noqa: F401  (re-exported for mcp_manager)
    StdioTransport,  # noqa: F401  (re-exported for mcp_manager)
    _strip_surrounding_quotes,  # noqa: F401  (re-exported for callers)
)

logger = logging.getLogger("encre.tools.mcp")

# ──────────────────────────────────────────────────────────────────────
# JSON-RPC 2.0 constants
# ──────────────────────────────────────────────────────────────────────

JSONRPC_VERSION = "2.0"
MCP_PROTOCOL_VERSION = "2024-11-05"

# Standard JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# MCP-specific error codes (reserved range -32000 to -32099)
SERVER_NOT_INITIALIZED = -32002

JSONRPC_ERROR_MESSAGES: dict[int, str] = {
    PARSE_ERROR: "Parse error",
    INVALID_REQUEST: "Invalid Request",
    METHOD_NOT_FOUND: "Method not found",
    INVALID_PARAMS: "Invalid params",
    INTERNAL_ERROR: "Internal error",
    SERVER_NOT_INITIALIZED: "Server not initialized",
}


# ──────────────────────────────────────────────────────────────────────
# JSON-RPC 2.0 message helpers
# ──────────────────────────────────────────────────────────────────────

def _make_request(method: str, params: dict[str, Any] | None = None,
                  request_id: int | str = 0) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 request object."""
    msg: dict[str, Any] = {
        "jsonrpc": JSONRPC_VERSION,
        "id": request_id,
        "method": method,
    }
    if params is not None:
        msg["params"] = params
    return msg


def _make_notification(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 notification (no id field)."""
    msg: dict[str, Any] = {
        "jsonrpc": JSONRPC_VERSION,
        "method": method,
    }
    if params is not None:
        msg["params"] = params
    return msg


def _is_valid_message(msg: dict[str, Any]) -> bool:
    """Check if a dict is a valid JSON-RPC 2.0 message."""
    return (
        isinstance(msg, dict)
        and msg.get("jsonrpc") == JSONRPC_VERSION
        and "method" in msg
    )


def _is_error_response(msg: dict[str, Any]) -> bool:
    """Check if a JSON-RPC message is an error response."""
    return "error" in msg and "id" in msg


def _is_success_response(msg: dict[str, Any]) -> bool:
    """Check if a JSON-RPC message is a success response."""
    return "result" in msg and "id" in msg


def _extract_error(msg: dict[str, Any]) -> tuple[int, str]:
    """Extract error code and message from a JSON-RPC error response."""
    error = msg.get("error", {})
    code = error.get("code", INTERNAL_ERROR)
    message = error.get("message", JSONRPC_ERROR_MESSAGES.get(code, "Unknown error"))
    return code, message


# ──────────────────────────────────────────────────────────────────────
# Transport layer
# ──────────────────────────────────────────────────────────────────────




class MCPClient:
    """Low-level MCP client implementing the JSON-RPC 2.0 protocol.

    Handles:
    - Session lifecycle (initialize -> initialized)
    - Tool discovery (tools/list)
    - Tool execution (tools/call)
    - Resource access (resources/list, resources/read)
    - Prompt access (prompts/list, prompts/get)
    - Error propagation with proper JSON-RPC codes

    Typical usage::

        transport = StdioTransport("npx -y @anthropic/mcp-server-filesystem /tmp")
        async with MCPClient(transport) as client:
            tools = await client.list_tools()
            result = await client.call_tool("read_file", {"path": "/tmp/foo.txt"})
    """

    def __init__(self, transport: MCPTransport) -> None:
        """Initialize the MCP client with a transport layer.

        Args:
            transport: The transport implementation (stdio or HTTP).
        """
        self._transport = transport
        self._initialized = False
        self._server_info: dict[str, Any] = {}
        self._server_capabilities: dict[str, Any] = {}
        self._tools_cache: dict[str, dict[str, Any]] | None = None
        self._tools_list: list[dict[str, Any]] | None = None

    # ------------------------------------------------------------------
    # Async context manager
    # ------------------------------------------------------------------

    async def __aenter__(self) -> MCPClient:
        """Enter async context: initialize the MCP connection."""
        await self.initialize()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Exit async context: close the MCP connection."""
        await self.close()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def initialize(self) -> dict[str, Any]:
        """Perform the MCP initialize handshake.

        1. Connect the transport.
        2. Send ``initialize`` request.
        3. Send ``notifications/initialized`` notification.

        Returns:
            The ``initialize`` response result dict containing server info
            and capabilities.
        """
        if self._initialized:
            return self._server_info

        # Connect transport
        await self._transport.connect()

        # Send initialize request
        init_params = {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {},
                "resources": {},
                "prompts": {},
            },
            "clientInfo": {
                "name": CLIENT_NAME,
                "version": CLIENT_VERSION,
            },
        }

        logger.info("Sending MCP initialize request (protocol=%s)", MCP_PROTOCOL_VERSION)
        response = await self._send_request("initialize", init_params)

        result = response.get("result", {})
        self._server_info = result
        self._server_capabilities = result.get("capabilities", {})
        self._initialized = True

        logger.info(
            "MCP initialized: server=%s v%s, capabilities=%s",
            result.get("serverInfo", {}).get("name", "unknown"),
            result.get("protocolVersion", "unknown"),
            list(self._server_capabilities.keys()),
        )

        # Send initialized notification
        await self._send_notification("notifications/initialized")

        return result

    async def close(self) -> None:
        """Disconnect the transport and release resources."""
        if self._transport.is_connected:
            await self._transport.disconnect()
        self._initialized = False
        self._tools_cache = None
        self._tools_list = None

    # ------------------------------------------------------------------
    # Tool operations
    # ------------------------------------------------------------------

    async def list_tools(self) -> list[dict[str, Any]]:
        """Discover available tools from the MCP server.

        Calls ``tools/list`` and caches the result.  Subsequent calls
        return the cached value.  Use ``invalidate_cache()`` to force
        a re-fetch.

        Returns:
            A list of tool schema dicts, each with ``name``, ``description``,
            and ``inputSchema`` keys.
        """
        self._ensure_initialized()

        if self._tools_list is not None:
            return self._tools_list

        response = await self._send_request("tools/list")
        tools: list[dict[str, Any]] = response.get("result", {}).get("tools", [])

        self._tools_list = tools
        self._tools_cache = {t["name"]: t for t in tools}
        logger.info("Discovered %d tools from MCP server", len(tools))
        return tools

    async def get_tool_schema(self, name: str) -> dict[str, Any] | None:
        """Get the schema for a specific tool by name."""
        if self._tools_cache is None:
            await self.list_tools()
        return self._tools_cache.get(name) if self._tools_cache else None

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Call a tool on the MCP server.

        Args:
            name: The tool name.
            arguments: Tool arguments dict.

        Returns:
            The tool result content as a list of content item dicts.
            Each item has a ``type`` key (``"text"``, ``"image"``, ``"resource"``)
            and corresponding content fields.
        """
        self._ensure_initialized()

        params: dict[str, Any] = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments

        logger.debug("Calling MCP tool: %s", name)
        response = await self._send_request("tools/call", params)

        result = response.get("result", {})
        content: list[dict[str, Any]] = result.get("content", [])

        # Check for isError flag
        if result.get("isError"):
            text_parts = [
                item.get("text", "")
                for item in content
                if item.get("type") == "text"
            ]
            error_text = "\n".join(text_parts)
            raise MCPError(f"MCP tool '{name}' returned an error: {error_text}")

        return content

    def invalidate_cache(self) -> None:
        """Clear cached tool schemas so the next ``list_tools()`` call
        re-fetches from the server."""
        self._tools_cache = None
        self._tools_list = None

    # ------------------------------------------------------------------
    # Resource operations
    # ------------------------------------------------------------------

    async def list_resources(self) -> list[dict[str, Any]]:
        """List available resources from the MCP server.

        Returns:
            A list of resource descriptors.
        """
        self._ensure_initialized()
        response = await self._send_request("resources/list")
        return response.get("result", {}).get("resources", [])

    async def read_resource(self, uri: str) -> dict[str, Any]:
        """Read a resource from the MCP server.

        Args:
            uri: The resource URI to read.

        Returns:
            The resource content dict.
        """
        self._ensure_initialized()
        response = await self._send_request("resources/read", {"uri": uri})
        return response.get("result", {})

    # ------------------------------------------------------------------
    # Prompt operations
    # ------------------------------------------------------------------

    async def list_prompts(self) -> list[dict[str, Any]]:
        """List available prompts from the MCP server.

        Returns:
            A list of prompt descriptors.
        """
        self._ensure_initialized()
        response = await self._send_request("prompts/list")
        return response.get("result", {}).get("prompts", [])

    async def get_prompt(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Retrieve a prompt from the MCP server.

        Args:
            name: The prompt name.
            arguments: Optional arguments for the prompt template.

        Returns:
            The prompt result dict containing ``messages`` and optional
            ``description``.
        """
        self._ensure_initialized()
        params: dict[str, Any] = {"name": name}
        if arguments:
            params["arguments"] = arguments
        response = await self._send_request("prompts/get", params)
        return response.get("result", {})

    # ------------------------------------------------------------------
    # Generic request helpers
    # ------------------------------------------------------------------

    async def _send_request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send a JSON-RPC request and return the parsed response.

        Raises:
            MCPProtocolError: If the server returned a JSON-RPC error.
        """
        message = _make_request(method, params)
        response = await self._transport.send_message(message)

        if _is_error_response(response):
            code, msg = _extract_error(response)
            raise MCPProtocolError(code, msg, response.get("error", {}).get("data"))

        return response

    async def _send_notification(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Send a JSON-RPC notification."""
        message = _make_notification(method, params)
        await self._transport.send_notification(message)

    def _ensure_initialized(self) -> None:
        """Raise if the client has not been initialized."""
        if not self._initialized:
            raise MCPError(
                "MCP client not initialized. Call initialize() first or use as async context manager."
            )

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def server_info(self) -> dict[str, Any]:
        """Information about the connected MCP server."""
        return self._server_info

    @property
    def server_capabilities(self) -> dict[str, Any]:
        """Capabilities advertised by the MCP server."""
        return self._server_capabilities

    @property
    def is_initialized(self) -> bool:
        """Is initialized."""
        return self._initialized

