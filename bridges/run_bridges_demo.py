"""
UACP Integration Bridges Demo

Demonstrates all three integration adapters:
  1. REST API Adapter   — wraps jsonplaceholder.typicode.com as UACP skills
  2. Web Interaction    — scrapes, searches, extracts links via UACP
  3. MCP-UACP Bridge    — lists auto-discovered MCP tools from UACP registry

Usage:
    python run_bridges_demo.py
"""
import asyncio
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
BRIDGES_DIR = os.path.join(ROOT_DIR, "bridges")
SERVER_DIR = os.path.join(ROOT_DIR, "server")

sys.path.insert(0, os.path.join(ROOT_DIR, "agent"))
from uacp_client import UACPClient, RegistryClient

import httpx as _httpx


# ---------------------------------------------------------------------------
# Process helpers
# ---------------------------------------------------------------------------

def start_service(module: str, port: int, cwd: str, extra_args: list[str] | None = None) -> subprocess.Popen:
    cmd = [
        sys.executable, "-m", "uvicorn", f"{module}:app",
        "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning",
    ]
    return subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def start_script(script: str, cwd: str, extra: list[str] | None = None) -> subprocess.Popen:
    cmd = [sys.executable, script] + (extra or [])
    return subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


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


def section(title: str) -> None:
    print(f"\n{'═' * 60}")
    print(f"  {title}")
    print(f"{'═' * 60}")


# ---------------------------------------------------------------------------
# Demo tests
# ---------------------------------------------------------------------------

async def demo_rest_adapter(client: UACPClient) -> list[dict]:
    """Test REST adapter skills."""
    results = []

    # get_post
    print("\n  ▸ Skill: get_post (fetch post #1 from jsonplaceholder)")
    r = await client.task("get_post", {"id": "1"})
    ok = r.get("status") == "success"
    print(f"    {'✓' if ok else '✗'} {r}")
    results.append({"skill": "get_post", "ok": ok})

    # get_user
    print("\n  ▸ Skill: get_user (fetch user #1)")
    r = await client.task("get_user", {"id": "1"})
    ok = r.get("status") == "success"
    title = r.get("result", {}).get("data", {}).get("name", "?")
    print(f"    {'✓' if ok else '✗'} User: {title}")
    results.append({"skill": "get_user", "ok": ok})

    return results


async def demo_web_service(client: UACPClient) -> list[dict]:
    """Test web interaction skills."""
    results = []

    # check_status
    print("\n  ▸ Skill: check_status (is httpbin.org up?)")
    try:
        r = await client.task("check_status", {"url": "https://httpbin.org/get"})
        ok = r.get("status") == "success"
        code = r.get("result", {}).get("status_code", "?")
        print(f"    {'✓' if ok else '✗'} Status: {code}")
    except Exception as e:
        ok = False
        print(f"    ✗ Timeout/Error: {e}")
    results.append({"skill": "check_status", "ok": ok})

    # extract_text
    print("\n  ▸ Skill: extract_text (get text from httpbin.org)")
    try:
        r = await client.task("extract_text", {"url": "https://httpbin.org/html", "max_length": 500})
        ok = r.get("status") == "success"
        text = r.get("result", {}).get("text", "")[:80]
        print(f"    {'✓' if ok else '✗'} Text: {text}...")
    except Exception as e:
        ok = False
        print(f"    ✗ Timeout/Error: {e}")
    results.append({"skill": "extract_text", "ok": ok})

    # extract_links
    print("\n  ▸ Skill: extract_links (links from httpbin.org)")
    try:
        r = await client.task("extract_links", {"url": "https://httpbin.org", "limit": 10})
        ok = r.get("status") == "success"
        count = r.get("result", {}).get("total_links", 0)
        print(f"    {'✓' if ok else '✗'} Found {count} link(s)")
    except Exception as e:
        ok = False
        print(f"    ✗ Timeout/Error: {e}")
    results.append({"skill": "extract_links", "ok": ok})

    # search_web
    print("\n  ▸ Skill: search_web (search 'UACP protocol')")
    try:
        r = await client.task("search_web", {"query": "UACP universal agent connectivity protocol", "limit": 3})
        ok = r.get("status") == "success"
        n = len(r.get("result", {}).get("results", []))
        print(f"    {'✓' if ok else '✗'} Got {n} search result(s)")
    except Exception as e:
        ok = False
        print(f"    ✗ Timeout/Error: {e}")
    results.append({"skill": "search_web", "ok": ok})

    return results


async def demo_mcp_bridge(bridge_url: str) -> list[dict]:
    """Test MCP bridge HTTP demo mode."""
    import httpx
    results = []

    print("\n  ▸ Listing MCP tools (auto-discovered from UACP registry)")
    async with httpx.AsyncClient(timeout=10.0) as c:
        r = await c.get(f"{bridge_url}/tools")
        data = r.json()
    tools = data.get("tools", [])
    print(f"    ✓ {len(tools)} MCP tool(s) discovered:")
    for t in tools:
        print(f"      • {t['name']}")
    results.append({"test": "list_tools", "ok": len(tools) > 0})

    # Call a tool through the bridge
    if tools:
        tool_name = tools[0]["name"]
        print(f"\n  ▸ Calling MCP tool '{tool_name}' via bridge")
        async with httpx.AsyncClient(timeout=15.0) as c:
            r = await c.post(f"{bridge_url}/call/{tool_name}", json={"input": {}})
            data = r.json()
        ok = data.get("status") in ("success", None) and "error" not in str(data).lower()[:50]
        print(f"    {'✓' if ok else '~'} Response received")
        results.append({"test": f"call_{tool_name}", "ok": ok})

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    procs: list[subprocess.Popen] = []
    all_results: list[dict] = []

    section("UACP Integration Bridges Demo")

    try:
        # --- Start services ---
        print("\n[1/5] Starting services...")

        # Node server (registry)
        p1 = start_service("main", 8000, SERVER_DIR)
        procs.append(p1)
        print("       Registry         → port 8000")

        # REST adapter (jsonplaceholder)
        p2 = start_script("rest_adapter.py", BRIDGES_DIR, ["--example", "jsonplaceholder", "--port", "8010"])
        procs.append(p2)
        print("       REST Adapter      → port 8010")

        # Web service
        p3 = start_script("web_service.py", BRIDGES_DIR, ["--port", "8020"])
        procs.append(p3)
        print("       Web Service       → port 8020")

        # MCP bridge (HTTP demo mode)
        p4 = start_script("mcp_bridge.py", BRIDGES_DIR, ["--http", "--port", "5000"])
        procs.append(p4)
        print("       MCP Bridge (HTTP) → port 5000")

        # --- Wait for services ---
        print("\n[2/5] Waiting for services...")
        for name, port in [("Registry", 8000), ("REST Adapter", 8010), ("Web Service", 8020), ("MCP Bridge", 5000)]:
            ok = await wait_for(f"http://127.0.0.1:{port}/")
            print(f"       {name}: {'ONLINE' if ok else 'FAILED'}")
            if not ok and name == "Registry":
                print("       ERROR: Registry is required. Aborting.")
                return

        # --- Demo: REST Adapter ---
        section("REST API Adapter (jsonplaceholder.typicode.com)")
        rest_client = UACPClient("http://127.0.0.1:8010")
        meta = await rest_client.meta()
        print(f"  Identity: {meta.get('id')}")
        print(f"  Skills:   {meta.get('skills')}")
        rest_results = await demo_rest_adapter(rest_client)
        all_results.extend(rest_results)

        # --- Demo: Web Service ---
        section("Website Interaction Service")
        web_client = UACPClient("http://127.0.0.1:8020", timeout=45.0)
        meta = await web_client.meta()
        print(f"  Identity: {meta.get('id')}")
        print(f"  Skills:   {meta.get('skills')}")
        web_results = await demo_web_service(web_client)
        all_results.extend(web_results)

        # --- Demo: MCP Bridge ---
        section("MCP-UACP Bridge (auto-discovery)")
        mcp_results = await demo_mcp_bridge("http://127.0.0.1:5000")
        all_results.extend(mcp_results)

        # --- Summary ---
        section("DEMO SUMMARY")
        passed = sum(1 for r in all_results if r.get("ok"))
        total = len(all_results)
        for r in all_results:
            mark = "✓" if r.get("ok") else "✗"
            label = r.get("skill") or r.get("test")
            print(f"  {mark} {label}")
        print(f"\n  Result: {passed}/{total} tests passed")

    finally:
        print("\n[5/5] Shutting down...")
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()
        print("       All services stopped.")


if __name__ == "__main__":
    asyncio.run(main())
