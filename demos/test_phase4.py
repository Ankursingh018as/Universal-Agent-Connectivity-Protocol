"""
Phase 4 Integration Test — Verifies all new services and SDK work correctly.

Tests:
  1. Travel service (hotels + flights)
  2. Currency service (convert + rates)
  3. Places service (attractions + tips)
  4. SDK client
  5. SDK tool discovery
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
SDK_DIR = os.path.join(ROOT_DIR, "sdk")

sys.path.insert(0, SDK_DIR)
from uacp import UACPClient, RegistryClient
from uacp.tools import discover_tools

REGISTRY_URL = "http://localhost:8000"

# ---------------------------------------------------------------------------

def start(module: str, port: int, cwd: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", f"{module}:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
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


async def register(sid: str, ep: str, skills: list[str]):
    import httpx
    async with httpx.AsyncClient(timeout=5.0) as c:
        response = await c.post(f"{REGISTRY_URL}/uacp/register", json={
            "id": sid, "endpoint": ep, "skills": skills,
        })
        response.raise_for_status()


passed = 0
failed = 0

def check(name: str, condition: bool, detail: str = ""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  [PASS] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name} — {detail}")


async def main() -> int:
    global passed, failed
    processes = []

    try:
        print("\n=== Phase 4 Integration Test ===\n")

        # Start services
        services = [
            ("main",             8000, SERVER_DIR),
            ("weather_service",  8001, SAMPLES_DIR),
            ("math_service",     8002, SAMPLES_DIR),
            ("travel_service",   8003, SAMPLES_DIR),
            ("currency_service", 8004, SAMPLES_DIR),
            ("places_service",   8005, SAMPLES_DIR),
        ]

        for mod, port, cwd in services:
            processes.append(start(mod, port, cwd))

        print("  Starting 6 services...")
        for mod, port, cwd in services:
            ok = await wait_for(f"http://localhost:{port}/")
            if not ok:
                print(f"  FATAL: {mod} on port {port} failed to start!")
                return 1

        print("  All services online.\n")

        # Register
        await register("uacp://weather.service.001", "http://localhost:8001", ["forecast", "temperature_lookup"])
        await register("uacp://math.service.001", "http://localhost:8002", ["calculate", "convert_units"])
        await register("uacp://travel.service.001", "http://localhost:8003", ["hotel_search", "flight_search"])
        await register("uacp://currency.service.001", "http://localhost:8004", ["currency_convert", "exchange_rate"])
        await register("uacp://places.service.001", "http://localhost:8005", ["attractions", "local_tips"])

        await asyncio.sleep(0.5)

        # ----- Test 1: Travel service -----
        print("── Travel Service ──")
        travel = UACPClient("http://localhost:8003")
        meta = await travel.meta()
        check("travel meta", meta["id"] == "uacp://travel.service.001")

        hotels = await travel.task("hotel_search", {"city": "Tokyo"})
        check("hotel_search tokyo", hotels["status"] == "success" and hotels["result"]["hotels_found"] > 0,
              str(hotels))

        flights = await travel.task("flight_search", {"destination": "Tokyo"})
        check("flight_search tokyo", flights["status"] == "success" and flights["result"]["flights_found"] > 0,
              str(flights))

        # ----- Test 2: Currency service -----
        print("\n── Currency Service ──")
        currency = UACPClient("http://localhost:8004")

        convert = await currency.task("currency_convert", {"amount": 1000, "from_currency": "USD", "to_currency": "JPY"})
        check("currency_convert USD→JPY", convert["status"] == "success" and convert["result"]["converted_amount"] > 0,
              str(convert))

        rates = await currency.task("exchange_rate", {"base": "USD"})
        check("exchange_rate USD", rates["status"] == "success" and "JPY" in rates["result"]["rates"],
              str(rates))

        # ----- Test 3: Places service -----
        print("\n── Places Service ──")
        places = UACPClient("http://localhost:8005")

        attr = await places.task("attractions", {"city": "Tokyo"})
        check("attractions tokyo", attr["status"] == "success" and attr["result"]["total_attractions"] > 0,
              str(attr))

        tips = await places.task("local_tips", {"city": "Tokyo"})
        check("local_tips tokyo", tips["status"] == "success" and "transport" in tips["result"]["tips"],
              str(tips))

        # ----- Test 4: SDK discovery -----
        print("\n── SDK Tool Discovery ──")
        tools, skill_map = await discover_tools(REGISTRY_URL)
        check("discover_tools", len(tools) >= 10, f"found {len(tools)} tools")

        # Check that new skills are in skill_map
        for skill in ["hotel_search", "flight_search", "currency_convert", "attractions", "local_tips"]:
            check(f"skill '{skill}' discovered", skill in skill_map, f"not in {list(skill_map.keys())}")

        # ----- Test 5: Registry lists all nodes -----
        print("\n── Registry ──")
        registry = RegistryClient(REGISTRY_URL)
        nodes = await registry.list_nodes()
        check("registry node count", len(nodes) >= 5, f"only {len(nodes)} nodes")

        total_skills = sum(len(n.get("skills", [])) for n in nodes)
        check("total skills >= 10", total_skills >= 10, f"only {total_skills}")

        # Summary
        print(f"\n{'=' * 50}")
        print(f"  Results: {passed} passed, {failed} failed out of {passed + failed}")
        print(f"{'=' * 50}\n")

        return int(failed > 0)

    finally:
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
