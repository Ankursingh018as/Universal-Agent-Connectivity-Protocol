"""
MCP-UACP Bridge — Exposes UACP services as MCP tools.

This MCP server connects to a UACP registry, discovers all available
services, and dynamically generates MCP tools for each UACP skill.
Any MCP-compatible LLM (Claude, GPT, etc.) can then use UACP services
through standard MCP tool calls.

Architecture:
    LLM ←→ MCP Protocol ←→ [This Bridge] ←→ UACP Registry ←→ UACP Services

Run as MCP server (stdio transport — for VS Code / Claude Desktop):
    python mcp_bridge.py

Run as standalone HTTP demo:
    python mcp_bridge.py --http --port 5000
"""
import asyncio
import json
import sys
from typing import Any

import httpx

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

REGISTRY_URL = "http://localhost:8000"  # UACP registry / node server
BRIDGE_ID = "uacp://mcp-bridge.agent.local"

# ---------------------------------------------------------------------------
# UACP helpers
# ---------------------------------------------------------------------------

async def uacp_find(registry_url: str, skill: str) -> list[dict[str, Any]]:
    """Query the UACP registry for nodes that offer a skill."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{registry_url}/uacp/find", params={"skill": skill})
        resp.raise_for_status()
        return resp.json().get("matches", [])


async def uacp_task(endpoint: str, skill: str, input_data: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a task to a UACP node."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{endpoint}/uacp/task",
            json={"task": skill, "input": input_data},
        )
        resp.raise_for_status()
        return resp.json()


async def uacp_registry_nodes(registry_url: str) -> list[dict[str, Any]]:
    """List all nodes in the registry."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{registry_url}/uacp/registry")
        resp.raise_for_status()
        return resp.json().get("nodes", [])


# ---------------------------------------------------------------------------
# MCP tool generation from UACP registry
# ---------------------------------------------------------------------------

"""
Typed skill schemas — used to generate proper MCP tool inputSchemas.
Imported from the SDK when available, otherwise uses a known subset.
"""
try:
    from uacp.tools import SKILL_SCHEMAS as _SDK_SCHEMAS
except ImportError:
    _SDK_SCHEMAS = {}

# Fallback schemas for when the SDK is not installed
_FALLBACK_SCHEMAS: dict[str, dict[str, Any]] = {
    "forecast": {"description": "Get weather forecast for a city", "properties": {"city": {"type": "string", "description": "City name"}}, "required": ["city"]},
    "temperature_lookup": {"description": "Get current temperature for a city", "properties": {"city": {"type": "string", "description": "City name"}}, "required": ["city"]},
    "calculate": {"description": "Perform a math calculation", "properties": {"operation": {"type": "string"}, "a": {"type": "number"}, "b": {"type": "number"}}, "required": ["operation", "a"]},
    "convert_units": {"description": "Convert between units", "properties": {"value": {"type": "number"}, "from_unit": {"type": "string"}, "to_unit": {"type": "string"}}, "required": ["value", "from_unit", "to_unit"]},
    "hotel_search": {"description": "Search for hotels in a city", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    "flight_search": {"description": "Search for flights", "properties": {"destination": {"type": "string"}}, "required": ["destination"]},
    "currency_convert": {"description": "Convert between currencies", "properties": {"amount": {"type": "number"}, "from_currency": {"type": "string"}, "to_currency": {"type": "string"}}, "required": ["amount", "from_currency", "to_currency"]},
    "attractions": {"description": "Get attractions in a city", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    "local_tips": {"description": "Get local tips for a city", "properties": {"city": {"type": "string"}}, "required": ["city"]},
}

SKILL_SCHEMAS = _SDK_SCHEMAS or _FALLBACK_SCHEMAS


async def discover_tools(registry_url: str) -> list[dict[str, Any]]:
    """
    Query the UACP registry and generate an MCP tool definition for each
    unique skill across all registered nodes.
    Uses typed schemas for proper parameter definitions.
    """
    nodes = await uacp_registry_nodes(registry_url)

    skill_map: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        for skill in node.get("skills", []):
            skill_map.setdefault(skill, []).append(node)

    tools = []
    for skill, providers in skill_map.items():
        provider_ids = [p["id"] for p in providers]
        schema = SKILL_SCHEMAS.get(skill, {})

        # Build proper inputSchema from skill schemas
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        description = schema.get(
            "description",
            f"UACP skill '{skill}'",
        )

        tools.append({
            "name": f"uacp_{skill}",
            "description": (
                f"{description} "
                f"(via UACP — providers: {', '.join(provider_ids)})"
            ),
            "inputSchema": {
                "type": "object",
                "properties": properties if properties else {
                    "input": {"type": "object", "description": f"Parameters for '{skill}'"},
                },
                "required": required if properties else [],
            },
            "_uacp_skill": skill,
            "_uacp_providers": providers,
        })

    return tools


async def call_tool(
    registry_url: str, tool_name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """
    Execute an MCP tool call by routing it through UACP.
    Accepts both flat parameters and wrapped {"input": {...}} format.
    """
    if not tool_name.startswith("uacp_"):
        return {"error": f"Unknown tool: {tool_name}"}

    skill = tool_name[len("uacp_"):]

    # Accept both flat params and wrapped {"input": {...}}
    if "input" in arguments and isinstance(arguments["input"], dict) and len(arguments) == 1:
        input_data = arguments["input"]
    else:
        input_data = arguments

    # Discover
    matches = await uacp_find(registry_url, skill)
    if not matches:
        return {"error": f"No UACP service found for skill '{skill}'"}

    node = matches[0]
    endpoint = node["endpoint"]

    result = await uacp_task(endpoint, skill, input_data)
    return result


# ---------------------------------------------------------------------------
# MCP stdio server (JSON-RPC 2.0 over stdin/stdout)
# ---------------------------------------------------------------------------

class MCPBridgeServer:
    """
    Minimal MCP server implementation using stdio transport.
    Handles: initialize, tools/list, tools/call
    """

    def __init__(self, registry_url: str) -> None:
        self.registry_url = registry_url
        self._tools: list[dict[str, Any]] = []

    async def start(self) -> None:
        """Run the MCP server, reading JSON-RPC from stdin."""
        # Pre-discover tools
        self._tools = await discover_tools(self.registry_url)
        _log(f"Discovered {len(self._tools)} UACP tools")

        reader = asyncio.StreamReader()
        protocol = asyncio.StreamReaderProtocol(reader)
        await asyncio.get_event_loop().connect_read_pipe(lambda: protocol, sys.stdin.buffer)

        buf = b""
        while True:
            chunk = await reader.read(4096)
            if not chunk:
                break
            buf += chunk

            # Process complete lines (Content-Length or newline-delimited)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                # Skip Content-Length headers
                if line.lower().startswith(b"content-length"):
                    continue
                try:
                    msg = json.loads(line)
                    response = await self._handle(msg)
                    if response is not None:
                        _send(response)
                except json.JSONDecodeError:
                    continue

    async def _handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method", "")
        req_id = msg.get("id")

        if method == "initialize":
            return _result(req_id, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {"listChanged": True}},
                "serverInfo": {"name": "uacp-mcp-bridge", "version": "1.0"},
            })

        if method == "initialized":
            return None  # notification, no response

        if method == "tools/list":
            # Refresh tools from registry
            self._tools = await discover_tools(self.registry_url)
            tool_defs = [
                {
                    "name": t["name"],
                    "description": t["description"],
                    "inputSchema": t["inputSchema"],
                }
                for t in self._tools
            ]
            return _result(req_id, {"tools": tool_defs})

        if method == "tools/call":
            params = msg.get("params", {})
            tool_name = params.get("name", "")
            arguments = params.get("arguments", {})
            result = await call_tool(self.registry_url, tool_name, arguments)
            return _result(req_id, {
                "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
            })

        # Unsupported method
        if req_id is not None:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return None


def _result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _send(msg: dict[str, Any]) -> None:
    data = json.dumps(msg)
    payload = f"Content-Length: {len(data)}\r\n\r\n{data}"
    sys.stdout.write(payload)
    sys.stdout.flush()


def _log(msg: str) -> None:
    sys.stderr.write(f"[MCP-UACP Bridge] {msg}\n")
    sys.stderr.flush()


# ---------------------------------------------------------------------------
# HTTP demo mode
# ---------------------------------------------------------------------------

async def http_demo(port: int, registry_url: str) -> None:
    """Run the bridge as a simple HTTP server for testing."""
    from fastapi import FastAPI
    import uvicorn

    demo_app = FastAPI(title="MCP-UACP Bridge Demo", version="1.0")

    @demo_app.get("/tools")
    async def list_tools():
        tools = await discover_tools(registry_url)
        return {"tools": [{"name": t["name"], "description": t["description"]} for t in tools]}

    @demo_app.post("/call/{tool_name}")
    async def call(tool_name: str, body: dict[str, Any]):
        return await call_tool(registry_url, tool_name, body)

    config = uvicorn.Config(demo_app, host="127.0.0.1", port=port, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="MCP-UACP Bridge")
    parser.add_argument("--registry", default=REGISTRY_URL, help="UACP registry URL")
    parser.add_argument("--http", action="store_true", help="Run as HTTP demo instead of MCP stdio")
    parser.add_argument("--port", type=int, default=5000, help="HTTP demo port")
    args = parser.parse_args()

    if args.http:
        _log(f"Starting HTTP demo on port {args.port}, registry: {args.registry}")
        asyncio.run(http_demo(args.port, args.registry))
    else:
        _log(f"Starting MCP stdio server, registry: {args.registry}")
        bridge = MCPBridgeServer(args.registry)
        asyncio.run(bridge.start())
