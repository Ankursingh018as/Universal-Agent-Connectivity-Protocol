"""
UACP Client — Reusable Python client for interacting with UACP nodes and registries.

Provides:
  - UACPClient:    talk to a single UACP node (meta, task, verify)
  - RegistryClient: talk to a UACP registry (register, find, list, verify)
"""
import httpx
from typing import Any, Optional


class UACPClient:
    """Client for communicating with a single UACP node."""

    def __init__(self, endpoint: str, timeout: float = 10.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout

    async def meta(self) -> dict[str, Any]:
        """GET /.uacp/meta — retrieve the node's capability declaration."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.endpoint}/.uacp/meta")
            resp.raise_for_status()
            return resp.json()

    async def task(self, skill: str, input: dict[str, Any] | None = None) -> dict[str, Any]:
        """POST /uacp/task — execute a skill on the node."""
        payload = {"task": skill, "input": input or {}}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.endpoint}/uacp/task", json=payload)
            resp.raise_for_status()
            return resp.json()

    async def verify(self, identity: str) -> dict[str, Any]:
        """GET /uacp/verify — verify an identity against this node."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.endpoint}/uacp/verify", params={"identity": identity})
            resp.raise_for_status()
            return resp.json()

    async def health(self) -> dict[str, Any]:
        """GET / — basic health check."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.endpoint}/")
            resp.raise_for_status()
            return resp.json()

    def __repr__(self) -> str:
        return f"UACPClient({self.endpoint!r})"


class RegistryClient:
    """Client for communicating with a UACP discovery registry."""

    def __init__(self, endpoint: str, timeout: float = 10.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout

    async def register(
        self,
        id: str,
        skills: list[str],
        endpoint: str,
        version: str = "1.0",
    ) -> dict[str, Any]:
        """POST /uacp/register — register a node with the registry."""
        payload = {"id": id, "skills": skills, "version": version, "endpoint": endpoint}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.endpoint}/uacp/register", json=payload)
            resp.raise_for_status()
            return resp.json()

    async def find(self, skill: str) -> list[dict[str, Any]]:
        """GET /uacp/find?skill=... — discover nodes by skill. Returns the matches list."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.endpoint}/uacp/find", params={"skill": skill})
            resp.raise_for_status()
            data = resp.json()
            return data.get("matches", [])

    async def list_nodes(self) -> list[dict[str, Any]]:
        """GET /uacp/registry — list all registered nodes."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.endpoint}/uacp/registry")
            resp.raise_for_status()
            data = resp.json()
            return data.get("nodes", [])

    async def verify(self, identity: str) -> dict[str, Any]:
        """GET /uacp/verify — verify an identity against the registry."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.endpoint}/uacp/verify", params={"identity": identity})
            resp.raise_for_status()
            return resp.json()

    def __repr__(self) -> str:
        return f"RegistryClient({self.endpoint!r})"
