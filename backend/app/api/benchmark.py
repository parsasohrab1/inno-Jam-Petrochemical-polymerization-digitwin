"""International benchmark endpoint (see docs/BENCHMARK.md)."""
from __future__ import annotations

from fastapi import APIRouter

from app import benchmark

router = APIRouter()


@router.get("/benchmark")
def international_benchmark() -> dict:
    return benchmark.report()
