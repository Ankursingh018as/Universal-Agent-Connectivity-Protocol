"""
UACP Reference Registry — Phase 2

Implements Layer 3 (Discovery) and registry-backed Layer 5 (Trust/Verification).

Endpoints
---------
GET  /                                 Health check
POST /uacp/register                    Register a node
DELETE /uacp/unregister?identity=...   Deregister a node
GET  /uacp/find?skill=<skill>          Discover nodes by skill
GET  /uacp/nodes                       List all registered nodes
GET  /uacp/verify?identity=<id>        Verify an identity against the registry

Run
---
    uvicorn main:app --host 0.0.0.0 --port 9000 --reload
"""

from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

import config
from models import (
    DiscoverResponse,
    NodeEntry,
    NodeListResponse,
    RegistrationRequest,
    RegistrationResponse,
    RegistryVerifyResponse,
    UnregisterResponse,
)
from store import store

app = FastAPI(
    title="UACP Reference Registry",
    description="Phase 2 — Registry service implementing Layer 3 Discovery and Layer 5 Verification.",
    version=config.REGISTRY_VERSION,
)

_started_at = datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
async def health():
    """Registry liveness check."""
    return {
        "status": "ok",
        "registry_id": config.REGISTRY_ID,
        "version": config.REGISTRY_VERSION,
        "protocol": "uacp",
        "started_at": _started_at,
        "registered_nodes": await store.count(),
    }


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

@app.post("/uacp/register", response_model=RegistrationResponse, tags=["Registry"])
async def register_node(body: RegistrationRequest):
    """
    Register a UACP node with the registry.

    The node announces its identity URI, the skills it exposes, its version,
    and the HTTP endpoint where its UACP APIs are reachable. Calling this
    endpoint again with the same identity replaces the existing registration
    (idempotent upsert).
    """
    entry = NodeEntry(
        id=body.id,
        endpoint=body.endpoint,
        skills=body.skills,
        version=body.version,
        metadata=body.metadata,
    )
    await store.register(entry)
    return RegistrationResponse(
        registered=True,
        id=body.id,
        registered_at=entry.registered_at,
        message=f"Node '{body.id}' registered successfully with {len(body.skills)} skill(s).",
    )


# ---------------------------------------------------------------------------
# Unregistration
# ---------------------------------------------------------------------------

@app.delete("/uacp/unregister", response_model=UnregisterResponse, tags=["Registry"])
async def unregister_node(identity: str = Query(..., description="UACP identity URI to remove")):
    """
    Remove a node from the registry by its identity URI.
    Returns 404 if the identity is not currently registered.
    """
    removed = await store.unregister(identity)
    if not removed:
        raise HTTPException(
            status_code=404,
            detail=f"Identity '{identity}' not found in registry.",
        )
    return UnregisterResponse(
        unregistered=True,
        id=identity,
        message=f"Node '{identity}' removed from registry.",
    )


# ---------------------------------------------------------------------------
# Discovery — Layer 3
# ---------------------------------------------------------------------------

@app.get("/uacp/find", response_model=DiscoverResponse, tags=["Discovery"])
async def find_nodes(skill: str = Query(..., description="Skill name to search for")):
    """
    Discover all registered nodes that provide a given skill.

    Returns a list of matching node entries including their identities,
    endpoints, and full skill lists — everything an agent needs to begin
    communicating with them.
    """
    import re
    if not re.match(r"^[a-z0-9_]+$", skill):
        raise HTTPException(
            status_code=422,
            detail="Skill name must match ^[a-z0-9_]+$ (lowercase alphanumeric and underscore only).",
        )
    matches = await store.find_by_skill(skill)
    return DiscoverResponse(skill=skill, matches=matches, count=len(matches))


# ---------------------------------------------------------------------------
# Node listing
# ---------------------------------------------------------------------------

@app.get("/uacp/nodes", response_model=NodeListResponse, tags=["Registry"])
async def list_nodes():
    """Return all nodes currently registered in the registry."""
    nodes = await store.all_nodes()
    return NodeListResponse(nodes=nodes, count=len(nodes))


# ---------------------------------------------------------------------------
# Verification — Layer 5 (registry-backed)
# ---------------------------------------------------------------------------

@app.get("/uacp/verify", response_model=RegistryVerifyResponse, tags=["Trust"])
async def verify_identity(identity: str = Query(..., description="UACP identity URI to verify")):
    """
    Verify whether a UACP identity is registered and therefore recognized
    by the network.

    Phase 2 implements registry-backed verification: an identity is
    considered verified if it appears in the registry's store. Phase 5
    will extend this with cryptographic signature validation.
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    node = await store.get(identity)

    if node is not None:
        return RegistryVerifyResponse(
            verified=True,
            identity=identity,
            timestamp=timestamp,
            message=f"Identity '{identity}' is registered and verified.",
            node=node,
        )

    return RegistryVerifyResponse(
        verified=False,
        identity=identity,
        timestamp=timestamp,
        message=f"Identity '{identity}' is not registered in this registry. "
                "Cryptographic verification available in Phase 5.",
        node=None,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=True)
