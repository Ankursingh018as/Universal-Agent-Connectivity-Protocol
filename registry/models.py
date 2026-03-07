"""Pydantic models for the UACP registry — mirrors spec/register.schema.json and spec/discover.schema.json."""

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

class RegistrationRequest(BaseModel):
    """Body for POST /uacp/register."""
    id: str = Field(
        ...,
        pattern=r"^uacp://[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+$",
        description="Unique UACP identity URI.",
        examples=["uacp://weather.service.001"],
    )
    skills: list[str] = Field(
        ...,
        min_length=1,
        description="Skill names this node can execute.",
    )
    version: str = Field(..., min_length=1)
    endpoint: str = Field(
        ...,
        description="Base HTTP URL where this node's UACP endpoints are reachable.",
        examples=["http://localhost:8000"],
    )
    metadata: Optional[dict[str, Any]] = Field(default=None)

    @field_validator("skills")
    @classmethod
    def validate_skills(cls, v: list[str]) -> list[str]:
        import re
        pattern = re.compile(r"^[a-z0-9_]+$")
        for skill in v:
            if not pattern.match(skill):
                raise ValueError(
                    f"Skill '{skill}' must match ^[a-z0-9_]+$ (lowercase alphanumeric and underscore only)"
                )
        if len(v) != len(set(v)):
            raise ValueError("Skills must be unique")
        return v


class RegistrationResponse(BaseModel):
    """Response for POST /uacp/register."""
    registered: bool
    id: str
    registered_at: str
    message: str


# ---------------------------------------------------------------------------
# Node entry (stored + returned in discovery)
# ---------------------------------------------------------------------------

class NodeEntry(BaseModel):
    """A registered UACP node as stored in the registry."""
    id: str
    endpoint: str
    skills: list[str]
    version: str
    registered_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    metadata: Optional[dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

class DiscoverResponse(BaseModel):
    """Response for GET /uacp/find?skill=<skill> — mirrors spec/discover.schema.json."""
    skill: str
    matches: list[NodeEntry]
    count: int


# ---------------------------------------------------------------------------
# Node list (all nodes)
# ---------------------------------------------------------------------------

class NodeListResponse(BaseModel):
    nodes: list[NodeEntry]
    count: int


# ---------------------------------------------------------------------------
# Unregister
# ---------------------------------------------------------------------------

class UnregisterResponse(BaseModel):
    unregistered: bool
    id: str
    message: str


# ---------------------------------------------------------------------------
# Registry verify (extends the base UACP verify schema)
# ---------------------------------------------------------------------------

class RegistryVerifyResponse(BaseModel):
    """Registry-issued verify response — identity looked up against stored nodes."""
    verified: bool
    identity: str
    timestamp: str
    message: str
    node: Optional[NodeEntry] = None
