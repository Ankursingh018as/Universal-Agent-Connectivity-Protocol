"""
UACP Reference Server — Phase 2
Implements all mandatory UACP endpoints plus Layer 3 Discovery:
  GET    /.uacp/meta
  POST   /uacp/task
  GET    /uacp/verify
  POST   /uacp/register
  DELETE /uacp/register
  GET    /uacp/find
  GET    /uacp/registry

Run
---
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""
import time
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import config
from handlers.task_handlers import dispatch
from models import (
    CapabilityResponse,
    FindResponse,
    RegisterRequest,
    RegisterResponse,
    RegistryListResponse,
    TaskRequest,
    TaskResponse,
    UnregisterResponse,
    VerifyResponse,
)
from registry import registry

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="UACP Node",
    description="Universal Agent Connectivity Protocol — Phase 2 reference implementation",
    version=config.SERVICE_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_start_time = time.time()

# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/", tags=["health"])
def root():
    """Basic liveness check."""
    return {
        "node": config.SERVICE_ID,
        "protocol": "uacp",
        "status": "online",
        "uptime_seconds": round(time.time() - _start_time, 2),
    }

# ---------------------------------------------------------------------------
# Layer 2 — Capability  →  GET /.uacp/meta
# ---------------------------------------------------------------------------

@app.get("/.uacp/meta", response_model=CapabilityResponse, tags=["uacp"])
def get_meta():
    """
    Return this node's identity and declared capability set.
    Every UACP-compatible service must implement this endpoint.
    """
    return CapabilityResponse(
        id=config.SERVICE_ID,
        skills=config.SERVICE_SKILLS,
        version=config.SERVICE_VERSION,
    )

# ---------------------------------------------------------------------------
# Layer 4 — Task Execution  →  POST /uacp/task
# ---------------------------------------------------------------------------

@app.post("/uacp/task", response_model=TaskResponse, tags=["uacp"])
def post_task(request: TaskRequest):
    """
    Accept a task request and execute it via the registered skill handler.
    Returns a structured TaskResponse regardless of outcome.
    """
    if request.task not in config.SERVICE_SKILLS:
        return TaskResponse(
            status="error",
            result={},
            error=f"Skill '{request.task}' is not offered by this node. "
                  f"Available: {config.SERVICE_SKILLS}",
        )

    status, result, error = dispatch(request.task, request.input)
    return TaskResponse(status=status, result=result, error=error)

# ---------------------------------------------------------------------------
# Layer 3 — Discovery  (Phase 2)
# ---------------------------------------------------------------------------

@app.post("/uacp/register", response_model=RegisterResponse, tags=["discovery"])
def register_node(request: RegisterRequest):
    """
    Register a UACP node in this server's discovery registry.
    If the node is already registered, its entry is updated.
    """
    if not request.id.startswith("uacp://"):
        return RegisterResponse(
            registered=False,
            id=request.id,
            message="Invalid identity format. Must start with 'uacp://'.",
        )
    registry.register(
        id=request.id,
        skills=request.skills,
        version=request.version,
        endpoint=request.endpoint,
    )
    return RegisterResponse(
        registered=True,
        id=request.id,
        message="Node registered successfully.",
    )


@app.delete("/uacp/register", response_model=UnregisterResponse, tags=["discovery"])
def unregister_node(identity: str = Query(..., description="UACP identity URI to remove")):
    """
    Remove a node from the discovery registry.
    """
    removed = registry.unregister(identity)
    return UnregisterResponse(
        removed=removed,
        id=identity,
        message="Node removed." if removed else "Identity not found in registry.",
    )


@app.get("/uacp/find", response_model=FindResponse, tags=["discovery"])
def find_by_skill(skill: str = Query(..., description="Skill name to search for")):
    """
    Discover registered nodes that offer a given skill.
    """
    matches = registry.find_by_skill(skill)
    return FindResponse(skill=skill, matches=matches)


@app.get("/uacp/registry", response_model=RegistryListResponse, tags=["discovery"])
def list_registry():
    """
    List every node currently registered in the discovery registry.
    """
    nodes = registry.list_all()
    return RegistryListResponse(count=len(nodes), nodes=nodes)


# ---------------------------------------------------------------------------
# Layer 1+5 — Identity / Trust  →  GET /uacp/verify
# ---------------------------------------------------------------------------

@app.get("/uacp/verify", response_model=VerifyResponse, tags=["uacp"])
def get_verify(identity: str = Query(..., description="UACP identity URI to verify")):
    """
    Verify whether a given UACP identity URI is valid and known to this node.
    Phase 2: validates format, checks own identity, and queries the registry.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not identity.startswith("uacp://"):
        return VerifyResponse(
            verified=False,
            identity=identity,
            timestamp=timestamp,
            message="Invalid format. UACP identity must start with 'uacp://'.",
        )

    if identity == config.SERVICE_ID:
        return VerifyResponse(
            verified=True,
            identity=identity,
            timestamp=timestamp,
            message="Identity matches this node.",
        )

    # Phase 2: check the discovery registry
    if registry.contains(identity):
        return VerifyResponse(
            verified=True,
            identity=identity,
            timestamp=timestamp,
            message="Identity found in discovery registry.",
        )

    return VerifyResponse(
        verified=False,
        identity=identity,
        timestamp=timestamp,
        message="Identity not recognized by this node or its registry.",
    )

# ---------------------------------------------------------------------------
# Lifecycle — register self on startup
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def _self_register():
    """
    Register this node on startup.

    1. Always self-registers in the embedded discovery registry.
    2. If REGISTRY_URL is set in config, also POSTs to the standalone
       UACP registry service so global discovery is possible.
    """
    # 1 — Embedded registry
    registry.register(
        id=config.SERVICE_ID,
        skills=config.SERVICE_SKILLS,
        version=config.SERVICE_VERSION,
        endpoint=config.SERVICE_ENDPOINT,
    )
    print(f"[UACP] Self-registered in embedded registry: {config.SERVICE_ID}")

    # 2 — External standalone registry (Phase 2)
    if config.REGISTRY_URL:
        import httpx
        payload = {
            "id": config.SERVICE_ID,
            "skills": config.SERVICE_SKILLS,
            "version": config.SERVICE_VERSION,
            "endpoint": config.SERVICE_ENDPOINT,
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{config.REGISTRY_URL.rstrip('/')}/uacp/register",
                    json=payload,
                )
                resp.raise_for_status()
            print(f"[UACP] Registered with external registry at {config.REGISTRY_URL}")
        except Exception as exc:
            print(f"[UACP] Warning: external registry registration failed — {exc}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"Starting UACP node  {config.SERVICE_ID}")
    print(f"Skills: {config.SERVICE_SKILLS}")
    print(f"Docs:   http://{config.HOST}:{config.PORT}/docs")
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=True)
