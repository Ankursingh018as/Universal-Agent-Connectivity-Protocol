from typing import Any, Literal
from pydantic import BaseModel, Field


class CapabilityResponse(BaseModel):
    """Response schema for GET /.uacp/meta"""
    id: str = Field(..., description="UACP identity URI of this service")
    skills: list[str] = Field(..., description="Skills this service can execute")
    version: str = Field(..., description="UACP protocol version")
    protocol: Literal["uacp"] = "uacp"


class TaskRequest(BaseModel):
    """Request schema for POST /uacp/task"""
    task: str = Field(..., description="Skill/task name to execute")
    input: dict[str, Any] = Field(default_factory=dict, description="Task input parameters")


class TaskResponse(BaseModel):
    """Response schema for POST /uacp/task"""
    status: Literal["success", "error", "pending"]
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class VerifyResponse(BaseModel):
    """Response schema for GET /uacp/verify"""
    verified: bool
    identity: str
    timestamp: str
    message: str


# ---------------------------------------------------------------------------
# Phase 2 — Discovery (Layer 3)
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    """Request schema for POST /uacp/register"""
    id: str = Field(..., description="UACP identity URI of the registering service")
    skills: list[str] = Field(..., description="Skills offered by the service")
    version: str = Field(default="1.0", description="UACP protocol version")
    endpoint: str = Field(..., description="Base URL where the service is reachable")


class RegisterResponse(BaseModel):
    """Response schema for POST /uacp/register"""
    registered: bool
    id: str
    message: str


class RegistryEntry(BaseModel):
    """A single node stored in the registry."""
    id: str
    skills: list[str]
    version: str
    endpoint: str
    registered_at: str


class FindResponse(BaseModel):
    """Response schema for GET /uacp/find"""
    skill: str
    matches: list[RegistryEntry]


class RegistryListResponse(BaseModel):
    """Response schema for GET /uacp/registry"""
    count: int
    nodes: list[RegistryEntry]


class UnregisterResponse(BaseModel):
    """Response schema for DELETE /uacp/register"""
    removed: bool
    id: str
    message: str
