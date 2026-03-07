"""
UACP LLM Demo — End-to-end test with a real LLM API.

Starts all UACP services (registry, weather, math, web, REST adapter),
then sends real queries through an LLM (Groq/OpenAI/Ollama) that
autonomously discovers and uses UACP tools.

Usage:
    set GROQ_API_KEY=gsk_xxxx
    python run_llm_demo.py --provider groq

    set OPENAI_API_KEY=sk-xxxx
    python run_llm_demo.py --provider openai
"""
import asyncio
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
SERVER_DIR = os.path.join(ROOT_DIR, "server")
SAMPLES_DIR = os.path.join(ROOT_DIR, "samples")
BRIDGES_DIR = os.path.join(ROOT_DIR, "bridges")

sys.path.insert(0, SCRIPT_DIR)
from uacp_client import RegistryClient
from llm_agent import chat_with_llm, discover_tools, PROVIDERS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def start_service(module: str, port: int, cwd: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", f"{module}:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def start_script(script: str, cwd: str, extra: list[str] | None = None) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, script] + (extra or []),
        cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


async def wait_for(url: str, retries: int = 25, delay: float = 0.5) -> bool:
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


# ---------------------------------------------------------------------------
# Demo queries
# ---------------------------------------------------------------------------

DEMO_QUERIES = [
    "What is the weather forecast in Tokyo?",
    "Calculate 256 multiplied by 3.14",
    "Convert 100 celsius to fahrenheit",
    "Is the website https://example.com up and running?",
    "What are the links on the page https://httpbin.org?",
]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main(provider: str, model: str | None, api_key: str | None, verbose: bool) -> None:
    procs: list[subprocess.Popen] = []
    registry_url = "http://127.0.0.1:8000"

    print("=" * 65)
    print("  UACP LLM Agent Demo — Real LLM + UACP Services")
    print(f"  Provider: {provider} | Model: {model or PROVIDERS[provider]['default_model']}")
    print("=" * 65)

    try:
        # 1. Start services
        print("\n[1/4] Starting UACP services...")
        p1 = start_service("main", 8000, SERVER_DIR)
        procs.append(p1)
        print("       Registry + Node → port 8000")

        p2 = start_service("weather_service", 8001, SAMPLES_DIR)
        procs.append(p2)
        print("       Weather service  → port 8001")

        p3 = start_service("math_service", 8002, SAMPLES_DIR)
        procs.append(p3)
        print("       Math service     → port 8002")

        p4 = start_script("web_service.py", BRIDGES_DIR, ["--port", "8020"])
        procs.append(p4)
        print("       Web service      → port 8020")

        # 2. Wait
        print("\n[2/4] Waiting for services...")
        for name, port in [("Registry", 8000), ("Weather", 8001), ("Math", 8002), ("Web", 8020)]:
            ok = await wait_for(f"http://127.0.0.1:{port}/")
            print(f"       {name}: {'ONLINE' if ok else 'FAILED'}")
            if not ok and name == "Registry":
                print("       ERROR: Registry is required. Aborting.")
                return

        # Register sample services with registry
        reg = RegistryClient(registry_url)
        await reg.register("uacp://weather.service.001", ["forecast", "temperature_lookup"], "http://127.0.0.1:8001")
        await reg.register("uacp://math.service.001", ["calculate", "convert_units"], "http://127.0.0.1:8002")
        print("       Registered: weather + math services")

        # 3. Show discovered tools
        tools, _ = await discover_tools(registry_url)
        print(f"\n[3/4] UACP tools available to LLM ({len(tools)}):")
        for t in tools:
            print(f"       • {t['function']['name']}")

        # 4. Run queries
        print(f"\n[4/4] Running {len(DEMO_QUERIES)} queries through {provider}...\n")
        results = []

        for i, query in enumerate(DEMO_QUERIES, 1):
            print(f"{'─' * 65}")
            print(f"  Query {i}: {query}")
            print(f"{'─' * 65}")

            try:
                answer = await chat_with_llm(
                    query, provider, model, registry_url, api_key, verbose,
                )
                print(f"\n  Answer: {answer}\n")
                results.append({"query": query, "ok": True, "answer": answer})
            except Exception as e:
                print(f"\n  ERROR: {e}\n")
                results.append({"query": query, "ok": False, "error": str(e)})

        # Summary
        print(f"\n{'=' * 65}")
        print("  DEMO SUMMARY")
        print(f"{'=' * 65}")
        passed = sum(1 for r in results if r["ok"])
        for r in results:
            mark = "✓" if r["ok"] else "✗"
            q = r["query"][:50]
            print(f"  {mark} {q}")

        print(f"\n  Result: {passed}/{len(results)} queries completed")
        print(f"{'=' * 65}")

    finally:
        print("\nShutting down services...")
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()
        print("Done.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="UACP LLM Demo")
    parser.add_argument("--provider", default="groq", choices=list(PROVIDERS.keys()))
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--api-key", type=str, default=None)
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    asyncio.run(main(args.provider, args.model, args.api_key, args.verbose))
