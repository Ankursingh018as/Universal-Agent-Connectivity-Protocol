"""
UACP Phase 1 — Reference Server
Implements the three mandatory UACP endpoints:
  GET  /.uacp/meta
  POST /uacp/task
  GET  /uacp/verify
"""
import sys
import time
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import config
from handlers.task_handlers import dispatch
from models import CapabilityResponse, TaskRequest, TaskResponse, VerifyResponse

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="UACP Node",
    description="Universal Agent Connectivity Protocol — Phase 1 reference implementation",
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
# Layer 1+5 — Identity / Trust  →  GET /uacp/verify
# ---------------------------------------------------------------------------

@app.get("/uacp/verify", response_model=VerifyResponse, tags=["uacp"])
def get_verify(identity: str = Query(..., description="UACP identity URI to verify")):
    """
    Verify whether a given UACP identity URI is valid and known to this node.
    Phase 1: validates format and checks against own identity.
    Phase 5 will add cryptographic signature verification.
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

    # Phase 1: unknown identities are unverified (no registry yet — Phase 2)
    return VerifyResponse(
        verified=False,
        identity=identity,
        timestamp=timestamp,
        message="Identity not recognized by this node. Registry lookup available in Phase 2.",
    )

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"Starting UACP node  {config.SERVICE_ID}")
    print(f"Skills: {config.SERVICE_SKILLS}")
    print(f"Docs:   http://{config.HOST}:{config.PORT}/docs")
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=True)
