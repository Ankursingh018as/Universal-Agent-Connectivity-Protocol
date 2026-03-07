# Phase 4 — Universal Adapter Layer

## Vision
Make UACP the "Internet layer for AI agents" — a universal adapter that bridges **MCP**, **OpenAI Tools**, **LangChain**, and any future agent framework through a single protocol.

---

## Implementation Plan

### Phase 4A: New Sample Services (for killer demo)
| Service | Port | Skills |
|---------|------|--------|
| Travel/Hotel | 8003 | `hotel_search`, `flight_search` |
| Currency | 8004 | `currency_convert`, `exchange_rate` |
| Places | 8005 | `attractions`, `local_tips` |

### Phase 4B: Python SDK (`pip install uacp`)
```
sdk/
├── pyproject.toml
└── uacp/
    ├── __init__.py       # Public API exports
    ├── client.py          # UACPClient, RegistryClient
    ├── agent.py           # Agent class (LLM + auto-discovery)
    ├── tools.py           # OpenAI tool converter
    └── langchain.py       # LangChain BaseTool integration
```

**Usage:**
```python
from uacp import Agent, UACPClient, RegistryClient

# Simple agent
agent = Agent(registry="http://localhost:8000", provider="groq")
result = await agent.run("Plan a trip to Tokyo")

# Direct client
client = UACPClient("http://localhost:8001")
weather = await client.task("forecast", {"city": "Tokyo"})

# LangChain
from uacp.langchain import load_tools
tools = load_tools(registry="http://localhost:8000")
```

### Phase 4C: LangChain Integration
- `UACPTool(BaseTool)` — wraps any UACP skill as a LangChain tool
- `load_tools(registry_url)` — auto-discovers and returns list of LangChain tools
- Works with any LangChain agent (ReAct, OpenAI Functions, etc.)

### Phase 4D: Enhanced MCP Bridge
- Proper tool schemas with typed parameters (not just generic `input` object)
- Reuses SKILL_SCHEMAS from the SDK

### Phase 4E: Killer Demo — "Plan a Trip to Tokyo"
- Starts ALL services (weather, math, currency, travel, places, web)
- LLM agent auto-discovers 15+ skills from the registry
- Agent orchestrates: weather → hotels → attractions → currency → final plan
- Rich formatted output showing UACP's power

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                  Applications                    │
│  ┌──────────┐  ┌──────────┐  ┌───────────────┐  │
│  │ LangChain│  │  OpenAI  │  │   MCP Client  │  │
│  │  Agent   │  │  Tools   │  │ (Claude/VSCode)│  │
│  └────┬─────┘  └────┬─────┘  └───────┬───────┘  │
│       │              │                │          │
│  ┌────▼─────┐  ┌────▼─────┐  ┌───────▼───────┐  │
│  │  UACP    │  │  UACP    │  │   UACP MCP    │  │
│  │ LangChain│  │  Tools   │  │    Bridge      │  │
│  │  Loader  │  │ Converter│  │               │  │
│  └────┬─────┘  └────┬─────┘  └───────┬───────┘  │
│       └──────────────┼────────────────┘          │
│              ┌───────▼───────┐                   │
│              │  UACP Python  │                   │
│              │     SDK       │                   │
│              │  (pip install │                   │
│              │    uacp)      │                   │
│              └───────┬───────┘                   │
│              ┌───────▼───────┐                   │
│              │ UACP Registry │                   │
│              │  (Discovery)  │                   │
│              └───────┬───────┘                   │
│       ┌──────────────┼────────────────┐          │
│  ┌────▼─────┐  ┌────▼─────┐  ┌───────▼───────┐  │
│  │ Weather  │  │  Travel  │  │   Currency    │  │
│  │ Service  │  │  Service │  │   Service     │  │
│  └──────────┘  └──────────┘  └───────────────┘  │
└─────────────────────────────────────────────────┘
```
