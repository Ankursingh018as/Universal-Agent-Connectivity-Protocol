"""
Task handlers for the UACP demo service.
Each handler corresponds to one declared skill.
Add new functions and register them in TASK_REGISTRY to extend capabilities.
"""
import time
from typing import Any

import config


def handle_echo(input: dict[str, Any]) -> dict[str, Any]:
    """Returns the input payload unchanged."""
    return {"echo": input}


def handle_ping(input: dict[str, Any]) -> dict[str, Any]:
    """Liveness check — always returns pong."""
    return {"pong": True, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def handle_info(input: dict[str, Any]) -> dict[str, Any]:
    """Returns metadata about this UACP node."""
    return {
        "id": config.SERVICE_ID,
        "version": config.SERVICE_VERSION,
        "skills": config.SERVICE_SKILLS,
        "protocol": "uacp",
    }


# Registry maps skill names → handler functions
TASK_REGISTRY: dict[str, Any] = {
    "echo": handle_echo,
    "ping": handle_ping,
    "info": handle_info,
}


def dispatch(task: str, input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    """
    Route a task to its handler.
    Returns (status, result, error).
    """
    handler = TASK_REGISTRY.get(task)
    if handler is None:
        return "error", {}, f"Unknown task: '{task}'. Available skills: {list(TASK_REGISTRY)}"
    try:
        result = handler(input)
        return "success", result, None
    except Exception as exc:
        return "error", {}, str(exc)
