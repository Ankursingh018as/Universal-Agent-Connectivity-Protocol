"""
UACP Phase 3 Demo — Full end-to-end demonstration

This script:
  1. Starts the demo node server  (port 8000 — acts as registry)
  2. Starts the weather service   (port 8001)
  3. Starts the math service      (port 8002)
  4. Registers both services with the registry
  5. Runs the UACP agent against a set of sample goals
  6. Shuts everything down

Usage:
    python run_demo.py
"""
import asyncio
import subprocess
import sys
import time
import os

# Add parent dirs to path so imports work
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

from uacp_client import RegistryClient, UACPClient


# ---------------------------------------------------------------------------
# Process management
# ---------------------------------------------------------------------------

def start_service(module: str, port: int, cwd: str) -> subprocess.Popen:
    """Start a uvicorn service as a subprocess."""
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", f"{module}:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return proc


async def wait_for_service(url: str, retries: int = 20, delay: float = 0.5) -> bool:
    """Wait until a service responds to GET /."""
    import httpx
    for _ in range(retries):
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return True
        except Exception:
            pass
        await asyncio.sleep(delay)
    return False


# ---------------------------------------------------------------------------
# Demo goals
# ---------------------------------------------------------------------------

DEMO_GOALS = [
    "What is the weather forecast in Tokyo",
    "Get the temperature in London",
    "Calculate 42 * 17",
    "Convert 100 celsius to fahrenheit",
    "Convert 10 km to miles",
]


# ---------------------------------------------------------------------------
# Main demo
# ---------------------------------------------------------------------------

async def main() -> None:
    procs: list[subprocess.Popen] = []

    print("=" * 70)
    print("  UACP Phase 3 — Agent Integration Demo")
    print("=" * 70)

    try:
        # 1. Start services
        print("\n[1/5] Starting UACP services...")

        server_dir = os.path.join(ROOT_DIR, "server")
        samples_dir = os.path.join(ROOT_DIR, "samples")

        p1 = start_service("main", 8000, server_dir)
        procs.append(p1)
        print("       Node server (registry)  → port 8000")

        p2 = start_service("weather_service", 8001, samples_dir)
        procs.append(p2)
        print("       Weather service          → port 8001")

        p3 = start_service("math_service", 8002, samples_dir)
        procs.append(p3)
        print("       Math service             → port 8002")

        # 2. Wait for services
        print("\n[2/5] Waiting for services to come online...")
        for name, port in [("Node server", 8000), ("Weather", 8001), ("Math", 8002)]:
            ok = await wait_for_service(f"http://127.0.0.1:{port}/")
            status = "ONLINE" if ok else "FAILED"
            print(f"       {name}: {status}")
            if not ok:
                print(f"       ERROR: {name} did not start. Aborting.")
                return

        # 3. Register services with the registry (node server on 8000)
        print("\n[3/5] Registering services with registry...")
        registry = RegistryClient("http://127.0.0.1:8000")

        await registry.register(
            id="uacp://weather.service.001",
            skills=["forecast", "temperature_lookup"],
            endpoint="http://127.0.0.1:8001",
        )
        print("       Registered: uacp://weather.service.001 (forecast, temperature_lookup)")

        await registry.register(
            id="uacp://math.service.001",
            skills=["calculate", "convert_units"],
            endpoint="http://127.0.0.1:8002",
        )
        print("       Registered: uacp://math.service.001 (calculate, convert_units)")

        # Verify registry contents
        nodes = await registry.list_nodes()
        print(f"       Registry now has {len(nodes)} node(s)")

        # 4. Run agent against demo goals
        print("\n[4/5] Running UACP Agent...\n")

        from agent import UACPAgent
        agent = UACPAgent(
            agent_id="uacp://assistant.agent.local",
            registry_url="http://127.0.0.1:8000",
        )

        all_results = []
        for goal in DEMO_GOALS:
            print(f"\n{'─' * 60}")
            report = await agent.execute_goal(goal)
            all_results.append(report)

        # 5. Summary
        print(f"\n\n{'=' * 70}")
        print("  DEMO SUMMARY")
        print(f"{'=' * 70}")
        total_tasks = 0
        total_success = 0
        for report in all_results:
            total_tasks += report["tasks_planned"]
            total_success += report["tasks_completed"]
            status = "✓" if report["tasks_completed"] == report["tasks_planned"] else "✗"
            print(f"  {status} \"{report['goal']}\"")
            for r in report["results"]:
                if r["status"] == "success":
                    print(f"      → {r['result']}")
                else:
                    print(f"      → ERROR: {r.get('error')}")

        print(f"\n  Total: {total_success}/{total_tasks} tasks succeeded")
        print(f"{'=' * 70}")

    finally:
        # Cleanup
        print("\n[5/5] Shutting down services...")
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(timeout=5)
        print("       All services stopped.")


if __name__ == "__main__":
    asyncio.run(main())
