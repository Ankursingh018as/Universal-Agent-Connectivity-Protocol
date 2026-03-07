# UACP Python SDK

Universal Agent Connectivity Protocol — Python SDK.

```python
from uacp import UACPClient, RegistryClient, Agent

# Talk to a UACP node
client = UACPClient("http://localhost:8001")
weather = await client.task("forecast", {"city": "Tokyo"})

# Discover services
registry = RegistryClient("http://localhost:8000")
nodes = await registry.list_nodes()

# LLM Agent with auto-discovery
agent = Agent(registry="http://localhost:8000", provider="groq")
answer = await agent.run("Plan a trip to Tokyo")

# LangChain integration
from uacp.langchain import load_tools
tools = load_tools(registry_url="http://localhost:8000")
```

## Install

```bash
pip install -e sdk/            # Core
pip install -e "sdk/[langchain]"  # With LangChain support
pip install -e "sdk/[all]"        # Everything
```
