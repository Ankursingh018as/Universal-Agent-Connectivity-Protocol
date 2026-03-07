"""
UACP Tools — Convert UACP skills to OpenAI-compatible tool/function definitions.

Usage:
    from uacp.tools import discover_tools

    tools, skill_map = await discover_tools("http://localhost:8000")
    # tools  → list of OpenAI tool defs
    # skill_map → {"forecast": [{"id": "...", "endpoint": "..."}]}
"""
from typing import Any

from uacp.client import RegistryClient

# ---------------------------------------------------------------------------
# Skill schemas — define parameter shapes for known UACP skills
# ---------------------------------------------------------------------------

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
    # -- Weather --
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
    # -- Math --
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
    # -- Travel --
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
    # -- Currency --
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
    # -- Places --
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
}


# ---------------------------------------------------------------------------
# Tool converters
# ---------------------------------------------------------------------------

def skill_to_openai_tool(skill: str, providers: list[dict]) -> dict[str, Any]:
    """Convert a UACP skill into an OpenAI-compatible tool definition."""
    schema = SKILL_SCHEMAS.get(skill, {
        "description": f"UACP skill '{skill}'",
        "properties": {},
        "required": [],
    })
    provider_ids = [p.get("id", "unknown") for p in providers]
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


async def discover_tools(
    registry_url: str,
) -> tuple[list[dict], dict[str, list[dict]]]:
    """
    Query UACP registry and return:
      - tools: list of OpenAI-format tool definitions
      - skill_map: {skill_name: [provider_nodes]}
    """
    registry = RegistryClient(registry_url)
    nodes = await registry.list_nodes()

    skill_map: dict[str, list[dict]] = {}
    for node in nodes:
        for skill in node.get("skills", []):
            skill_map.setdefault(skill, []).append(node)

    tools = [skill_to_openai_tool(skill, providers) for skill, providers in skill_map.items()]
    return tools, skill_map
