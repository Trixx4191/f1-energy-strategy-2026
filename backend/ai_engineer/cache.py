"""
AI response cache.

Race weekends generate a lot of repeated questions against the same
underlying data ("what's the balance in T3?" asked five different ways).
Cache the final AI response keyed on (session snapshot hash, question),
so repeat/similar queries don't re-run a multi-turn tool-calling loop.

This is an in-memory dict for now — the interface is intentionally
Redis-shaped (get/set/make_key) so swapping in a real Redis client later
is a one-file change, not a rewrite of every caller. See project plan
Phase 6 for the Redis swap.
"""

from __future__ import annotations

import hashlib
import json
from typing import Protocol

from backend.schema.models import Session


class CacheBackend(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, ttl_seconds: int = 3600) -> None: ...


class InMemoryCache:
    """Dict-backed cache. Same get/set shape as a Redis client would have
    (minus actual TTL enforcement, which doesn't matter for a single
    process's lifetime) so this is a drop-in stand-in during development."""

    def __init__(self):
        self._store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._store.get(key)

    def set(self, key: str, value: str, ttl_seconds: int = 3600) -> None:
        self._store[key] = value

    def clear(self) -> None:
        self._store.clear()


def session_snapshot_hash(session: Session) -> str:
    """A cache key component that changes iff the underlying data changes —
    so a cached answer is invalidated automatically if the session is
    reloaded with different laps, not just left stale forever."""
    payload = {
        "track": session.metadata.track,
        "driver": session.metadata.driver,
        "lap_numbers": sorted(l.lap_number for l in session.laps),
        "lap_times": sorted((l.lap_number, l.lap_time) for l in session.laps),
    }
    raw = json.dumps(payload, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


def make_cache_key(session: Session, question: str) -> str:
    snapshot = session_snapshot_hash(session)
    q_norm = question.strip().lower()
    q_hash = hashlib.sha256(q_norm.encode()).hexdigest()[:16]
    return f"ai_response:{snapshot}:{q_hash}"
