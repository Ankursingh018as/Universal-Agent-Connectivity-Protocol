"""
UACP Killer Demo — "Plan a Trip to Tokyo"

This demo showcases UACP's power as a universal agent connectivity layer.
An LLM agent auto-discovers 15+ skills from 6 UACP services and
orchestrates them to build a comprehensive travel plan:

  Weather → Hotels → Flights → Attractions → Currency → Local Tips

Services started:
  Port 8000 — UACP Registry + Reference Node
  Port 8001 — Weather Service
  Port 8002 — Math Service
  Port 8003 — Travel Service (Hotels + Flights)
  Port 8004 — Currency Service
  Port 8005 — Places Service (Attractions + Tips)

Usage:
    set GROQ_API_KEY=gsk_xxxx
    python trip_planner.py

    # Or with OpenAI:
    set OPENAI_API_KEY=sk-xxxx
    python trip_planner.py --provider openai
"""
import asyncio
import os
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
SERVER_DIR = os.path.join(ROOT_DIR, "server")
SAMPLES_DIR = os.path.join(ROOT_DIR, "samples")

# Add SDK to path
SDK_DIR = os.path.join(ROOT_DIR, "sdk")
sys.path.insert(0, SDK_DIR)

from uacp import Agent, RegistryClient

REGISTRY_URL = "http://localhost:8000"

# ---------------------------------------------------------------------------
# Service management
# ---------------------------------------------------------------------------

SERVICES = [
    ("main:app",             8000, SERVER_DIR,  "Registry + Node"),
    ("weather_service:app",  8001, SAMPLES_DIR, "Weather"),
    ("math_service:app",     8002, SAMPLES_DIR, "Math"),
    ("travel_service:app",   8003, SAMPLES_DIR, "Travel (Hotels+Flights)"),
    ("currency_service:app", 8004, SAMPLES_DIR, "Currency"),
    ("places_service:app",   8005, SAMPLES_DIR, "Places (Attractions)"),
]


def start_service(module: str, port: int, cwd: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", module,
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


async def wait_for(url: str, retries: int = 30, delay: float = 0.5) -> bool:
    import httpx
    for _ in range(retries):
        try:
            async with httpx.AsyncClient(timeout=2.0) as c:
                r = await c.get(url)
                if r.status_code < 500:
                    return True
        except Exception:
            pass
        await asyncio.sleep(delay)
    return False


async def register_service(service_id: str, endpoint: str, skills: list[str]) -> None:
    import httpx
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            await c.post(f"{REGISTRY_URL}/uacp/register", json={
                "id": service_id,
                "endpoint": endpoint,
                "skills": skills,
            })
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Fancy output
# ---------------------------------------------------------------------------

def banner(text: str) -> None:
    width = 70
    print()
    print("=" * width)
    print(f"  {text}")
    print("=" * width)


def section(text: str) -> None:
    print(f"\n{'─' * 60}")
    print(f"  {text}")
    print(f"{'─' * 60}")


def info(label: str, value: str) -> None:
    print(f"  {label:<20} {value}")


# ---------------------------------------------------------------------------
# Main demo
# ---------------------------------------------------------------------------

TRIP_QUERY = """Plan a comprehensive trip to Tokyo for me. I need:

1. **Weather**: What's the current weather and best time to visit?
2. **Flights**: Find available flights to Tokyo
3. **Hotels**: Search for hotels in Tokyo (show budget and luxury options)
4. **Attractions**: What are the top things to do and see?
5. **Currency**: How much is $1000 USD in Japanese Yen?
6. **Local Tips**: Give me insider tips on transport, food, etiquette, and budget

Please organize everything into a clear, comprehensive travel plan."""


async def run_demo(provider: str = "groq", model: str | None = None):
    processes: list[subprocess.Popen] = []

    try:
        # ── Start services ──
        banner("UACP KILLER DEMO — Plan a Trip to Tokyo")
        print()
        section("Starting UACP Services")

        for module, port, cwd, name in SERVICES:
            proc = start_service(module, port, cwd)
            processes.append(proc)
            info(f"Port {port}", f"{name} ... starting")

        # Wait for all services
        print()
        print("  Waiting for services to come online...")
        for module, port, cwd, name in SERVICES:
            ok = await wait_for(f"http://localhost:{port}/")
            status = "READY" if ok else "FAILED"
            info(f"Port {port}", f"{name} [{status}]")
            if not ok:
                print(f"  ERROR: {name} failed to start!")
                return

        # ── Register services ──
        section("Registering Services with UACP Registry")
        await asyncio.sleep(1)

        registrations = [
            ("uacp://weather.service.001", "http://localhost:8001", ["forecast", "temperature_lookup"]),
            ("uacp://math.service.001", "http://localhost:8002", ["calculate", "convert_units"]),
            ("uacp://travel.service.001", "http://localhost:8003", ["hotel_search", "flight_search"]),
            ("uacp://currency.service.001", "http://localhost:8004", ["currency_convert", "exchange_rate"]),
            ("uacp://places.service.001", "http://localhost:8005", ["attractions", "local_tips"]),
        ]

        for sid, ep, skills in registrations:
            await register_service(sid, ep, skills)
            info(sid.split("://")[1], f"{len(skills)} skills registered")

        # ── Discover tools ──
        section("Agent Discovering UACP Tools")
        agent = Agent(
            registry=REGISTRY_URL,
            provider=provider,
            model=model,
            verbose=True,
            max_rounds=10,
            timeout=60.0,
        )
        tools = await agent.discover()
        print(f"\n  Total tools discovered: {len(tools)}")
        for t in tools:
            name = t["function"]["name"]
            desc = t["function"]["description"].split("(via UACP")[0].strip()
            info(name, desc)

        # ── Run the trip planning query ──
        section("Sending Query to LLM Agent")
        print(f"\n  Provider: {provider}")
        print(f"  Model: {agent.model or PROVIDERS_MODELS.get(provider, '?')}")
        print(f"  Query: \"Plan a comprehensive trip to Tokyo...\"\n")

        print("  Agent is working (using UACP tools)...\n")

        answer = await agent.run(TRIP_QUERY)

        # ── Display result ──
        banner("TRIP PLAN RESULT")
        print()
        print(answer)
        print()
        banner("DEMO COMPLETE")

        # ── Summary ──
        section("UACP Demo Summary")
        registry = RegistryClient(REGISTRY_URL)
        nodes = await registry.list_nodes()
        total_skills = sum(len(n.get("skills", [])) for n in nodes)
        info("Services", str(len(nodes)))
        info("Total Skills", str(total_skills))
        info("LLM Provider", provider)
        info("Protocol", "UACP/1.0")
        print()
        print("  This demo showed how a single LLM agent can:")
        print("  - Auto-discover 15+ skills from 6 independent UACP services")
        print("  - Orchestrate multiple service calls in sequence")
        print("  - Combine weather, flights, hotels, attractions, currency, and tips")
        print("  - All through the Universal Agent Connectivity Protocol")
        print()

    finally:
        # Cleanup
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait(timeout=5)


# Provider model defaults for display
PROVIDERS_MODELS = {
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.1",
    "together": "meta-llama/Llama-3-70b-chat-hf",
    "openrouter": "meta-llama/llama-3.3-70b-instruct",
}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="UACP Trip Planner Demo")
    parser.add_argument("--provider", default="groq", choices=list(PROVIDERS_MODELS.keys()))
    parser.add_argument("--model", default=None, help="Override LLM model")
    args = parser.parse_args()

    asyncio.run(run_demo(args.provider, args.model))
