"""
UACP Phase 2 — In-Memory Discovery Registry

Stores registered UACP nodes and supports skill-based lookup.
In production this would be backed by a persistent store; the
in-memory dict is sufficient for the reference implementation.
"""
import threading
from datetime import datetime, timezone
from typing import Optional

from models import RegistryEntry


class Registry:
    """Thread-safe in-memory registry of UACP nodes."""

    def __init__(self) -> None:
        self._nodes: dict[str, RegistryEntry] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def register(self, id: str, skills: list[str], version: str, endpoint: str) -> RegistryEntry:
        """Register or update a node in the registry."""
        entry = RegistryEntry(
            id=id,
            skills=skills,
            version=version,
            endpoint=endpoint,
            registered_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        with self._lock:
            self._nodes[id] = entry
        return entry

    def unregister(self, id: str) -> bool:
        """Remove a node from the registry. Returns True if it existed."""
        with self._lock:
            return self._nodes.pop(id, None) is not None

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def find_by_skill(self, skill: str) -> list[RegistryEntry]:
        """Return all nodes that declare a given skill."""
        with self._lock:
            return [e for e in self._nodes.values() if skill in e.skills]

    def get(self, id: str) -> Optional[RegistryEntry]:
        """Look up a single node by identity URI."""
        with self._lock:
            return self._nodes.get(id)

    def list_all(self) -> list[RegistryEntry]:
        """Return all registered nodes."""
        with self._lock:
            return list(self._nodes.values())

    def contains(self, id: str) -> bool:
        """Check whether a node is registered."""
        with self._lock:
            return id in self._nodes


# Singleton instance used by the server
registry = Registry()
