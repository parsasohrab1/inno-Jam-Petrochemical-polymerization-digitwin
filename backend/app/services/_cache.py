"""Tiny monotonic TTL cache for expensive optimiser calls."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

_store: dict[str, tuple[float, Any]] = {}


def cached(key: str, ttl_s: float, producer: Callable[[], Any]) -> Any:
    now = time.monotonic()
    hit = _store.get(key)
    if hit is not None and now - hit[0] < ttl_s:
        return hit[1]
    value = producer()
    _store[key] = (now, value)
    return value


def invalidate(prefix: str = "") -> None:
    for k in [k for k in _store if k.startswith(prefix)]:
        _store.pop(k, None)
