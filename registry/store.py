"""
In-memory node registry store.

All registered nodes are keyed by their UACP identity URI.
Thread-safety is provided by a simple asyncio.Lock because FastAPI runs in a
single-process async event loop. For a production registry, swap this with
a persistent backend (Redis, SQLite, Postgres, etc.).
"""

import asyncio
from datetime import datetime, timezone
from typing import Optional

from models import NodeEntry


class RegistryStore:
    def __init__(self) -> None:
        self._nodes: dict[str, NodeEntry] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    async def register(self, entry: NodeEntry) -> NodeEntry:
        """Insert or replace a node registration. Returns the stored entry."""
        async with self._lock:
            self._nodes[entry.id] = entry
        return entry

    async def unregister(self, identity: str) -> bool:
        """Remove a node by identity URI. Returns True if it existed."""
        async with self._lock:
            return self._nodes.pop(identity, None) is not None

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    async def get(self, identity: str) -> Optional[NodeEntry]:
        """Return a node entry by identity URI, or None if not found."""
        return self._nodes.get(identity)

    async def find_by_skill(self, skill: str) -> list[NodeEntry]:
        """Return all nodes that declare the requested skill."""
        return [
            node for node in self._nodes.values()
            if skill in node.skills
        ]

    async def all_nodes(self) -> list[NodeEntry]:
        """Return all registered nodes."""
        return list(self._nodes.values())

    async def count(self) -> int:
        return len(self._nodes)


# Singleton store — imported by main.py
store = RegistryStore()
