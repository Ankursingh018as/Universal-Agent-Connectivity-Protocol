"""
UACP Agent — LLM-powered agent with auto-discovery of UACP services.

Usage:
    from uacp import Agent

    agent = Agent(registry="http://localhost:8000", provider="groq")
    answer = await agent.run("What's the weather in Tokyo?")
"""
import json
import os
from typing import Any

import httpx

from uacp.client import UACPClient, RegistryClient
from uacp.tools import discover_tools

# ---------------------------------------------------------------------------
# LLM provider configs
# ---------------------------------------------------------------------------

PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "env_key": "GROQ_API_KEY",
        "default_model": "llama-3.3-70b-versatile",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "env_key": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "env_key": "",
        "default_model": "llama3.1",
    },
    "together": {
        "base_url": "https://api.together.xyz/v1",
        "env_key": "TOGETHER_API_KEY",
        "default_model": "meta-llama/Llama-3-70b-chat-hf",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "env_key": "OPENROUTER_API_KEY",
        "default_model": "meta-llama/llama-3.3-70b-instruct",
    },
}

SYSTEM_PROMPT = """You are a helpful AI assistant connected to the UACP (Universal Agent Connectivity Protocol) network.
You have access to various tools that let you:
- Check weather and temperatures for cities
- Do math calculations and unit conversions
- Search for hotels and flights
- Convert currencies and check exchange rates
- Get tourist attractions and local travel tips
- Search the web and extract content from websites

When the user asks something, use the available tools to get real data.
Always use tools when relevant rather than making up information.
When planning a trip, use multiple tools to gather weather, hotels, attractions, currency, and tips.
After getting tool results, provide a clear, well-organized answer."""


class Agent:
    """LLM-powered UACP agent with auto-discovery."""

    def __init__(
        self,
        registry: str = "http://localhost:8000",
        provider: str = "groq",
        model: str | None = None,
        api_key: str | None = None,
        system_prompt: str | None = None,
        verbose: bool = False,
        max_rounds: int = 10,
        timeout: float = 60.0,
    ) -> None:
        self.registry_url = registry
        self.provider_name = provider
        self.model = model
        self.api_key = api_key
        self.system_prompt = system_prompt or SYSTEM_PROMPT
        self.verbose = verbose
        self.max_rounds = max_rounds
        self.timeout = timeout

        # Resolved at run time
        self._tools: list[dict] = []
        self._skill_map: dict[str, list[dict]] = {}

    async def _resolve_api_key(self) -> str:
        provider = PROVIDERS.get(self.provider_name, {})
        if self.api_key:
            return self.api_key
        env_key = provider.get("env_key", "")
        if env_key:
            key = os.environ.get(env_key, "")
            if key:
                return key
        if self.provider_name == "ollama":
            return ""
        raise ValueError(
            f"API key not set. Pass api_key= or set {provider.get('env_key', '???')} env var."
        )

    async def discover(self) -> list[dict]:
        """Discover available UACP tools from the registry."""
        self._tools, self._skill_map = await discover_tools(self.registry_url)
        if self.verbose:
            names = [t["function"]["name"] for t in self._tools]
            print(f"  [Agent] Discovered {len(self._tools)} tools: {names}")
        return self._tools

    async def execute_tool(self, tool_name: str, arguments: dict[str, Any]) -> str:
        """Execute a UACP tool call and return result as string."""
        if not tool_name.startswith("uacp_"):
            return json.dumps({"error": f"Unknown tool: {tool_name}"})

        skill = tool_name[len("uacp_"):]
        providers = self._skill_map.get(skill, [])
        if not providers:
            return json.dumps({"error": f"No UACP service found for skill '{skill}'"})

        endpoint = providers[0]["endpoint"]
        client = UACPClient(endpoint, timeout=self.timeout)
        try:
            result = await client.task(skill, arguments)
            return json.dumps(result, indent=2)
        except Exception as e:
            return json.dumps({"error": f"Service call failed: {type(e).__name__}: {e}"})

    async def run(self, query: str) -> str:
        """Send a query, let the LLM use UACP tools, return the final answer."""
        provider = PROVIDERS.get(self.provider_name)
        if not provider:
            return f"Unknown provider: {self.provider_name}. Available: {list(PROVIDERS.keys())}"

        api_key = await self._resolve_api_key()
        base_url = provider["base_url"]
        model = self.model or provider["default_model"]

        # Discover tools
        if not self._tools:
            await self.discover()

        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": query},
        ]

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        for round_num in range(self.max_rounds):
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": 0.1,
            }
            if self._tools:
                payload["tools"] = self._tools
                payload["tool_choice"] = "auto"

            if self.verbose:
                print(f"  [Agent] LLM call round {round_num + 1}...")

            async with httpx.AsyncClient(timeout=self.timeout) as http:
                resp = await http.post(
                    f"{base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                )

            if resp.status_code != 200:
                return f"LLM API error ({resp.status_code}): {resp.text[:500]}"

            data = resp.json()
            choice = data["choices"][0]
            message = choice["message"]
            tool_calls = message.get("tool_calls")

            if not tool_calls:
                return message.get("content", "(no response)")

            # Execute tool calls
            messages.append(message)
            for tc in tool_calls:
                fn = tc["function"]
                tool_name = fn["name"]
                try:
                    args = json.loads(fn["arguments"])
                except json.JSONDecodeError:
                    args = {}

                if self.verbose:
                    print(f"  [Agent] Tool call: {tool_name}({json.dumps(args)})")

                result_str = await self.execute_tool(tool_name, args)

                if self.verbose:
                    print(f"  [Agent] Result: {result_str[:200]}")

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result_str,
                })

        return "(max tool rounds reached)"
