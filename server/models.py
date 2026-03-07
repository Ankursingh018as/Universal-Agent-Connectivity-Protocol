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
