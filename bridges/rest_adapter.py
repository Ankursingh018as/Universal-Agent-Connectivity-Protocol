"""
REST API Adapter — Wraps any REST API as a UACP-compatible node.

Given a base URL and a list of API route definitions, this adapter:
1. Registers itself with the UACP registry as a normal node
2. Exposes each API route as a UACP skill
3. Translates incoming UACP task requests into REST API calls
4. Returns the API response in UACP task format

Usage:
    python rest_adapter.py --config api_config.json
    python rest_adapter.py --base-url https://api.example.com --port 8010

api_config.json example:
{
    "name": "github-api",
    "base_url": "https://api.github.com",
    "headers": {"Accept": "application/vnd.github.v3+json"},
    "routes": [
        {
            "skill": "get_user",
            "method": "GET",
            "path": "/users/{username}",
            "description": "Fetch a GitHub user profile"
        },
        {
            "skill": "list_repos",
            "method": "GET",
            "path": "/users/{username}/repos",
            "description": "List repositories for a user"
        }
    ]
}
"""
import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI, Request
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class RouteDefinition(BaseModel):
    skill: str
    method: str = "GET"
    path: str  # e.g. "/users/{username}"
    description: str = ""
    body_template: dict[str, Any] | None = None  # for POST/PUT/PATCH


class AdapterConfig(BaseModel):
    name: str = "rest-adapter"
    base_url: str
    headers: dict[str, str] = {}
    routes: list[RouteDefinition] = []
    port: int = 8010
    registry_url: str = "http://localhost:8000"


# ---------------------------------------------------------------------------
# Route-to-skill dispatcher
# ---------------------------------------------------------------------------

_PATH_PARAM_RE = re.compile(r"\{(\w+)\}")


async def dispatch_rest(
    config: AdapterConfig,
    skill: str,
    input_data: dict[str, Any],
) -> dict[str, Any]:
    """
    Find the route definition for *skill*, substitute path params from
    *input_data*, call the REST API, and return the result.
    """
    route = next((r for r in config.routes if r.skill == skill), None)
    if route is None:
        return {"status": "error", "error": f"Unknown skill: {skill}"}

    # Build URL — substitute path params
    path = route.path
    for param in _PATH_PARAM_RE.findall(route.path):
        value = input_data.pop(param, "")
        path = path.replace(f"{{{param}}}", str(value))

    url = config.base_url.rstrip("/") + path

    # Remaining input_data → query params (GET) or JSON body (POST/PUT/PATCH)
    async with httpx.AsyncClient(timeout=30.0, headers=config.headers) as client:
        method = route.method.upper()
        if method == "GET":
            resp = await client.get(url, params=input_data)
        elif method in ("POST", "PUT", "PATCH"):
            body = route.body_template.copy() if route.body_template else {}
            body.update(input_data)
            resp = await client.request(method, url, json=body)
        elif method == "DELETE":
            resp = await client.delete(url, params=input_data)
        else:
            return {"status": "error", "error": f"Unsupported HTTP method: {method}"}

    # Parse response
    try:
        data = resp.json()
    except Exception:
        data = resp.text

    return {
        "status": "success" if resp.is_success else "error",
        "http_status": resp.status_code,
        "data": data,
    }


# ---------------------------------------------------------------------------
# FastAPI app factory
# ---------------------------------------------------------------------------

def create_app(config: AdapterConfig) -> FastAPI:
    service_id = f"uacp://{config.name}.adapter.rest"
    skills = [r.skill for r in config.routes]

    app = FastAPI(title=f"REST Adapter: {config.name}", version="1.0")

    # ---- UACP endpoints ----

    @app.get("/.uacp/meta")
    async def meta():
        return {
            "id": service_id,
            "name": config.name,
            "skills": skills,
            "version": "1.0",
            "protocol": "UACP/1.0",
            "adapter": "rest",
            "base_url": config.base_url,
            "routes": [
                {"skill": r.skill, "method": r.method, "path": r.path, "description": r.description}
                for r in config.routes
            ],
        }

    @app.post("/uacp/task")
    async def task(request: Request):
        body = await request.json()
        skill = body.get("task", "")
        input_data = body.get("input", {})

        if skill not in skills:
            return {"status": "error", "error": f"Skill '{skill}' not available. Available: {skills}"}

        result = await dispatch_rest(config, skill, dict(input_data))
        return {"status": result["status"], "result": result}

    @app.get("/uacp/verify")
    async def verify():
        return {
            "id": service_id,
            "status": "verified",
            "protocol": "UACP/1.0",
            "adapter": "rest",
            "skills": skills,
        }

    # ---- Auto-register with UACP registry ----

    @app.on_event("startup")
    async def register():
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    f"{config.registry_url}/uacp/register",
                    json={
                        "id": service_id,
                        "endpoint": f"http://localhost:{config.port}",
                        "skills": skills,
                    },
                )
                print(f"[REST Adapter] Registered '{config.name}' with registry ({len(skills)} skills)")
        except Exception as e:
            print(f"[REST Adapter] Registry registration skipped: {e}")

    return app


# ---------------------------------------------------------------------------
# Built-in example configs (no external file needed)
# ---------------------------------------------------------------------------

EXAMPLE_CONFIGS = {
    "jsonplaceholder": AdapterConfig(
        name="jsonplaceholder",
        base_url="https://jsonplaceholder.typicode.com",
        routes=[
            RouteDefinition(skill="get_post", method="GET", path="/posts/{id}", description="Fetch a post by ID"),
            RouteDefinition(skill="list_posts", method="GET", path="/posts", description="List all posts"),
            RouteDefinition(skill="get_user", method="GET", path="/users/{id}", description="Fetch a user by ID"),
            RouteDefinition(skill="list_users", method="GET", path="/users", description="List all users"),
            RouteDefinition(skill="get_comments", method="GET", path="/posts/{postId}/comments", description="Get comments for a post"),
        ],
    ),
    "github": AdapterConfig(
        name="github-api",
        base_url="https://api.github.com",
        headers={"Accept": "application/vnd.github.v3+json"},
        routes=[
            RouteDefinition(skill="github_user", method="GET", path="/users/{username}", description="Get GitHub user profile"),
            RouteDefinition(skill="github_repos", method="GET", path="/users/{username}/repos", description="List user repos"),
        ],
    ),
}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="REST API → UACP Adapter")
    parser.add_argument("--config", type=str, help="Path to JSON config file")
    parser.add_argument("--example", choices=list(EXAMPLE_CONFIGS.keys()), help="Use a built-in example config")
    parser.add_argument("--base-url", type=str, help="API base URL (overrides config)")
    parser.add_argument("--port", type=int, default=8010, help="Adapter port")
    parser.add_argument("--registry", type=str, default="http://localhost:8000", help="UACP registry URL")
    args = parser.parse_args()

    # Load config
    if args.config:
        raw = json.loads(Path(args.config).read_text())
        config = AdapterConfig(**raw)
    elif args.example:
        config = EXAMPLE_CONFIGS[args.example]
    else:
        config = EXAMPLE_CONFIGS["jsonplaceholder"]  # default demo

    # Override
    if args.base_url:
        config.base_url = args.base_url
    config.port = args.port
    config.registry_url = args.registry

    app = create_app(config)
    uvicorn.run(app, host="127.0.0.1", port=config.port)


if __name__ == "__main__":
    main()
