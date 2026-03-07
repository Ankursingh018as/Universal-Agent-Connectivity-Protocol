"""
UACP Python SDK — Universal Agent Connectivity Protocol.

Core classes:
    UACPClient     — Talk to a single UACP node (meta, task, verify)
    RegistryClient — Talk to a UACP registry (register, find, list)
    Agent          — LLM-powered agent with auto-discovery

Integrations:
    uacp.tools     — OpenAI function/tool converters
    uacp.langchain — LangChain BaseTool wrappers
"""

from uacp.client import UACPClient, RegistryClient
from uacp.agent import Agent
from uacp.tools import discover_tools, skill_to_openai_tool, SKILL_SCHEMAS

__version__ = "0.4.0"
__all__ = [
    "UACPClient",
    "RegistryClient",
    "Agent",
    "discover_tools",
    "skill_to_openai_tool",
    "SKILL_SCHEMAS",
]
