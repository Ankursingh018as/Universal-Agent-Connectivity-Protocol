"""
UACP LangChain Integration — Use UACP services as LangChain tools.

Usage:
    from uacp.langchain import load_tools

    # Load all UACP skills as LangChain tools
    tools = await load_tools(registry_url="http://localhost:8000")

    # Use with any LangChain agent
    from langchain.agents import AgentExecutor, create_openai_tools_agent
    agent = create_openai_tools_agent(llm, tools, prompt)

Or create individual tools:
    from uacp.langchain import UACPTool

    weather_tool = UACPTool(
        skill="forecast",
        endpoint="http://localhost:8001",
        description="Get weather for a city",
    )
    result = await weather_tool.ainvoke({"city": "Tokyo"})
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Type

from uacp.client import UACPClient, RegistryClient
from uacp.tools import SKILL_SCHEMAS

# Try to import LangChain — graceful fallback if not installed
try:
    from langchain_core.tools import BaseTool
    from pydantic import BaseModel, Field, create_model

    _HAS_LANGCHAIN = True
except ImportError:
    _HAS_LANGCHAIN = False


def _ensure_langchain() -> None:
    if not _HAS_LANGCHAIN:
        raise ImportError(
            "LangChain is required for UACP LangChain integration. "
            "Install with: pip install uacp[langchain]"
        )


# Type mapping from JSON Schema to Python types
_TYPE_MAP = {
    "string": str,
    "number": float,
    "integer": int,
    "boolean": bool,
    "object": dict,
    "array": list,
}


def _build_input_model(skill: str) -> Type[BaseModel] | None:
    """Build a Pydantic model from skill schema for LangChain input validation."""
    _ensure_langchain()
    schema = SKILL_SCHEMAS.get(skill)
    if not schema:
        return None

    properties = schema.get("properties", {})
    required = set(schema.get("required", []))
    if not properties:
        return None

    fields = {}
    for name, prop in properties.items():
        py_type = _TYPE_MAP.get(prop.get("type", "string"), str)
        desc = prop.get("description", "")
        if name in required:
            fields[name] = (py_type, Field(description=desc))
        else:
            fields[name] = (py_type | None, Field(default=None, description=desc))

    model_name = f"UACP_{skill}_Input"
    return create_model(model_name, **fields)


if _HAS_LANGCHAIN:

    class UACPTool(BaseTool):
        """A LangChain tool that wraps a single UACP skill."""

        name: str = ""
        description: str = ""
        skill: str = ""
        endpoint: str = ""
        timeout: float = 45.0

        def __init__(
            self,
            skill: str,
            endpoint: str,
            description: str | None = None,
            timeout: float = 45.0,
            **kwargs: Any,
        ) -> None:
            schema = SKILL_SCHEMAS.get(skill, {})
            desc = description or schema.get("description", f"UACP skill: {skill}")
            tool_name = f"uacp_{skill}"

            # Build args schema
            args_schema = _build_input_model(skill)

            super().__init__(
                name=tool_name,
                description=desc,
                skill=skill,
                endpoint=endpoint,
                timeout=timeout,
                args_schema=args_schema,
                **kwargs,
            )

        def _run(self, **kwargs: Any) -> str:
            """Synchronous fallback — runs async version in event loop."""
            return asyncio.get_event_loop().run_until_complete(self._arun(**kwargs))

        async def _arun(self, **kwargs: Any) -> str:
            """Execute the UACP skill and return result as string."""
            client = UACPClient(self.endpoint, timeout=self.timeout)
            try:
                result = await client.task(self.skill, kwargs)
                return json.dumps(result, indent=2)
            except Exception as e:
                return json.dumps({"error": f"{type(e).__name__}: {e}"})

else:
    # Stub for when LangChain is not installed
    class UACPTool:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            _ensure_langchain()


async def load_tools(
    registry_url: str = "http://localhost:8000",
    timeout: float = 45.0,
) -> list:
    """
    Discover all UACP services and return a list of LangChain tools.

    Usage:
        tools = await load_tools("http://localhost:8000")
        # tools is a list of LangChain BaseTool instances

    Each tool's name is ``uacp_<skill>`` and accepts the skill's parameters
    directly as keyword arguments.
    """
    _ensure_langchain()

    registry = RegistryClient(registry_url)
    nodes = await registry.list_nodes()

    # Collect unique skills → first provider endpoint
    skill_endpoints: dict[str, str] = {}
    for node in nodes:
        endpoint = node.get("endpoint", "")
        for skill in node.get("skills", []):
            if skill not in skill_endpoints:
                skill_endpoints[skill] = endpoint

    tools = []
    for skill, endpoint in skill_endpoints.items():
        tools.append(UACPTool(skill=skill, endpoint=endpoint, timeout=timeout))

    return tools
