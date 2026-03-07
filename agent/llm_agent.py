"""
UACP LLM Agent — Connects real LLMs (Groq, OpenAI, Ollama, etc.) to UACP services.

This agent:
  1. Discovers all UACP skills from the registry
  2. Converts them into LLM tool/function definitions
  3. Sends user queries to the LLM with available tools
  4. Executes tool calls by dispatching UACP tasks
  5. Returns the LLM's final answer

Supports any OpenAI-compatible API endpoint:
  - Groq Cloud    (GROQ_API_KEY)
  - OpenAI        (OPENAI_API_KEY)
  - Ollama        (local, no key)
  - Together AI   (TOGETHER_API_KEY)
  - Any OpenAI-compatible endpoint

Usage:
    # Set your API key
    set GROQ_API_KEY=gsk_xxxx

    # Interactive mode (Groq)
    python llm_agent.py --provider groq

    # Single query
    python llm_agent.py --provider groq --query "What's the weather in Tokyo?"

    # With OpenAI
    python llm_agent.py --provider openai --query "Calculate 42 * 17"

    # With local Ollama
    python llm_agent.py --provider ollama --query "Search the web for UACP protocol"
"""
import asyncio
import json
import os
import sys
from typing import Any

import httpx

# Add parent dirs for imports
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

from uacp_client import RegistryClient, UACPClient

# ---------------------------------------------------------------------------
# Provider configurations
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

# ---------------------------------------------------------------------------
# UACP → LLM tool conversion
# ---------------------------------------------------------------------------

# Skill → tool schema definitions
# Each entry maps a skill name to its OpenAI function schema properties.
SKILL_SCHEMAS: dict[str, dict[str, Any]] = {
    "echo": {
        "description": "Echo back the input message",
        "properties": {"message": {"type": "string", "description": "Message to echo"}},
        "required": ["message"],
    },
    "ping": {
        "description": "Ping the service and get a pong response",
        "properties": {},
        "required": [],
    },
    "info": {
        "description": "Get service information",
        "properties": {},
        "required": [],
    },
    "forecast": {
        "description": "Get weather forecast for a city",
        "properties": {"city": {"type": "string", "description": "City name (e.g. Tokyo, London, Paris)"}},
        "required": ["city"],
    },
    "temperature_lookup": {
        "description": "Get current temperature for a city",
        "properties": {"city": {"type": "string", "description": "City name"}},
        "required": ["city"],
    },
    "calculate": {
        "description": "Perform a math calculation",
        "properties": {
            "operation": {"type": "string", "description": "Math operation: +, -, *, /, **, sqrt"},
            "a": {"type": "number", "description": "First operand"},
            "b": {"type": "number", "description": "Second operand (not needed for sqrt)"},
        },
        "required": ["operation", "a"],
    },
    "convert_units": {
        "description": "Convert between units. Supported: celsius/fahrenheit, km/miles, kg/lbs, meters/feet",
        "properties": {
            "value": {"type": "number", "description": "Value to convert"},
            "from_unit": {"type": "string", "description": "Source unit"},
            "to_unit": {"type": "string", "description": "Target unit"},
        },
        "required": ["value", "from_unit", "to_unit"],
    },
    # -- Travel (Phase 4) --
    "hotel_search": {
        "description": "Search for hotels in a city. Returns name, rating, price, area.",
        "properties": {
            "city": {"type": "string", "description": "City name (e.g. Tokyo, London, Paris)"},
            "max_price": {"type": "number", "description": "Maximum price per night in USD (optional)"},
            "min_rating": {"type": "number", "description": "Minimum rating 0-5 (optional)"},
        },
        "required": ["city"],
    },
    "flight_search": {
        "description": "Search for flights to a destination. Returns airline, times, prices.",
        "properties": {
            "destination": {"type": "string", "description": "Destination city"},
            "max_price": {"type": "number", "description": "Maximum ticket price in USD (optional)"},
            "class": {"type": "string", "description": "Flight class: Economy or Business (optional)"},
        },
        "required": ["destination"],
    },
    # -- Currency (Phase 4) --
    "currency_convert": {
        "description": "Convert an amount between currencies (e.g. USD to JPY, EUR to INR)",
        "properties": {
            "amount": {"type": "number", "description": "Amount to convert"},
            "from_currency": {"type": "string", "description": "Source currency code (e.g. USD, EUR, JPY)"},
            "to_currency": {"type": "string", "description": "Target currency code"},
        },
        "required": ["amount", "from_currency", "to_currency"],
    },
    "exchange_rate": {
        "description": "Get current exchange rates for a base currency",
        "properties": {
            "base": {"type": "string", "description": "Base currency code (default: USD)"},
        },
        "required": [],
    },
    # -- Places (Phase 4) --
    "attractions": {
        "description": "Get top attractions and things to do in a city",
        "properties": {
            "city": {"type": "string", "description": "City name"},
            "category": {"type": "string", "description": "Filter by category: Cultural, Landmark, Food, Shopping, Nature, Art, Museum, Historical (optional)"},
        },
        "required": ["city"],
    },
    "local_tips": {
        "description": "Get local travel tips for a city — transport, food, etiquette, budget, best season",
        "properties": {
            "city": {"type": "string", "description": "City name"},
        },
        "required": ["city"],
    },
    # -- Web --
    "fetch_page": {
        "description": "Fetch a webpage and return its HTML content",
        "properties": {
            "url": {"type": "string", "description": "URL of the webpage to fetch"},
            "max_length": {"type": "integer", "description": "Maximum content length (default 50000)"},
        },
        "required": ["url"],
    },
    "extract_text": {
        "description": "Extract clean text from a webpage (strips HTML)",
        "properties": {
            "url": {"type": "string", "description": "URL of the webpage"},
            "max_length": {"type": "integer", "description": "Maximum text length (default 10000)"},
        },
        "required": ["url"],
    },
    "extract_links": {
        "description": "Extract all links from a webpage",
        "properties": {
            "url": {"type": "string", "description": "URL of the webpage"},
            "filter": {"type": "string", "description": "Regex filter for URLs"},
            "limit": {"type": "integer", "description": "Max number of links to return"},
        },
        "required": ["url"],
    },
    "search_web": {
        "description": "Search the web using DuckDuckGo",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
            "limit": {"type": "integer", "description": "Max results (default 10)"},
        },
        "required": ["query"],
    },
    "fill_form": {
        "description": "Submit form data (POST) to a URL",
        "properties": {
            "url": {"type": "string", "description": "URL to submit to"},
            "data": {"type": "object", "description": "Form data to submit"},
            "content_type": {"type": "string", "description": "'form' or 'json' (default: form)"},
        },
        "required": ["url", "data"],
    },
    "check_status": {
        "description": "Check if a website is up and return its status code",
        "properties": {"url": {"type": "string", "description": "URL to check"}},
        "required": ["url"],
    },
    "get_post": {
        "description": "Get a blog post by ID",
        "properties": {"id": {"type": "string", "description": "Post ID"}},
        "required": ["id"],
    },
    "list_posts": {
        "description": "List all blog posts",
        "properties": {},
        "required": [],
    },
    "get_user": {
        "description": "Get a user by ID",
        "properties": {"id": {"type": "string", "description": "User ID"}},
        "required": ["id"],
    },
    "list_users": {
        "description": "List all users",
        "properties": {},
        "required": [],
    },
    "get_comments": {
        "description": "Get comments for a post",
        "properties": {"postId": {"type": "string", "description": "Post ID"}},
        "required": ["postId"],
    },
    "github_user": {
        "description": "Get GitHub user profile",
        "properties": {"username": {"type": "string", "description": "GitHub username"}},
        "required": ["username"],
    },
    "github_repos": {
        "description": "List GitHub user repositories",
        "properties": {"username": {"type": "string", "description": "GitHub username"}},
        "required": ["username"],
    },
}


def skill_to_tool(skill: str, providers: list[dict]) -> dict[str, Any]:
    """Convert a UACP skill into an OpenAI-compatible tool definition."""
    schema = SKILL_SCHEMAS.get(skill, {
        "description": f"UACP skill '{skill}'",
        "properties": {},
        "required": [],
    })
    provider_ids = [p["id"] for p in providers]

    return {
        "type": "function",
        "function": {
            "name": f"uacp_{skill}",
            "description": f"{schema['description']} (via UACP — providers: {', '.join(provider_ids)})",
            "parameters": {
                "type": "object",
                "properties": schema.get("properties", {}),
                "required": schema.get("required", []),
            },
        },
    }


async def discover_tools(registry_url: str) -> tuple[list[dict], dict[str, list[dict]]]:
    """
    Query UACP registry and return:
      - List of OpenAI-format tool definitions
      - Mapping of skill_name → provider nodes
    """
    registry = RegistryClient(registry_url)
    nodes = await registry.list_nodes()

    skill_map: dict[str, list[dict]] = {}
    for node in nodes:
        for skill in node.get("skills", []):
            skill_map.setdefault(skill, []).append(node)

    tools = [skill_to_tool(skill, providers) for skill, providers in skill_map.items()]
    return tools, skill_map


# ---------------------------------------------------------------------------
# UACP tool execution
# ---------------------------------------------------------------------------

async def execute_uacp_tool(
    tool_name: str,
    arguments: dict[str, Any],
    skill_map: dict[str, list[dict]],
) -> str:
    """Execute a UACP tool call and return the result as a string."""
    # Strip uacp_ prefix
    if not tool_name.startswith("uacp_"):
        return json.dumps({"error": f"Unknown tool: {tool_name}"})

    skill = tool_name[len("uacp_"):]
    # LLM sends parameters directly (no wrapper)
    params = arguments

    # Find a provider
    providers = skill_map.get(skill, [])
    if not providers:
        return json.dumps({"error": f"No UACP service found for skill '{skill}'"})

    endpoint = providers[0]["endpoint"]
    client = UACPClient(endpoint, timeout=45.0)

    try:
        result = await client.task(skill, params)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": f"Service call failed: {type(e).__name__}: {e}"})


# ---------------------------------------------------------------------------
# LLM chat with tool use loop
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a helpful AI assistant connected to the UACP (Universal Agent Connectivity Protocol) network.
You have access to various tools that let you:
- Check weather and temperatures for cities
- Do math calculations and unit conversions
- Search for hotels and flights
- Convert currencies and check exchange rates
- Get tourist attractions and local travel tips
- Search the web and extract content from websites
- Interact with REST APIs

When the user asks something, use the available tools to get real data. Always use tools when relevant rather than making up information.
When planning a trip, use multiple tools to gather weather, hotels, attractions, currency, and tips.
After getting tool results, provide a clear, natural-language answer to the user."""


async def chat_with_llm(
    query: str,
    provider_name: str,
    model: str | None,
    registry_url: str,
    api_key: str | None = None,
    verbose: bool = False,
) -> str:
    """
    Send a user query to the LLM with UACP tools, execute any tool calls,
    and return the final response.
    """
    provider = PROVIDERS.get(provider_name)
    if not provider:
        return f"Unknown provider: {provider_name}. Available: {list(PROVIDERS.keys())}"

    base_url = provider["base_url"]
    model = model or provider["default_model"]

    # Resolve API key
    if not api_key:
        env_key = provider["env_key"]
        if env_key:
            api_key = os.environ.get(env_key, "")
        if not api_key and provider_name != "ollama":
            return f"API key not set. Set {provider['env_key']} environment variable."

    # Discover UACP tools
    if verbose:
        print("  [Agent] Discovering UACP tools from registry...")
    tools, skill_map = await discover_tools(registry_url)

    if verbose:
        print(f"  [Agent] Found {len(tools)} tools: {[t['function']['name'] for t in tools]}")

    # Build messages
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": query},
    ]

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    # Tool use loop (max 5 rounds to avoid infinite loops)
    for round_num in range(5):
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        if verbose:
            print(f"  [Agent] Calling LLM (round {round_num + 1})...")

        async with httpx.AsyncClient(timeout=60.0) as http:
            resp = await http.post(
                f"{base_url}/chat/completions",
                json=payload,
                headers=headers,
            )

        if resp.status_code != 200:
            error_text = resp.text[:500]
            return f"LLM API error ({resp.status_code}): {error_text}"

        data = resp.json()
        choice = data["choices"][0]
        message = choice["message"]

        # Check if model wants to call tools
        tool_calls = message.get("tool_calls")

        if not tool_calls:
            # Model is done — return the final text
            return message.get("content", "(no response)")

        # Execute all tool calls
        messages.append(message)  # append assistant message with tool_calls

        for tc in tool_calls:
            fn = tc["function"]
            tool_name = fn["name"]
            try:
                args = json.loads(fn["arguments"])
            except json.JSONDecodeError:
                args = {"params": {}}

            if verbose:
                print(f"  [Agent] Tool call: {tool_name}({json.dumps(args, indent=2)})")

            result_str = await execute_uacp_tool(tool_name, args, skill_map)

            if verbose:
                result_preview = result_str[:200]
                print(f"  [Agent] Tool result: {result_preview}...")

            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result_str,
            })

    return "(Agent reached maximum tool call rounds)"


# ---------------------------------------------------------------------------
# Interactive REPL
# ---------------------------------------------------------------------------

async def interactive_mode(
    provider_name: str,
    model: str | None,
    registry_url: str,
    api_key: str | None,
    verbose: bool,
) -> None:
    print("=" * 60)
    print("  UACP LLM Agent — Interactive Mode")
    print(f"  Provider: {provider_name} | Model: {model or PROVIDERS[provider_name]['default_model']}")
    print(f"  Registry: {registry_url}")
    print("=" * 60)

    # Show available tools
    tools, _ = await discover_tools(registry_url)
    print(f"\n  {len(tools)} UACP tools available:")
    for t in tools:
        print(f"    • {t['function']['name']}")
    print(f"\n  Type your questions (or 'quit' to exit)\n")

    while True:
        try:
            query = input("You > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not query:
            continue
        if query.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        print()
        answer = await chat_with_llm(query, provider_name, model, registry_url, api_key, verbose)
        print(f"Agent > {answer}\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="UACP LLM Agent — connects real LLMs to UACP services")
    parser.add_argument("--provider", default="groq", choices=list(PROVIDERS.keys()),
                        help="LLM provider (default: groq)")
    parser.add_argument("--model", type=str, default=None, help="Model name (uses provider default if unset)")
    parser.add_argument("--api-key", type=str, default=None, help="API key (or set via env var)")
    parser.add_argument("--registry", default="http://localhost:8000", help="UACP registry URL")
    parser.add_argument("--query", type=str, default=None, help="Single query (skips interactive mode)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show tool call details")
    args = parser.parse_args()

    if args.query:
        answer = asyncio.run(chat_with_llm(
            args.query, args.provider, args.model,
            args.registry, args.api_key, args.verbose,
        ))
        print(answer)
    else:
        asyncio.run(interactive_mode(
            args.provider, args.model, args.registry,
            args.api_key, args.verbose,
        ))


if __name__ == "__main__":
    main()
