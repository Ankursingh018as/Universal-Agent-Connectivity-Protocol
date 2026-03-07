"""
UACP Autonomous Agent — Phase 3

An agent that:
  1. Connects to a UACP registry
  2. Discovers services by skill
  3. Verifies service identities
  4. Dispatches tasks to discovered services
  5. Aggregates results and reports back

This demonstrates the core UACP value proposition: an agent that can
dynamically find and use services without any hardcoded integrations.

Usage:
    python agent.py                          # interactive mode
    python agent.py --goal "weather Tokyo"   # single goal mode
"""
import asyncio
import argparse
import sys
from typing import Any

from uacp_client import RegistryClient, UACPClient

# ---------------------------------------------------------------------------
# Agent configuration
# ---------------------------------------------------------------------------

AGENT_ID = "uacp://assistant.agent.local"
REGISTRY_URL = "http://localhost:8000"  # the demo node acts as registry too

# ---------------------------------------------------------------------------
# Goal → skill mapping (simple rule-based planner)
# ---------------------------------------------------------------------------

GOAL_SKILL_MAP: dict[str, list[dict[str, Any]]] = {
    "weather": [
        {"skill": "forecast", "extract_city": True},
    ],
    "temperature": [
        {"skill": "temperature_lookup", "extract_city": True},
    ],
    "calculate": [
        {"skill": "calculate", "extract_math": True},
    ],
    "convert": [
        {"skill": "convert_units", "extract_conversion": True},
    ],
}


def parse_goal(goal: str) -> list[dict[str, Any]]:
    """
    Parse a natural-language goal into a list of skill invocations.
    This is a simple keyword-based planner; a real agent would use an LLM.
    """
    goal_lower = goal.lower().strip()
    tasks: list[dict[str, Any]] = []

    # Check for weather-related goals
    if any(kw in goal_lower for kw in ("weather", "forecast")):
        city = _extract_city(goal)
        tasks.append({"skill": "forecast", "input": {"city": city}})

    if "temperature" in goal_lower:
        city = _extract_city(goal)
        tasks.append({"skill": "temperature_lookup", "input": {"city": city}})

    # Check for math-related goals
    if any(kw in goal_lower for kw in ("calculate", "compute", "math")):
        tasks.append({"skill": "calculate", "input": _extract_math(goal)})

    if any(kw in goal_lower for kw in ("convert", "conversion")):
        tasks.append({"skill": "convert_units", "input": _extract_conversion(goal)})

    # Fallback: try treating the first word as a skill name
    if not tasks:
        parts = goal.split(maxsplit=1)
        skill = parts[0].lower()
        remaining = parts[1] if len(parts) > 1 else ""
        tasks.append({"skill": skill, "input": {"query": remaining} if remaining else {}})

    return tasks


def _extract_city(goal: str) -> str:
    """Extract a city name from a goal string (last capitalized word or last word)."""
    words = goal.split()
    # Find the last word that looks like a city name (capitalized, not a keyword)
    keywords = {"weather", "forecast", "temperature", "check", "get", "find", "in", "for", "the", "of", "and", "what", "is"}
    for word in reversed(words):
        clean = word.strip(".,!?\"'")
        if clean.lower() not in keywords and clean:
            return clean
    return words[-1] if words else "unknown"


def _extract_math(goal: str) -> dict[str, Any]:
    """Try to extract a math operation from goal text."""
    words = goal.lower().split()
    ops = {"+": "+", "-": "-", "*": "*", "/": "/", "plus": "+", "minus": "-",
           "times": "*", "divided": "/", "sqrt": "sqrt", "power": "**"}
    operation = "+"
    numbers: list[float] = []
    for w in words:
        w = w.strip(".,!?")
        if w in ops:
            operation = ops[w]
        else:
            try:
                numbers.append(float(w))
            except ValueError:
                pass
    return {
        "operation": operation,
        "a": numbers[0] if len(numbers) > 0 else 0,
        "b": numbers[1] if len(numbers) > 1 else 0,
    }


def _extract_conversion(goal: str) -> dict[str, Any]:
    """Try to extract unit conversion parameters from goal text."""
    words = goal.lower().split()
    numbers: list[float] = []
    units: list[str] = []
    skip = {"convert", "conversion", "to", "from", "in", "into"}
    for w in words:
        w = w.strip(".,!?")
        try:
            numbers.append(float(w))
        except ValueError:
            if w not in skip and w:
                units.append(w)
    return {
        "value": numbers[0] if numbers else 0,
        "from": units[0] if len(units) > 0 else "",
        "to": units[1] if len(units) > 1 else "",
    }


# ---------------------------------------------------------------------------
# Core agent logic
# ---------------------------------------------------------------------------

class UACPAgent:
    """
    An autonomous agent that uses UACP to discover and invoke services.
    """

    def __init__(self, agent_id: str, registry_url: str) -> None:
        self.agent_id = agent_id
        self.registry = RegistryClient(registry_url)
        self._log_buffer: list[str] = []

    def _log(self, msg: str) -> None:
        line = f"[Agent] {msg}"
        self._log_buffer.append(line)
        print(line)

    async def execute_goal(self, goal: str) -> dict[str, Any]:
        """
        End-to-end execution of a user goal:
          1. Parse goal → skill invocations
          2. Discover service for each skill
          3. Verify service identity
          4. Dispatch task
          5. Aggregate results
        """
        self._log_buffer = []
        self._log(f"Goal received: \"{goal}\"")
        self._log("Parsing goal into tasks...")

        planned_tasks = parse_goal(goal)
        self._log(f"Planned {len(planned_tasks)} task(s): {[t['skill'] for t in planned_tasks]}")

        results: list[dict[str, Any]] = []

        for i, plan in enumerate(planned_tasks, 1):
            skill = plan["skill"]
            task_input = plan["input"]

            self._log(f"--- Task {i}/{len(planned_tasks)}: skill='{skill}' ---")

            # Step 1: Discover
            self._log(f"Discovering services with skill '{skill}'...")
            matches = await self.registry.find(skill)

            if not matches:
                self._log(f"No services found for skill '{skill}'")
                results.append({
                    "skill": skill,
                    "status": "error",
                    "error": f"No service found for skill '{skill}'",
                })
                continue

            # Pick the first matching node
            node = matches[0]
            node_id = node["id"]
            node_endpoint = node["endpoint"]
            self._log(f"Found service: {node_id} at {node_endpoint}")

            # Step 2: Verify identity
            self._log(f"Verifying identity: {node_id}...")
            verify_result = await self.registry.verify(node_id)
            verified = verify_result.get("verified", False)
            self._log(f"Verification: {'PASSED' if verified else 'FAILED'} — {verify_result.get('message', '')}")

            if not verified:
                results.append({
                    "skill": skill,
                    "status": "error",
                    "error": f"Identity verification failed for {node_id}",
                })
                continue

            # Step 3: Dispatch task
            self._log(f"Dispatching task '{skill}' to {node_id} with input: {task_input}")
            service = UACPClient(node_endpoint)
            task_result = await service.task(skill, task_input)
            self._log(f"Response: status={task_result['status']}")

            results.append({
                "skill": skill,
                "service": node_id,
                "endpoint": node_endpoint,
                **task_result,
            })

        # Aggregate
        self._log("=== All tasks complete ===")
        report = {
            "agent": self.agent_id,
            "goal": goal,
            "tasks_planned": len(planned_tasks),
            "tasks_completed": sum(1 for r in results if r.get("status") == "success"),
            "results": results,
            "log": self._log_buffer.copy(),
        }
        return report


# ---------------------------------------------------------------------------
# Interactive REPL
# ---------------------------------------------------------------------------

async def interactive_loop(agent: UACPAgent) -> None:
    """Simple REPL that takes goals from stdin."""
    print("=" * 60)
    print(f"  UACP Agent — {agent.agent_id}")
    print(f"  Registry:    {agent.registry.endpoint}")
    print("  Type a goal or 'quit' to exit.")
    print("=" * 60)

    while True:
        try:
            goal = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not goal:
            continue
        if goal.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        try:
            report = await agent.execute_goal(goal)
            print(f"\n--- Results ---")
            for r in report["results"]:
                if r["status"] == "success":
                    print(f"  [{r['skill']}] from {r.get('service', '?')} → {r['result']}")
                else:
                    print(f"  [{r['skill']}] ERROR: {r.get('error', 'unknown')}")
            print(f"Tasks: {report['tasks_completed']}/{report['tasks_planned']} succeeded")
        except Exception as exc:
            print(f"[Agent] Error: {exc}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    parser = argparse.ArgumentParser(description="UACP Autonomous Agent")
    parser.add_argument("--goal", type=str, help="Execute a single goal and exit")
    parser.add_argument("--registry", type=str, default=REGISTRY_URL, help="Registry URL")
    parser.add_argument("--id", type=str, default=AGENT_ID, help="Agent identity URI")
    args = parser.parse_args()

    agent = UACPAgent(agent_id=args.id, registry_url=args.registry)

    if args.goal:
        report = await agent.execute_goal(args.goal)
        print(f"\n{'=' * 60}")
        print("FINAL REPORT")
        print(f"{'=' * 60}")
        for r in report["results"]:
            if r["status"] == "success":
                print(f"  [{r['skill']}] → {r['result']}")
            else:
                print(f"  [{r['skill']}] ERROR: {r.get('error')}")
        print(f"\n{report['tasks_completed']}/{report['tasks_planned']} tasks succeeded.")
    else:
        await interactive_loop(agent)


if __name__ == "__main__":
    asyncio.run(main())
